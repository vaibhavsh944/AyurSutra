"""Automated Test Suite for Phase 1 WP1.4: Duplicate Prevention & Scoring.

PRD Section 5.3, Section 5.4, Section 11 (WP1.4), Section 12:
- Duplicate scoring table (40/20/20/10/10/10)
- Score >= 80 is strong and blocks save until decision recorded
- Score 60-79 produces moderate warning
- Database advisory lock race condition test between two counters
"""

import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from backend.app.db.session import SyncSessionLocal
from backend.app.models.patient import DuplicateDecision, Patient, PatientContact
from backend.app.services.duplicate_service import (
    acquire_phonetic_advisory_lock,
    check_duplicates,
    compute_duplicate_score,
    record_duplicate_decision,
)
from backend.app.services.name_service import build_phonetic_key
from sqlalchemy.orm import Session


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_duplicate_score_calculation(db: Session) -> None:
    """Verify points calculation according to Section 5.3 table."""
    suffix = uuid.uuid4().hex[:6]
    uhid = f"AS-261122-{suffix}-1"

    # Create existing patient in Belagavi
    p = Patient(
        uhid=uhid,
        name_original="Basavaraj Patil",
        name_latin="Basavaraj Patil",
        phonetic_key=build_phonetic_key("Basavaraj Patil"),
        father_husband_name="Mallappa Patil",
        gender="MALE",
        dob=date(1980, 1, 1),
        estimated_age_years=46,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    contact = PatientContact(
        patient_uhid=p.uhid,
        phone="+919845012345",
        whose_phone="SELF",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(contact)
    db.flush()
    db.refresh(p)

    # 1. Exact match across all signals:
    # 40 (name) + 20 (age) + 20 (village) + 10 (gender) + 10 (phone) + 10 (father) = 110 (capped at 100+)
    score, signals = compute_duplicate_score(
        candidate=p,
        name="Basavraj Patil",  # spelling variant matches phonetic key (40 pts)
        gender="MALE",  # same gender (10 pts)
        dob=date(1980, 1, 1),  # same dob (20 pts)
        age_years=46,
        phone="+919845012345",  # same phone (10 pts)
        village_name=None,
        father_husband_name="Mallappa Patil",  # same father (10 pts)
    )
    assert signals["name_match"] == 40
    assert signals["age_dob_match"] == 20
    assert signals["gender_match"] == 10
    assert signals["phone_match"] == 10
    assert signals["father_husband_match"] == 10
    assert score >= 90  # Strong match, blocks saving

    # 2. Gender mismatch penalty: -10
    score_female, signals_female = compute_duplicate_score(
        candidate=p,
        name="Basavraj Patil",
        gender="FEMALE",
        dob=None,
        age_years=70,  # age mismatch
        phone=None,
        village_name=None,
        father_husband_name=None,
    )
    assert signals_female["name_match"] == 40
    assert signals_female["gender_match"] == -10
    assert score_female == 30  # 40 - 10 = 30


def test_blocking_threshold_and_decision_storage(db: Session) -> None:
    """Verify score >= 80 blocks saving and decision is recorded with reason."""
    suffix = uuid.uuid4().hex[:6]
    cand_uhid = f"AS-261122-{suffix}-2"
    p = Patient(
        uhid=cand_uhid,
        name_original="Ramesh Kulkarni",
        name_latin="Ramesh Kulkarni",
        phonetic_key=build_phonetic_key("Ramesh Kulkarni"),
        gender="MALE",
        dob=date(1975, 6, 15),
        estimated_age_years=51,
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(p)
    db.flush()

    contact = PatientContact(
        patient_uhid=cand_uhid,
        phone="+919448011223",
        whose_phone="SELF",
        created_by="TEST",
        created_device="DEV-01",
        updated_by="TEST",
    )
    db.add(contact)
    db.flush()

    # Search for duplicate
    dups = check_duplicates(
        db=db,
        name="Ramesh Kulkarni",
        gender="MALE",
        dob=date(1975, 6, 15),
        age_years=51,
        phone="+919448011223",
    )
    assert len(dups) >= 1
    top_dup = dups[0]
    assert top_dup.score >= 80
    assert top_dup.is_blocking is True

    # Record receptionist decision: DIFFERENT_PERSON with reason
    new_uhid = f"AS-261122-{suffix}-3"
    decision = record_duplicate_decision(
        db=db,
        matched_uhid=top_dup.matched_uhid,
        score=top_dup.score,
        choice="DIFFERENT_PERSON",
        reason="father_and_son_with_same_name",
        user_id="receptionist_1",
        device_id="DEV-DESK-01",
        patient_uhid=new_uhid,
    )
    db.commit()

    # Verify decision is persisted in DB
    db.expire_all()
    saved_dec = db.query(DuplicateDecision).filter(DuplicateDecision.id == decision.id).first()
    assert saved_dec is not None
    assert saved_dec.choice == "DIFFERENT_PERSON"
    assert saved_dec.reason == "father_and_son_with_same_name"
    assert saved_dec.score >= 80


def test_two_counters_advisory_lock_race_condition() -> None:
    """Verify advisory lock prevents duplicate registration race condition across two counters.

    PRD Section 5.4 & Section 12:
    'Two counters saving the same new person at the same moment produce one record,
     or one record plus one flagged pair.'
    """
    token_suffix = uuid.uuid4().hex[:6]
    test_name = f"Mahalingappa Desai {token_suffix}"
    phonetic_key = build_phonetic_key(test_name)
    test_phone = f"+919845{uuid.uuid4().int % 1000000:06d}"

    def register_counter(counter_id: str, uhid: str) -> tuple[str, bool, int]:
        s: Session = SyncSessionLocal()
        try:
            # 1. Acquire transaction advisory lock on phonetic key
            acquire_phonetic_advisory_lock(s, phonetic_key)

            # 2. Check for duplicate while holding lock
            dups = check_duplicates(
                db=s,
                name=test_name,
                gender="MALE",
                dob=date(1970, 1, 1),
                phone=test_phone,
            )
            if dups and dups[0].score >= 80:
                # Detected duplicate
                s.rollback()
                return (counter_id, False, dups[0].score)

            # 3. Insert new patient
            p = Patient(
                uhid=uhid,
                name_original=test_name,
                name_latin=test_name,
                phonetic_key=phonetic_key,
                gender="MALE",
                dob=date(1970, 1, 1),
                estimated_age_years=56,
                created_by=counter_id,
                created_device=f"DEV-{counter_id}",
                updated_by=counter_id,
            )
            s.add(p)
            s.flush()
            c = PatientContact(
                patient_uhid=uhid,
                phone=test_phone,
                whose_phone="SELF",
                created_by=counter_id,
                created_device=f"DEV-{counter_id}",
                updated_by=counter_id,
            )
            s.add(c)
            s.commit()
            return (counter_id, True, 0)
        finally:
            s.close()

    # Run simultaneously from Counter 1 and Counter 2
    uhid_c1 = f"AS-261122-{uuid.uuid4().hex[:6]}-0"
    uhid_c2 = f"AS-261122-{uuid.uuid4().hex[:6]}-1"

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(register_counter, "C1", uhid_c1)
        f2 = executor.submit(register_counter, "C2", uhid_c2)
        res1 = f1.result()
        res2 = f2.result()

    results = [res1, res2]
    created = [r for r in results if r[1] is True]
    blocked = [r for r in results if r[1] is False]

    # Exactly one succeeded in creating, and the second was blocked by duplicate check
    assert len(created) == 1, f"Expected 1 creation, got: {results}"
    assert len(blocked) == 1, f"Expected 1 blocked, got: {results}"
    assert blocked[0][2] >= 80, f"Blocked counter did not detect >= 80 score: {blocked}"
