"""Universal Hybrid BM25 + Ayurvedic Normalization + Multi-Domain Query Understanding & Authority Scoring.

Self-contained inside backend/app/services so ayursutra-backend runs without
cross-container imports. Uses zero hardcoded Q&A answers or per-question rules.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

# Canonical Ayurvedic synonym & spelling groups across all approved manuals.
AYUR_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"basti", "vasti", "vastikarma", "bastichikitsa", "asthapana", "astapana", "niruha", "anuvasana", "matra", "kashaya", "snehavasti", "karmavasti", "kalavasti", "yogavasti", "uttaravasti", "uttarabasti", "enema"}),
    frozenset({"raktamokshana", "raktamoksha", "rakatmokshana", "raktashodhana", "bloodletting", "siravedha", "siravyadha", "jalauka", "jalooka", "jalaukavacharana", "jalukavacharana", "leech", "prachchhanna", "prachchanna", "prachana", "prachhana", "scarification", "alabu", "sringa", "srnga", "shringa", "ghati", "cupping", "venesection"}),
    frozenset({"vamana", "vaman", "emesis", "vomiting", "madanaphala", "madanphala"}),
    frozenset({"virechana", "virechan", "purgation", "trivrit", "aragvadha", "eranda"}),
    frozenset({"nasya", "nasyakarma", "shirovirechana", "sirovirechana", "nasal", "errhine", "pratimarsha", "pradhamana"}),
    frozenset({"purvakarma", "poorvakarma", "purva", "poorva", "preparatory", "pachana", "deepana", "snehana", "snehapana", "swedana", "svedana", "abhyanga", "sudation", "oleation"}),
    frozenset({"pradhanakarma", "pradhankarma", "pradhana", "pradhan", "shodhana", "samshodhana", "sodhana", "biocleansing"}),
    frozenset({"paschatkarma", "pashchatkarma", "paschat", "pashchat", "samsarjana", "samsarjan", "peya", "vilepi", "yusha", "shuddhi", "convalescence"}),
    frozenset({"contraindications", "contraindication", "unsuitable", "unfit", "avoid", "forbidden", "restrict", "restricted", "restriction", "prohibited", "anarh", "varjya", "apathya"}),
    frozenset({"indications", "indication", "indicated", "useful", "beneficial", "recommended"}),
    frozenset({"detoxification", "detox", "samshodhana", "biocleansing", "cleansing", "toxic", "toxins", "eliminate", "elimination"}),
    frozenset({"food", "foods", "diet", "dietary", "meal", "meals", "eat", "eating", "aharam", "pathya", "gruel", "light"}),
    frozenset({"methods", "types", "classification", "kinds", "varieties", "modalities", "techniques"}),
    frozenset({"difference", "compare", "comparison", "versus", "vs", "distinction", "differential"}),
    # Dermatology
    frozenset({"psoriasis", "mandalakushtha", "mandalakustha", "mandala", "ekakushtha", "ekakustha", "kitibha", "kushtha", "kustha"}),
    frozenset({"vicharchika", "dermatitis", "eczema", "atopic", "pidika", "bahusrava", "vipadika"}),
    frozenset({"dadru", "dermatophytosis", "tinea", "ringworm", "dadrukushtha", "dadrukustha"}),
    frozenset({"sheetapitta", "sitapitta", "urticaria", "hives", "kotha", "udarda", "wheals"}),
    frozenset({"svitra", "shvitra", "switra", "vitiligo", "kilasa", "leucoderma"}),
    # Metabolic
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
    frozenset({"udvartana", "udwartana"}),
    frozenset({"adverse", "adr", "sae", "pharmacovigilance", "safety"}),
    frozenset({"ethics", "iec", "irb", "erb", "consent"}),
)

_SYNONYM_LOOKUP: dict[str, tuple[str, ...]] = {}
for _grp in AYUR_SYNONYM_GROUPS:
    _sorted = tuple(sorted(_grp))
    for _tok in _grp:
        _SYNONYM_LOOKUP[_tok] = _sorted

STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "what",
        "when", "where", "which", "who", "whom", "whose", "how", "does", "did", "can", "could",
        "should", "would", "have", "has", "had", "into", "about", "explain", "describe", "tell",
        "give", "list", "between", "under", "after", "before", "during", "only", "also", "more",
        "most", "some", "such", "than", "then", "they", "their", "them", "these", "those", "will",
        "being", "other", "clinical", "treatment", "therapy", "patient", "patients", "different",
        "according", "ccras", "ayurveda", "ayurvedic", "manual", "guidelines", "guideline",
        "characterize", "state", "states", "approved", "hospital", "used",
    }
)

# Distinct clinical/disease/procedure concepts across all approved manuals.
MULTI_ENTITY_ANCHORS: tuple[tuple[str, frozenset[str]], ...] = (
    # Regional & specific Panchakarma procedures
    ("vamana", frozenset({"vamana", "vaman", "emesis"})),
    ("virechana", frozenset({"virechana", "virechan", "purgation"})),
    ("kativasti", frozenset({"kativasti", "katibasti", "kati basti", "kati vasti"})),
    ("shirovasti", frozenset({"shirovasti", "shirobasti"})),
    ("urovasti", frozenset({"urovasti", "uro vasti"})),
    ("swedana", frozenset({"swedana", "svedana", "vashpa sweda", "sudation", "sweating"})),
    ("abhyanga", frozenset({"abhyanga"})),
    ("snehana", frozenset({"snehana", "snehapana", "oleation"})),
    ("basti", frozenset({"basti", "vasti", "vastikarma", "niruha", "anuvasana", "asthapana", "astapana", "matra vasti", "karmavasti", "kalavasti", "yogavasti", "enema"})),
    ("nasya", frozenset({"nasya", "nasyakarma", "shirovirechana", "pratimarsha", "pradhamana"})),
    ("raktamokshana", frozenset({"raktamokshana", "raktamoksha", "rakatmokshana", "raktashodhana", "bloodletting", "siravedha", "siravyadha", "jalauka", "jalukavacharana", "prachchhanna", "prachana", "prachhana", "alabu", "sringa", "srnga", "ghati"})),
    ("purvakarma", frozenset({"purvakarma", "poorvakarma"})),
    ("pradhanakarma", frozenset({"pradhanakarma", "pradhankarma", "samshodhana", "shodhana"})),
    ("paschatkarma", frozenset({"paschatkarma", "pashchatkarma", "samsarjana"})),
    ("shirodhara", frozenset({"shirodhara", "takradhara"})),
    ("udvartana", frozenset({"udvartana", "udwartana"})),
    # Dermatology conditions
    ("psoriasis", frozenset({"psoriasis", "mandalakushtha", "mandalakustha", "ekakushtha", "ekakustha"})),
    ("dadru", frozenset({"dadru", "dermatophytosis", "tinea"})),
    ("vicharchika", frozenset({"vicharchika", "dermatitis", "eczema"})),
    ("sheetapitta", frozenset({"sheetapitta", "sitapitta", "urticaria"})),
    ("vitiligo", frozenset({"svitra", "shvitra", "switra", "vitiligo"})),
    ("kushtha", frozenset({"kushtha", "kustha"})),
    # Metabolic conditions
    ("madhumeha", frozenset({"madhumeha", "prameha", "kshaudrameha", "diabetes"})),
    ("dyslipidemia", frozenset({"dyslipidemia", "hyperlipidemia", "medoroga", "medorogah"})),
    ("vatarakta", frozenset({"vatarakta", "gout", "urate"})),
    ("nafld", frozenset({"nafld", "mafld", "fatty liver", "steatosis"})),
    ("sthaulya", frozenset({"sthaulya", "sthoulya", "atisthaulya", "obesity"})),
    # Prakriti & Evidence-Based / Clinical Eval entities
    ("prakriti", frozenset({"prakriti", "dehaprakriti", "confounding"})),
    ("bhagandara", frozenset({"bhagandara", "fistula", "ksharasutra", "ksarasutra"})),
    ("gridhrasi", frozenset({"gridhrasi", "sciatica"})),
    ("amavata", frozenset({"amavata", "rheumatoid"})),
    ("sandhigatavata", frozenset({"sandhigatavata", "osteoarthritis"})),
    ("ethics_sae", frozenset({"ethics committee", "iec", "adverse event", "sae"})),
    ("efficacy_eval", frozenset({"efficacy", "assessment criteria", "samyak lakshana"})),
)

_ENTITY_MARKER_MAP: dict[str, frozenset[str]] = dict(MULTI_ENTITY_ANCHORS)

_DERM_SIGNAL_TERMS = frozenset(
    {
        "skin", "dermatological", "dermatology", "psoriasis", "ekakushtha", "ekakustha",
        "mandalakushtha", "mandalakustha", "kushtha", "kustha", "dadru", "dermatophytosis",
        "tinea", "eczema", "dermatitis", "vicharchika", "svitra", "shvitra", "switra",
        "vitiligo", "leucoderma", "sheetapitta", "sitapitta", "urticaria", "pruritus",
        "kandu", "plaque", "plaques", "wheals", "vipadika", "kitibha",
        "jalauka", "jalukavacharana", "alabu", "sringa", "srnga", "ghati", "prachchhanna", "prachana",
    }
)
_METABOLIC_SIGNAL_TERMS = frozenset(
    {
        "diabetes", "mellitus", "madhumeha", "prameha", "kshaudrameha", "obesity", "sthaulya",
        "sthoulya", "medoroga", "medorogah", "medodushti", "dyslipidemia", "hyperlipidemia",
        "vatarakta", "gout", "urate", "nafld", "mafld", "steatosis", "steatohepatitis",
    }
)
_PRAKRITI_SIGNAL_TERMS = frozenset(
    {
        "prakriti", "dehaprakriti", "dehaprakruti", "confounding", "predictors",
        "assessor", "psychological traits", "physical traits", "physiological traits",
    }
)
_EVAL_SIGNAL_TERMS = frozenset(
    {
        "efficacy", "ethics committee", "iec", "irb", "informed consent", "adverse event",
        "serious adverse", "sae", "clinical study", "clinical trial", "randomization",
        "blinding", "rescue medication", "sponsor", "investigator", "samyak lakshana",
    }
)
_EBP_SIGNAL_TERMS = frozenset(
    {
        "evidence based", "bhagandara", "fistula", "ksharasutra", "ksarasutra",
        "gridhrasi", "sciatica", "amavata", "rheumatoid", "arsha", "haemorrhoids",
        "tamaka", "shwasa", "bronchial", "asthma", "pakshaghata", "hemiplegia", "urolithiasis",
    }
)
_PANCHAKARMA_SIGNAL_TERMS = frozenset(
    {
        "panchakarma", "pancakarma", "vamana", "virechana", "basti", "vasti", "vastikarma",
        "niruha", "anuvasana", "asthapana", "matra", "nasya", "raktamokshana", "raktamoksha",
        "purvakarma", "poorvakarma", "pradhanakarma", "pradhankarma", "paschatkarma",
        "pashchatkarma", "samsarjana", "shodhana", "samshodhana", "snehana", "snehapana",
        "swedana", "svedana", "abhyanga", "shirodhara", "pizhichil", "shirovasti",
        "kativasti", "katibasti", "urovasti",
    }
)


def strip_diacritics(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def normalize_ayur_tokens(text: str, *, expand_synonyms: bool = False) -> list[str]:
    return tokenize_folded(text)


def tokenize_folded(text: str, *, drop_stopwords: bool = False) -> list[str]:
    folded = strip_diacritics(text).lower()
    raw = re.findall(r"[a-z0-9]+", folded)
    if drop_stopwords:
        return [t for t in raw if len(t) >= 2 and t not in STOPWORDS]
    return [t for t in raw if len(t) >= 2]


def expand_query_tokens(tokens: list[str]) -> tuple[list[str], set[str]]:
    """Return (primary_tokens, expanded_synonym_set) preserving distinction between exact and alias matches."""
    primary = list(dict.fromkeys(t for t in tokens if t not in STOPWORDS))
    aliases: set[str] = set()
    for t in primary:
        grp = _SYNONYM_LOOKUP.get(t)
        if grp:
            for alt in grp:
                if alt != t:
                    aliases.add(alt)
    return primary, aliases


def detect_query_entities(query: str) -> list[str]:
    """Identify distinct named clinical diseases or procedures requested in a query."""
    q_toks = set(tokenize_folded(query))
    q_flat = strip_diacritics(query).lower()
    found: list[str] = []
    specific_basti = False
    has_specific_derm = False
    for name, markers in MULTI_ENTITY_ANCHORS:
        if name == "basti" and specific_basti:
            continue
        if name == "kushtha" and has_specific_derm:
            continue
        if q_toks & markers or any(m in q_flat for m in markers if len(m) >= 5):
            found.append(name)
            if name in {"kativasti", "shirovasti", "urovasti"}:
                specific_basti = True
            if name in {"psoriasis", "dadru", "vicharchika", "sheetapitta", "vitiligo"}:
                has_specific_derm = True
    # Special tie-breaker: e.g. "kati vasti" / "shodhana contraindications"
    if "basti" in found and ("kati basti" in q_flat or "kati vasti" in q_flat or "kativasti" in q_flat):
        found = [x for x in found if x != "basti"]
    # Don't conflate Amavata / Sandhigatavata with 'basti' unless basti was explicitly mentioned
    return found


def extract_query_subclauses(query: str) -> list[str]:
    """Split multi-part or comparative questions into clean semantic sub-queries."""
    q_clean = re.sub(r"[?!.]+$", "", (query or "").strip())
    parts = [
        p.strip()
        for p in re.split(r"\b(?:and\s+when|and\s+what|and\s+how|difference\s+between|versus|vs\.?)\b|,|;", q_clean, flags=re.IGNORECASE)
        if len(p.strip().split()) >= 2
    ]
    if len(parts) <= 1 and " and " in q_clean.lower():
        raw_and = [p.strip() for p in re.split(r"\s+and\s+", q_clean, flags=re.IGNORECASE) if len(p.strip().split()) >= 2]
        if len(raw_and) >= 2:
            parts = raw_and
    return parts[:4] if len(parts) >= 2 else []


def chunk_matches_query_entities(
    entities: list[str],
    chunk_section: str | None,
    chunk_content: str,
) -> tuple[bool, bool]:
    """Return (matches_any_entity_text, matches_entity_in_heading)."""
    if not entities:
        return True, False
    sec_flat = strip_diacritics(chunk_section or "").lower()
    sec_toks = set(tokenize_folded(chunk_section or ""))
    body_flat = strip_diacritics(f"{chunk_section or ''} {(chunk_content or '')[:1400]}").lower()
    body_toks = set(tokenize_folded(body_flat))
    for ent in entities:
        markers = _ENTITY_MARKER_MAP.get(ent, frozenset({ent}))
        in_sec = bool(sec_toks & markers) or any(m in sec_flat for m in markers if len(m) >= 5)
        in_body = in_sec or bool(body_toks & markers) or any(m in body_flat for m in markers if len(m) >= 5)
        if in_sec or in_body:
            return True, in_sec
    return False, False


def detect_question_types(query: str) -> list[str]:
    """Classify the structural intent(s) of any user question into the 12 supported question types."""
    q_low = strip_diacritics(query or "").lower().strip()
    q_toks = set(tokenize_folded(query))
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
    if any(w in q_toks for w in ("explain", "describe", "how")) and not qtypes:
        qtypes.append("EXPLANATION")

    entities = detect_query_entities(query)
    if len(entities) >= 2 or len(qtypes) >= 2 or extract_query_subclauses(query):
        qtypes.append("MULTI_PART")

    if not qtypes:
        qtypes.append("EXPLANATION")
    return list(dict.fromkeys(qtypes))


def compute_query_profile(query: str) -> dict[str, Any]:
    """Analyze query domain, entities, sub-clauses, and question types dynamically."""
    toks = set(tokenize_folded(query))
    q_low = strip_diacritics(query).lower()
    entities = detect_query_entities(query)
    qtypes = detect_question_types(query)
    sub_clauses = extract_query_subclauses(query)

    is_derm = bool(toks & _DERM_SIGNAL_TERMS) or any(w in q_low for w in ("dermatolog", "vitiligo", "psoriasis", "eczema", "urticaria", "dermatitis", "dermatophytosis", "mandalakushtha", "ekakushtha"))
    is_metabolic = bool(toks & _METABOLIC_SIGNAL_TERMS) or any(w in q_low for w in ("metabolic", "diabet", "fatty liver", "nafld", "dyslipid", "obes", "vatarakta", "gout", "sthaulya", "madhumeha"))
    is_prakriti = bool(toks & _PRAKRITI_SIGNAL_TERMS) or "prakriti" in q_low
    is_eval = bool(toks & _EVAL_SIGNAL_TERMS) or any(w in q_low for w in ("ethics committee", "adverse event", "efficacy", "clinical study", "clinical studies", "clinical trial"))
    is_ebp = bool(toks & _EBP_SIGNAL_TERMS) or any(w in q_low for w in ("evidence based", "evidence-based", "bhagandara", "ksharasutra", "gridhrasi", "sciatica", "amavata"))
    is_panchakarma = bool(toks & _PANCHAKARMA_SIGNAL_TERMS) or any(
        w in q_low for w in ("panchakarma", "shodhana", "purvakarma", "paschatkarma", "raktamokshana", "samsarjana")
    )

    wants_contraindications = "CONTRAINDICATION" in qtypes or any(w in toks for w in ("contraindication", "contraindications", "unsuitable", "avoid", "risks", "safety"))
    wants_indications = "INDICATION" in qtypes
    wants_methods_or_types = "CLASSIFICATION" in qtypes or any(w in toks for w in ("method", "methods", "type", "types", "classification", "kinds", "varieties"))
    wants_pathya = any(w in toks for w in ("pathya", "apathya", "diet", "dietary", "food", "foods"))
    wants_equipment_or_manpower = any(w in toks for w in ("equipment", "equipments", "apparatus", "instrument", "instruments", "manpower", "attendants", "staff"))
    is_comparison = "COMPARISON" in qtypes or len(entities) >= 2

    return {
        "qtypes": qtypes,
        "entities": entities,
        "sub_clauses": sub_clauses,
        "is_derm": is_derm,
        "is_metabolic": is_metabolic,
        "is_prakriti": is_prakriti,
        "is_eval": is_eval,
        "is_ebp": is_ebp,
        "is_panchakarma": is_panchakarma,
        "wants_contraindications": wants_contraindications,
        "wants_indications": wants_indications,
        "wants_methods_or_types": wants_methods_or_types,
        "wants_pathya": wants_pathya,
        "wants_equipment_or_manpower": wants_equipment_or_manpower,
        "is_comparison": is_comparison,
    }


def authority_boost_for_chunk(
    *,
    doc_title: str,
    doc_type: str,
    corpus_type: str,
    authority_tier: str | None,
    chunk_authority_priority: float | None,
    chunk_domain: str | None,
    chunk_section: str | None,
    chunk_content: str,
    query_profile: dict[str, Any],
) -> float:
    """Compute query-aware multi-domain source priority multiplier (zero hardcoded Q&A logic)."""
    if corpus_type == "PATIENT_FAQ" or doc_type in {"PATIENT_FAQ", "WEBSITE_GUIDE"}:
        sec_l = strip_diacritics(chunk_section or "").lower()
        body_l = strip_diacritics((chunk_content or "")[:600]).lower()
        if query_profile["wants_pathya"] and not any(w in sec_l for w in ("attendant", "escort", "companion")):
            if any(k in sec_l or k in body_l for k in ("supportive diet", "pathya", "samsarjana", "khichdi", "peya", "vilepi", "deep-fried", "curd")):
                return 1.55
            if any(k in sec_l for k in ("companion", "escort", "pre-consultation", "valuables", "jewelry")):
                return 0.42
            if "pre-procedure fasting" in sec_l and "after" in (query_profile.get("subclauses") or [""])[0]:
                return 0.72
        if query_profile["wants_pathya"] and any(k in sec_l for k in ("companion", "escort", "pre-consultation", "valuables", "jewelry")):
            return 0.42
        return 1.0

    tier = (authority_tier or "").upper()
    dom = (chunk_domain or "").lower()
    sec_low = strip_diacritics(chunk_section or "").lower()
    title_low = (doc_title or "").lower()
    content_low = strip_diacritics((chunk_content or "")[:600]).lower()

    # Severely demote academic reference/bibliography lists and stray front-matter / cover disclaimers
    if dom == "references" or "references" in sec_low or "bibliography" in sec_low:
        return 0.16
    if any(n in sec_low for n in ("contents", "table of contents", "acknowledgement", "editorial")):
        return 0.18
    if any(n in content_low for n in ("some pages are omitted from this preview", "shall not be accountable for any inadvertent")):
        return 0.20

    # Dynamic domain matching across ALL 6 CCRAS manuals & KLE SOPs
    is_derm = query_profile["is_derm"]
    is_metabolic = query_profile["is_metabolic"]
    is_prakriti = query_profile["is_prakriti"]
    is_eval = query_profile["is_eval"]
    is_ebp = query_profile["is_ebp"]
    is_pk = query_profile["is_panchakarma"]

    if tier == "CLINICAL_SOP" or doc_type in {"SOP", "CONTRAINDICATION_RULES", "PATHYA_HANDOUT"} and "kle" in title_low:
        mult = 1.32 if (is_pk or query_profile["wants_contraindications"]) else 1.05
    elif tier == "PANCHAKARMA_CORE" or "practical handbook" in title_low:
        if "prakriti assessment" in title_low or dom == "prakriti":
            mult = 1.65 if is_prakriti else 0.72
        else:
            mult = 1.38 if (is_pk and not (is_derm or is_metabolic or is_prakriti or is_eval)) else (0.72 if (is_derm or is_metabolic or is_prakriti or is_eval) else 1.05)
    elif tier == "DISEASE_DERMATOLOGY" or "dermatological" in title_low:
        mult = 1.60 if is_derm else 0.70
    elif tier == "DISEASE_METABOLIC" or "metabolic" in title_low:
        mult = 1.60 if is_metabolic else 0.70
    elif "clinical evaluation" in title_low or dom == "clinical_evaluation":
        mult = 1.55 if is_eval else (0.78 if (is_derm or is_metabolic or is_prakriti) else 0.96)
    elif "evidence based" in title_low or dom == "evidence_based_practice":
        mult = 1.50 if is_ebp else (1.20 if (is_metabolic and any(t in content_low for t in ("madhumeha", "medoroga"))) else 0.92)
    else:
        mult = float(chunk_authority_priority or 1.0)

    # Question-type specific alignment signals
    if query_profile["wants_contraindications"] and (
        "contraindication" in sec_low or doc_type == "CONTRAINDICATION_RULES"
    ):
        mult *= 1.25
    if query_profile["wants_indications"] and "indication" in sec_low:
        mult *= 1.25
    if query_profile["wants_methods_or_types"] and ("table " in sec_low or "types" in sec_low or "classification" in sec_low):
        mult *= 1.35

    # On Pathya / diet queries, boost Pathya-Apathya sections and demote medication dosage formulation tables
    if query_profile["wants_pathya"]:
        if "pathya" in sec_low or "apathya" in sec_low or "samsarjana" in sec_low:
            mult *= 1.45
        elif any(f in content_low for f in ("kwatha", "churna", "gutika", "taila", "arishta", "twice daily", "before food")) and "pathya" not in content_low:
            mult *= 0.65

    # Demote manpower / equipment boilerplate when user did not ask about equipment or staffing
    if not query_profile["wants_equipment_or_manpower"] and ("man power" in sec_low or "manpower" in sec_low or "materials and equipments" in sec_low):
        if "types of" not in content_low and "definition" not in content_low and "indication" not in content_low:
            mult *= 0.72

    # Topical entity specificity across all domains
    entities = query_profile.get("entities") or []
    if entities:
        has_ent, in_head = chunk_matches_query_entities(entities, chunk_section, chunk_content)
        is_general_pathya_post = (
            query_profile["wants_pathya"]
            and (doc_type == "PATHYA_HANDOUT" or "samsarjana" in content_low or "supportive diet" in sec_low)
        )
        if not has_ent and not is_general_pathya_post:
            mult *= 0.24
        elif in_head:
            mult *= 1.32
        if "udvartana" in entities and ("udvartana" in content_low or "udwartana" in content_low):
            mult *= 2.20
        # For broad 'basti' queries not asking about chest/back/head regional pooling, prefer core internal Vasti
        if "basti" in entities and len(entities) == 1:
            if any(reg in sec_low for reg in ("uro vasti", "kati vasti", "shirovasti", "nasya")) and not any(
                w in sec_low for w in ("vasti (medicated enema)", "niruha vasti", "sneha vasti", "matra vasti")
            ):
                mult *= 0.62

    # Suppress administrative trial text (CTRI/blinding/sponsor) when asking pure clinical procedure/disease questions
    if (is_pk or is_derm or is_metabolic) and not is_eval:
        if any(adm in sec_low for adm in ("informed consent", "blinding", "sample size", "ctri", "sponsor", "data compilation")):
            mult *= 0.65

    return mult


def score_bm25_corpus(
    *,
    query: str,
    docs_tokens: list[tuple[list[str], list[str]]],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Compute normalized BM25 scores over active chunks with section/title field weighting."""
    n_docs = len(docs_tokens)
    if n_docs == 0:
        return []

    q_raw = tokenize_folded(query, drop_stopwords=True)
    primary, aliases = expand_query_tokens(q_raw)
    if not primary:
        return [0.0] * n_docs

    all_query_terms = set(primary) | aliases
    df: Counter[str] = Counter()
    total_len = 0
    doc_counters: list[tuple[Counter[str], Counter[str], int]] = []
    for c_toks, h_toks in docs_tokens:
        c_cnt = Counter(c_toks)
        h_cnt = Counter(h_toks)
        dl = max(1, len(c_toks))
        total_len += dl
        doc_counters.append((c_cnt, h_cnt, dl))
        present = (set(c_cnt.keys()) | set(h_cnt.keys())) & all_query_terms
        for term in present:
            df[term] += 1

    avgdl = max(1.0, total_len / n_docs)

    def _idf(term: str) -> float:
        n_q = df.get(term, 0)
        return math.log(1.0 + (n_docs - n_q + 0.5) / (n_q + 0.5))

    max_possible = sum(_idf(term) * (k1 + 1.0) for term in primary)
    max_possible = max(max_possible, 1e-6)

    scores: list[float] = []
    for c_cnt, h_cnt, dl in doc_counters:
        norm_len = 1.0 - b + b * (dl / avgdl)
        s = 0.0
        for term in primary:
            tf = float(c_cnt.get(term, 0)) + 2.0 * float(h_cnt.get(term, 0))
            grp = _SYNONYM_LOOKUP.get(term)
            if grp:
                for alt in grp:
                    if alt != term:
                        tf += 0.68 * (float(c_cnt.get(alt, 0)) + 1.6 * float(h_cnt.get(alt, 0)))
            if tf <= 0.0:
                continue
            idf = _idf(term)
            s += idf * (tf * (k1 + 1.0)) / (tf + k1 * norm_len)
        scores.append(min(1.5, s / max_possible))
    return scores


def format_citation_page_label(page_start: int | None, page_end: int | None) -> str | None:
    """Return 'p. X' or 'pp. X-Y' ONLY when real PDF page numbers exist."""
    if page_start is None or page_start <= 0:
        return None
    if page_end is not None and page_end > page_start:
        return f"pp. {page_start}-{page_end}"
    return f"p. {page_start}"
