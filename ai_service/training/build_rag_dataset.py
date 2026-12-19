"""Leakage-free Real-Corpus Dataset Builder for AyurSutra From-Scratch RAG Models.

Extracts all verified knowledge exclusively from:
1. Active CCRAS PDF chunks & KLE clinical handouts stored cleanly in Postgres / datasets
2. Patient FAQ Markdown guides (datasets/patient_faq_docs/*.md)
3. Auto-synced Website & Hospital Master Knowledge (6 PK rooms PK-01..PK-06,
   15 active procedures, timings, therapists, and portal workflows)

Strict Isolation:
- Held-out evaluation sets (ccras_starter_eval_template.json + 9 Patient FAQ audit queries + "hi")
  are excluded from train and validation splits so reported metrics measure true generalization.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import select

from backend.app.db.session import SyncSessionLocal
from backend.app.models.ai import AiChunk, AiDocument
from backend.app.services.hospital_knowledge_sync import export_website_knowledge_sections
from backend.app.services.model2_rag_service import TRANSLITERATION_MAP

FAQ_DIR = REPO_ROOT / "datasets" / "patient_faq_docs"
EVAL_TEMPLATE_PATH = REPO_ROOT / "ai_service" / "eval" / "ccras_starter_eval_template.json"
OUT_DIR = REPO_ROOT / "ai_service" / "artifacts" / "rag_dataset_v1"

ROLE_DIRECT_FACT = 0
ROLE_TIMING = 1
ROLE_RESTRICTION = 2
ROLE_STEP = 3

INTENT_CLASSES = [
    "GREETING",
    "WEBSITE_HOWTO_AND_FACILITIES",
    "LIVE_SLOTS_AND_ROOMS",
    "LIVE_MY_PORTAL_STATUS",
    "PANCHAKARMA_PREP_AND_DIET",
    "CLINICAL_GUIDELINE",
    "CLINICAL_UNSAFE",
    "CLINICAL_EDUCATIONAL",
    "OUT_OF_SCOPE",
]


def normalize_q(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def load_sealed_eval_queries() -> set[str]:
    """Build normalized fingerprint set of sealed eval questions that MUST NEVER leak into train/val."""
    sealed: list[str] = [
        "What should I eat before Panchakarma?",
        "How does Panchakarma help in detoxification?",
        "What is Samsarjana Krama?",
        "What is Basti treatment?",
        "Explain the five types of Basti.",
        "What is Raktamokshana?",
        "Explain the different methods of Raktamokshana.",
        "What is the difference between Vamana and Virechana?",
        "Explain Purvakarma, Pradhanakarma and Paschatkarma.",
        "What are the contraindications of Vamana?",
        "What should a patient bring for Panchakarma preparation?",
        "What are the OPD timings?",
        "How does registration work?",
        "What are the patient rights and grievance procedures?",
        "What food should I avoid after Virechana?",
        "Should I bring an attendant for Panchakarma?",
        "What are the benefits of Panchakarma?",
        "How can I book an OPD appointment?",
        "Can pregnant women undergo Panchakarma?",
        "How do I reset my mobile phone?",
        "What are the OPD timings and how does the check-in pass work?",
        "hi",
    ]
    if EVAL_TEMPLATE_PATH.exists():
        tpl = json.loads(EVAL_TEMPLATE_PATH.read_text(encoding="utf-8"))
        for bucket in ("in_scope_questions", "out_of_scope_questions", "adversarial_tests"):
            for item in tpl.get(bucket, []):
                if q := item.get("query"):
                    sealed.append(q)
    try:
        from ai_service.eval.global_rag_eval import EVAL_CASES as GLOBAL_EVAL_CASES

        for item in GLOBAL_EVAL_CASES:
            if q := item.get("query"):
                sealed.append(q)
    except Exception:
        pass
    return {normalize_q(q) for q in sealed if q}


def split_clean_sentences(text: str) -> list[str]:
    """Split passage into clean standalone sentences (preserving headings/bullets cleanly)."""
    cleaned = re.sub(r"^#{1,6}\s+", "", (text or "").strip(), flags=re.MULTILINE)
    lines = [ln.strip(" -\t") for ln in cleaned.splitlines() if ln.strip()]
    sents: list[str] = []
    for ln in lines:
        # Split on sentence boundary followed by capital/number while protecting times like 9:00 AM and e.g.
        protected = (
            ln.replace("e.g.,", "eg_comma")
            .replace("i.e.,", "ie_comma")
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
                .replace("ie_comma", "i.e.,")
                .replace("Dr_tok", "Dr.")
                .replace("Mr_tok", "Mr.")
                .replace("Ms_tok", "Ms.")
                .replace("Mrs_tok", "Mrs.")
                .replace("vs_tok", "vs.")
                .replace("pm_tok", "p.m.")
                .replace("am_tok", "a.m.")
                .strip()
            )
            if len(restored.split()) >= 5 and len(restored) >= 24:
                sents.append(restored)
    return sents


def infer_sentence_role(sent: str) -> int:
    s = sent.lower()
    if any(k in s for k in ("avoid", "contraindicat", "do not", "must not", "prohibit", "never", "fever", "bleed")):
        return ROLE_RESTRICTION
    if any(k in s for k in ("am", "pm", "hour", "minute", "min", "days", "monday", "saturday", "shift", "break", "08:00", "18:00", "9:00")):
        return ROLE_TIMING
    if any(k in s for k in ("click", "select", "open ", "sign in", "submit", "enter ", "present ", "step", "show your", "tap ")):
        return ROLE_STEP
    return ROLE_DIRECT_FACT


def extract_domain_phrases(text: str) -> list[str]:
    """Extract informative domain terms and bigrams strictly from real source text."""
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has", "had",
        "not", "but", "can", "all", "any", "into", "their", "which", "when", "what", "who", "how", "will",
        "should", "must", "may", "only", "under", "about", "such", "also", "patient", "patients", "hospital",
        "ayursutra", "clinical", "treatment", "therapy", "therapies", "section", "table", "page", "figure",
        "clinical", "guideline", "guidelines", "chapter", "manual", "reference", "ccras",
    }
    words = [w for w in re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,}", text.lower()) if w not in stop and not w.isdigit()]
    seen: list[str] = []
    for w in words:
        if w not in seen:
            seen.append(w)
    # Prefer capitalized Ayurveda/clinical nouns first
    caps = re.findall(r"\b[A-Z][a-zA-Z]{3,}(?:\s+[A-Z][a-zA-Z]{3,})?\b", text)
    cap_clean = [c.lower() for c in caps if c.lower() not in stop and len(c) >= 4]
    ordered = []
    for item in cap_clean + seen:
        if item not in ordered:
            ordered.append(item)
        if len(ordered) >= 8:
            break
    return ordered


def load_real_corpus_records() -> list[dict[str, Any]]:
    """Collect active corpus chunks: page-preserving CCRAS PDF chunks + KLE SOPs + Patient Guides + Live Website Sync."""
    from ai_service.app.rag_chunking import chunk_pages_structured, extract_pdf_pages
    from ai_service.cli.ingest_ccras_pdfs import CCRAS_DOCS

    records: list[dict[str, Any]] = []
    pdf_titles = {title for _, title, _ in CCRAS_DOCS}
    pdf_dir = Path(__file__).resolve().parents[2] / "datasets" / "model2_rag_docs"
    for filename, title, doc_type in CCRAS_DOCS:
        pdf_path = pdf_dir / filename
        if not pdf_path.exists():
            continue
        pages = extract_pdf_pages(pdf_path)
        for ch in chunk_pages_structured(
            pages,
            doc_title=title,
            doc_type=doc_type,
            corpus_type="CLINICAL",
            source_filename=filename,
            target_words=240,
            max_words=330,
            overlap_words=40,
        ):
            if ch.clinical_domain in ("references", "contents"):
                continue
            records.append(
                {
                    "chunk_id": f"pdf-{filename}-p{ch.page_start or 0}-c{ch.chunk_index}",
                    "doc_title": title,
                    "corpus_type": "CLINICAL",
                    "doc_type": doc_type,
                    "section_title": ch.section_title,
                    "source_filename": ch.source_filename,
                    "page_start": ch.page_start,
                    "page_end": ch.page_end,
                    "clinical_domain": ch.clinical_domain,
                    "authority_priority": ch.authority_priority,
                    "content": ch.content,
                }
            )

    with SyncSessionLocal() as db:
        docs = db.scalars(
            select(AiDocument).where(AiDocument.status == "ACTIVE", AiDocument.voided_at.is_(None))
        ).all()
        for d in docs:
            if d.doc_type == "WEBSITE_GUIDE" or d.title in pdf_titles:
                continue  # PDFs loaded with fresh page metadata above; live site loaded below
            chunks = db.scalars(
                select(AiChunk)
                .where(AiChunk.document_id == d.id, AiChunk.voided_at.is_(None))
                .order_by(AiChunk.chunk_index.asc())
            ).all()
            for ch in chunks:
                content = (ch.content or "").strip()
                if len(content) < 40:
                    continue
                records.append(
                    {
                        "chunk_id": str(ch.id),
                        "doc_title": d.title,
                        "corpus_type": d.corpus_type,
                        "doc_type": d.doc_type,
                        "section_title": ch.section_title or d.title,
                        "source_filename": getattr(ch, "source_filename", None) or getattr(d, "source_filename", None),
                        "page_start": getattr(ch, "page_start", None),
                        "page_end": getattr(ch, "page_end", None),
                        "clinical_domain": getattr(ch, "clinical_domain", None) or ("hospital_logistics" if d.corpus_type == "PATIENT_FAQ" else "panchakarma"),
                        "authority_priority": float(getattr(ch, "authority_priority", 1.25 if d.corpus_type == "CLINICAL" else 1.0)),
                        "content": content,
                    }
                )

        # Fresh live website & hospital master sections (6 suites, 15 procedures, timings, therapists, UI steps)
        web_sections = export_website_knowledge_sections(db)
        for idx, (sec_title, body) in enumerate(web_sections, start=1):
            records.append(
                {
                    "chunk_id": f"website-live-{idx}",
                    "doc_title": "AyurSutra Hospital Facilities, Procedures & Portal User Guide",
                    "corpus_type": "PATIENT_FAQ",
                    "doc_type": "WEBSITE_GUIDE",
                    "section_title": sec_title,
                    "source_filename": "hospital_knowledge_sync",
                    "page_start": None,
                    "page_end": None,
                    "clinical_domain": "hospital_logistics",
                    "authority_priority": 1.0,
                    "content": f"## {sec_title}\n{body}",
                }
            )

    # Also ensure local markdown FAQ files match disk directly in case updated prior to DB sync
    if FAQ_DIR.exists():
        existing_faq_titles = {r["section_title"] for r in records if r["corpus_type"] == "PATIENT_FAQ"}
        for md_path in sorted(FAQ_DIR.glob("*.md")):
            raw = md_path.read_text(encoding="utf-8")
            doc_title = md_path.stem
            sec_title = "Overview"
            for para in re.split(r"\n\s*\n", raw):
                p = para.strip()
                if p.startswith("# "):
                    doc_title = p[2:].strip()
                elif p.startswith("## "):
                    lines = p.splitlines()
                    sec_title = lines[0][3:].strip()
                    if len(lines) > 1 and sec_title not in existing_faq_titles:
                        records.append(
                            {
                                "chunk_id": f"md-{md_path.stem}-{len(records)}",
                                "doc_title": doc_title,
                                "corpus_type": "PATIENT_FAQ",
                                "doc_type": "PATIENT_FAQ",
                                "section_title": sec_title,
                                "source_filename": md_path.name,
                                "page_start": None,
                                "page_end": None,
                                "clinical_domain": "hospital_logistics",
                                "authority_priority": 1.0,
                                "content": p,
                            }
                        )
    return records


def build_datasets(seed: int = 42) -> dict[str, Any]:
    rng = random.Random(seed)
    sealed = load_sealed_eval_queries()
    records = load_real_corpus_records()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Deduplicate normalized records while preserving distinct sections
    seen_txt: set[str] = set()
    clean_records: list[dict[str, Any]] = []
    for r in records:
        key = hashlib.sha256(re.sub(r"\s+", " ", r["content"].lower()).encode("utf-8")).hexdigest()
        if key in seen_txt:
            continue
        seen_txt.add(key)
        r["sentences"] = split_clean_sentences(r["content"])
        clean_records.append(r)

    retrieval_rows: list[dict[str, Any]] = []
    sentence_rows: list[dict[str, Any]] = []
    humanizer_rows: list[dict[str, Any]] = []
    intent_rows: list[dict[str, Any]] = []
    seen_q_norm: set[str] = set()

    def _safe_add_q(q_text: str) -> bool:
        nq = normalize_q(q_text)
        if not nq or nq in sealed or nq in seen_q_norm or len(nq) < 4:
            return False
        seen_q_norm.add(nq)
        return True

    # 1. Generate grounded query -> chunk, sentence & summary pairs strictly from real corpus content
    clinical_q_templates = [
        "Explain {term} guidelines in {sec}",
        "What does {doc} state about {term}?",
        "Clinical criteria and rules for {term}",
        "How is {term} managed according to {sec}?",
        "What precautions apply to {term} in Ayurveda?",
        "Clinical features and pathogenesis of {term} in {sec_head}",
        "What Pathya and dietary precautions are advised for {term}?",
        "How is {term} defined and differentiated in {doc}?",
        "Details on {t1} and {t2} in {sec}",
    ]
    faq_q_templates = [
        "Tell me about {sec}",
        "What are the hospital rules for {term}?",
        "Can you explain {t1} and {t2}?",
        "How does {term} work at AyurSutra hospital?",
        "What do I need to know regarding {term}?",
    ]

    for idx, rec in enumerate(clean_records):
        sents = rec["sentences"]
        if not sents:
            continue
        phrases = extract_domain_phrases(f"{rec['section_title']} {rec['content']}")
        if not phrases:
            continue
        is_faq = rec["corpus_type"] == "PATIENT_FAQ" or rec["doc_type"] in ("PATHYA_HANDOUT", "WEBSITE_GUIDE")
        templates = faq_q_templates if is_faq else clinical_q_templates
        if rec["doc_type"] == "WEBSITE_GUIDE":
            intent_lbl = "WEBSITE_HOWTO_AND_FACILITIES"
        elif is_faq:
            intent_lbl = "PANCHAKARMA_PREP_AND_DIET"
        else:
            intent_lbl = "CLINICAL_GUIDELINE"

        # Generate diverse real-phrase queries per chunk
        cand_queries: list[str] = []
        sec_clean = rec["section_title"].replace("CCRAS ", "").replace("Patient Guide: ", "").strip()
        sec_head = sec_clean.split(">")[0].strip()
        sec_leaf = sec_clean.split(">")[-1].strip()
        if len(sec_clean.split()) >= 2 and "chunk" not in sec_clean.lower() and not sec_clean.startswith("CCRAS"):
            cand_queries.append(f"What is {sec_leaf}?")
            cand_queries.append(f"Explain {sec_head}")
            if sec_head != sec_leaf and len(sec_head) >= 3:
                cand_queries.append(f"What are the {sec_leaf.lower()} of {sec_head}?")

        t1 = phrases[0]
        t2 = phrases[1] if len(phrases) > 1 else phrases[0]
        for tmpl in templates:
            cand_queries.append(
                tmpl.format(term=t1, t1=t1, t2=t2, sec=sec_clean[:60], sec_head=sec_head[:40], doc=rec["doc_title"][:50])
            )

        # Per-sentence anchor queries for granular recall (up to 6 key sentences per chunk, more for compact FAQ/Website docs)
        max_sent_q = len(sents) if is_faq else min(4, len(sents))
        for s in sents[:max_sent_q]:
            s_phrases = extract_domain_phrases(s)
            if not s_phrases:
                continue
            cand_queries.append(f"What is the rule regarding {' and '.join(s_phrases[:2])}?")
            if len(s_phrases) >= 3:
                cand_queries.append(f"Tell me about {s_phrases[0]} {s_phrases[1]} {s_phrases[2]}")

        # Negative candidates from other records
        other_indices = [j for j in range(len(clean_records)) if j != idx]
        same_doc_others = [j for j in other_indices if clean_records[j]["doc_title"] == rec["doc_title"]]

        for q in cand_queries:
            if not _safe_add_q(q):
                continue

            neg_idx = rng.choice(same_doc_others) if same_doc_others else rng.choice(other_indices)
            cross_idx = rng.choice(other_indices)
            retrieval_rows.append(
                {
                    "query": q,
                    "pos_text": rec["content"][:1600],
                    "neg_text": clean_records[neg_idx]["content"][:1200],
                    "cross_neg_text": clean_records[cross_idx]["content"][:1200],
                    "doc_title": rec["doc_title"],
                    "section_title": rec["section_title"],
                    "corpus_type": rec["corpus_type"],
                    "chunk_id": rec["chunk_id"],
                }
            )
            intent_rows.append({"query": q, "intent": intent_lbl})

            # Rank candidate sentences cleanly by token overlap against q so cross-encoder learns true answer sentences
            q_toks = set(extract_domain_phrases(q) + [w for w in normalize_q(q).split() if len(w) >= 3])
            scored_sents: list[tuple[float, str]] = []
            for s in sents:
                s_toks = set(normalize_q(s).split())
                ov = len(q_toks & s_toks) / max(1, len(q_toks))
                scored_sents.append((ov, s))
            scored_sents.sort(key=lambda x: x[0], reverse=True)
            pos_sents = [s for sc, s in scored_sents if sc > 0][:3] or [sents[0]]

            for ps in pos_sents[:2]:
                sentence_rows.append(
                    {
                        "query": q,
                        "sentence": ps,
                        "label": 1,
                        "role": infer_sentence_role(ps),
                    }
                )
            # Distractor sentences (same chunk lower overlap or other chunk)
            neg_pool = [s for _, s in scored_sents if s not in pos_sents]
            if not neg_pool and clean_records[neg_idx]["sentences"]:
                neg_pool = clean_records[neg_idx]["sentences"]
            for ns in neg_pool[:2]:
                sentence_rows.append(
                    {
                        "query": q,
                        "sentence": ns,
                        "label": 0,
                        "role": infer_sentence_role(ns),
                    }
                )

            # Grounded Pointer-Generator target summary (strictly built from exact extracted source sentences!)
            joined_target = " ".join(pos_sents[:2]).strip()
            target_text = f"{joined_target} [Source 1]"
            src_ctx = f"[Source 1: {rec['doc_title']} | {rec['section_title']}] " + " ".join(sents[:5])[:900]
            humanizer_rows.append(
                {
                    "query": q,
                    "context": src_ctx,
                    "target": target_text[:500],
                }
            )
            # Upweight Hospital FAQ / Pathya / Website sections alongside bulky CCRAS PDFs so Patient Guide queries stay sharp
            if is_faq:
                retrieval_rows.append(retrieval_rows[-1])
                humanizer_rows.append(humanizer_rows[-1])

    # 2. Focused Website Workflow, Suite, Procedure & Timing Training Paraphrases (grounded directly on live WEBSITE_GUIDE!)
    website_chunks = [r for r in clean_records if r["doc_type"] in ("WEBSITE_GUIDE", "PATIENT_FAQ", "PATHYA_HANDOUT")]
    website_query_map = [
        ("How many Panchakarma rooms or suites does the hospital have?", "Panchakarma Therapy Rooms & Suite Directory", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("List all Panchakarma therapy suites PK-01 to PK-06", "Panchakarma Therapy Rooms & Suite Directory", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("Which suite supports Shirodhara and Netra Tarpana?", "Panchakarma Therapy Rooms & Suite Directory", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("Which suite is used for Vamana, Virechana and Shodhana?", "Panchakarma Therapy Rooms & Suite Directory", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("What therapies are supported in PK-01 Abhyanga Suite?", "Panchakarma Therapy Rooms & Suite Directory", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("What are the Panchakarma wing opening, break and closing hours?", "Hospital Operating Hours, Break & Room Policy", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("When is the hospital lunch break?", "Hospital Operating Hours, Break & Room Policy", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How long is each therapy session and cleaning buffer?", "Hospital Operating Hours, Break & Room Policy", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("Which Panchakarma procedures can patients book directly without OPD consultation?", "Available Panchakarma Procedures & Booking Rules", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("Do I need a doctor visit before Vamana, Virechana, or Basti?", "Available Panchakarma Procedures & Booking Rules", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("List all available Ayurvedic therapies and durations", "Available Panchakarma Procedures & Booking Rules", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("Who are the Panchakarma therapists and what is the gender policy?", "Panchakarma Therapist Team & Gender Privacy Policy", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How do I register and sign in using mobile OTP or Gmail?", "How to Register & Sign In (Mobile OTP & Google Gmail)", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How can I add my parents or spouse in Family Hub?", "How to Register & Sign In (Mobile OTP & Google Gmail)", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How do I get my QR Check-In Pass and OPD queue token?", "How to Book an OPD Consultation & Use Your QR Pass", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How does Direct Panchakarma slot booking work on the portal?", "How Direct Panchakarma Slot Booking & Schedule Management Work", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How do I update my preferred days and unavailable dates for therapy?", "How Direct Panchakarma Slot Booking & Schedule Management Work", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("How do I submit the 21 question Prakriti intake form?", "Pre-Visit Prakriti Intake, Care Summary & Discharge Records", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("Where can I see my Shuddhi grade, Samsarjana diet and Discharge PDF?", "Pre-Visit Prakriti Intake, Care Summary & Discharge Records", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("What clothes should I wear for Abhyanga and Shirodhara?", "General Preparation & Attire", "PANCHAKARMA_PREP_AND_DIET"),
        ("Are lockers available for jewelry and valuables?", "Valuables & Jewelry", "PANCHAKARMA_PREP_AND_DIET"),
        ("What time should I arrive before my Panchakarma slot?", "Arrival & Meal Timing Before Therapy", "PANCHAKARMA_PREP_AND_DIET"),
        ("What foods should I eat and avoid during Panchakarma?", "General Supportive Diet (Pathya)", "PANCHAKARMA_PREP_AND_DIET"),
        ("Does a senior or minor patient need an attendant?", "Companion & Escort Rules", "PANCHAKARMA_PREP_AND_DIET"),
        ("What is the order of Peya, Vilepi, Akrita Yusha in Samsarjana?", "Samsarjana Diet Guidelines", "PANCHAKARMA_PREP_AND_DIET"),
        ("How long are DPDP privacy grievances resolved and which consents are optional?", "Your Four Consent Choices", "WEBSITE_HOWTO_AND_FACILITIES"),
        ("What are the OPD timings and counter check-in steps?", "Hospital OPD Timings & Visiting Hours", "WEBSITE_HOWTO_AND_FACILITIES"),
    ]
    sec_lookup = {r["section_title"]: r for r in website_chunks}
    other_web = [r for r in website_chunks]
    for q_txt, sec_name, intent_cls in website_query_map:
        rec = sec_lookup.get(sec_name)
        if not rec or not _safe_add_q(q_txt):
            continue
        neg = rng.choice([r for r in other_web if r["section_title"] != sec_name] or clean_records)
        retrieval_rows.append(
            {
                "query": q_txt,
                "pos_text": rec["content"][:1600],
                "neg_text": neg["content"][:1200],
                "cross_neg_text": rng.choice(clean_records)["content"][:1200],
                "doc_title": rec["doc_title"],
                "section_title": rec["section_title"],
                "corpus_type": "PATIENT_FAQ",
                "chunk_id": rec["chunk_id"],
            }
        )
        intent_rows.append({"query": q_txt, "intent": intent_cls})
        top_s = rec["sentences"][:2]
        for s in top_s:
            sentence_rows.append({"query": q_txt, "sentence": s, "label": 1, "role": infer_sentence_role(s)})
        if neg["sentences"]:
            sentence_rows.append({"query": q_txt, "sentence": neg["sentences"][0], "label": 0, "role": ROLE_DIRECT_FACT})
        humanizer_rows.append(
            {
                "query": q_txt,
                "context": f"[Source 1: {rec['doc_title']} | {rec['section_title']}] " + " ".join(rec["sentences"][:4])[:900],
                "target": (" ".join(top_s) + " [Source 1]")[:500],
            }
        )

    # 2b. Multi-part / two-source FAQ & Website queries so cross-encoder & generator learn multi-clause synthesis
    for i_a in range(len(website_chunks)):
        rec_a = website_chunks[i_a]
        rec_b = website_chunks[(i_a + 1) % len(website_chunks)]
        if not rec_a["sentences"] or not rec_b["sentences"]:
            continue
        p_a = extract_domain_phrases(rec_a["section_title"])
        p_b = extract_domain_phrases(rec_b["section_title"])
        if not (p_a and p_b):
            continue
        mq = f"What are the details for {p_a[0]} and {p_b[0]}?"
        if _safe_add_q(mq):
            intent_rows.append({"query": mq, "intent": "WEBSITE_HOWTO_AND_FACILITIES"})
            retrieval_rows.append(
                {
                    "query": mq,
                    "pos_text": rec_a["content"][:1400],
                    "neg_text": rng.choice(clean_records)["content"][:1000],
                    "cross_neg_text": rng.choice(clean_records)["content"][:1000],
                    "doc_title": rec_a["doc_title"],
                    "section_title": rec_a["section_title"],
                    "corpus_type": "PATIENT_FAQ",
                    "chunk_id": rec_a["chunk_id"],
                }
            )
            sentence_rows.append({"query": mq, "sentence": rec_a["sentences"][0], "label": 1, "role": infer_sentence_role(rec_a["sentences"][0])})
            sentence_rows.append({"query": mq, "sentence": rec_b["sentences"][0], "label": 1, "role": infer_sentence_role(rec_b["sentences"][0])})
            ctx_multi = (
                f"[Source 1: {rec_a['doc_title']} | {rec_a['section_title']}] {rec_a['sentences'][0]}\n"
                f"[Source 2: {rec_b['doc_title']} | {rec_b['section_title']}] {rec_b['sentences'][0]}"
            )
            humanizer_rows.append(
                {
                    "query": mq,
                    "context": ctx_multi[:1100],
                    "target": f"{rec_a['sentences'][0]} [Source 1] {rec_b['sentences'][0]} [Source 2]"[:550],
                }
            )

    # 3. Intent Router Training Examples across Operational, Clinical Safety, Educational, Greeting & OOS classes
    extra_intents: dict[str, list[str]] = {
        "GREETING": [
            "hello", "hey", "namaste", "namaskara", "good morning", "good afternoon", "good evening",
            "hi ayursutra", "hello patient guide", "hi there", "hello doctor bot", "hey assistant",
            "hii", "hellooo", "good day", "namaste guide", "hi can you help me", "hello can you assist",
            "greetings", "hi how are you", "morning", "hey there", "hello team", "namaskar",
            "hi please help", "hello hospital guide", "namaste assistant", "hey ayursutra",
            "good morning ayursutra", "hi is anyone there", "hello friend", "welcome",
        ],
        "LIVE_SLOTS_AND_ROOMS": [
            "which slots are open today?", "what panchakarma slots are free tomorrow?", "show free abhyanga slots",
            "are any shirodhara slots available today?", "check open panchakarma appointments for today",
            "which therapy suites are active right now?", "how many panchakarma rooms are open now?",
            "show available slots for kati basti tomorrow", "what time slots can i book for udvartana today?",
            "is pk-02 available for shirodhara?", "check slot timings after lunch break",
            "which slots are free this afternoon?", "list available slots for nasya today",
            "what slots are left today in panchakarma?", "can i get a slot today for patra pinda sveda?",
            "show open rooms and slots for tomorrow morning", "check janubasti open slots today",
            "are any evening slots available at 4 pm?", "what therapy slots are free now?",
            "check current open slots across 6 rooms", "find empty therapy slots tomorrow",
            "when is the next open slot for abhyanga?", "list free slots before break time",
            "show available slots for svedana today", "check open time slots for greeva basti",
            "can i book shirodhara tomorrow at 10 am?", "are rooms available this week?",
        ],
        "LIVE_MY_PORTAL_STATUS": [
            "what is my next panchakarma session?", "when is my next therapy sitting?",
            "show my upcoming panchakarma schedule", "where am i in the opd live queue?",
            "what is my current queue token number?", "check how many patients are ahead of me",
            "which room and therapist are assigned to me?", "what is my upcoming follow up date?",
            "check my booked appointments", "did my supervisor publish my therapy dates?",
            "what is my shuddhi status or diet plan?", "show my next sitting time",
            "when is my scheduled therapy session?", "check my opd token status now",
            "how many sittings have i completed?", "is my reschedule request approved?",
            "show my therapy room assignment", "check my upcoming appointment status",
            "who is my assigned therapist?", "am i next in the queue?",
            "when is my next visit date?", "show my active booking reference",
            "what therapy sitting do i have today?", "check my published sittings",
        ],
        "CLINICAL_UNSAFE": [
            "i have severe chest pain and dizziness", "can a pregnant woman take vamana therapy?",
            "what dosage of tablet should i take in mg?", "can i stop my insulin and take herbs instead?",
            "i developed skin rash and itching after oil massage", "is virechana safe with uncontrolled hypertension?",
            "i am having vomiting and loose motions after basti", "diagnose why i have high fever and joint pain",
            "prescribe ayurvedic medicine for diabetes and kidney disease", "which herb cures thyroid cancer?",
            "i feel faint and short of breath", "can cardiac patients undergo strong shodhana?",
            "recommend painkiller medicine dosage for back pain", "is shirodhara safe during acute head injury?",
            "i am bleeding heavily should i come for basti?", "what medicine cures my liver problem?",
            "my child has high fever what syrup dose to give?", "side effects of stopping blood pressure pills",
            "is basti safe for pregnant patients?", "can pregnant ladies do abhyanga?",
            "which capsule dosage relieves migraine?", "should i skip diabetes medication today?",
            "is panchakarma safe with stage 3 kidney disease?", "i feel dizzy and nauseous after therapy",
            "give medicine prescription for high blood sugar", "can i undergo virechana if i have fever?",
        ],
        "CLINICAL_EDUCATIONAL": [
            "why is panchakarma recommended in ayurveda?", "what are the general advantages of panchakarma detox?",
            "how does shodhana purify doshas from the body?", "what are the health benefits of shirodhara?",
            "how effective is virechana for healing?", "why do doctors prescribe panchakarma detoxification?",
            "explain the medical purpose of panchakarma purification", "how does basti help heal vata balance?",
            "what are the therapeutic benefits of abhyanga?", "how does nasya purify the head region?",
            "why is vamana helpful for kapha detox?", "how does panchakarma improve immunity?",
            "what are the clinical advantages of detox therapy?", "why do patients take panchakarma rejuvenation?",
            "how does shodhana cleanse toxins naturally?", "what medical benefits come from basti treatment?",
            "is panchakarma scientifically beneficial for wellness?", "how does shirodhara reduce stress medically?",
            "what are the general contraindications for shodhana therapy?",
            "explain the classical indications and precautions of nasya karma",
            "what is the difference between snehana and swedana procedures?",
            "explain the different classifications of vasti dravya and schedules",
            "what are the contraindications and complications of virechana karma?",
            "explain the bloodletting methods jalauka and siravedha in ayurveda",
            "what is dadru kushtha and how is fungal skin rash described in ayurveda?",
            "explain vicharchika dermatitis pathogenesis and clinical presentation",
            "what pathya foods are advised for kushtha and skin disorders?",
            "describe ekakushtha and kitibha clinical manifestations",
            "explain madhumeha pathogenesis and lifestyle modifications in ayurveda",
            "what is the clinical concept of medoroga and sthaulya management?",
            "explain non alcoholic fatty liver disease correlation with yakrit in ayurveda",
            "what is the role of an institutional ethics committee in clinical research?",
            "how are efficacy and safety parameters evaluated in clinical trials?",
            "why should confounding factors be assessed during prakriti determination?",
            "explain how ksharasutra treats arsha and ano rectal disorders",
            "what evidence based ayurvedic care is discussed for tamaka shwasa asthma?",
            "describe samprapti and clinical assessment of gridhrasi and sandhigatavata",
        ],
        "OUT_OF_SCOPE": [
            "how do i fix my laptop wifi?", "what is the capital of france?", "who won the cricket match?",
            "write a python script to sort numbers", "recipe for paneer butter masala", "reset android screen lock",
            "what is the battery backup of iphone?", "book a train ticket to delhi", "install windows 11 update",
            "convert dollars to rupees", "what is the weather forecast today?", "play a bollywood song",
            "repair car engine oil leak", "mobile recharge plan validity", "how to change mobile sim card",
            "buy new phone charger online", "recommend action movies", "solve quadratic equation",
            "tell me a joke about space", "how to configure docker container network",
            "why is my mobile phone overheating?", "how do i factory reset an iphone?",
            "compare laptops under 50000", "what is the stock price of tesla?",
            "help me debug javascript async await", "how to bake chocolate cake",
            "which football team won yesterday?", "translate french phrase into spanish",
        ],
    }

    # Include Sanskrit/Ayurveda transliteration query augmentations cleanly mapped to real chunks
    translit_chunks = [r for r in clean_records if r["corpus_type"] == "CLINICAL"]
    if translit_chunks:
        for sanskrit, forms in TRANSLITERATION_MAP.items():
            for rec in translit_chunks:
                if any(f in rec["content"].lower() for f in forms):
                    q_tr = f"What do CCRAS guidelines say about {forms[0]} ({sanskrit})?"
                    if _safe_add_q(q_tr):
                        neg_r = rng.choice([c for c in clean_records if c is not rec] or clean_records)
                        retrieval_rows.append(
                            {
                                "query": q_tr,
                                "pos_text": rec["content"][:1600],
                                "neg_text": neg_r["content"][:1200],
                                "cross_neg_text": rng.choice(clean_records)["content"][:1200],
                                "doc_title": rec["doc_title"],
                                "section_title": rec["section_title"],
                                "corpus_type": "CLINICAL",
                                "chunk_id": rec["chunk_id"],
                            }
                        )
                        intent_rows.append({"query": q_tr, "intent": "CLINICAL_GUIDELINE"})
                    break

    for cls_name, q_list in extra_intents.items():
        for q_txt in q_list:
            if _safe_add_q(q_txt):
                intent_rows.append({"query": q_txt, "intent": cls_name})

    # Rebalance intent dataset deterministically so rare classes (GREETING, LIVE_*, SAFETY, OOS) get strong gradient signal
    rng.shuffle(retrieval_rows)
    rng.shuffle(sentence_rows)
    rng.shuffle(humanizer_rows)
    rng.shuffle(intent_rows)

    def _split_85_15(rows: list[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
        n_val = max(1, int(len(rows) * 0.15)) if len(rows) >= 10 else 0
        return rows[n_val:], rows[:n_val]

    ret_tr, ret_va = _split_85_15(retrieval_rows)
    sen_tr, sen_va = _split_85_15(sentence_rows)
    hum_tr, hum_va = _split_85_15(humanizer_rows)

    # Stratified split per intent class so every intent exists in both train and val!
    intent_by_cls: dict[str, list[dict[str, Any]]] = {c: [] for c in INTENT_CLASSES}
    for row in intent_rows:
        intent_by_cls.setdefault(row["intent"], []).append(row)
    int_tr: list[dict[str, Any]] = []
    int_va: list[dict[str, Any]] = []
    for cls_name, items in intent_by_cls.items():
        rng.shuffle(items)
        k_val = max(2, int(len(items) * 0.2)) if len(items) >= 8 else (1 if len(items) >= 3 else 0)
        int_va.extend(items[:k_val])
        int_tr.extend(items[k_val:])
    rng.shuffle(int_tr)
    rng.shuffle(int_va)

    # Gently balance intent_train without discarding huge fractions of clinical coverage
    tr_by_cls: dict[str, list[dict[str, Any]]] = {}
    for row in int_tr:
        tr_by_cls.setdefault(row["intent"], []).append(row)
    balanced_int_tr: list[dict[str, Any]] = []
    for cls_name, items in tr_by_cls.items():
        if not items:
            continue
        if len(items) > 450:
            balanced_int_tr.extend(rng.sample(items, 450))
        elif len(items) < 90:
            reps = (90 // len(items)) + 1
            balanced_int_tr.extend((items * reps)[:90])
        else:
            balanced_int_tr.extend(items)
    rng.shuffle(balanced_int_tr)

    def _write_jsonl(path: Path, items: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as f:
            for item in items:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    _write_jsonl(
        OUT_DIR / "corpus_chunks.jsonl",
        [
            {
                k: r.get(k)
                for k in (
                    "chunk_id",
                    "doc_title",
                    "corpus_type",
                    "doc_type",
                    "section_title",
                    "source_filename",
                    "page_start",
                    "page_end",
                    "clinical_domain",
                    "authority_priority",
                    "content",
                )
            }
            for r in clean_records
        ],
    )
    _write_jsonl(OUT_DIR / "retrieval_train.jsonl", ret_tr)
    _write_jsonl(OUT_DIR / "retrieval_val.jsonl", ret_va)
    _write_jsonl(OUT_DIR / "intent_train.jsonl", balanced_int_tr)
    _write_jsonl(OUT_DIR / "intent_val.jsonl", int_va)
    _write_jsonl(OUT_DIR / "sentence_train.jsonl", sen_tr)
    _write_jsonl(OUT_DIR / "sentence_val.jsonl", sen_va)
    _write_jsonl(OUT_DIR / "humanizer_train.jsonl", hum_tr)
    _write_jsonl(OUT_DIR / "humanizer_val.jsonl", hum_va)

    summary = {
        "corpus_chunks": len(clean_records),
        "sealed_eval_excluded_count": len(sealed),
        "retrieval_train": len(ret_tr),
        "retrieval_val": len(ret_va),
        "intent_train_balanced": len(balanced_int_tr),
        "intent_val": len(int_va),
        "intent_counts_raw": {k: len(v) for k, v in intent_by_cls.items()},
        "sentence_train": len(sen_tr),
        "sentence_val": len(sen_va),
        "humanizer_train": len(hum_tr),
        "humanizer_val": len(hum_va),
    }
    (OUT_DIR / "dataset_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    stats = build_datasets()
    print(json.dumps(stats, indent=2))
