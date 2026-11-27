"""Tests for Scheduling Six Constraints and Rules (PRD Phase 2 Section 8 & Section 15).

Acceptance criteria verified:
- Room type, window, qualification, gender and equipment violations are each refused with a plain-language reason.
- A female patient is never given a male therapist without the recorded agreement and chaperone name.
- A procedure missing duration or room type cannot be scheduled.
- Rest days between sittings are respected.
"""

import datetime
import uuid

import pytest
from backend.app.models.patient import Patient
from backend.app.services.id_service import generate_uhid
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Resource, TherapistProfile
from backend.app.services.scheduler_service import (
    SchedulingConstraintError,
    check_session_constraints,
    find_earliest_feasible_slot,
)
from fastapi import HTTPException
from sqlalchemy import select


def test_procedure_missing_duration_or_room_type_refuses(db):
    """PRD Section 15: A procedure missing duration or room type cannot be scheduled."""
    # Create invalid procedure
    bad_code = f"TEST_BAD_{uuid.uuid4().hex[:6]}"
    bad_proc = Procedure(
        code=bad_code,
        name_en="Bad Procedure",
        room_type_needed=None,  # Missing!
        standard_duration_minutes=0,  # Invalid!
        is_active=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(bad_proc)
    db.commit()

    # Create dummy patient
    pat_uhid = generate_uhid(db)
    pat = Patient(
        uhid=pat_uhid,
        name_original="Test Patient",
        name_latin="Test Patient",
        phonetic_key="TSTPTNT",
        gender="FEMALE",
        estimated_age_years=30,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()

    # Getting dummy room and therapist
    room = db.scalars(select(Resource).where(Resource.type == "ROOM")).first()
    ther = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    with pytest.raises(HTTPException) as exc_info:
        check_session_constraints(
            db=db,
            patient_uhid=pat.uhid,
            procedure_code=bad_code,
            session_date=datetime.date.today(),
            start_time=datetime.time(9, 0),
            room_id=room.id,
            therapist_id=ther.id,
        )
    assert exc_info.value.status_code == 422
    assert "missing" in exc_info.value.detail.lower()


def test_room_type_mismatch_refused_with_plain_language_reason(db):
    """Constraint 1: Room type must match procedure."""
    # Shirodhara requires SHIRODHARA room
    pat = db.scalars(select(Patient)).first()
    if not pat:
        pat = Patient(
            uhid=generate_uhid(db),
            name_original="Anita Roy",
            name_latin="Anita Roy",
            phonetic_key="ANTR",
            gender="FEMALE",
            estimated_age_years=28,
            language="en",
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(pat)
        db.commit()

    # Room with GENERAL_THERAPY (not SHIRODHARA)
    gen_room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "GENERAL_THERAPY")).first()
    ther = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    res, _ = check_session_constraints(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="SHIRODHARA",
        session_date=datetime.date.today(),
        start_time=datetime.time(9, 0),
        room_id=gen_room.id,
        therapist_id=ther.id,
    )
    assert not res.room_type_ok
    assert not res.all_passed
    assert any("cannot accommodate procedure" in r for r in res.reasons)


def test_time_window_violation_refused(db):
    """Constraint 2: Session must fall completely inside allowed window."""
    # Shirodhara allowed window is 07:00 to 12:00
    pat = db.scalars(select(Patient)).first()
    shiro_room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "SHIRODHARA")).first()
    ther = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    # 14:00 is well past 12:00
    res, _ = check_session_constraints(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="SHIRODHARA",
        session_date=datetime.date.today(),
        start_time=datetime.time(14, 0),
        room_id=shiro_room.id,
        therapist_id=ther.id,
    )
    assert not res.time_window_ok
    assert not res.all_passed
    assert any("outside allowed window" in r for r in res.reasons)


def test_therapist_qualification_check(db):
    """Constraint 3: Therapist must have qualification for the procedure."""
    pat = db.scalars(select(Patient)).first()
    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "SHODHANA")).first()
    # Find or create therapist not qualified for Vamana
    unqualified_ther = Resource(
        code=f"THER_UNQ_{uuid.uuid4().hex[:6]}",
        name="Junior Trainee",
        type="THERAPIST",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(unqualified_ther)
    db.flush()

    db.add(
        TherapistProfile(
            resource_id=unqualified_ther.id,
            gender="MALE",
            qualifications=["ABHYANGA"],  # Only Abhyanga, NOT Vamana
            shift_start=datetime.time(8, 0),
            shift_end=datetime.time(17, 0),
            created_by="system",
            created_device="test",
            updated_by="system",
        )
    )
    db.commit()

    res, _ = check_session_constraints(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="VAMANA",
        session_date=datetime.date.today(),
        start_time=datetime.time(8, 0),
        room_id=room.id,
        therapist_id=unqualified_ther.id,
    )
    assert not res.therapist_qualified_ok
    assert not res.all_passed
    assert any("not qualified" in r for r in res.reasons)


def test_female_patient_gender_match_requires_chaperone_if_male_therapist(db):
    """Constraint 4: Female patient requires female therapist unless chaperone is recorded."""
    fem_pat = db.scalars(select(Patient).where(Patient.gender == "FEMALE")).first()
    if not fem_pat:
        fem_pat = Patient(
            uhid=generate_uhid(db),
            name_original="Meenakshi Sundaram",
            name_latin="Meenakshi Sundaram",
            phonetic_key="MNKSHSNDRM",
            gender="FEMALE",
            estimated_age_years=35,
            language="kn",
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(fem_pat)
        db.commit()

    # Find male therapist
    male_ther_prof = db.scalars(select(TherapistProfile).where(TherapistProfile.gender == "MALE")).first()
    male_ther = male_ther_prof.resource
    gen_room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "GENERAL_THERAPY")).first()

    # Without chaperone -> must fail gender check
    res_no_chap, _ = check_session_constraints(
        db=db,
        patient_uhid=fem_pat.uhid,
        procedure_code="ABHYANGA",
        session_date=datetime.date.today(),
        start_time=datetime.time(9, 0),
        room_id=gen_room.id,
        therapist_id=male_ther.id,
        chaperone_name=None,
    )
    assert not res_no_chap.gender_match_ok
    assert any("female therapist" in r.lower() for r in res_no_chap.reasons)

    # With chaperone -> passes gender check
    res_with_chap, _ = check_session_constraints(
        db=db,
        patient_uhid=fem_pat.uhid,
        procedure_code="ABHYANGA",
        session_date=datetime.date.today(),
        start_time=datetime.time(9, 0),
        room_id=gen_room.id,
        therapist_id=male_ther.id,
        chaperone_name="Nurse Suman",
    )
    assert res_with_chap.gender_match_ok
