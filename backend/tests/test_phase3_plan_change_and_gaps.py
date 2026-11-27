"""Phase 3 Acceptance Tests: WP3.4 (Missed, Gaps, Dependencies) & WP3.9 (Plan Change).

PRD Section 13 Acceptance:
- A dependent session is never scheduled before its predecessor completes.
- A missed session re-proposes later sessions within the gap rules and alerts the doctor if the maximum gap is broken.
- Plan change impact preview matches what the scheduler later does.
"""
from __future__ import annotations

import datetime
import uuid

from backend.app.models.depth_scheduling import DoctorAlert, PatientInformTask, ProcedureDependency
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import (
    Course,
    Reservation,
    Resource,
    Session as SchedSession,
    TherapistProfile,
)
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.depth_scheduler_service import (
    check_procedure_dependency_satisfied,
    confirm_plan_change,
    handle_missed_session,
    preview_plan_change,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from backend.app.services.scheduler_service import (
    _build_tsrange_str,
    _to_ist_datetime,
)
from backend.app.services.id_service import generate_uhid
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


def _create_isolated_patient(db: Session, prefix: str = "GAP") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender="MALE",
        estimated_age_years=42,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()
    db.refresh(pat)
    return pat


def test_procedure_dependency_prevents_scheduling_before_predecessor_completes(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 5.6:

    A dependent session is never scheduled before its predecessor completes.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="DEP")

    # Add dependency if not already existing: VIRECHANA requires ABHYANGA first
    existing_dep = db.scalars(
        select(ProcedureDependency).where(
            ProcedureDependency.procedure_code == "VIRECHANA",
            ProcedureDependency.predecessor_code == "ABHYANGA",
        )
    ).first()
    if not existing_dep:
        dep = ProcedureDependency(
            procedure_code="VIRECHANA",
            predecessor_code="ABHYANGA",
            min_gap_days=1,
            max_gap_days=7,
            notes="Oleation must precede therapeutic purgation",
            is_demo=True,
            created_by="doctor1",
            created_device="DEV-DOC-01",
            updated_by="doctor1",
        )
        db.add(dep)
        db.commit()

    test_date = datetime.date.today() + datetime.timedelta(days=10)

    # 1. Check dependency before ABHYANGA is completed -> FAILS
    satisfied, reason = check_procedure_dependency_satisfied(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="VIRECHANA",
        session_date=test_date,
    )
    assert satisfied is False
    assert "requires predecessor" in reason.lower()

    # 2. Complete an ABHYANGA session for this patient before test_date
    prep_course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        total_sittings=1,
        status="COMPLETED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(prep_course)
    db.flush()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    therapist = db.scalars(
        select(Resource).join(TherapistProfile, Resource.id == TherapistProfile.resource_id).where(Resource.status == "AVAILABLE")
    ).first()

    prep_session = SchedSession(
        session_id=generate_session_id(db, test_date - datetime.timedelta(days=2)),
        course_id=prep_course.id,
        sitting_number=1,
        session_date=test_date - datetime.timedelta(days=2),
        start_time=datetime.time(8, 0),
        end_time=datetime.time(8, 45),
        room_id=room.id,
        therapist_id=therapist.id,
        status="COMPLETED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(prep_session)
    db.commit()

    # 3. Check dependency again -> SUCCEEDS
    satisfied, reason = check_procedure_dependency_satisfied(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="VIRECHANA",
        session_date=test_date,
    )
    assert satisfied is True
    assert reason is None


def test_missed_session_handling_and_doctor_alert(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 5.2:

    A missed session re-proposes later sessions within gap rules and alerts the
    doctor if the maximum gap is broken.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="MSD")
    course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        total_sittings=3,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(course)
    db.flush()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    therapist = db.scalars(
        select(Resource).join(TherapistProfile, Resource.id == TherapistProfile.resource_id).where(Resource.status == "AVAILABLE")
    ).first()

    offset = 1200 + (uuid.uuid4().int % 2000)
    d1 = datetime.date.today() + datetime.timedelta(days=offset)
    # Gap of 5 days to sitting 2 (exceeds default max_gap of 3 days)
    d2 = d1 + datetime.timedelta(days=5)

    s1 = SchedSession(
        session_id=generate_session_id(db, d1),
        course_id=course.id,
        sitting_number=1,
        session_date=d1,
        start_time=datetime.time(10, 0),
        end_time=datetime.time(10, 45),
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(s1)
    db.flush()

    s2 = SchedSession(
        session_id=generate_session_id(db, d2),
        course_id=course.id,
        sitting_number=2,
        session_date=d2,
        start_time=datetime.time(10, 0),
        end_time=datetime.time(10, 45),
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(s2)
    db.flush()

    # Add reservations for s1
    st_dt = _to_ist_datetime(d1, datetime.time(10, 0))
    et_dt = _to_ist_datetime(d1, datetime.time(10, 45))
    db.add(
        Reservation(
            session_id=s1.id,
            resource_id=room.id,
            time_range=_build_tsrange_str(st_dt, et_dt),
            reservation_type="ROOM",
            is_demo=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
    )
    db.commit()

    # Mark s1 as MISSED
    result = handle_missed_session(
        db=db,
        session_id=s1.id,
        missed_reason="Patient did not show up (no call)",
        user_id="supervisor1",
        device_id="DEV-SUP-01",
    )

    assert result["status"] == "MISSED"
    assert result["course_order_affected"] is True
    assert result["doctor_alert_id"] is not None

    # Check session is MISSED and reservations freed
    db.refresh(s1)
    assert s1.status == "MISSED"
    assert s1.missed_reason == "Patient did not show up (no call)"

    active_res = db.scalars(select(Reservation).where(Reservation.session_id == s1.id)).all()
    assert len(active_res) == 0

    # Check Doctor Alert created
    alert = db.get(DoctorAlert, result["doctor_alert_id"])
    assert alert is not None
    assert alert.alert_type == "COURSE_ORDER_AFFECTED"
    assert "exceeds maximum allowed gap" in alert.message

    # Check Patient Inform Task created
    task = db.scalars(
        select(PatientInformTask).where(PatientInformTask.session_id == s1.id, PatientInformTask.reason_type == "MISSED")
    ).first()
    assert task is not None
    assert task.status == "TO_CALL"


def test_plan_change_preview_and_confirm(db: Session) -> None:
    """PRD Section 13 Acceptance & WP3.9:

    Plan change impact preview matches what the scheduler later does.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="PLN")
    course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        total_sittings=7,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(course)
    db.flush()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    therapist = db.scalars(
        select(Resource).join(TherapistProfile, Resource.id == TherapistProfile.resource_id).where(Resource.status == "AVAILABLE")
    ).first()

    offset = 1300 + (uuid.uuid4().int % 2000)
    base_d = datetime.date.today() + datetime.timedelta(days=offset)

    sessions: list[SchedSession] = []
    for i in range(1, 8):
        s_date = base_d + datetime.timedelta(days=i)
        ses = SchedSession(
            session_id=generate_session_id(db, s_date),
            course_id=course.id,
            sitting_number=i,
            session_date=s_date,
            start_time=datetime.time(9, 0),
            end_time=datetime.time(9, 45),
            room_id=room.id,
            therapist_id=therapist.id,
            status="SCHEDULED",
            is_demo=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(ses)
        db.flush()
        sessions.append(ses)

    db.commit()

    # 1. Preview shortening course to 5 sittings
    preview = preview_plan_change(
        db=db,
        course_id=course.id,
        new_total_sittings=5,
        reason_chip="EARLY_SYMPTOM_RESOLUTION",
        notes="Patient showed rapid improvement",
    )

    assert preview.old_sittings == 7
    assert preview.new_sittings == 5
    assert preview.sessions_to_remove == 2
    assert preview.sessions_to_add == 0
    assert "2 sessions cancelled" in preview.impact_explanation

    # 2. Confirm plan change
    updated_course = confirm_plan_change(
        db=db,
        course_id=course.id,
        new_total_sittings=5,
        reason_chip="EARLY_SYMPTOM_RESOLUTION",
        user_id="doctor1",
        device_id="DEV-DOC-01",
        notes="Patient showed rapid improvement",
    )

    assert updated_course.total_sittings == 5

    # Check surplus sessions (6 and 7) were CANCELLED
    db.refresh(sessions[5])
    db.refresh(sessions[6])
    assert sessions[5].status == "CANCELLED"
    assert sessions[6].status == "CANCELLED"

    # Check sittings 1 to 5 remain SCHEDULED
    for s in sessions[:5]:
        db.refresh(s)
        assert s.status == "SCHEDULED"

    # Check PatientInformTask was created
    inform_task = db.scalars(
        select(PatientInformTask).where(
            PatientInformTask.patient_uhid == pat.uhid,
            PatientInformTask.reason_type == "PLAN_CHANGE",
        )
    ).first()
    assert inform_task is not None
    assert inform_task.status == "TO_CALL"
    assert "EARLY_SYMPTOM_RESOLUTION" in inform_task.explanation
