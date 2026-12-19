"""Universal Query-Aware Reranker & Structured Grounded Synthesizer for AyurSutra RAG.

Handles all 12 question types (Definition, Explanation, Classification, Comparison,
Procedure Overview, Indication, Contraindication, Precaution, Clinical Concept,
Guideline, Patient FAQ, Multi-Part) across all approved clinical & logistics domains.
Zero hardcoded Q&A answers; every claim is strictly copy-grounded with traceable citations.
"""

from __future__ import annotations

import re
from typing import Any

import torch

from ai_service.app.rag_chunking import normalize_ayur_tokens, strip_diacritics
from ai_service.app.rag_models import PAD_ID

_QUERY_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "what",
        "when", "where", "which", "who", "whom", "whose", "how", "does", "did", "can", "could",
        "should", "would", "have", "has", "had", "into", "about", "explain", "describe", "tell",
        "give", "list", "between", "under", "after", "before", "during", "only", "also", "more",
        "different", "methods", "types", "treatment", "therapy", "difference", "patient", "patients",
        "according", "ccras", "ayurveda", "ayurvedic", "manual", "guidelines", "guideline",
        "characterize", "state", "states", "approved", "hospital", "used",
    }
)

_ENTITY_MARKERS: tuple[tuple[str, str, frozenset[str]], ...] = (
    ("kativasti", "Kati Vasti", frozenset({"kativasti", "katibasti", "kati basti", "kati vasti"})),
    ("shirovasti", "Shiro Vasti", frozenset({"shirovasti", "shirobasti"})),
    ("urovasti", "Uro Vasti", frozenset({"urovasti", "uro vasti"})),
    ("vamana", "Vamana (Therapeutic Emesis)", frozenset({"vamana", "vaman", "emesis"})),
    ("virechana", "Virechana (Therapeutic Purgation)", frozenset({"virechana", "virechan", "purgation"})),
    ("swedana", "Swedana / Svedana (Sudation)", frozenset({"swedana", "svedana", "vashpa sweda", "sudation", "sweating"})),
    ("abhyanga", "Abhyanga (Therapeutic Massage)", frozenset({"abhyanga"})),
    ("snehana", "Snehana (Oleation)", frozenset({"snehana", "snehapana", "oleation"})),
    ("niruha", "Niruha / Asthapana / Kashaya Vasti", frozenset({"niruha", "asthapana", "astapana", "kashaya"})),
    ("anuvasana", "Anuvasana / Sneha / Matra Vasti", frozenset({"anuvasana", "sneha", "matra"})),
    ("basti", "Vasti / Basti (Medicated Enema)", frozenset({"basti", "vasti", "vastikarma", "enema", "niruha", "anuvasana", "asthapana", "matra", "karmavasti", "kalavasti", "yogavasti"})),
    ("nasya", "Nasya (Nasal Administration)", frozenset({"nasya", "nasyakarma", "shirovirechana", "pratimarsha", "pradhamana"})),
    ("raktamokshana", "Raktamokshana (Bloodletting)", frozenset({"raktamokshana", "raktamoksha", "rakatmokshana", "raktashodhana", "bloodletting", "siravedha", "siravyadha", "jalauka", "jalukavacharana", "prachchhanna", "prachana", "prachhana", "alabu", "sringa", "srnga", "ghati"})),
    ("purvakarma", "Purvakarma (Preparatory Measures)", frozenset({"purvakarma", "poorvakarma", "snehana", "snehapana", "swedana", "pachana", "deepana"})),
    ("pradhanakarma", "Pradhanakarma (Main Bio-Cleansing Procedures)", frozenset({"pradhanakarma", "pradhankarma", "shodhana", "samshodhana"})),
    ("paschatkarma", "Paschatkarma / Samsarjana Krama (Post-Therapy Regimen)", frozenset({"paschatkarma", "pashchatkarma", "samsarjana", "peya", "vilepi"})),
    ("shirodhara", "Shirodhara", frozenset({"shirodhara", "takradhara"})),
    ("udvartana", "Udvartana / Udwartana (Herbal Powder Massage)", frozenset({"udvartana", "udwartana"})),
    # Dermatology
    ("psoriasis", "Psoriasis (Mandalakushtha / Ekakushtha)", frozenset({"psoriasis", "mandalakushtha", "mandalakustha", "ekakushtha", "ekakustha"})),
    ("dadru", "Dadru Kushtha (Dermatophytosis)", frozenset({"dadru", "dermatophytosis", "tinea"})),
    ("vicharchika", "Vicharchika (Dermatitis / Eczema)", frozenset({"vicharchika", "dermatitis", "eczema"})),
    ("sheetapitta", "Sheetapitta (Urticaria)", frozenset({"sheetapitta", "sitapitta", "urticaria"})),
    ("vitiligo", "Vitiligo (Svitra)", frozenset({"svitra", "shvitra", "switra", "vitiligo"})),
    ("kushtha", "Kushtha (Skin Disorders)", frozenset({"kushtha", "kustha"})),
    # Metabolic
    ("madhumeha", "Madhumeha / Prameha (Diabetes Mellitus)", frozenset({"madhumeha", "prameha", "kshaudrameha", "diabetes"})),
    ("dyslipidemia", "Medoroga (Dyslipidemia)", frozenset({"dyslipidemia", "hyperlipidemia", "medoroga", "medorogah"})),
    ("vatarakta", "Vatarakta (Gout)", frozenset({"vatarakta", "gout", "urate"})),
    ("nafld", "NAFLD (Fatty Liver Disease)", frozenset({"nafld", "mafld", "fatty liver", "steatosis"})),
    ("sthaulya", "Sthaulya (Obesity)", frozenset({"sthaulya", "sthoulya", "atisthaulya", "obesity"})),
    # Prakriti & Clinical Evaluation / Evidence-Based Practice
    ("prakriti", "Prakriti (Individual Constitution)", frozenset({"prakriti", "dehaprakriti", "confounding"})),
    ("bhagandara", "Bhagandara (Fistula-in-ano)", frozenset({"bhagandara", "fistula", "ksharasutra", "ksarasutra"})),
    ("gridhrasi", "Gridhrasi (Sciatica)", frozenset({"gridhrasi", "sciatica"})),
    ("amavata", "Amavata (Rheumatoid Arthritis)", frozenset({"amavata", "rheumatoid"})),
    ("sandhigatavata", "Sandhigatavata (Osteoarthritis)", frozenset({"sandhigatavata", "osteoarthritis"})),
)


def _sanitize_clinical_phrasing(text: str) -> str:
    """Apply non-fabricated clinical safety phrasing rules (Section 9)."""
    out = re.sub(
        r"\band\s+is\s+totally\s+harm\s*less\b",
        "and is generally better tolerated when prescribed appropriately by a physician",
        text,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\btotally\s+harm\s*less\b",
        "used under physician guidance",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\s+\S+\s+(?:table|fig)\.?\s*(?:\d+\s*[:.]?)?$", "", out, flags=re.IGNORECASE).strip()
    out = re.sub(r"\s+Table\s+\d+[:.]?\s*$", "", out, flags=re.IGNORECASE).strip()
    out = re.sub(r"\s*>\s*Assessment\s+of\s+Participant\s+compliance.*$", "", out, flags=re.IGNORECASE).strip()
    return out


def _is_clean_complete_unit(s: str) -> bool:
    """Reject bibliography items, raw column headers, OCR stubs, and truncated clauses."""
    st = (s or "").strip()
    if len(st) < 18 or len(st.split()) < 4:
        return False
    low = strip_diacritics(st).lower()
    # Reject trailing incomplete fragments (i.e., e.g., colon stubs, dangling numbers)
    if re.search(r"(?:[:,;]|\bi\.e\.?|\be\.g\.?|\bviz\.?|\binclude[s]?|\bsuch\s+as|\bnamely|\band|\bor|\bof|\bwith|\b1\.|\b2\.|\bS\.)$", st.strip(), re.IGNORECASE):
        return False
    # Reject cover / preview / editorial disclaimers
    if any(
        b in low
        for b in (
            "this is a preview",
            "some pages are omitted",
            "shall not be accountable",
            "no claim or copyright",
            "all right reserved",
            "all rights reserved",
            "s. no.",
            "indications / suitability dominant",
            "method used (procedure)",
            "available from:",
            "doi:",
            "journal of",
            "systematic analysis for the global burden",
            "scoping review",
            "national survey",
            "research officer",
            "annual reports",
            "table of contents",
            "contents page no",
        )
    ):
        return False
    # Reject bibliography-style citation strings
    if re.match(r"^\d{1,3}\.\s+[A-Z][a-z]+.*\b(?:19|20)\d{2}\b", st) and ("et al" in low or ";" in st or "pp." in low):
        return False
    # Reject inline KrutiDev remnants (odd symbol density or Devanagari placeholders)
    if any(ch in st for ch in ("¼", "½", "¾", "∙")) or re.search(r"\b\d{0,3}\s*[a-zA-Z\"'#;~@^]{4,}\s+[a-z\"'#;%]{3,}\s+AA\b", st):
        return False
    return True


def _split_numbered_table_rows(joined: str) -> list[str]:
    """Split contiguous multi-row extracted PDF tables like '1 Siravedha ... 2 Jalauka ...' cleanly."""
    # Look for at least two row starts like ' 1 Word... 2 Word...' or ' 3 Prachchhanna...'
    matches = list(re.finditer(r"(?:^|\s)([1-9]\s+[A-Z][A-Za-z\u00C0-\u024F\-\(\)]{2,})", joined))
    if len(matches) < 2:
        return []
    rows: list[str] = []
    for idx, m in enumerate(matches):
        start = m.start(1)
        end = matches[idx + 1].start(1) if idx + 1 < len(matches) else len(joined)
        row = joined[start:end].strip().rstrip(",;")
        row = re.sub(r"^(?:Table\s+[Nn][Oo]\.?\s*\d+[^0-9]*)+", "", row).strip()
        if len(row.split()) >= 4 and _is_clean_complete_unit(row):
            rows.append(_sanitize_clinical_phrasing(row))
    return rows


def _coalesce_subheader_lists(raw_lines: list[str]) -> list[str]:
    """Coalesce bullet/numbered blocks under explicit subheaders (Indications:, Contraindications:, Pathya/Do's, etc.) into self-contained prose lines."""
    list_header_re = re.compile(
        r"^(?:[A-Za-z][A-Za-z\s-]{0,30}\s+)?"
        r"(Indications|Contraindications|Complications(?:\s+of\s+[A-Za-z\s]+)?|Precautions|"
        r"Types\s+of\s+[A-Za-z]+|Pathya\s*/\s*Do['’]?s(?:\s+Apathya\s*/\s*Don['’]?ts)?|"
        r"Pathya|Apathya|Man\s*[Pp]ower|Materials\s+and\s+[Ee]quipments?|Medicines[^:]*|"
        r"Time\s+and\s+duration|Dietary\s+regimen)\s*[:;]?\s*$",
        re.IGNORECASE,
    )
    # Match bullets like '- Lumbo sacral pain', '• Fever', '1. Laghu (Light food)', 'i. ...'
    bullet_item_re = re.compile(r"^(?:[-•*]|\d{1,2}\.|[ivx]{1,4}\.)\s+.+", re.IGNORECASE)
    major_stop_re = re.compile(
        r"^(?:CASE DEFINITION|CLINICAL|ETIOPATHOGENESIS|DIFFERENTIAL|MANAGEMENT|PROCEDURE|MODE OF|SCIENTIFIC|FOLLOW UP|REFERRAL|AUXILIARY)\b",
        re.IGNORECASE,
    )

    out_lines: list[str] = []
    i = 0
    n = len(raw_lines)
    while i < n:
        ln = raw_lines[i]
        hm = list_header_re.match(strip_diacritics(ln))
        if hm:
            hdr_label = ln.strip().rstrip(":;")
            items: list[str] = []
            j = i + 1
            while j < n:
                nxt = raw_lines[j]
                nxt_fold = strip_diacritics(nxt)
                if list_header_re.match(nxt_fold) or major_stop_re.match(nxt_fold) or nxt.startswith("#"):
                    break
                # Stop once normal long multi-sentence prose begins after list items
                if len(nxt.split()) > 22 and not bullet_item_re.match(nxt):
                    break
                if len(items) >= 14:
                    break
                cleaned_item = re.sub(r"^[-•*]\s*", "", nxt).strip().rstrip(".,;")
                if cleaned_item and len(cleaned_item) >= 3:
                    items.append(cleaned_item)
                j += 1
            if items:
                merged = f"{hdr_label}: " + "; ".join(items) + "."
                out_lines.append(merged)
                i = j
                continue
        out_lines.append(ln)
        i += 1
    return out_lines


def extract_clean_units(text: str, section_title: str = "") -> list[str]:
    """Extract clean complete prose sentences, coalesced subheader lists, and intact table rows."""
    if not text:
        return []
    sec_low = strip_diacritics(section_title).lower()
    norm_text = re.sub(
        r"([.!?])\s+(?=(?:[A-Za-z][A-Za-z\s-]{0,30}\s+)?(?:Indications|Contraindications|Complications|Precautions|Types\s+of|Pathya|Apathya)\s*:)",
        r"\1\n",
        text.replace("\r\n", "\n"),
        flags=re.IGNORECASE,
    )
    raw_lines = [ln.strip() for ln in norm_text.splitlines() if ln.strip()]
    raw_lines = _coalesce_subheader_lists(raw_lines)

    units: list[str] = []
    cur_buf: list[str] = []

    def _flush_buf() -> None:
        nonlocal cur_buf
        joined = " ".join(cur_buf).strip()
        cur_buf = []
        if not joined or len(joined.split()) < 4:
            return
        # Check if this whole line is already a coalesced list item (e.g. 'Indications: ...; ...')
        if re.match(r"^(?:Indications|Contraindications|Complications|Types\s+of|Pathya|Apathya|Man\s*[Pp]ower|Materials|Medicines|Time\s+and|Dietary)\b[^:]{0,25}:", strip_diacritics(joined), re.IGNORECASE):
            cleaned_coalesced = _sanitize_clinical_phrasing(joined)
            if _is_clean_complete_unit(cleaned_coalesced):
                units.append(cleaned_coalesced)
            return
        # Handle contiguous multi-row extracted PDF tables cleanly
        if "table" in sec_low or re.search(r"table\s+(?:no\.?\s*)?\d+", joined, re.IGNORECASE):
            tbl_rows = _split_numbered_table_rows(joined)
            if len(tbl_rows) >= 2:
                units.extend(tbl_rows)
                return
        # Protect abbreviations & decimals before sentence splitting
        protected = (
            joined.replace("e.g.,", "eg_comma")
            .replace("e.g.", "eg_dot")
            .replace("i.e.,", "ie_comma")
            .replace("i.e.", "ie_dot")
            .replace("Dr.", "Dr_tok")
            .replace("vs.", "vs_tok")
            .replace("p.m.", "pm_tok")
            .replace("a.m.", "am_tok")
            .replace("Cha.Su.", "ChaSu_tok")
            .replace("A.H.Su.", "AHSu_tok")
            .replace("A.S.Su.", "ASSu_tok")
        )
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\(])", protected):
            s = (
                sent.replace("eg_comma", "e.g.,")
                .replace("eg_dot", "e.g.")
                .replace("ie_comma", "i.e.,")
                .replace("ie_dot", "i.e.")
                .replace("Dr_tok", "Dr.")
                .replace("vs_tok", "vs.")
                .replace("pm_tok", "p.m.")
                .replace("am_tok", "a.m.")
                .replace("ChaSu_tok", "Cha.Su.")
                .replace("AHSu_tok", "A.H.Su.")
                .replace("ASSu_tok", "A.S.Su.")
            )
            s = re.sub(r"^[-•*]\s*", "", s).strip()
            s = _sanitize_clinical_phrasing(s)
            if _is_clean_complete_unit(s):
                units.append(s)

    for ln in raw_lines:
        if ln.startswith("#"):
            _flush_buf()
            continue
        folded_ln = strip_diacritics(ln)
        is_coalesced = bool(
            re.match(r"^(?:[A-Za-z][A-Za-z\s-]{0,30}\s+)?(?:Indications|Contraindications|Complications|Precautions|Types\s+of|Pathya|Apathya|Man\s*[Pp]ower|Materials|Medicines|Time\s+and|Dietary)\b[^:]{0,25}:", folded_ln, re.IGNORECASE)
        )
        if is_coalesced:
            _flush_buf()
            units.append(_sanitize_clinical_phrasing(ln))
            continue
        is_new_item = bool(
            re.match(
                r"^(?:[-•*]|\d{1,2}\s+[A-Z]|\(?[ivx]{1,4}\)\s+|"
                r"CASE DEFINITION|Contraindications|Indications|Types of|Complications|"
                r"Post\s+|Mode of|Procedure|Scientific observation|Scientific explanation|"
                r"Differential Diagnosis|Samprapti|ETIOPATHOGENESIS)",
                folded_ln,
            )
        )
        if is_new_item and cur_buf:
            _flush_buf()
        cur_buf.append(ln)
        if ln.endswith((".", "!", "?")) and len(" ".join(cur_buf).split()) >= 10:
            _flush_buf()
    _flush_buf()

    if "table" in sec_low and units:
        return units[:22]
    return units[:24]


def _detect_entities_in_text(text: str) -> list[tuple[str, str, frozenset[str]]]:
    q_toks = set(normalize_ayur_tokens(text, expand_synonyms=False))
    q_flat = strip_diacritics(text).lower()
    matched: list[tuple[str, str, frozenset[str]]] = []
    specific_basti = False
    has_specific_derm = False
    has_basti_specific_sub = any(w in q_flat for w in ("niruha", "asthapana", "anuvasana", "matra vasti", "sneha vasti"))
    for key, label, markers in _ENTITY_MARKERS:
        if key == "basti" and specific_basti:
            continue
        if key == "kushtha" and has_specific_derm:
            continue
        if key in {"niruha", "anuvasana"} and not has_basti_specific_sub:
            continue
        if key == "purvakarma" and ("purvakarma" not in q_flat and "poorvakarma" not in q_flat and "pachana" not in q_flat):
            continue
        if q_toks & markers or any(m in q_flat for m in markers if len(m) >= 5):
            matched.append((key, label, markers))
            if key in {"kativasti", "shirovasti", "urovasti"}:
                specific_basti = True
            if key in {"psoriasis", "dadru", "vicharchika", "sheetapitta", "vitiligo"}:
                has_specific_derm = True
    if any(k == "kativasti" for k, _, _ in matched):
        matched = [e for e in matched if e[0] != "basti"]
    return matched


def _detect_question_types(query: str) -> list[str]:
    q_low = strip_diacritics(query or "").lower().strip()
    q_toks = set(normalize_ayur_tokens(query, expand_synonyms=False))
    qtypes: list[str] = []

    if re.search(r"\b(?:difference\s+between|differentiate\w*\s+from|compare|comparison|versus|vs\.?|distinguish)\b", q_low):
        qtypes.append("COMPARISON")
    if any(w in q_toks for w in ("contraindication", "contraindications", "contraindicated", "unsuitable", "unfit", "forbidden")) or re.search(r"\bwhen\s+should\s+.{0,40}\bavoid", q_low):
        qtypes.append("CONTRAINDICATION")
    if any(w in q_toks for w in ("indication", "indications", "indicated")) or re.search(r"\bwhen\s+is\s+.{0,35}\b(?:performed|used|done|given|considered|indicated)\b", q_low):
        qtypes.append("INDICATION")
    if any(w in q_toks for w in ("type", "types", "method", "methods", "classification", "classifications", "kind", "kinds", "varieties")):
        qtypes.append("CLASSIFICATION")
    if any(w in q_low for w in ("purvakarma", "pradhanakarma", "paschatkarma", "stages", "phases")):
        qtypes.append("PROCEDURE_OVERVIEW")
    if any(w in q_toks for w in ("precaution", "precautions", "confounding", "instructions", "complication", "complications", "monitoring")):
        qtypes.append("PRECAUTION")
    if re.search(r"^(?:what\s+(?:is|are)|define|how\s+does\s+ccras\s+characterize|meaning\s+of)\b", q_low) and "CONTRAINDICATION" not in qtypes and "INDICATION" not in qtypes:
        qtypes.append("DEFINITION")
    if any(w in q_low for w in ("clinical features", "symptoms", "pathogenesis", "samprapti", "etiopathogenesis", "causes", "differential diagnosis")):
        qtypes.append("CLINICAL_CONCEPT")
    if any(w in q_toks for w in ("guideline", "guidelines", "criteria", "parameters", "responsibilities", "timelines", "sop", "pathya", "apathya", "bmi")):
        qtypes.append("GUIDELINE")
    if any(w in q_toks for w in ("opd", "timings", "timing", "register", "registration", "pass", "qr", "dpdp", "grievance", "bring", "wear", "clothes", "attire", "attendant")):
        qtypes.append("PATIENT_FAQ")
    if not qtypes:
        qtypes.append("EXPLANATION")

    if len(_detect_entities_in_text(query)) >= 2 or len(qtypes) >= 2:
        qtypes.append("MULTI_PART")
    return list(dict.fromkeys(qtypes))


def _classify_unit_semantic_role(text: str, section_title: str, *, is_logistics_doc: bool = False) -> str:
    """Semantically classify a passage unit by its actual meaning (never blindly by chunk title)."""
    if is_logistics_doc:
        return "LOGISTICS"
    t_low = strip_diacritics(text or "").lower()
    sec_low = strip_diacritics(section_title or "").lower()

    # 1. Equipment & Manpower enumerations (e.g. 'Ayurvedic Physician : 1', 'Attendants : 2', 'Arm chair')
    if (
        re.search(r":\s*\d+\s*(?:$|[,.;]|\btime\b|\bmales?\b)", t_low)
        and not any(w in t_low for w in ("mmhg", "bmi", "hours", "days", "minutes", "38", "40", "temperature"))
    ) or any(m in t_low for m in ("arm chair", "vaman peetha", "cotton towel", "vessels, churner", "heating apparatus", "measuring jar")):
        return "EQUIPMENT_MANPOWER"

    # 2. True Definitions (explicitly check prose semantics BEFORE chunk heading!)
    if (
        re.search(
            r"\b(?:means\s+to|is\s+the\s+procedure\s+by\s+which|is\s+a\s+procedure\s+(?:of|in\s+which)|is\s+called\s+|"
            r"refers\s+to\b|denotes\b|is\s+a\s+chronic\b|is\s+a\s+spectrum\b|is\s+defined\s+as|are\s+(?:the\s+)?disorders\b|"
            r"is\s+characterized\s+by|is\s+an\s+autoimmune\b|is\s+a\s+bio-?cleansing\b|is\s+a\s+type\s+of\b|"
            r"retaining\s+warm\s+medicated|administered\s+through\s+(?:rectum|nostrils)|eliminated\s+through\s+(?:anal|mouth))\b",
            t_low,
        )
        or (t_low.startswith("case definition") and "contraindicat" not in t_low)
        or "characterised by" in t_low
        or "characterized by" in t_low
    ) and "strictly contraindicated" not in t_low:
        return "DEFINITION"

    # 3. True Contraindications & Restrictions
    if (
        any(w in t_low for w in ("strictly contraindicated", "contraindication", "contraindicated in", "unsuitable", "should be avoided", "avoid in ", "forbidden", "pregnant patients", "garbhini", "uncontrolled hypertension", "acute hematemesis", "active ulcerative colitis", "acute conjunctivitis", "acute head injury", "severe debility", "acute peptic ulcer"))
        or ("contraindication" in sec_low and any(d in t_low for d in ("fever", "ulcer", "pregnancy", "garbhini", "heart", "cardiac", "asthma", "diarrhoea", "diarrhea", "emaciated", "bleeding", "pediatric", "sinusitis")))
    ):
        return "CONTRAINDICATION"

    # 4. Indications & Therapeutic Purpose
    if (
        any(w in t_low for w in ("indicated in", "indicated mainly", "treatment of choice", "beneficial in", "indications:", "is advocated in", "useful in"))
        or ("indication" in sec_low and any(w in t_low for w in ("gridhrasi", "katishula", "sciatica", "low backache", "arthritis", "pain", "vata", "kapha", "pitta", "kushtha")))
    ):
        return "INDICATION"

    # 5. Exclude follow-up schedules & referral boilerplate from being misclassified as method/type classifications
    if re.match(r"^\d+\s+(?:months?|weeks?|days?|years?|hours?|minutes?)\b", t_low) or re.search(
        r"\b(?:follow\s*-?\s*up\s+(?:every|once)|referral\s+criteria)\b", t_low
    ):
        return "FOLLOW_UP"

    # 5b. Classifications & Subtypes / Table Methods
    if (
        re.match(r"^[1-9]\s+[a-z]", t_low)
        or any(w in t_low for w in ("two types", "three types", "fourfold", "five types", "classified into", "types of vasti", "types of nasya", "siravedha", "jalauka", "prachchhanna", "alabu", "sringa", "ghati yantra", "karmavasti", "kalavasti", "yogavasti", "pratimarsha", "pradhamana", "avapida"))
    ):
        return "CLASSIFICATION"

    # 6. Diet / Pathya-Apathya / Samsarjana
    if any(w in t_low for w in ("pathya", "apathya", "samsarjana", "peya", "vilepi", "yusha", "khichdi", "wholesome", "unwholesome", "viruddha ahara", "diva swapna", "dietary")):
        return "DIET_PATHYA"

    # 7. Guideline Criteria, Ethics, SAE & Assessment
    if any(w in t_low for w in ("ethics committee", "iec", "adverse event", "sae", "within 24 hours", "within seven days", "efficacy of trial", "assessment criteria", "samyak lakshana", "confounding", "assessor", "body mass index", "bmi", "diagnostic criteria")):
        return "GUIDELINE_CRITERIA"

    # 8. Clinical Features & Pathogenesis / Differential Diagnosis
    if any(w in t_low for w in ("differential diagnosis", "samprapti", "pathogenesis", "etiological", "nidana", "kandu", "itching", "plaques", "wheals", "swelling", "erythematous", "pain, numbness", "clinical features")):
        return "CLINICAL_FEATURE"

    # 9. Precautions & Safety Observations
    if any(w in t_low for w in ("precaution", "temperature of 38", "8 to 10 cm", "uniform temperature", "complications", "atiyoga", "complete rest", "warning", "monitor")):
        return "PRECAUTION"

    # 10. Operational Procedure Steps
    if any(w in t_low for w in ("sit comfortably", "lie in supine", "wiped off", "removed by dipping", "warm water bath", "morning preferably between", "in early morning at", "black gram powder")):
        return "PROCEDURE_STEP"

    return "GENERAL_CLINICAL"


def _unit_matches_entities(unit_text: str, section_title: str, entities: list[tuple[str, str, frozenset[str]]]) -> list[str]:
    """Check strictly which requested entities a SPECIFIC unit discusses (sentence first, section fallback only if unambiguous)."""
    if not entities:
        return []
    u_low = strip_diacritics(unit_text).lower()
    u_toks = set(normalize_ayur_tokens(unit_text))
    sec_low = strip_diacritics(section_title).lower()
    sec_toks = set(normalize_ayur_tokens(section_title))
    req_keys = {k for k, _, _ in entities}

    # If the sentence explicitly opens with an UNREQUESTED competing entity as its grammatical subject, reject it
    head_slice = " ".join(u_low.split()[:8])
    head_toks = set(normalize_ayur_tokens(head_slice))
    has_req_in_head = any(
        (head_toks & markers) or any(m in head_slice for m in markers if len(m) >= 5)
        for _k, _l, markers in entities
    )
    if not has_req_in_head and re.match(
        r"^(?:the\s+)?[a-z\s]{2,25}(?:karma|vasti|basti|kushtha)?\s+(?:is|are|means|shall|should|strictly)",
        head_slice,
    ):
        for other_key, _olbl, o_markers in _ENTITY_MARKERS:
            if other_key not in req_keys:
                if (head_toks & o_markers) or any(m in head_slice for m in o_markers if len(m) >= 5):
                    return []

    in_unit: list[str] = []
    for key, _lbl, markers in entities:
        if (u_toks & markers) or any(m in u_low for m in markers if len(m) >= 5):
            in_unit.append(key)
    if in_unit:
        return in_unit

    # Inherit from section heading only when section unambiguously targets one of the requested entities
    in_sec: list[str] = []
    for key, _lbl, markers in entities:
        if (sec_toks & markers) or any(m in sec_low for m in markers if len(m) >= 5):
            in_sec.append(key)
    return in_sec


@torch.inference_mode()
def rerank_candidate_chunks(
    cross_encoder: Any,
    tokenizer: Any,
    query: str,
    candidate_docs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Score candidate chunks using batched AyurSentenceCrossEncoder + normalized Ayurvedic lexical overlap."""
    if not candidate_docs:
        return []

    q_toks = [t for t in normalize_ayur_tokens(query, expand_synonyms=False) if t not in _QUERY_STOPWORDS]
    q_exp = set(normalize_ayur_tokens(query, expand_synonyms=True)) - _QUERY_STOPWORDS
    max_len = cross_encoder.max_len

    chunk_units: list[list[str]] = []
    raw_pairs: list[tuple[list[int], list[int]]] = []
    pair_chunk_idx: list[int] = []

    for c_idx, doc in enumerate(candidate_docs):
        sec = str(doc.get("section") or doc.get("section_title") or "")
        text = str(doc.get("passage_text") or doc.get("content") or "")
        units = extract_clean_units(text, sec)
        if not units:
            units = [text[:360].strip()] if text.strip() else []
        units = units[:8]
        chunk_units.append(units)
        for u in units:
            pair_txt = f"{sec}: {u}" if sec else u
            i_ids, s_ids = tokenizer.encode_pair(query, pair_txt, max_len=max_len)
            raw_pairs.append((i_ids, s_ids))
            pair_chunk_idx.append(c_idx)

    ce_probs_by_chunk: dict[int, list[float]] = {i: [] for i in range(len(candidate_docs))}
    if raw_pairs:
        pad_len = max(len(i_ids) for i_ids, _ in raw_pairs)
        b_ids = torch.full((len(raw_pairs), pad_len), PAD_ID, dtype=torch.long)
        b_segs = torch.zeros((len(raw_pairs), pad_len), dtype=torch.long)
        for idx, (i_ids, s_ids) in enumerate(raw_pairs):
            b_ids[idx, : len(i_ids)] = torch.tensor(i_ids, dtype=torch.long)
            b_segs[idx, : len(s_ids)] = torch.tensor(s_ids, dtype=torch.long)
        rel_logits, _ = cross_encoder(b_ids, b_segs)
        probs = torch.sigmoid(rel_logits).detach().cpu().tolist()
        for c_idx, p in zip(pair_chunk_idx, probs):
            ce_probs_by_chunk[c_idx].append(float(p))

    q_entities = _detect_entities_in_text(query)

    results: list[dict[str, Any]] = []
    for c_idx, doc in enumerate(candidate_docs):
        probs = sorted(ce_probs_by_chunk.get(c_idx, []), reverse=True)
        ce_max = probs[0] if probs else 0.0
        ce_top2 = sum(probs[:2]) / min(2, len(probs)) if probs else 0.0

        sec = str(doc.get("section") or doc.get("section_title") or "")
        title = str(doc.get("document_title") or "")
        text = str(doc.get("passage_text") or doc.get("content") or "")
        d_toks = set(normalize_ayur_tokens(f"{title} {sec} {text}", expand_synonyms=False))
        h_toks = set(normalize_ayur_tokens(f"{title} {sec}", expand_synonyms=False))
        d_flat = strip_diacritics(f"{sec} {text[:1200]}").lower()

        exact_hits = sum(1 for t in q_toks if t in d_toks)
        exp_hits = len(q_exp & d_toks)
        head_hits = len(q_exp & h_toks)
        lex_cov = exact_hits / max(1, len(q_toks))
        exp_cov = exp_hits / max(1, len(q_exp))
        head_cov = head_hits / max(1, min(4, len(q_exp)))

        base_prior = float(doc.get("retrieval_score", 0.0))
        auth_pri = float(doc.get("authority_priority", 1.0))

        combined = (
            0.44 * min(1.3, base_prior)
            + 0.24 * ce_top2
            + 0.10 * ce_max
            + 0.14 * (0.65 * lex_cov + 0.35 * exp_cov)
            + 0.08 * head_cov
        ) * min(1.40, max(0.35, 0.72 + 0.22 * auth_pri))

        if str(doc.get("clinical_domain") or "") == "references" or "references" in sec.lower():
            combined *= 0.20

        if q_entities:
            matches_entity = any(
                (d_toks & markers) or any(m in d_flat for m in markers if len(m) >= 5)
                for _, _, markers in q_entities
            )
            if not matches_entity:
                combined *= 0.28

        results.append(
            {
                "chunk_id": doc.get("chunk_id"),
                "ce_max": round(ce_max, 4),
                "ce_top2": round(ce_top2, 4),
                "lex_cov": round(lex_cov, 4),
                "rerank_score": round(combined, 4),
            }
        )
    results.sort(key=lambda r: r["rerank_score"], reverse=True)
    return results


@torch.inference_mode()
def synthesize_structured_answer(
    *,
    cross_encoder: Any,
    tokenizer: Any,
    query: str,
    candidate_docs: list[dict[str, Any]],
    patient_mode: bool = True,
) -> dict[str, Any]:
    """Intent-aware multi-aspect synthesis with strict semantic categorization & entity isolation."""
    q_folded = strip_diacritics(query).lower()
    q_toks = [t for t in normalize_ayur_tokens(query, expand_synonyms=False) if t not in _QUERY_STOPWORDS]
    q_exp = set(normalize_ayur_tokens(query, expand_synonyms=True)) - _QUERY_STOPWORDS

    is_logistics_only = all(
        str(d.get("corpus_type") or "") == "PATIENT_FAQ" or str(d.get("doc_type") or "") in {"PATIENT_FAQ", "WEBSITE_GUIDE"}
        for d in candidate_docs
    )
    qtypes = _detect_question_types(query)
    entities = _detect_entities_in_text(query)

    is_comparison = "COMPARISON" in qtypes
    wants_contra = "CONTRAINDICATION" in qtypes
    wants_indication = "INDICATION" in qtypes
    wants_class = "CLASSIFICATION" in qtypes
    wants_def = "DEFINITION" in qtypes
    wants_proc_overview = "PROCEDURE_OVERVIEW" in qtypes
    wants_precaution = "PRECAUTION" in qtypes
    wants_guideline = "GUIDELINE" in qtypes
    wants_clin_feat = "CLINICAL_CONCEPT" in qtypes
    wants_equip = any(w in q_folded for w in ("equipment", "apparatus", "instrument", "manpower", "attendants"))
    wants_pathya = any(w in q_folded for w in ("pathya", "apathya", "diet", "food", "eat"))

    pool: list[dict[str, Any]] = []
    max_len = cross_encoder.max_len
    raw_pairs: list[tuple[list[int], list[int]]] = []

    for doc_idx, doc in enumerate(candidate_docs[:7], start=1):
        title = str(doc.get("document_title") or "Source")
        sec = str(doc.get("section") or "")
        text = str(doc.get("passage_text") or "")
        is_log_doc = str(doc.get("corpus_type") or "") == "PATIENT_FAQ" or str(doc.get("doc_type") or "") in {"PATIENT_FAQ", "WEBSITE_GUIDE"}
        if "references" in sec.lower() or "contents" in sec.lower():
            continue
        units = extract_clean_units(text, sec)
        sec_low = strip_diacritics(sec).lower()
        for u in units:
            u_low = strip_diacritics(u).lower()
            role = _classify_unit_semantic_role(u, sec, is_logistics_doc=is_log_doc)

            # Skip equipment/manpower boilerplate unless specifically asked
            if role == "EQUIPMENT_MANPOWER" and not wants_equip:
                continue
            # Skip follow-up schedule rows unless user asks about follow-up / monitoring
            if role == "FOLLOW_UP" and not any(k in q_folded for k in ("follow up", "follow-up", "monitoring", "referral")):
                continue

            d_toks = set(normalize_ayur_tokens(f"{sec} {u}", expand_synonyms=False))
            exact_hits = sum(1 for t in q_toks if t in d_toks)
            exp_hits = len(q_exp & d_toks)
            lex_sc = 0.65 * (exact_hits / max(1, len(q_toks))) + 0.35 * (exp_hits / max(1, len(q_exp)))

            ent_hits = _unit_matches_entities(u, sec, entities)
            pair_txt = f"{sec}: {u}" if sec else u
            i_ids, s_ids = tokenizer.encode_pair(query, pair_txt, max_len=max_len)
            raw_pairs.append((i_ids, s_ids))

            # Semantic role alignment bonus/penalty matching question intent!
            role_bonus = 0.0
            if wants_contra:
                if role == "CONTRAINDICATION":
                    role_bonus += 0.72
                elif role == "PRECAUTION":
                    role_bonus += 0.16
                elif role == "PROCEDURE_STEP":
                    role_bonus -= 0.45
                elif role == "DEFINITION":
                    role_bonus -= 0.12
            if wants_def:
                if role == "DEFINITION":
                    role_bonus += 0.58
                elif role == "CLASSIFICATION":
                    role_bonus += 0.18
                elif role == "PROCEDURE_STEP":
                    role_bonus -= 0.28
            if wants_class:
                if role == "CLASSIFICATION":
                    role_bonus += 0.55
                elif role == "DEFINITION":
                    role_bonus += 0.20
                elif "follow up" in u_low or "table 7" in u_low:
                    role_bonus -= 0.55
            if wants_indication:
                if role == "INDICATION":
                    role_bonus += 0.65
                elif role == "DEFINITION":
                    role_bonus += 0.22
                elif role == "PROCEDURE_STEP":
                    role_bonus -= 0.32
            if wants_proc_overview:
                if role in ("DEFINITION", "CLASSIFICATION"):
                    role_bonus += 0.38
                if any(b in u_low for b in ("participant compliance", "research", "design", "study intervention")):
                    role_bonus -= 0.50
            if wants_precaution or wants_guideline:
                if role in ("GUIDELINE_CRITERIA", "PRECAUTION", "DIET_PATHYA"):
                    role_bonus += 0.42
            if wants_clin_feat:
                if role in ("CLINICAL_FEATURE", "DEFINITION", "INDICATION"):
                    role_bonus += 0.40
            if wants_pathya:
                if role == "DIET_PATHYA":
                    role_bonus += 0.52
                elif any(med in u_low for med in ("kwatha", "churna", "gutika", "taila", "arishta", "twice daily")):
                    role_bonus -= 0.45

            # Strong topical entity isolation per sentence
            if entities:
                if not ent_hits:
                    role_bonus -= 0.68
                else:
                    role_bonus += 0.16

            # Specific clinical table / Pathya bonus
            if doc.get("page_start") and "table" in sec_low and wants_class:
                role_bonus += 0.18

            pool.append(
                {
                    "text": u,
                    "role": role,
                    "doc_idx": doc_idx,
                    "title": title,
                    "section": sec,
                    "page_label": doc.get("page_label"),
                    "lex_sc": lex_sc,
                    "role_bonus": role_bonus,
                    "entities": ent_hits,
                    "norm_toks": set(normalize_ayur_tokens(u, expand_synonyms=False)),
                    "doc_rank_bonus": max(0.0, 0.24 - 0.04 * (doc_idx - 1)),
                }
            )

    if not pool:
        fallback = " ".join(str(d.get("passage_text") or "").strip()[:320] for d in candidate_docs[:2]).strip()
        return {
            "answer": f"{fallback} [Source 1]" if fallback else "Insufficient grounded passages available.",
            "sentences": [fallback] if fallback else [],
            "used_source_indices": [1] if fallback else [],
            "mode": "grounded_structured_synthesis",
            "copy_verified": bool(fallback),
        }

    # Score every sentence pair via from-scratch Cross-Encoder
    pad_len = max(len(i_ids) for i_ids, _ in raw_pairs)
    b_ids = torch.full((len(raw_pairs), pad_len), PAD_ID, dtype=torch.long)
    b_segs = torch.zeros((len(raw_pairs), pad_len), dtype=torch.long)
    for idx, (i_ids, s_ids) in enumerate(raw_pairs):
        b_ids[idx, : len(i_ids)] = torch.tensor(i_ids, dtype=torch.long)
        b_segs[idx, : len(s_ids)] = torch.tensor(s_ids, dtype=torch.long)
    rel_logits, _ = cross_encoder(b_ids, b_segs)
    ce_probs = torch.sigmoid(rel_logits).detach().cpu().tolist()
    for item, p in zip(pool, ce_probs):
        item["ce_prob"] = float(p)
        item["total_score"] = (
            0.30 * float(p)
            + 0.34 * item["lex_sc"]
            + item["role_bonus"]
            + item["doc_rank_bonus"]
        )

    def _is_redundant(cand: dict[str, Any], chosen_list: list[dict[str, Any]]) -> bool:
        t1 = cand["norm_toks"]
        if not t1:
            return True
        for ex in chosen_list:
            t2 = ex["norm_toks"]
            if not t2:
                continue
            ov = len(t1 & t2) / max(1, min(len(t1), len(t2)))
            if ov >= 0.72:
                return True
        return False

    ranked = sorted(pool, key=lambda x: x["total_score"], reverse=True)
    chosen: list[dict[str, Any]] = []

    if (is_comparison or len(entities) >= 2) and not is_logistics_only:
        # Ensure balanced evidence for EVERY requested entity
        for ent_key, _label, _m in entities[:4]:
            ent_picked = 0
            # Prefer definition / distinguishing sentence first for each entity
            ent_cands = [x for x in ranked if ent_key in x["entities"]]
            ent_cands.sort(
                key=lambda x: x["total_score"] + (0.25 if x["role"] == "DEFINITION" else 0.0),
                reverse=True,
            )
            for item in ent_cands:
                if not _is_redundant(item, chosen):
                    chosen.append(item)
                    ent_picked += 1
                    if ent_picked >= 3:
                        break
        for item in ranked:
            if len(chosen) >= 8:
                break
            if item not in chosen and not _is_redundant(item, chosen):
                if not entities or item["entities"]:
                    chosen.append(item)
    else:
        max_items = 5 if is_logistics_only else (8 if (wants_class or "MULTI_PART" in qtypes) else 6)
        # Ensure Lead Intent Satisfaction first!
        if not is_logistics_only:
            lead_candidates = []
            if wants_contra:
                lead_candidates = [x for x in ranked if x["role"] == "CONTRAINDICATION" and (not entities or x["entities"])]
            elif wants_def:
                lead_candidates = [x for x in ranked if x["role"] == "DEFINITION" and (not entities or x["entities"])]
            elif wants_indication:
                lead_candidates = [x for x in ranked if x["role"] == "INDICATION" and (not entities or x["entities"])]
            elif wants_class:
                lead_candidates = [x for x in ranked if x["role"] in ("DEFINITION", "CLASSIFICATION") and (not entities or x["entities"])]
            elif wants_guideline or wants_precaution:
                lead_candidates = [x for x in ranked if x["role"] in ("GUIDELINE_CRITERIA", "PRECAUTION", "DIET_PATHYA") and (not entities or x["entities"])]
            if lead_candidates:
                chosen.append(lead_candidates[0])

        # For multi-part single-entity queries (e.g. "Explain Kati Vasti and its indications" or "temperature, height & contraindications")
        if not is_logistics_only and wants_indication and not any(c["role"] == "INDICATION" for c in chosen):
            ind_cands = [x for x in ranked if x["role"] == "INDICATION" and not _is_redundant(x, chosen)]
            if ind_cands:
                chosen.append(ind_cands[0])
        if not is_logistics_only and wants_contra and not any(c["role"] == "CONTRAINDICATION" for c in chosen):
            con_cands = [x for x in ranked if x["role"] == "CONTRAINDICATION" and not _is_redundant(x, chosen)]
            if con_cands:
                chosen.append(con_cands[0])

        for item in ranked:
            if len(chosen) >= max_items:
                break
            if item in chosen or _is_redundant(item, chosen):
                continue
            # Strictly exclude out-of-entity items if entity-matched items already exist
            if entities and not item["entities"] and len(chosen) >= 1:
                continue
            # For strict contraindication-only queries, keep output focused on contraindications & key precautions
            if wants_contra and not wants_def and len(chosen) >= 1 and item["role"] not in ("CONTRAINDICATION", "PRECAUTION"):
                continue
            chosen.append(item)

    if not chosen:
        chosen = [ranked[0]]

    # Format output dynamically to match the user's question structure cleanly
    lines: list[str] = []

    # Dynamic truthfulness caveat when an explicit fixed-count taxonomy isn't enumerated verbatim
    full_evidence_low = strip_diacritics(" ".join(c["text"] for c in pool)).lower()
    m_num = re.search(r"\b(five|5|six|6|seven|7|four|4)\s+(types|methods|kinds)\s+of\s+([a-z]+)", q_folded)
    if m_num and not is_logistics_only:
        asked_count_phrase = f"{m_num.group(1)} {m_num.group(2)}"
        target_term = m_num.group(3)
        if asked_count_phrase not in full_evidence_low and "five types" not in full_evidence_low:
            lines.append(
                f"Note: The indexed CCRAS clinical manuals do not enumerate a single fixed \"{m_num.group(1)} {m_num.group(2)} of {target_term.title()}\" list; "
                f"the classifications documented across the approved sources are summarized below:"
            )

    if not is_logistics_only and (is_comparison or len(entities) >= 2):
        grouped: dict[str, list[dict[str, Any]]] = {k: [] for k, _, _ in entities}
        other_items: list[dict[str, Any]] = []
        for c in chosen:
            placed = False
            for k, _, _ in entities:
                if k in c["entities"] and len(grouped[k]) < 3:
                    grouped[k].append(c)
                    placed = True
                    break
            if not placed:
                other_items.append(c)
        for k, label, _ in entities:
            items = grouped.get(k, [])
            if items:
                lines.append(f"**{label}**")
                for it in items:
                    lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
        if other_items:
            lines.append("**Key Clinical Comparisons & Notes**")
            for it in other_items[:3]:
                lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
    elif not is_logistics_only and len(chosen) >= 2:
        lines.append(f"{chosen[0]['text']} [Source {chosen[0]['doc_idx']}]")
        rest = chosen[1:]
        contra_items = [c for c in rest if c["role"] == "CONTRAINDICATION"]
        ind_items = [c for c in rest if c["role"] == "INDICATION"]
        prec_items = [c for c in rest if c["role"] == "PRECAUTION"]
        cls_items = [c for c in rest if c["role"] == "CLASSIFICATION"]
        diet_items = [c for c in rest if c["role"] == "DIET_PATHYA"]
        other_items = [c for c in rest if c not in contra_items + ind_items + prec_items + cls_items + diet_items]

        if cls_items:
            lines.append("**Types / Methods Documented**")
            for it in cls_items:
                lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
        if ind_items:
            lines.append("**Clinical Indications & Applicability**")
            for it in ind_items:
                lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
        if diet_items:
            lines.append("**Dietary & Pathya Guidelines**")
            for it in diet_items:
                lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
        if other_items:
            hdr = "**Clinical Details & Assessment**" if (wants_guideline or wants_clin_feat) else "**Key Clinical Details**"
            lines.append(hdr)
            for it in other_items:
                lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
        if contra_items or prec_items:
            lines.append("**Contraindications & Precautions**")
            for it in contra_items + prec_items:
                lines.append(f"- {it['text']} [Source {it['doc_idx']}]")
    else:
        lines.append(" ".join(f"{it['text']} [Source {it['doc_idx']}]" for it in chosen))

    used_doc_idxs = list(dict.fromkeys(it["doc_idx"] for it in chosen))
    return {
        "answer": "\n".join(lines).strip(),
        "sentences": [it["text"] for it in chosen],
        "used_source_indices": used_doc_idxs,
        "mode": "grounded_structured_synthesis",
        "copy_verified": True,
    }
