"""AyurSutra Duplicate Prevention and Scoring Engine.

PRD Phase 1 Section 5.3 & Section 5.4:
- Duplicate score signals (Default weights):
    - Phonetic key equal, or trigram similarity >= 0.6: 40 pts
    - Date of birth equal, or age within 2 years: 20 pts
    - Same village: 20 pts
    - Same gender: 10 pts (different gender gives -10 pts)
    - Same phone number: 10 pts
    - Father or husband name similar: 10 pts
- Score thresholds:
    - >= 80: Strong match (blocks saving until receptionist records decision)
    - 60 to 79: Moderate match (yellow non-blocking warning list)
    - < 60: Low risk
- Database advisory lock on hashtext(phonetic_key) during registration to prevent counter race conditions.
"""

import difflib
from dataclasses import dataclass
from datetime import date

from backend.app.models.patient import DuplicateDecision, Patient, PatientContact
from backend.app.services.audit import sync_log_event
from backend.app.services.name_service import build_phonetic_key, transliterate_indic_to_latin
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session


@dataclass
class DuplicateMatchResult:
    matched_uhid: str
    matched_name: str
    matched_gender: str
    matched_age: int | None
    matched_village: str | None
    matched_phone: str | None
    score: int
    signals: dict[str, int]
    is_blocking: bool  # True if score >= 80


def compute_duplicate_score(
    candidate: Patient,
    name: str,
    gender: str,
    dob: date | None,
    age_years: int | None,
    phone: str | None,
    village_name: str | None,
    father_husband_name: str | None,
) -> tuple[int, dict[str, int]]:
    """Compute score signals as defined in Section 5.3."""
    score = 0
    signals: dict[str, int] = {}

    # Signal 1: Phonetic key equal, or trigram similarity at least 0.6 (40 pts)
    cand_key = candidate.phonetic_key
    input_key = build_phonetic_key(name)
    input_latin = transliterate_indic_to_latin(name).lower()
    cand_latin = candidate.name_latin.lower()
    sim = difflib.SequenceMatcher(None, input_latin, cand_latin).ratio()

    if cand_key == input_key or sim >= 0.6:
        signals["name_match"] = 40
        score += 40
    else:
        signals["name_match"] = 0

    # Signal 2: Date of birth equal, or age within 2 years (20 pts)
    cand_age = candidate.estimated_age_years
    dob_match = False
    if dob and candidate.dob and dob == candidate.dob:
        dob_match = True
    elif age_years is not None and cand_age is not None and abs(age_years - cand_age) <= 2:
        dob_match = True

    if dob_match:
        signals["age_dob_match"] = 20
        score += 20
    else:
        signals["age_dob_match"] = 0

    # Signal 3: Same village (20 pts)
    cand_village = None
    if candidate.addresses:
        addr = candidate.addresses[0]
        cand_village = addr.free_text_village or (
            addr.village.name if hasattr(addr, "village") and addr.village else None
        )

    if (
        village_name
        and cand_village
        and village_name.strip().lower() == cand_village.strip().lower()
    ):
        signals["village_match"] = 20
        score += 20
    else:
        signals["village_match"] = 0

    # Signal 4: Same gender (+10), different gender (-10)
    if candidate.gender.upper() == gender.upper():
        signals["gender_match"] = 10
        score += 10
    else:
        signals["gender_match"] = -10
        score -= 10

    # Signal 5: Same phone number (10 pts)
    phone_matched = False
    if phone:
        digits = "".join(filter(str.isdigit, phone))[-10:]
        for c in candidate.contacts:
            c_digits = "".join(filter(str.isdigit, c.phone))[-10:]
            if digits == c_digits:
                phone_matched = True
                break

    if phone_matched:
        signals["phone_match"] = 10
        score += 10
    else:
        signals["phone_match"] = 0

    # Signal 6: Father or husband name similar (10 pts)
    fh_match = False
    if father_husband_name and candidate.father_husband_name:
        fh_sim = difflib.SequenceMatcher(
            None,
            father_husband_name.strip().lower(),
            candidate.father_husband_name.strip().lower(),
        ).ratio()
        if fh_sim >= 0.7:
            fh_match = True

    if fh_match:
        signals["father_husband_match"] = 10
        score += 10
    else:
        signals["father_husband_match"] = 0

    final_score = max(0, score)
    return final_score, signals


def check_duplicates(
    db: Session,
    name: str,
    gender: str,
    dob: date | None = None,
    age_years: int | None = None,
    phone: str | None = None,
    village_name: str | None = None,
    father_husband_name: str | None = None,
    threshold: int = 60,
) -> list[DuplicateMatchResult]:
    """Scan database for potential duplicates scoring >= threshold (default 60)."""
    input_key = build_phonetic_key(name)
    input_latin = transliterate_indic_to_latin(name).lower()

    # Pre-filter candidates by phonetic key, latin name prefix, or phone
    conditions = [
        Patient.phonetic_key == input_key,
        Patient.phonetic_key.ilike(f"%{input_key}%"),
        Patient.name_latin.ilike(f"%{input_latin[:4]}%"),
    ]

    if phone:
        digits = "".join(filter(str.isdigit, phone))[-10:]
        if len(digits) >= 10:
            conditions.append(
                Patient.uhid.in_(
                    select(PatientContact.patient_uhid).where(
                        PatientContact.phone.ilike(f"%{digits}%")
                    )
                )
            )

    stmt = (
        select(Patient)
        .where(
            Patient.voided_at.is_(None),
            Patient.status != "MERGED",
            or_(*conditions),
        )
        .limit(50)
    )
    candidates = list(db.scalars(stmt).all())

    results: list[DuplicateMatchResult] = []
    for cand in candidates:
        cand_phone = cand.contacts[0].phone if cand.contacts else None
        cand_village = None
        if cand.addresses:
            cand_village = cand.addresses[0].free_text_village or (
                cand.addresses[0].village.name
                if hasattr(cand.addresses[0], "village") and cand.addresses[0].village
                else None
            )

        score, signals = compute_duplicate_score(
            candidate=cand,
            name=name,
            gender=gender,
            dob=dob,
            age_years=age_years,
            phone=phone,
            village_name=village_name,
            father_husband_name=father_husband_name,
        )

        if score >= threshold:
            results.append(
                DuplicateMatchResult(
                    matched_uhid=cand.uhid,
                    matched_name=cand.name_original,
                    matched_gender=cand.gender,
                    matched_age=cand.estimated_age_years,
                    matched_village=cand_village,
                    matched_phone=cand_phone,
                    score=score,
                    signals=signals,
                    is_blocking=(score >= 80),
                )
            )

    results.sort(key=lambda r: r.score, reverse=True)
    return results


def acquire_phonetic_advisory_lock(db: Session, phonetic_key: str) -> None:
    """Take a transaction-level PostgreSQL advisory lock on hashtext(phonetic_key).

    PRD Section 5.4: Two counters saving the same new person at the same moment.
    The save takes a database advisory lock on the phonetic key, so the second save sees the first.
    """
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key));"), {"key": phonetic_key})


def record_duplicate_decision(
    db: Session,
    matched_uhid: str,
    score: int,
    choice: str,
    reason: str,
    user_id: str,
    device_id: str,
    patient_uhid: str | None = None,
) -> DuplicateDecision:
    """Store decision with score, matched patient, choice and reason."""
    if choice not in ("SAME_PERSON", "DIFFERENT_PERSON"):
        raise ValueError(f"Invalid choice '{choice}'. Must be 'SAME_PERSON' or 'DIFFERENT_PERSON'")

    decision = DuplicateDecision(
        patient_uhid=patient_uhid,
        matched_uhid=matched_uhid,
        score=score,
        choice=choice,
        reason=reason,
        user_id=user_id,
        device_id=device_id,
        created_by=user_id,
        created_device=device_id,
        updated_by=user_id,
    )
    db.add(decision)
    db.flush()

    sync_log_event(
        session=db,
        entity_type="duplicate_decision",
        entity_id=str(decision.id),
        action="duplicate_decision_recorded",
        user_id=user_id,
        device_id=device_id,
        new_value={
            "matched_uhid": matched_uhid,
            "patient_uhid": patient_uhid,
            "score": score,
            "choice": choice,
            "reason": reason,
        },
    )
    return decision
