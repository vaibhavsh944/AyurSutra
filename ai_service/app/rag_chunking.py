"""Shared page-preserving PDF/Markdown parser, cleaner, section chunker, and Ayurvedic term normalizer.

Used consistently by:
- ai_service.training.build_rag_dataset (offline dataset + triplet synthesis)
- ai_service.cli.ingest_ccras_pdfs (Postgres PDF ingestion)
- backend.app.services.assistant_service (Markdown FAQ, SOP ingestion, hybrid lexical matching)
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Canonical Ayurvedic synonym groups across Panchakarma, Dermatology, Metabolic,
# Prakriti, Clinical Evaluation, and Evidence-Based Practice (for retrieval expansion only).
AYUR_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"basti", "vasti", "vastikarma", "bastichikitsa", "asthapana", "astapana", "niruha", "anuvasana", "matra", "kashaya", "snehavasti", "karmavasti", "kalavasti", "yogavasti", "uttaravasti", "uttarabasti", "enema"}),
    frozenset({"raktamokshana", "raktamoksha", "rakatmokshana", "raktashodhana", "bloodletting", "siravedha", "siravyadha", "jalauka", "jalooka", "jalaukavacharana", "jalukavacharana", "leech", "prachchhanna", "prachchanna", "prachana", "prachhana", "scarification", "alabu", "sringa", "srnga", "shringa", "ghati", "cupping", "venesection"}),
    frozenset({"vamana", "vaman", "emesis", "vomiting", "madanaphala", "madanphala"}),
    frozenset({"virechana", "virechan", "purgation", "trivrit", "aragvadha", "eranda"}),
    frozenset({"nasya", "nasyakarma", "shirovirechana", "sirovirechana", "nasal", "errhine"}),
    frozenset({"purvakarma", "poorvakarma", "purva", "poorva", "preparatory", "pachana", "deepana", "snehana", "snehapana", "swedana", "svedana", "abhyanga", "sudation", "oleation"}),
    frozenset({"pradhanakarma", "pradhankarma", "pradhana", "pradhan", "shodhana", "samshodhana", "sodhana", "biocleansing"}),
    frozenset({"paschatkarma", "pashchatkarma", "paschat", "pashchat", "samsarjana", "samsarjan", "peya", "vilepi", "yusha", "shuddhi", "convalescence"}),
    frozenset({"contraindications", "contraindication", "unsuitable", "unfit", "avoid", "forbidden", "anarh", "varjya", "apathya", "prohibited"}),
    frozenset({"indications", "indication", "indicated", "useful", "beneficial", "recommended"}),
    frozenset({"methods", "types", "classification", "kinds", "varieties", "modalities", "techniques"}),
    frozenset({"difference", "compare", "comparison", "versus", "vs", "distinction", "differential"}),
    # Dermatology & Skin Disorders
    frozenset({"psoriasis", "mandalakushtha", "mandalakustha", "mandala", "ekakushtha", "ekakustha", "kitibha", "kushtha", "kustha"}),
    frozenset({"vicharchika", "dermatitis", "eczema", "atopic", "pidika", "bahusrava", "vipadika"}),
    frozenset({"dadru", "dermatophytosis", "tinea", "ringworm", "dadrukushtha", "dadrukustha"}),
    frozenset({"sheetapitta", "sitapitta", "urticaria", "hives", "kotha", "udarda", "wheals"}),
    frozenset({"svitra", "shvitra", "switra", "vitiligo", "kilasa", "leucoderma"}),
    # Metabolic Disorders
    frozenset({"madhumeha", "prameha", "kshaudrameha", "diabetes", "mellitus", "hyperglycemia", "hyperglycemic"}),
    frozenset({"medoroga", "medorogah", "dyslipidemia", "hyperlipidemia", "cholesterol", "triglycerides", "medodushti", "medodusti"}),
    frozenset({"vatarakta", "gout", "hyperuricemia", "urate", "uric"}),
    frozenset({"nafld", "mafld", "nash", "steatosis", "steatohepatitis", "yakrit"}),
    frozenset({"sthaulya", "sthoulya", "atisthaulya", "obesity", "overweight", "bmi"}),
    # Prakriti, Clinical Eval & Evidence-Based Practice
    frozenset({"prakriti", "constitution", "dehaprakriti", "dehaprakruti"}),
    frozenset({"bhagandara", "fistula", "ksharasutra", "ksarasutra"}),
    frozenset({"gridhrasi", "sciatica", "katishula", "kativasti", "katibasti"}),
    frozenset({"amavata", "rheumatoid", "arthritis", "sandhigatavata", "osteoarthritis"}),
    frozenset({"adverse", "adr", "sae", "pharmacovigilance", "safety"}),
    frozenset({"ethics", "iec", "irb", "erb", "consent"}),
)

_SYNONYM_LOOKUP: dict[str, tuple[str, ...]] = {}
for _grp in AYUR_SYNONYM_GROUPS:
    _sorted_grp = tuple(sorted(_grp))
    for _term in _grp:
        _SYNONYM_LOOKUP[_term] = _sorted_grp

_DOC_AUTHORITY_RULES: list[tuple[str, str, float, str]] = [
    ("practical handbook", "PANCHAKARMA_CORE", 1.35, "panchakarma"),
    ("prakriti assessment", "PANCHAKARMA_CORE", 1.25, "prakriti"),
    ("kle sop", "CLINICAL_SOP", 1.28, "panchakarma"),
    ("kle contraindications", "CLINICAL_SOP", 1.30, "panchakarma_safety"),
    ("kle pathya", "CLINICAL_SOP", 1.28, "panchakarma_samsarjana"),
    ("clinical evaluation", "GENERAL_CLINICAL", 1.08, "clinical_evaluation"),
    ("evidence based", "GENERAL_CLINICAL", 1.05, "evidence_based_practice"),
    ("dermatological", "DISEASE_DERMATOLOGY", 1.00, "dermatology"),
    ("metabolic disorders", "DISEASE_METABOLIC", 1.00, "metabolic"),
    ("website", "LIVE_FACILITY_GUIDE", 1.00, "hospital_logistics"),
    ("patient guide", "HOSPITAL_LOGISTICS", 1.00, "hospital_logistics"),
]

_RUNNING_HEADER_PATTERNS = (
    re.compile(r"^\s*(?:\d+\s*\|\s*)?Standard Treatment Guidelines in Ayurveda on .*?(?:\|\s*\d+\s*)?$", re.IGNORECASE),
    re.compile(r"^\s*Standard Treatment Guidelines in Ayurveda on .*$", re.IGNORECASE),
    re.compile(r"^\s*General Guidelines for Clinical Evaluation of Ayurvedic Interventions\s*$", re.IGNORECASE),
    re.compile(r"^\s*Evidence[- ]Based Ayurvedic (?:Clinical )?Practice.*$", re.IGNORECASE),
    re.compile(r"^\s*A?\s*PRACTICAL HANDBOOK OF PANCHAKARMA PROCEDURES\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:\d{1,3}\s+)?Manual of SOPs for Prakriti Assessment(?:\s+\d{1,3})?\s*$", re.IGNORECASE),
    re.compile(r"^\s*(?:\d{1,3}|[ivxlcdm]{1,6})\s*$", re.IGNORECASE),
    re.compile(r"^\s*[\u25a0\u25cf■•]?\s*[Ili1|\[\]]{6,}\s*$"),
    re.compile(r"^\s*Table\s+No\.?\s*\d+.*|^S\.\s*No\.?$", re.IGNORECASE),
)

_MAJOR_HEADING_PATTERNS = (
    re.compile(r"^#{1,6}\s+(.+)$"),
    re.compile(r"^(PREFACE|INTRODUCTION|PROLOGUE|BACKGROUND|GLOSSARY|ANNEXURE\s*[-–]?\s*[IVX0-9]+(?:\s*:\s*.+)?)\s*:?$", re.IGNORECASE),
    re.compile(
        r"^((?:\d+\.\s*)?(?:VAMANA|VIRECHANA|VASTI|BASTI|NIRUHA VASTI|KASHAYA VASTI|ASTHAPANA|"
        r"SNEHA VASTI|ANUVASANA|MATRA VASTI|UTTARA VASTI|SHIROVASTI|SHIROBASTI|KATI\s*[VB]ASTI|"
        r"URO\s*[VB]ASTI|JANU\s*[VB]ASTI|NASYA|SHIRODHARA|TAKRA\s*DHARA|PIZHICHIL|PIZICHIL|"
        r"RAKTAMOKSHANA|RAKTA\s*MOKSHANA|SHASHTIKA\s*SHALI|ABHYANGA|SWEDANA|VASHPA\s*SWEDA|"
        r"SNEHANA|SNEHAPANA|PURVAKARMA|POORVAKARMA|PRADHANKARMA|PRADHANAKARMA|PASCHATKARMA|"
        r"PASHCHATKARMA|SAMSARJANA\s*KRAMA|SHIROROGA|SCIATICA\s*\(GRIDHRASI\)|"
        r"DERMATITIS|DERMATOPHYTOSIS|PSORIASIS|URTICARIA|VITILIGO|"
        r"DIABETES\s+MELLITUS|DYSLIPIDEMIA|GOUT|NON[- ]?ALCOHOLIC\s+FATTY\s+LIVER\s+DISEASE|OBESITY|"
        r"ANAEMIA|BRONCHIAL\s+ASTHAMA|BRONCHIAL\s+ASTHMA|CARDIOVASCULAR\s+DISEASE|DIABETES|"
        r"PEPTIC\s+ULCER|EPILEPSY|FILARIASIS|FISTULA-IN-ANO|HAEMORRHOIDS|HEMIPLEGIA|"
        r"HYPERTENSION|MALARIA|OBESITY\s+AND\s+LIPID\s+DISORDERS|PARAPLEGIA|RHEUMATOID\s+ARTHRITIS|UROLITHIASIS)"
        r"(?:\s*[/\-]\s*[A-Z][A-Z\s/]{2,45})?(?:\s*\([^)]{2,45}\))?\s*:?)$"
    ),
    re.compile(r"^(Table\s+(?:[Nn][Oo]\.?\s*)?\d+\s*:.+)$"),
    # Outline headings like 2.11.8. Efficacy evaluation or 1. PHYSICAL TRAITS (all caps / decimal dotted, never prose sentences)
    re.compile(r"^(\d+\.\d+(?:\.\d+){0,2}\.?\s+[A-Z][A-Za-z0-9\s,&/\-()]{3,75})$"),
    re.compile(r"^(\d+\.\s+[A-Z][A-Z0-9\s,&/\-()]{4,65})$"),
    re.compile(r"^((?:i{1,3}|iv|v|vi)\.\s+(?:Poorvakarma|Purvakarma|Pradhankarma|Pradhanakarma|Paschatkarma|Samsarjana|Ksharasutra)[^.]{0,50})$", re.IGNORECASE),
    re.compile(r"^(Management\s+Protocol|Level\s+[123]\s*[-:].{3,95})$"),
)

_SUB_HEADING_PATTERN = re.compile(
    r"^(CASE\s+DEFINITION|ETIOPATHOGENESIS|SAMPRAPTI|CLINICAL\s+FEATURES?|CLINICAL\s+DIAGNOSIS|"
    r"DIFFERENTIAL\s+DIAGNOSIS|EVALUATION\s+AND\s+ASSESSMENT|MANAGEMENT\s+PROTOCOL|PATHYA[- ]?APATHYA|"
    r"Indications|Contraindications|Complications(?:\s+of\s+[A-Za-z\s]{2,35})?|"
    r"Mode\s+of\s+(?:drug\s+)?administration(?:\s*/\s*procedure[s;]*)?|"
    r"Procedure(?:\s*[:])|Post\s+[A-Za-z]+\s+regimen|Dietary\s+regimen|"
    r"Duration\s+and\s+time|Materials\s+and\s+[Ee]quipments?|Medicines[^:]*|"
    r"Man\s*[Pp]ower|Types\s+of\s+Vasti[^:]*|Preparation\s+of\s+Vasti\s+dravya|"
    r"Scientific\s+(?:observation|explanation)s?|Vegas\s*\([^)]+\)\s*of\s+\w+|(?i:References|Bibliography))\s*[\d,\-\s]*[:;]?\s*$"
)


def strip_diacritics(text: str) -> str:
    """Fold Unicode IAST/diacritics (e.g. Sirāvedha, Śṛṅga, Doṣa) into clean ASCII."""
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def normalize_ayur_tokens(text: str, *, expand_synonyms: bool = False) -> list[str]:
    """Tokenize text with diacritic folding and optional Ayurvedic synonym expansion."""
    folded = strip_diacritics(text).lower()
    raw_tokens = re.findall(r"[a-z0-9]+", folded)
    tokens: list[str] = [tok for tok in raw_tokens if len(tok) >= 2]
    if not expand_synonyms:
        return tokens
    seen = set(tokens)
    expanded = list(tokens)
    for tok in tokens:
        syns = _SYNONYM_LOOKUP.get(tok)
        if syns:
            for s in syns:
                if s not in seen:
                    seen.add(s)
                    expanded.append(s)
    return expanded


def is_krutidev_or_garbled_line(line: str) -> bool:
    """Detect legacy KrutiDev-010 ASCII Devanagari footnotes and OCR barcode garbage."""
    s = line.strip()
    if not s:
        return True
    low = s.lower()
    if any(
        boilerplate in low
        for boilerplate in (
            "this is a preview",
            "some pages are omitted from this preview",
            "shall not be accountable for any inadvertent error",
            "all possible efforts have been made to ensure the correctness",
            "some of the photographs have been used from various open sources",
            "see discussions, stats",
            "researchgate.net",
        )
    ):
        return True
    if any(ch in s for ch in ("¼", "½", "¾", "∙", "ñ")):
        return True
    if re.search(r"[Ili1\|]{8,}", s):
        return True
    # Pure punctuation / OCR bar lines
    if len(s) >= 12:
        weird_chars = sum(1 for c in s if c in ";~@^_`\\%{}[]*+=\"'")
        if weird_chars / len(s) > 0.14:
            return True
    if re.search(r"\b[a-z]{1,3}[A-Z][a-zA-Z]{2,}[;%~]", s):
        return True
    return False


def _strip_inline_krutidev(s: str) -> str:
    """Clean inline KrutiDev-010 mojibake spans preceding English/IAST terms without damaging prose."""
    # Remove inline KrutiDev Devanagari ASCII spans like `64 v#af"kdk... AA`
    s = re.sub(r"\b\d{0,3}\s*[A-Za-z0-9\"'#/%&;~@^`*+=\\]{4,}(?:\s+[A-Za-z0-9\"'#/%&;~@^`*+=\\]{2,}){1,5}\s+AA\b", "", s)
    # Remove short KrutiDev prefixes right before clean parenthesized transliterations e.g. `vifpr (Apachita)` -> `(Apachita)`
    s = re.sub(r"\b(?:[a-z']{1,5}[A-Z][a-z'~;]{1,8}|[a-z\"'#&;~`]{4,14})\s+(?=\([A-Z][a-zA-Z\s-]{2,30}\))", lambda m: m.group(0) if any(w in m.group(0).lower() for w in ("of", "in", "by", "or", "and", "the", "with", "called", "termed", "known", "as", "is", "are", "for", "from", "to", "such", "like")) else "", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def _is_front_matter_or_toc_page(raw_text: str, page_num: int) -> bool:
    """Detect editorial boards, pure copyright cover pages, member rosters, abbreviations, and TOC/Index pages."""
    lines = [re.sub(r"\s+", " ", ln.strip()) for ln in (raw_text or "").splitlines() if ln.strip()]
    if not lines:
        return True
    low = "\n".join(lines).lower()

    # Pure editorial / expert committee / member roster / copyright / photo-list pages
    editorial_markers = (
        "editorial review board",
        "national expert committee",
        "subject experts/ contributors",
        "consultant editor",
        "executive editors",
        "members of working & consultative groups",
        "members of working &amp; consultative groups",
        "technical advisory group",
        "list of photographs",
        "list of patents (processes and drugs)",
        "standard treatment guidelines in ayurveda on\ndermatological",
    )
    if any(m in low for m in editorial_markers) and len(lines) < 55:
        return True
    if "dr." in low and sum(1 for ln in lines if "dr." in ln.lower() or "prof." in ln.lower()) >= 5:
        return True

    # Early-book copyright / disclaimer pages with no clinical definitions
    if page_num <= 16 and (
        "all right reserved" in low
        or "all rights reserved" in low
        or "shall not be accountable for any inadvertent error" in low
        or "acknowledgement" in low[:80]
    ):
        return True

    # Table of Contents / Index pages: heading says Index/Contents + many lines ending in page digits or ranges
    head_probe = " ".join(lines[:7]).lower()
    if any(k in head_probe for k in ("table of contents", "contents page no", "sr. no. chapters", "s.no. chapters", "index")) or (
        lines[0].lower() in {"contents", "index", "table of contents"}
        or ("contents" in lines[:3] or "CONTENTS" in lines[:3])
    ):
        num_ended = sum(1 for ln in lines if re.search(r"\b\d{1,3}(?:\s*-\s*\d{1,3})?\s*$", ln))
        if num_ended >= 4:
            return True

    # Also catch continuation pages of multi-page Index/TOC (like Clinical Eval p. 18-20)
    if page_num <= 24:
        num_ended = sum(1 for ln in lines if re.search(r"(?:\d+\.){1,3}\d*\s+[A-Za-z].*\b\d{1,3}(?:-\d{1,3})?\s*$", ln))
        if num_ended >= 5:
            return True

    return False


def _is_bibliography_chunk(text: str, section_title: str) -> bool:
    """Detect whether a chunk is predominantly academic citations/references rather than clinical guidance."""
    sec_low = strip_diacritics(section_title or "").lower()
    if "references" in sec_low or "bibliography" in sec_low:
        return True
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    low = strip_diacritics((text or "")[:2000]).lower()
    numbered_cites = len(re.findall(r"(?:^|\n)\d{1,3}\.\s+(?:[A-Z][a-z]+|[A-Za-z]+\s+[A-Z]{1,3}\b)", text or ""))
    bib_signals = sum(
        1
        for sig in (
            "et al.", "available from:", "available from", "doi:", "vol.", "isbn", "chaukhamba",
            "chaukhambha", "varanasi", "pp.", "journal of", "diabetes care", "online repository",
            "j am acad", "br j dermatol", "indian j", "pubmed", "uptodate", "springer", "edited by",
        )
        if sig in low
    )
    year_cites = len(re.findall(r"(?:19|20)\d{2}\s*[;:(]|\[cited\s+20\d{2}", low))
    if numbered_cites >= 2 and (bib_signals >= 2 or year_cites >= 2):
        return True
    if bib_signals >= 3 and len(lines) >= 2:
        return True
    return False


def infer_doc_authority_and_domain(
    *,
    title: str,
    doc_type: str = "",
    corpus_type: str = "CLINICAL",
    source_filename: str | None = None,
) -> tuple[str, float, str]:
    """Return (authority_tier, authority_weight, clinical_domain) from document metadata."""
    probe = f"{title} {source_filename or ''} {doc_type} {corpus_type}".lower()
    if corpus_type == "PATIENT_FAQ" or doc_type in {"PATIENT_FAQ", "WEBSITE_GUIDE"}:
        if doc_type == "WEBSITE_GUIDE":
            return "LIVE_FACILITY_GUIDE", 1.0, "hospital_logistics"
        return "HOSPITAL_LOGISTICS", 1.0, "hospital_logistics"
    for needle, tier, weight, dom in _DOC_AUTHORITY_RULES:
        if needle in probe:
            return tier, weight, dom
    if doc_type == "SOP":
        return "CLINICAL_SOP", 1.25, "panchakarma"
    if doc_type in {"CONTRAINDICATION_RULES", "PATHYA_HANDOUT"}:
        return "CLINICAL_SOP", 1.25, "panchakarma"
    return "GENERAL_CLINICAL", 1.0, "general_ayurveda"


def infer_chunk_domain(text: str, section_title: str | None, doc_domain: str) -> str:
    """Assign granular clinical sub-domain strictly from chunk section/content and document context."""
    sec_probe = strip_diacritics(section_title or "").lower()
    if doc_domain == "hospital_logistics":
        probe = strip_diacritics(f"{section_title or ''} {text[:500]}").lower()
        if "samsarjana" in probe or "diet" in probe or "attendant" in probe:
            return "hospital_logistics_diet"
        if "opd" in probe or "timing" in probe or "registration" in probe or "pass" in probe:
            return "hospital_logistics_opd"
        if "dpdp" in probe or "privacy" in probe or "grievance" in probe or "rights" in probe:
            return "hospital_logistics_rights"
        return "hospital_logistics"

    if _is_bibliography_chunk(text, sec_probe):
        return "references"

    # Match explicit major section/disease/procedure headings first so incidental terms never steal domain
    for probe in (sec_probe, strip_diacritics(text[:380]).lower()):
        if not probe:
            continue
        if doc_domain == "prakriti":
            return "prakriti"
        if doc_domain == "clinical_evaluation" and not any(
            k in probe for k in ("vamana", "virechana", "vasti", "basti", "nasya", "raktamokshana", "paschatkarma", "samsarjana")
        ):
            return "clinical_evaluation"
        if doc_domain == "dermatology" and any(
            k in probe for k in ("dermatitis", "vicharchika", "dermatophytosis", "dadru", "psoriasis", "mandala", "urticaria", "sheetapitta", "vitiligo", "svitra", "kushtha", "kustha")
        ) and "raktamokshana" not in probe:
            return "dermatology"
        if doc_domain == "metabolic" and any(
            k in probe for k in ("diabetes", "madhumeha", "prameha", "dyslipidemia", "medoroga", "gout", "vatarakta", "fatty liver", "nafld", "obesity", "sthaulya", "sthoulya")
        ):
            return "metabolic"
        if any(k in probe for k in ("raktamokshana", "raktashodhana", "siravedha", "jalauka", "prachchhanna", "prachana", "alabu", "sringa", "ghati yantra")):
            return "panchakarma_raktamokshana"
        if any(k in probe for k in ("samsarjana", "paschatkarma", "pashchat karma", "peya", "vilepi")):
            return "panchakarma_samsarjana"
        if any(k in probe for k in ("vamana", "therapeutic emesis", "vamanam")):
            return "panchakarma_vamana"
        if any(k in probe for k in ("virechana", "therapeutic purgation")):
            return "panchakarma_virechana"
        if any(k in probe for k in ("vasti", "basti", "niruha", "anuvasana", "asthapana", "matra vasti", "karmavasti", "kalavasti", "yogavasti")):
            return "panchakarma_basti"
        if any(k in probe for k in ("nasya", "shirovirechana", "nasal insufflation")):
            return "panchakarma_nasya"
        if any(k in probe for k in ("purvakarma", "poorvakarma", "snehapana", "swedana", "vashpa sweda", "snehana", "abhyanga", "pachana", "pizhichil", "shirodhara")):
            return "panchakarma_purvakarma"
    if "panchakarma" in strip_diacritics(f"{sec_probe} {text[:300]}").lower() and doc_domain == "panchakarma":
        return "panchakarma_general"
    return doc_domain or "general_ayurveda"


def clean_pdf_page_text(raw_text: str) -> str:
    """Clean one PDF page: remove running headers, footers, page numbers, barcode bars, and KrutiDev noise."""
    cleaned_lines: list[str] = []
    for line in (raw_text or "").replace("\r\n", "\n").splitlines():
        s = line.strip()
        if not s:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        # Strip leading OCR page-border/icon artifacts (e.g. "■Ill...", "t (TAMAKA SHWASA) 4", "^ DIABETES")
        s = re.sub(r"^[\u25a0\u25cf■•^]+", "", s).strip()
        s = re.sub(r"^[t\^]\s+(\([A-Z\s]+\))", r"\1", s)
        s = re.sub(r"\s+[4+m*]\s*$", "", s) if re.match(r"^[A-Z\s\(\)-]{5,}\s+[4+m*]$", s) else s
        if not s or is_krutidev_or_garbled_line(s):
            continue
        is_header = False
        for pat in _RUNNING_HEADER_PATTERNS:
            if pat.match(s) and not s.lower().startswith("table "):
                is_header = True
                break
        if is_header:
            continue
        s = _strip_inline_krutidev(s)
        if not s or is_krutidev_or_garbled_line(s):
            continue
        s = s.replace("\uf0b7", "- ").replace("\uf0a7", "- ").replace("\uf0d8", "- ").replace("•", "- ")
        # Preserve ASCII bullets cleanly
        s = re.sub(r"^[♦◊]\s*", "- ", s)
        s = re.sub(r"[ \t]{2,}", " ", s).strip()
        # Strip trailing footnote superscript numbers glued to multi-char clinical terms
        s = re.sub(
            r"\b(?!to|of|in|on|at|by|or|as|no|up|for|from|day|age|min|max|hrs|sec|ml|gm|mg|kg|cm|mm)"
            r"([A-Za-z]{3,}|[A-Za-z]+\))(\d{1,2})([.,;:]?)(?=\s|$)",
            r"\1\3",
            s,
            flags=re.IGNORECASE,
        )
        if s:
            cleaned_lines.append(s)
    text = "\n".join(cleaned_lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def _detect_heading(line: str) -> tuple[str | None, bool]:
    """Return (heading_title, is_major_boundary) if line looks like a chapter, section, or table header."""
    s = line.strip()
    if not s or len(s) > 120 or s.startswith(("-", "•", "*")):
        return None, False
    # Never promote glossary rows, bibliography lines, or statistics banners as section headings
    if re.search(r"(?:publications|citations|et al\.|doi:|journal|varanasi|is defined as|refers to)\b", s, re.IGNORECASE):
        return None, False
    for pat in _MAJOR_HEADING_PATTERNS:
        m = pat.match(s)
        if m:
            title = re.sub(r"\s+", " ", m.group(1)).strip().rstrip(":")
            if (
                len(title) >= 3
                and len(title.split()) <= 14
                and not re.match(r"^(?:\d{1,2}\.\s+)?(?:if|when|the|note|some|in|this|a|an)\b", title.lower())
                and not title.endswith((".", ","))
            ):
                return title, True
    m_sub = _SUB_HEADING_PATTERN.match(s)
    if m_sub:
        return m_sub.group(1).strip().rstrip(":;"), False
    return None, False


def _detect_chapter_divider_banner(page_lines: list[str]) -> str | None:
    """Detect two/three-line chapter divider banners used in CCRAS STG PDFs."""
    non_empty = [re.sub(r"[\u0900-\u097F\s]+", " ", ln).strip() for ln in page_lines]
    non_empty = [ln for ln in non_empty if ln]
    if len(non_empty) <= 5 and any(ln.upper() == "CHAPTER" for ln in non_empty):
        cands = [
            ln for ln in non_empty
            if ln.upper() != "CHAPTER" and not ln.isdigit() and len(ln) >= 4 and re.search(r"[A-Za-z]{4,}", ln)
        ]
        if cands:
            return cands[0].title()
    return None


@dataclass
class ParsedChunk:
    chunk_index: int
    section_title: str
    content: str
    token_count: int
    keywords_text: str
    source_filename: str | None
    page_start: int | None
    page_end: int | None
    clinical_domain: str
    authority_priority: float
    chunk_metadata: dict[str, Any] = field(default_factory=dict)


def extract_pdf_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Read all pages from a PDF (without arbitrary truncation), returning substantive 1-based pages."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    pages: list[tuple[int, str]] = []
    for page_idx, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        if _is_front_matter_or_toc_page(raw, page_idx):
            continue
        cleaned = clean_pdf_page_text(raw)
        if cleaned:
            pages.append((page_idx, cleaned))
    return pages


def chunk_pages_structured(
    pages: list[tuple[int | None, str]],
    *,
    doc_title: str,
    doc_type: str = "CLINICAL_GUIDELINE",
    corpus_type: str = "CLINICAL",
    source_filename: str | None = None,
    target_words: int = 240,
    max_words: int = 330,
    overlap_words: int = 40,
) -> list[ParsedChunk]:
    """Chunk page-annotated text preserving real page numbers, chapters, sections, and contiguous tables."""
    _, auth_weight, doc_domain = infer_doc_authority_and_domain(
        title=doc_title,
        doc_type=doc_type,
        corpus_type=corpus_type,
        source_filename=source_filename,
    )

    chunks: list[ParsedChunk] = []
    current_major: str = doc_title
    current_chapter: str | None = None
    current_sub: str | None = None
    in_table_block: bool = False
    buf_lines: list[tuple[int | None, str]] = []
    buf_words: int = 0

    def _current_section() -> str:
        base = current_major
        if current_chapter and current_chapter.lower() not in current_major.lower() and current_major.lower() == doc_title.lower():
            base = current_chapter
        if current_sub and current_sub.lower() != base.lower():
            if base.lower() != doc_title.lower():
                return f"{base} > {current_sub}"
            return current_sub
        return base

    def _flush(keep_overlap: bool = False) -> None:
        nonlocal buf_lines, buf_words
        raw_text = "\n".join(ln for _, ln in buf_lines if ln).strip()
        raw_text = re.sub(r"\n{3,}", "\n\n", raw_text)
        words = raw_text.split()
        if len(words) < 18:
            if not keep_overlap:
                buf_lines = []
                buf_words = 0
            return
        sec = _current_section()
        pg_nums = [pg for pg, ln in buf_lines if pg is not None and ln]
        p_start = min(pg_nums) if pg_nums else None
        p_end = max(pg_nums) if pg_nums else None
        dom = infer_chunk_domain(raw_text, sec, doc_domain)
        eff_priority = 0.25 if dom == "references" else auth_weight
        kw_tokens = normalize_ayur_tokens(f"{sec} {raw_text}", expand_synonyms=False)
        chunks.append(
            ParsedChunk(
                chunk_index=len(chunks),
                section_title=sec[:250],
                content=raw_text,
                token_count=len(words),
                keywords_text=" ".join(dict.fromkeys(kw_tokens))[:4000],
                source_filename=source_filename,
                page_start=p_start,
                page_end=p_end,
                clinical_domain=dom,
                authority_priority=eff_priority,
                chunk_metadata={
                    "chapter": (current_chapter or current_major)[:180],
                    "major_heading": current_major[:180],
                    "sub_heading": current_sub[:120] if current_sub else None,
                    "is_table": in_table_block,
                    "page_start": p_start,
                    "page_end": p_end,
                    "source_filename": source_filename,
                    "clinical_domain": dom,
                },
            )
        )
        if keep_overlap and overlap_words > 0:
            tail: list[tuple[int | None, str]] = []
            w_acc = 0
            for pg, ln in reversed(buf_lines):
                w = len(ln.split())
                if w_acc + w > overlap_words and tail:
                    break
                tail.insert(0, (pg, ln))
                w_acc += w
            buf_lines = tail
            buf_words = w_acc
        else:
            buf_lines = []
            buf_words = 0

    for page_num, page_text in pages:
        non_empty = [ln.strip() for ln in page_text.splitlines() if ln.strip()]
        # Detect multi-line CHAPTER banner pages (STG Dermatological & STG Metabolic Disorders)
        banner_chap = _detect_chapter_divider_banner(non_empty)
        if banner_chap:
            if buf_words >= 30:
                _flush(keep_overlap=False)
            current_chapter = banner_chap
            current_major = banner_chap
            current_sub = None
            in_table_block = False
            continue

        # Skip standalone 1-3 line ALL-CAPS photo-caption-only pages
        if 1 <= len(non_empty) <= 3 and all(len(ln.split()) <= 5 and ln.upper() == ln for ln in non_empty):
            continue

        for line in page_text.splitlines():
            s = line.strip()
            if not s:
                if buf_lines and buf_lines[-1][1] != "":
                    buf_lines.append((page_num, ""))
                continue

            heading, is_major = _detect_heading(s)
            if heading:
                h_low = heading.lower()
                if h_low.startswith("table "):
                    if buf_words >= 40:
                        _flush(keep_overlap=False)
                    in_table_block = True
                    current_sub = heading
                elif is_major:
                    if in_table_block and not h_low.startswith(("management", "level", "protocol", "internal medication")):
                        in_table_block = False
                    if buf_words >= 30:
                        _flush(keep_overlap=False)
                    current_major = heading
                    if current_chapter is None or not heading[0].isdigit():
                        current_chapter = heading
                    current_sub = None
                    in_table_block = False
                else:
                    if not in_table_block and buf_words >= (30 if h_low in ("references", "bibliography") else target_words):
                        _flush(keep_overlap=False)
                    current_sub = heading
                    if in_table_block and (
                        h_low.startswith(("internal", "local", "follow", "diet", "precaution", "differential", "case definition"))
                        or h_low in ("references", "bibliography")
                    ):
                        in_table_block = False

            if (
                current_sub
                and current_sub.lower() in ("references", "bibliography")
                and not heading
                and (
                    s.startswith("- ")
                    or any(w in s.lower() for w in ("clinical diagnosis", "management", "shodhana", "panchakarma", "level 1", "case definition"))
                )
            ):
                current_sub = None

            if in_table_block and (
                s.lower().startswith(("internal medication", "- ", "general instructions", "follow up", "level "))
            ):
                _flush(keep_overlap=False)
                in_table_block = False

            w_cnt = len(s.split())
            buf_lines.append((page_num, s))
            buf_words += w_cnt

            cap = int(max_words * 1.45) if in_table_block else max_words
            if buf_words >= cap:
                _flush(keep_overlap=not in_table_block)

    if buf_words > 0:
        _flush(keep_overlap=False)

    for idx, ch in enumerate(chunks):
        ch.chunk_index = idx
    return chunks


def format_page_label(page_start: int | None, page_end: int | None) -> str | None:
    """Format honest page label strictly when real page metadata exists (never fabricated)."""
    if page_start is None:
        return None
    if page_end is not None and page_end > page_start:
        return f"pp. {page_start}-{page_end}"
    return f"p. {page_start}"
