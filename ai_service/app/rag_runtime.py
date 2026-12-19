"""Runtime Loader, SHA-256 Tamper Guard, Copy-Guard Verifier & Discourse Realizer for AyurSutra RAG."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import torch

from ai_service.app.rag_models import (
    INTENT_LABELS,
    PAD_ID,
    AyurBiEncoder1024,
    AyurIntentRouterNet,
    AyurPointerGeneratorLLM,
    AyurSentenceCrossEncoder,
    AyurSubwordTokenizer,
)
from ai_service.app.rag_synthesis import (
    rerank_candidate_chunks,
    synthesize_structured_answer,
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_garbled_pdf_line(ln: str) -> bool:
    """Filter out KrutiDev/Devlys Sanskrit scan mojibake, bib references, and figure noise."""
    s = (ln or "").strip()
    if not s:
        return True
    low = s.lower()
    if any(
        bib in low
        for bib in (
            "available from:",
            "et al.",
            "government of india;",
            "http://",
            "https://",
            "isbn",
            "researchgate.net",
            "see discussions, stats",
            "some panchakarma centres in india",
            "llllllll",
        )
    ):
        return True
    if any(ch in s for ch in ("¼", "½", "¾", "∙", "lwñ", "vñâ", "pñlañ", "vokE", "lE;d")):
        return True
    if re.search(r"[A-Za-z][~;@`^\u201d\u2018\u2019][A-Za-z]|[¼½]\s*[A-Za-z0-9]", s):
        return True
    return False


def _split_sentences_clean(text: str, section_title: str = "") -> list[str]:
    norm_txt = (text or "").replace("\uf0b7", " ").replace("\uf0d8", " ").replace("\xa0", " ").strip()
    cleaned = re.sub(r"^#{1,6}\s+", "", norm_txt, flags=re.MULTILINE)
    sec_norm = {re.sub(r"\s+", " ", p.strip().lower()) for p in (section_title or "").split("·") if p.strip()}
    raw_lines = [re.sub(r"\s+", " ", ln.lstrip("•▪●-\uf0b7\uf0d8\t ")).strip() for ln in cleaned.splitlines() if ln.strip()]

    # Merge soft-wrapped PDF lines while skipping mojibake/bibliography lines & preserving tables
    lines: list[str] = []
    for ln in raw_lines:
        ln_low = ln.lower()
        if ln_low in sec_norm or _is_garbled_pdf_line(ln):
            continue
        if (
            lines
            and "|" not in ln
            and "|" not in lines[-1]
            and not lines[-1].endswith((".", "!", "?", ":"))
            and len(lines[-1].split()) >= 4
            and (ln[0].islower() or ln[0].isdigit() or len(ln.split()) <= 10)
        ):
            lines[-1] = f"{lines[-1]} {ln}"
        else:
            lines.append(ln)

    sents: list[str] = []
    for ln in lines:
        ln_low = ln.lower()
        if ln_low in sec_norm or _is_garbled_pdf_line(ln):
            continue
        if not ln.endswith((".", "!", "?")) and len(ln.split()) <= 11:
            continue
        protected = (
            ln.replace("e.g.,", "eg_comma")
            .replace("e.g.", "eg_dot")
            .replace("i.e.,", "ie_comma")
            .replace("i.e.", "ie_dot")
            .replace("Dr.", "Dr_tok")
            .replace("Mr.", "Mr_tok")
            .replace("Ms.", "Ms_tok")
            .replace("Mrs.", "Mrs_tok")
            .replace("vs.", "vs_tok")
            .replace("p.m.", "pm_tok")
            .replace("a.m.", "am_tok")
        )
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\(])", protected)
        for p in parts:
            restored = (
                p.replace("eg_comma", "e.g.,")
                .replace("eg_dot", "e.g.")
                .replace("ie_comma", "i.e.,")
                .replace("ie_dot", "i.e.")
                .replace("Dr_tok", "Dr.")
                .replace("Mr_tok", "Mr.")
                .replace("Ms_tok", "Ms.")
                .replace("Mrs_tok", "Mrs.")
                .replace("vs_tok", "vs.")
                .replace("pm_tok", "p.m.")
                .replace("am_tok", "a.m.")
                .strip()
            )
            # Clean PDF footnote superscripts attached to end of words (e.g. 'disorders21.' -> 'disorders.', 'Amasaya)20.' -> 'Amasaya).')
            restored = re.sub(r"([a-z\)])\d{1,3}(?=[.,;:]|\s|$)", r"\1", restored)
            restored = re.sub(r"\.\.+", ".", restored)
            restored = re.sub(r"\(\s*$", "", restored).strip()
            # Strip trailing incomplete heading stubs appended at end of paragraphs (e.g. "Post Vamana regimen:")
            restored = re.sub(r"\s+[A-Z][A-Za-z0-9\s/-]{2,40}:\s*$", "", restored).strip()
            if restored.endswith(":"):
                continue
            # Filter truncated mid-phrase fragments, mojibake, and raw chemical formula rows
            if _is_garbled_pdf_line(restored):
                continue
            if len(restored.split()) < 5 or len(restored) < 24 or not restored[0].isupper():
                continue
            if re.search(r"\b(?:as|by|for|with|and|or|to|of|in|from|into|such|namely|the|a|an|include|includes|i\.e\.?|e\.g\.?)\s*[.:]?$", restored, re.IGNORECASE):
                continue
            if re.search(r"\([A-Za-z]{1,4}\d+[A-Za-z0-9]*\)", restored):
                continue
            sents.append(restored)
    return sents


def _extract_numeric_tokens(text: str) -> set[str]:
    """Extract times, counts, durations, suite codes, and dosages for strict hallucination checking."""
    no_cite = re.sub(r"\[Source\s+\d+\]", "", text, flags=re.IGNORECASE)
    return set(re.findall(r"\b\d+(?::\d+)?(?:\.\d+)?\b", no_cite))


def _humanize_case(text: str, source_corpus_text: str) -> str:
    """Restore clean Title/Acronym capitalization for lowercase tokenizer decodings using source casing."""
    src_words = re.findall(r"[A-Za-z0-9-]+", source_corpus_text)
    case_map: dict[str, str] = {}
    for w in src_words:
        low = w.lower()
        if w != low and low not in case_map:
            case_map[low] = w
    for fixed in ("AyurSutra", "OPD", "Panchakarma", "Samsarjana", "Krama", "Vamana", "Virechana", "Basti", "Shirodhara", "Abhyanga", "Nasya", "Swedana", "Svedana", "UHID", "QR", "DPDP", "OTP", "CCRAS", "AM", "PM", "PK-01", "PK-02", "PK-03", "PK-04", "PK-05", "PK-06"):
        case_map[fixed.lower()] = fixed

    def _repl(m: re.Match[str]) -> str:
        w = m.group(0)
        return case_map.get(w.lower(), w)

    fixed_txt = re.sub(r"\b[a-zA-Z0-9-]+\b", _repl, text)
    # Capitalize start of each sentence
    fixed_txt = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), fixed_txt)
    return fixed_txt.strip()


def verify_copy_grounded_answer(
    generated_text: str,
    source_sentences: list[tuple[int, str]],
    citations_count: int,
) -> tuple[bool, str]:
    """Strict Zero-Hallucination & Fluency Copy-Guard: block word salad, cross-source errors, or invented facts."""
    txt = (generated_text or "").strip()
    no_cite_txt = re.sub(r"\[Source\s+\d+\]", "", txt, flags=re.IGNORECASE).strip()
    all_gen_toks = re.findall(r"[a-zA-Z0-9]+", no_cite_txt.lower())
    if len(all_gen_toks) < 6 or not no_cite_txt.endswith((".", "!", "?")):
        return False, ""

    # Anti-gibberish fluency checks: reject repetitive/fragmented generation
    unique_ratio = len(set(all_gen_toks)) / len(all_gen_toks)
    if unique_ratio < 0.70:
        return False, ""

    cited_nums = [int(n) for n in re.findall(r"\[Source\s+(\d+)\]", txt, flags=re.IGNORECASE)]
    if not cited_nums or any(n < 1 or n > citations_count for n in cited_nums):
        return False, ""

    full_source_text = " ".join(s for _, s in source_sentences)
    gen_nums = _extract_numeric_tokens(txt)
    src_nums = _extract_numeric_tokens(full_source_text)
    if not gen_nums.issubset(src_nums):
        return False, ""

    # Bigram & exact per-source grounding checks
    src_toks_all = re.findall(r"[a-zA-Z0-9]+", full_source_text.lower())
    src_bigrams = set(zip(src_toks_all, src_toks_all[1:]))
    gen_bigrams = list(zip(all_gen_toks, all_gen_toks[1:]))
    if not gen_bigrams:
        return False, ""
    bigram_prec = sum(1 for bg in gen_bigrams if bg in src_bigrams) / len(gen_bigrams)
    if bigram_prec < 0.72:
        return False, ""

    # Per-cited-source entailment: text must share meaningful content bigrams with the cited source(s)
    for src_k in set(cited_nums):
        k_txt = " ".join(s for idx, s in source_sentences if idx == src_k)
        k_toks = re.findall(r"[a-zA-Z0-9]+", k_txt.lower())
        k_bi = set(zip(k_toks, k_toks[1:]))
        if not k_bi or not any(bg in k_bi for bg in gen_bigrams):
            return False, ""

    stop = {
        "the", "a", "an", "and", "or", "is", "are", "to", "of", "for", "in", "on", "at", "with", "by",
        "from", "as", "your", "you", "this", "that", "it", "be", "can", "may", "must", "should", "source",
        "before", "after", "please", "hospital", "ayursutra",
    }
    gen_words = [w for w in re.findall(r"[a-zA-Z]{3,}", no_cite_txt.lower()) if w not in stop]
    src_words = set(re.findall(r"[a-zA-Z]{3,}", full_source_text.lower()))
    if not gen_words:
        return False, ""
    if sum(1 for w in gen_words if w in src_words) / len(gen_words) < 0.80:
        return False, ""

    return True, _humanize_case(txt, full_source_text)


class RagModelBundle:
    """Loaded, SHA-256 verified bundle of all 4 from-scratch RAG neural models."""

    def __init__(self, artifact_dir: Path):
        manifest_path = artifact_dir / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Missing manifest.json in {artifact_dir}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        for key, fname in (
            ("tokenizer_json", "tokenizer.json"),
            ("bi_encoder_pt", "bi_encoder.pt"),
            ("intent_router_pt", "intent_router.pt"),
            ("cross_encoder_pt", "cross_encoder.pt"),
            ("pointer_gen_pt", "pointer_gen.pt"),
        ):
            fpath = artifact_dir / fname
            if not fpath.exists():
                raise FileNotFoundError(f"Missing {fname} in {artifact_dir}")
            expected_sha = manifest["files"][key]["sha256"]
            actual_sha = sha256_file(fpath)
            if actual_sha.lower() != expected_sha.lower():
                raise ValueError(f"SHA-256 tamper mismatch on {fname}: expected {expected_sha}, got {actual_sha}")

        self.artifact_dir = artifact_dir
        self.manifest = manifest
        self.model_version = manifest.get("model_version", "ayur-rag-scratch-v1.0")
        self.tokenizer = AyurSubwordTokenizer.load(artifact_dir / "tokenizer.json")

        bi_ckpt = torch.load(artifact_dir / "bi_encoder.pt", map_location="cpu", weights_only=True)
        self.bi_encoder = AyurBiEncoder1024(**bi_ckpt["config"])
        self.bi_encoder.load_state_dict(bi_ckpt["state_dict"])
        self.bi_encoder.eval()

        int_ckpt = torch.load(artifact_dir / "intent_router.pt", map_location="cpu", weights_only=True)
        self.intent_router = AyurIntentRouterNet(**int_ckpt["config"])
        self.intent_router.load_state_dict(int_ckpt["state_dict"])
        self.intent_router.eval()
        self.intent_temp = float(int_ckpt.get("temperature", 1.0))

        ce_ckpt = torch.load(artifact_dir / "cross_encoder.pt", map_location="cpu", weights_only=True)
        self.cross_encoder = AyurSentenceCrossEncoder(**ce_ckpt["config"])
        self.cross_encoder.load_state_dict(ce_ckpt["state_dict"])
        self.cross_encoder.eval()

        pg_ckpt = torch.load(artifact_dir / "pointer_gen.pt", map_location="cpu", weights_only=True)
        self.pointer_gen = AyurPointerGeneratorLLM(**pg_ckpt["config"])
        self.pointer_gen.load_state_dict(pg_ckpt["state_dict"])
        self.pointer_gen.eval()

    @torch.no_grad()
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        max_len = self.bi_encoder.max_len
        encoded = [self.tokenizer.encode(t, max_len=max_len, add_cls=True, add_eos=True) for t in texts]
        pad_len = max(len(x) for x in encoded)
        batch = torch.full((len(encoded), pad_len), PAD_ID, dtype=torch.long)
        for i, seq in enumerate(encoded):
            batch[i, : len(seq)] = torch.tensor(seq, dtype=torch.long)
        vecs = self.bi_encoder(batch).cpu().numpy()
        return [[float(x) for x in row] for row in vecs]

    @torch.no_grad()
    def classify_intent(self, query: str) -> dict[str, Any]:
        ids = self.tokenizer.encode(query, max_len=64, add_cls=True, add_eos=True)
        t_in = torch.tensor([ids], dtype=torch.long)
        logits = self.intent_router(t_in) / max(0.2, self.intent_temp)
        probs = torch.softmax(logits, dim=-1)[0].cpu().numpy()
        best_idx = int(np.argmax(probs))
        return {
            "intent": INTENT_LABELS[best_idx],
            "confidence": round(float(probs[best_idx]), 4),
            "probabilities": {INTENT_LABELS[i]: round(float(probs[i]), 4) for i in range(len(INTENT_LABELS))},
        }

    @torch.no_grad()
    def rerank_chunks(
        self,
        query: str,
        candidate_docs: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Score and re-rank candidate chunks using the loaded Cross-Encoder + Ayurvedic lexical alignment."""
        return rerank_candidate_chunks(
            cross_encoder=self.cross_encoder,
            tokenizer=self.tokenizer,
            query=query,
            candidate_docs=candidate_docs,
        )

    @torch.no_grad()
    def rank_and_generate(
        self,
        query: str,
        candidate_docs: list[dict[str, Any]],
        patient_mode: bool = True,
        use_generator: bool = True,
    ) -> dict[str, Any]:
        """Rank candidate sentences via Cross-Encoder + lexical query focus, then synthesize grounded response."""
        res = synthesize_structured_answer(
            cross_encoder=self.cross_encoder,
            tokenizer=self.tokenizer,
            query=query,
            candidate_docs=candidate_docs,
            patient_mode=patient_mode,
        )
        if res.get("used_source_indices"):
            return res
        sent_pool: list[tuple[int, str]] = []
        seen_norm: set[str] = set()
        for src_idx, doc in enumerate(candidate_docs, start=1):
            for sent in _split_sentences_clean(doc.get("passage_text", ""), section_title=doc.get("section", "")):
                nk = re.sub(r"\s+", " ", sent.lower())
                if nk in seen_norm:
                    continue
                seen_norm.add(nk)
                sent_pool.append((src_idx, sent))

        if not sent_pool:
            return {"answer": "", "used_source_indices": [], "mode": "empty", "copy_verified": False}

        # Pairwise cross-encoder scoring for every candidate sentence
        max_len = self.cross_encoder.max_len
        pair_ids: list[list[int]] = []
        pair_segs: list[list[int]] = []
        for _, sent in sent_pool:
            i_ids, s_ids = self.tokenizer.encode_pair(query, sent, max_len=max_len)
            pair_ids.append(i_ids)
            pair_segs.append(s_ids)
        pad_len = max(len(p) for p in pair_ids)
        b_ids = torch.full((len(pair_ids), pad_len), PAD_ID, dtype=torch.long)
        b_segs = torch.zeros((len(pair_ids), pad_len), dtype=torch.long)
        for idx, (i_ids, s_ids) in enumerate(zip(pair_ids, pair_segs, strict=True)):
            b_ids[idx, : len(i_ids)] = torch.tensor(i_ids, dtype=torch.long)
            b_segs[idx, : len(s_ids)] = torch.tensor(s_ids, dtype=torch.long)

        rel_logits, _ = self.cross_encoder(b_ids, b_segs)
        rel_probs = torch.sigmoid(rel_logits).cpu().numpy()

        # Blend Cross-Encoder probability with domain-keyword IDF + Ayurvedic synonym match across candidate sentences
        stop_q = {
            "what", "are", "the", "and", "how", "does", "do", "can", "you", "for", "with", "this", "that",
            "should", "before", "after", "when", "where", "which", "who", "tell", "from", "into", "their", "give",
            "book", "panchakarma", "explain", "describe", "meaning", "about", "its",
        }
        all_q_toks = [t for t in re.findall(r"[a-zA-Z0-9-]{2,}", query.lower()) if t not in {"what", "are", "the", "and", "how", "does", "do", "can", "you", "for", "with", "should", "is", "in", "to", "a", "an", "my", "i", "its"}]
        specific_q = [t for t in all_q_toks if t not in stop_q] or all_q_toks
        _rag_syns = {
            "basti": ("vasti", "vastikarma", "enema", "matra", "niruha", "anuvasana"),
            "vasti": ("basti", "vastikarma", "enema"),
            "vamana": ("vamanam", "emesis", "emetic"),
            "virechana": ("virechan", "purgation"),
            "nasya": ("nasal", "errhine"),
            "abhyanga": ("massage", "snehana", "oleation"),
            "swedana": ("svedana", "sweda", "vashpa", "steam", "sudation"),
            "shirodhara": ("murdhataila", "forehead", "dhara"),
            "treatment": ("therapy", "procedure", "measure", "chikitsa"),
            "therapy": ("treatment", "procedure", "measure"),
            "benefits": ("benefit", "indications", "scientific", "cure", "prevent", "enhances", "management", "therapeutic", "purpose", "choice"),
            "benefit": ("benefits", "indications", "scientific", "cure", "prevent", "enhances", "management", "therapeutic", "choice"),
            "detoxification": ("samshodhana", "bio-cleansing", "cleansing", "toxic", "toxins", "eliminate", "elimination", "expelled"),
            "detox": ("samshodhana", "bio-cleansing", "cleansing", "toxic", "toxins", "eliminate"),
        }
        is_overview_q = bool(
            re.search(r"\b(what\s+is|what\s+are|explain|describe|meaning|benefits?|how\s+does|detox)\b", query.lower())
        )
        df_s: dict[str, int] = {}
        sent_tok_sets: list[set[str]] = []
        for _, stxt in sent_pool:
            st = set(re.findall(r"[a-zA-Z0-9-]{2,}", stxt.lower()))
            sent_tok_sets.append(st)
            for tok in st:
                df_s[tok] = df_s.get(tok, 0) + 1

        import math as _math
        n_s = max(1, len(sent_pool))
        idf_q = {t: _math.log((n_s + 1) / (df_s.get(t, 0) + df_s.get(f"{t}s", 0) + 1)) + 1.0 for t in specific_q}
        tot_idf = sum(idf_q.values()) or 1.0

        combined_scores = np.zeros(len(sent_pool), dtype=float)
        lex_scores = np.zeros(len(sent_pool), dtype=float)
        for i, st_set in enumerate(sent_tok_sets):
            stxt_low = sent_pool[i][1].lower()
            matched = {
                t
                for t in specific_q
                if (
                    t in st_set
                    or (len(t) >= 4 and f"{t}s" in st_set)
                    or (len(t) >= 5 and t.endswith("s") and t[:-1] in st_set)
                    or any(s in st_set for s in _rag_syns.get(t, ()))
                )
            }
            lex_sc = sum(idf_q[t] for t in matched) / tot_idf if specific_q else 0.0
            lex_scores[i] = lex_sc
            # Light source-rank prior so top retrieval docs win ties
            src_prior = max(0.0, 0.08 - 0.02 * (sent_pool[i][0] - 1))
            def_bonus = 0.0
            target_subject_toks = []
            for qt in specific_q:
                if qt in ("vamana", "virechana", "basti", "vasti", "vastikarma", "nasya", "shirodhara", "abhyanga", "swedana", "svedana", "panchakarma", "shodhana", "samshodhana", "purvakarma", "snehana", "kativasti"):
                    target_subject_toks.append(qt)
                    target_subject_toks.extend(_rag_syns.get(qt, ()))
            if is_overview_q and lex_sc > 0.0 and (
                any(
                    p in stxt_low
                    for p in (
                        "means to",
                        "is the procedure",
                        "is a procedure",
                        "is a type of",
                        "is a bio-cleansing",
                        "can be defined as",
                        "refers to",
                        "treatment of choice",
                        "most important procedure",
                        "intends to eliminate",
                        "help to prevent and cure",
                        "plays a definite role",
                        "scientific observation",
                    )
                )
            ):
                def_bonus = 0.20
                if target_subject_toks and any(
                    re.match(rf"^(?:the\s+)?{re.escape(tok)}(?:karma)?\s+(?:means\b|is\s+(?:the|a)\b|can be defined)", stxt_low)
                    for tok in target_subject_toks
                ):
                    def_bonus += 0.28
            elif is_overview_q and ("approx." in stxt_low or stxt_low.startswith("afterwards ") or " - 1" in stxt_low):
                def_bonus = -0.06
            # Penalize sentences explicitly defining a DIFFERENT named therapy than the one asked
            if target_subject_toks and not any(t in ("panchakarma", "shodhana", "samshodhana") for t in target_subject_toks):
                other_proc_m = re.match(
                    r"^(?:the\s+)?(vamana|virechana|vasti|vastikarma|basti|nasya|shirodhara|shirovasti|kativasti|abhyanga|swedana|svedana)\b",
                    stxt_low,
                )
                if other_proc_m and other_proc_m.group(1) not in target_subject_toks:
                    def_bonus -= 0.35
            combined_scores[i] = float(rel_probs[i]) * 0.40 + lex_sc * 0.48 + src_prior + def_bonus

        # Multi-part sub-clause coverage so multi-clause queries answer every distinct clause
        sub_clauses = [c.strip() for c in re.split(r"\band\b|\bplus\b|,|\?", query, flags=re.IGNORECASE) if len(c.strip().split()) >= 2]
        selected_indices: list[int] = []
        max_sents = 2 if patient_mode else 4
        if len(sub_clauses) >= 2:
            max_sents = min(3, len(sent_pool))
            q_terms_per_clause = [
                [t for t in re.findall(r"[a-zA-Z0-9-]{3,}", cl.lower()) if t not in {"what", "are", "the", "how", "does", "for", "with", "work", "can", "you", "its", "explain", "describe"}]
                for cl in sub_clauses
            ]
            for c_terms in q_terms_per_clause:
                if not c_terms:
                    continue
                best_i = -1
                best_sc = -1.0
                for i, st_set in enumerate(sent_tok_sets):
                    if i in selected_indices:
                        continue
                    c_matches = sum(
                        1
                        for t in c_terms
                        if (
                            t in st_set
                            or f"{t}s" in st_set
                            or (t.endswith("s") and t[:-1] in st_set)
                            or any(s in st_set for s in _rag_syns.get(t, ()))
                        )
                    )
                    if c_matches == 0:
                        continue
                    clause_ov = c_matches / len(c_terms)
                    sc = combined_scores[i] * 0.45 + clause_ov * 0.55
                    if sc > best_sc:
                        best_sc = sc
                        best_i = i
                if best_i >= 0:
                    selected_indices.append(best_i)

        ranked_order = np.argsort(-combined_scores)
        top_idx = int(ranked_order[0])
        top_has_lex = lex_scores[top_idx] > 0.0
        for i_np in ranked_order:
            i = int(i_np)
            if i in selected_indices:
                continue
            if selected_indices:
                lead_i = selected_indices[0]
                if combined_scores[i] < (combined_scores[lead_i] * 0.60):
                    continue
                if top_has_lex and lex_scores[i] <= 0.0 and not (sent_pool[i][0] == sent_pool[lead_i][0] and float(rel_probs[i]) >= 0.45):
                    continue
            selected_indices.append(i)
            if len(selected_indices) >= max_sents:
                break

        if not selected_indices:
            selected_indices = [int(ranked_order[0])]

        chosen = [sent_pool[i] for i in selected_indices[:max_sents]]

        # Try Pointer-Generator synthesis with strict anti-gibberish + bigram + per-source Copy-Guard
        if use_generator:
            src_ctx = " ".join(f"[Source {s_idx}] {txt}" for s_idx, txt in chosen)
            src_ids_list = self.tokenizer.encode(f"{query} [SEP] {src_ctx}", max_len=self.pointer_gen.max_src_len, add_cls=True, add_eos=True)
            src_t = torch.tensor([src_ids_list], dtype=torch.long)
            out_ids, mean_p_gen = self.pointer_gen.generate(src_t, max_new_tokens=88)
            raw_gen = self.tokenizer.decode(out_ids)
            ok_guard, clean_gen = verify_copy_grounded_answer(raw_gen, chosen, len(candidate_docs))
            if ok_guard:
                missing_clause = False
                if len(sub_clauses) >= 2:
                    gen_low = clean_gen.lower()
                    for _, stxt in chosen:
                        toks = [w for w in re.findall(r"[a-zA-Z0-9:]{3,}", stxt.lower()) if w not in ("the", "and", "for")]
                        if toks and sum(1 for w in toks if w in gen_low) / len(toks) < 0.45:
                            missing_clause = True
                            break
                if not missing_clause:
                    used = sorted({int(n) for n in re.findall(r"\[Source\s+(\d+)\]", clean_gen) if 1 <= int(n) <= len(candidate_docs)})
                    return {
                        "answer": clean_gen,
                        "used_source_indices": used,
                        "mode": "pointer_generator_copy_verified",
                        "mean_p_gen": round(mean_p_gen, 4),
                        "copy_verified": True,
                    }

        # Fail-closed crisp discourse realization grouped neatly by source index
        stitched_parts: list[str] = []
        used_sources: list[int] = []
        for pos_i, (s_idx, stxt) in enumerate(chosen):
            body = stxt.rstrip(".")
            next_diff_src = (pos_i == len(chosen) - 1) or (chosen[pos_i + 1][0] != s_idx)
            if next_diff_src:
                stitched_parts.append(f"{body} [Source {s_idx}].")
            else:
                stitched_parts.append(f"{body}.")
            if s_idx not in used_sources:
                used_sources.append(s_idx)

        answer = " ".join(stitched_parts)
        return {
            "answer": answer,
            "used_source_indices": used_sources,
            "mode": "cross_encoder_discourse_realizer",
            "copy_verified": True,
        }


class RagRuntimeManager:
    def __init__(self) -> None:
        self.bundle: RagModelBundle | None = None
        self.disabled_reason: str | None = None

    def load_dir(self, artifact_dir: Path) -> RagModelBundle:
        bundle = RagModelBundle(artifact_dir)
        self.bundle = bundle
        self.disabled_reason = None
        return bundle

    def disable(self, reason: str = "MODEL_DISABLED by administrator kill switch") -> None:
        self.bundle = None
        self.disabled_reason = reason


rag_runtime_manager = RagRuntimeManager()
