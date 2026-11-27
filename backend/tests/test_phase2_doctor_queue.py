"""Test Suite for Doctor Queue, Call Next, and Not This Patient (WP2.2).

PRD Section 6.1:
- Queue sorts by visit type priority (EMERGENCY > PRIORITY > VIP > OPD), then token.
- Call next sets IN_CONSULTATION, records consultation start time, and shows consulting doctor.
- Other doctor calling same patient is blocked ("Being seen by Dr...").
- Not this patient reverses status to CHECKED_IN.
"""

import uuid
from datetime import UTC, date, datetime

from backend.app.models.patient import Patient
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.services.clinical_service import (
    call_patient,
    get_doctor_queue,
    reverse_call_patient,
)
from backend.app.services.id_service import generate_token, generate_uhid, generate_visit_id
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


def _create_test_patient_and_visit(
    db: Session,
    visit_type: str,
    token_num: int,
    doctor_id: str | None = None,
) -> tuple[Patient, Visit]:
    u_val = int(uuid.uuid4().hex[:6], 16) % 800000 + 100000
    uhid = f"AS-01-{u_val:06d}-1"
    p = Patient(
        uhid=uhid,
        name_original=f"Queue Patient {token_num}",
        name_latin=f"Queue Patient {token_num}",
        phonetic_key="queuepat",
        gender="MALE",
        estimated_age_years=35,
        dob_estimated=True,
        language="kn",
        status="ACTIVE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(p)
    db.commit()

    v = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=uhid,
        service_code="OPD_GENERAL",
        visit_type=visit_type,
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=token_num,
        token_series="MAIN" if visit_type != "EMERGENCY" else "EMERGENCY",
        token_colour="Green",
        token_symbol="Circle",
        status="CHECKED_IN",
        assigned_doctor_id=doctor_id,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()
    return p, v


def test_doctor_queue_priority_sorting(db: Session) -> None:
    """PRD Section 6.1: Queue sorts by Emergency > Priority > VIP > OPD, then token."""
    # Create 4 visits: OPD with token 1, VIP with token 2, Priority with token 3, Emergency with token 4
    _, v_opd = _create_test_patient_and_visit(db, "OPD", 101)
    _, v_vip = _create_test_patient_and_visit(db, "VIP", 102)
    _, v_pri = _create_test_patient_and_visit(db, "PRIORITY", 103)
    _, v_em = _create_test_patient_and_visit(db, "EMERGENCY", 104)

    queue = get_doctor_queue(db)
    visit_ids = [q.visit_id for q in queue]

    # Verify Emergency comes before Priority, Priority before VIP, VIP before OPD
    assert visit_ids.index(v_em.visit_id) < visit_ids.index(v_pri.visit_id)
    assert visit_ids.index(v_pri.visit_id) < visit_ids.index(v_vip.visit_id)
    assert visit_ids.index(v_vip.visit_id) < visit_ids.index(v_opd.visit_id)


def test_call_next_locks_patient_and_prevents_stealing(db: Session) -> None:
    """PRD Section 6.1: Call next sets IN_CONSULTATION and blocks another doctor."""
    doc1 = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc1 is not None

    doc2 = db.scalars(select(AppUser).where(AppUser.user_id == "doc_pg")).first()
    assert doc2 is not None

    _, v = _create_test_patient_and_visit(db, "OPD", 201)

    # Doctor 1 calls patient
    v_called = call_patient(db, doc1, "device_d1", visit_id=v.visit_id)
    assert v_called.status == "IN_CONSULTATION"
    assert v_called.consulting_doctor_id == doc1.user_id
    assert v_called.consultation_started_at is not None

    # Doctor 2 tries to call the same patient -> must fail
    with pytest.raises(ValueError) as exc:
        call_patient(db, doc2, "device_d2", visit_id=v.visit_id)
    assert "Being seen by Dr" in str(exc.value)


def test_reverse_call_not_this_patient(db: Session) -> None:
    """PRD Section 6.1: 'Not this patient' returns visit to CHECKED_IN."""
    doc1 = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    assert doc1 is not None

    _, v = _create_test_patient_and_visit(db, "OPD", 301)
    call_patient(db, doc1, "device_d1", visit_id=v.visit_id)

    # Reverse call
    v_reversed = reverse_call_patient(db, doc1, "device_d1", visit_id=v.visit_id)
    assert v_reversed.status == "CHECKED_IN"
    assert v_reversed.consulting_doctor_id is None
    assert v_reversed.consultation_started_at is None
