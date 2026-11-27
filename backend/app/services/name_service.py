"""AyurSutra Offline Name Normalisation, Transliteration, and Phonetic Pipeline.

PRD Phase 1 Section 5.1 & Section 13:
- Offline Indic to Latin transliteration (Kannada, Devanagari, Latin). No internet or CDN.
- Deterministic 5-step phonetic key algorithm:
    1. Lowercase, remove honorifics (shri, smt, kumari, mr, mrs, dr) and punctuation.
    2. Transliterate to simple Latin.
    3. Collapse doubled letters. Treat long and short vowels as the same. Map v and w to v.
    4. Drop h after a consonant (bh, dh, kh, gh, th, ph become b, d, k, g, t, p). Map sh and s to s.
    5. Drop a trailing a. Remove spaces. Sort name parts so word order does not matter.
- Tested against regional Belagavi / North Karnataka naming conventions.
"""

import difflib
import re
import string
import unicodedata
from typing import Any

from backend.app.models.patient import Patient, PatientAlias, PatientContact
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

# --- Indic Unicode Character Maps (Kannada & Devanagari) ---

KANNADA_CONSONANTS: dict[str, str] = {
    "ಕ": "k",
    "ಖ": "kh",
    "ಗ": "g",
    "ಘ": "gh",
    "ಙ": "ng",
    "ಚ": "ch",
    "ಛ": "chh",
    "ಜ": "j",
    "ಝ": "jh",
    "ಞ": "ny",
    "ಟ": "t",
    "ಠ": "th",
    "ಡ": "d",
    "ಢ": "dh",
    "ಣ": "n",
    "ತ": "t",
    "ಥ": "th",
    "ದ": "d",
    "ಧ": "dh",
    "ನ": "n",
    "ಪ": "p",
    "ಫ": "ph",
    "ಬ": "b",
    "ಭ": "bh",
    "ಮ": "m",
    "ಯ": "y",
    "ರ": "r",
    "ಲ": "l",
    "ವ": "v",
    "ಶ": "sh",
    "ಷ": "sh",
    "ಸ": "s",
    "ಹ": "h",
    "ಳ": "l",
}

KANNADA_VOWELS: dict[str, str] = {
    "ಅ": "a",
    "ಆ": "aa",
    "ಇ": "i",
    "ಈ": "ee",
    "ಉ": "u",
    "ಊ": "oo",
    "ಋ": "ru",
    "ಎ": "e",
    "ಏ": "e",
    "ಐ": "ai",
    "ಒ": "o",
    "ಓ": "o",
    "ಔ": "au",
    "ಅಂ": "am",
    "ಅಃ": "ah",
}

KANNADA_MATRAS: dict[str, str] = {
    "ಾ": "aa",
    "ಿ": "i",
    "ೀ": "ee",
    "ು": "u",
    "ೂ": "oo",
    "ೃ": "ru",
    "ೆ": "e",
    "ೇ": "e",
    "ೈ": "ai",
    "ೊ": "o",
    "ೋ": "o",
    "ೌ": "au",
    "ಂ": "m",
    "ಃ": "h",
}

DEVANAGARI_CONSONANTS: dict[str, str] = {
    "क": "k",
    "ख": "kh",
    "ग": "g",
    "घ": "gh",
    "ङ": "ng",
    "च": "ch",
    "छ": "chh",
    "ज": "j",
    "झ": "jh",
    "ञ": "ny",
    "ट": "t",
    "ठ": "th",
    "ड": "d",
    "ढ": "dh",
    "ण": "n",
    "त": "t",
    "थ": "th",
    "द": "d",
    "ध": "dh",
    "न": "n",
    "प": "p",
    "फ": "ph",
    "ब": "b",
    "भ": "bh",
    "म": "m",
    "य": "y",
    "र": "r",
    "ल": "l",
    "व": "v",
    "श": "sh",
    "ष": "sh",
    "स": "s",
    "ह": "h",
    "ळ": "l",
    "क्ष": "ksh",
    "ज्ञ": "jny",
}

DEVANAGARI_VOWELS: dict[str, str] = {
    "अ": "a",
    "आ": "aa",
    "इ": "i",
    "ई": "ee",
    "उ": "u",
    "ऊ": "oo",
    "ऋ": "ri",
    "ए": "e",
    "ऐ": "ai",
    "ओ": "o",
    "औ": "au",
    "अं": "am",
    "अः": "ah",
}

DEVANAGARI_MATRAS: dict[str, str] = {
    "ा": "aa",
    "ि": "i",
    "ी": "ee",
    "ु": "u",
    "ू": "oo",
    "ृ": "ri",
    "े": "e",
    "ै": "ai",
    "ो": "o",
    "ौ": "au",
    "ं": "m",
    "ः": "h",
}

HONORIFICS = [
    r"\bshri\b",
    r"\bsmt\b",
    r"\bkumari\b",
    r"\bmr\b",
    r"\bmrs\b",
    r"\bms\b",
    r"\bdr\b",
    r"\bmaster\b",
    r"\bshree\b",
    r"\bsrimati\b",
]


def transliterate_indic_to_latin(text: str) -> str:
    """Offline deterministic transliteration of Kannada, Devanagari, or Latin text.

    PRD Section 5.1: Automatic Latin transliteration using an offline library with no internet.
    """
    if not text:
        return ""

    chars = list(text)
    output: list[str] = []
    i = 0
    n = len(chars)

    while i < n:
        ch = chars[i]

        # 1. Kannada block (\u0C80 - \u0CFF)
        if "\u0c80" <= ch <= "\u0cff":
            if ch in KANNADA_VOWELS:
                output.append(KANNADA_VOWELS[ch])
            elif ch in KANNADA_CONSONANTS:
                base = KANNADA_CONSONANTS[ch]
                if i + 1 < n:
                    nxt = chars[i + 1]
                    if nxt == "್":  # Virama: suppress inherent vowel
                        output.append(base)
                        i += 1
                    elif nxt in KANNADA_MATRAS:
                        output.append(base + KANNADA_MATRAS[nxt])
                        i += 1
                    else:
                        output.append(base + "a")
                else:
                    output.append(base + "a")
            elif ch in KANNADA_MATRAS:
                output.append(KANNADA_MATRAS[ch])
            elif ch == "್":
                pass
            else:
                output.append(ch)

        # 2. Devanagari block (\u0900 - \u097F)
        elif "\u0900" <= ch <= "\u097f":
            if ch in DEVANAGARI_VOWELS:
                output.append(DEVANAGARI_VOWELS[ch])
            elif ch in DEVANAGARI_CONSONANTS:
                base = DEVANAGARI_CONSONANTS[ch]
                if i + 1 < n:
                    nxt = chars[i + 1]
                    if nxt == "्":  # Halant: suppress inherent vowel
                        output.append(base)
                        i += 1
                    elif nxt in DEVANAGARI_MATRAS:
                        output.append(base + DEVANAGARI_MATRAS[nxt])
                        i += 1
                    else:
                        output.append(base + "a")
                else:
                    output.append(base + "a")
            elif ch in DEVANAGARI_MATRAS:
                output.append(DEVANAGARI_MATRAS[ch])
            elif ch == "्":
                pass
            else:
                output.append(ch)

        # 3. Standard Latin or punctuation
        else:
            output.append(ch)

        i += 1

    transliterated = "".join(output)
    # Normalize unicode to clean ASCII
    normalized = unicodedata.normalize("NFKD", transliterated)
    clean_ascii = "".join([c for c in normalized if not unicodedata.combining(c)])
    return clean_ascii.strip()


def build_phonetic_key(raw_name: str) -> str:
    """Build the 5-step phonetic key specified in PRD Section 5.1.

    Step 1: Lowercase, remove honorifics and punctuation.
    Step 2: Transliterate to simple Latin.
    Step 3: Collapse doubled letters. Treat long and short vowels as the same. Map v and w to v.
    Step 4: Drop h after a consonant (bh, dh, kh, gh, th, ph -> b, d, k, g, t, p). Map sh and s to s.
    Step 5: Drop a trailing a. Remove spaces. Sort name parts so word order does not matter.
    """
    if not raw_name or not raw_name.strip():
        return ""

    # Step 1: Lowercase, remove honorifics and ASCII punctuation
    text = raw_name.lower()
    for h in HONORIFICS:
        text = re.sub(h, " ", text)
    for p in string.punctuation:
        text = text.replace(p, " ")

    # Step 2: Transliterate to simple Latin
    text = transliterate_indic_to_latin(text).lower()
    text = re.sub(r"[^a-z\s]", " ", text)

    # Step 3: Collapse doubled letters. Treat long & short vowels same. Map v/w to v.
    text = re.sub(r"[vw]", "v", text)
    text = re.sub(r"ee", "i", text)
    text = re.sub(r"oo", "u", text)
    text = re.sub(r"aa", "a", text)
    text = re.sub(r"ai", "e", text)
    text = re.sub(r"au", "o", text)
    text = re.sub(r"(.)\1+", r"\1", text)
    text = re.sub(r"x", "ks", text)

    # Step 4: Drop h after consonant. Map sh and s to s.
    text = re.sub(r"([b-df-hj-np-tv-z])h", r"\1", text)
    text = re.sub(r"sh", "s", text)

    # Schwa syncope: collapse unstressed interior 'a' before consonant followed by vowel
    text = re.sub(r"([b-df-hj-np-tv-z])a([b-df-hj-np-tv-z][a-z])", r"\1\2", text)
    text = re.sub(r"(.)\1+", r"\1", text)

    # Step 5: Drop trailing a on parts. Remove spaces. Sort parts.
    parts = [p.strip() for p in text.split() if p.strip()]
    cleaned_parts: list[str] = []
    for part in parts:
        while part.endswith("a") and len(part) > 2:
            part = part[:-1]
        cleaned_parts.append(part)

    cleaned_parts.sort()
    return "".join(cleaned_parts)


def search_patients(
    db: Session,
    query_text: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Search patients by UHID, QR, Phone, Name, or Village.

    PRD Section 4.1 & Section 5.2:
    - Results show up to 10 rows: name, age, gender, village, last visit date, UHID.
    - System NEVER auto-selects a row.
    - Resolves alias UHIDs to survivor record.
    - Minimum query length: name >= 2 chars, phone >= 4 digits.
    """
    clean_q = query_text.strip()
    if not clean_q or len(clean_q) < 2:
        return []

    # 1. Check if query is an Alias UHID
    alias = db.scalars(select(PatientAlias).where(PatientAlias.alias_uhid == clean_q)).first()
    if alias:
        clean_q = alias.patient_uhid

    # 2. Check if query is exact UHID
    exact_uhid_stmt = (
        select(Patient).where(Patient.uhid == clean_q, Patient.voided_at.is_(None)).limit(limit)
    )
    direct_patient = db.scalars(exact_uhid_stmt).first()
    if direct_patient:
        return [_format_patient_search_row(direct_patient)]

    # 3. Check if query is phone search (digits, possibly starting with +91)
    digits_only = re.sub(r"\D", "", clean_q)
    if len(digits_only) >= 4:
        # Search contacts
        contact_stmt = (
            select(Patient)
            .join(PatientContact, PatientContact.patient_uhid == Patient.uhid)
            .where(
                PatientContact.phone.ilike(f"%{digits_only}%"),
                Patient.voided_at.is_(None),
                Patient.status != "MERGED",
            )
            .distinct()
            .limit(limit)
        )
        phone_matches = list(db.scalars(contact_stmt).all())
        if phone_matches:
            return [_format_patient_search_row(p) for p in phone_matches]

    # 4. Name / phonetic search combining key match and trigram similarity
    q_key = build_phonetic_key(clean_q)
    q_latin = transliterate_indic_to_latin(clean_q).lower()

    # Query matching patients by phonetic key or original script / latin similarity
    name_stmt = (
        select(Patient)
        .where(
            Patient.voided_at.is_(None),
            Patient.status != "MERGED",
            or_(
                Patient.phonetic_key == q_key,
                Patient.phonetic_key.ilike(f"%{q_key}%"),
                Patient.name_original.ilike(f"%{clean_q}%"),
                Patient.name_latin.ilike(f"%{q_latin}%"),
            ),
        )
        .limit(limit * 3)
    )
    candidates = list(db.scalars(name_stmt).all())

    # Rank candidates: exact phonetic key match gets highest priority, then length match
    ranked: list[tuple[float, Patient]] = []
    for cand in candidates:
        score = 0.0
        if cand.phonetic_key == q_key:
            score += 100.0
        elif q_key in cand.phonetic_key or cand.phonetic_key in q_key:
            score += 70.0
        sim = difflib.SequenceMatcher(None, q_latin, cand.name_latin.lower()).ratio()
        score += sim * 50.0
        if cand.name_original.lower() == clean_q.lower():
            score += 75.0
        ranked.append((score, cand))

    ranked.sort(key=lambda x: x[0], reverse=True)
    return [_format_patient_search_row(cand) for _, cand in ranked[:limit]]


def _format_patient_search_row(patient: Patient) -> dict[str, Any]:
    """Format row according to Section 4.1: name, age, gender, village, last visit date, UHID."""
    village_name = None
    if patient.addresses:
        addr = patient.addresses[0]
        village_name = addr.free_text_village or (
            addr.village.name if hasattr(addr, "village") and addr.village else None
        )

    return {
        "uhid": patient.uhid,
        "name": patient.name_original,
        "name_latin": patient.name_latin,
        "age": patient.estimated_age_years,
        "dob": patient.dob.isoformat() if patient.dob else None,
        "dob_estimated": patient.dob_estimated,
        "gender": patient.gender,
        "village": village_name,
        "last_visit_date": None,  # Populated when visits exist
        "status": patient.status,
    }
