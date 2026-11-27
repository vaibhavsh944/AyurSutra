"""Phase 3 Acceptance Tests: WP3.10 (Roster Publishing) & WP3.11 (Patients to Inform).

PRD Section 13 Acceptance:
- A change after publishing is marked CHANGED.
- Every change to a known session creates exactly one Patients to inform task per patient.
- Only reception sees the full phone number on that list.
- Tasks uncalled > 60 minutes turn red.
"""
from __future__ import annotations

import datetime
import uuid

from backend.app.models.depth_scheduling import PatientInformTask, RosterPublish
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.user import AppUser
from backend.app.models.scheduling import (
    Course,
    Reservation,
    Resource,
    Session as SchedSession,
    TherapistProfile,
)
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.depth_scheduler_service import (
    create_and_apply_change_set,
    get_patient_inform_tasks,
    publish_next_day_roster,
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


def _create_isolated_patient_with_contact(db: Session, prefix: str = "INF") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender="FEMALE",
        estimated_age_years=30,
        language="kn",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.flush()

    contact = PatientContact(
        patient_uhid=pat.uhid,
        phone="+919845012345",
        whose_phone="SELF",
        is_primary=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(contact)
    db.commit()
    db.refresh(pat)
    return pat


def test_roster_publish_and_change_marking(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 7:

    Publishing locks next-day snapshot.
    Subsequent changes to tomorrow mark is_changed=True.
    """
    seed_phase2_demo_data(db, "system")

    tomorrow = datetime.date.today() + datetime.timedelta(days=7000 + (uuid.uuid4().int % 2000))
    pat = _create_isolated_patient_with_contact(db, prefix="RST")

    course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        total_sittings=1,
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

    ses = SchedSession(
        session_id=generate_session_id(db, tomorrow),
        course_id=course.id,
        sitting_number=1,
        session_date=tomorrow,
        start_time=datetime.time(9, 0),
        end_time=datetime.time(9, 45),
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_changed=False,
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.commit()

    # 1. Publish next-day roster
    supervisor = db.scalars(select(AppUser).where(AppUser.role_id == "SUPERVISOR")).first()
    sup_user_id = supervisor.user_id if supervisor else "sup_floor"

    roster_res = publish_next_day_roster(
        db=db,
        roster_date=tomorrow,
        user_id=sup_user_id,
        force_incomplete_accept=True,
    )
    assert roster_res.is_locked is True
    assert roster_res.roster_date == tomorrow
    assert roster_res.total_sessions_published >= 1

    # 2. Modify tomorrow's session via change set
    cs = create_and_apply_change_set(
        db=db,
        change_type="SUPERVISOR_MOVE",
        explanation="Routine shift after roster publish",
        items_data=[
            {
                "session": ses,
                "new_date": tomorrow,
                "new_start_time": datetime.time(10, 0),
                "new_end_time": datetime.time(10, 45),
            }
        ],
        user_id=sup_user_id,
        device_id="DEV-SUP-01",
        is_demo=True,
    )

    db.refresh(ses)
    # PRD Section 7: After publishing, any change to tomorrow is marked CHANGED
    assert ses.is_changed is True


def test_patients_to_inform_phone_masking(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 8:

    Only reception sees the full phone number on the Patients to inform list.
    Other roles see masked numbers.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient_with_contact(db, prefix="MSK")
    now = datetime.datetime.now(datetime.timezone.utc)

    # Insert task with full phone number "9845012345"
    task = PatientInformTask(
        patient_uhid=pat.uhid,
        reason_type="SCHEDULE_CHANGE",
        old_time_desc="10:00",
        new_time_desc="11:00",
        explanation="Therapist shift",
        phone_number="+919845012345",
        patient_name=pat.full_name or "Patient",
        primary_language=pat.language or "kn",
        status="TO_CALL",
        due_by=now + datetime.timedelta(hours=2),
        is_demo=True,
        created_by="supervisor1",
        created_device="DEV-01",
        updated_by="supervisor1",
    )
    db.add(task)
    db.commit()

    # 1. Reception view -> Full unmasked phone number
    reception_tasks = get_patient_inform_tasks(db, user_role="RECEPTION")
    rec_item = next(t for t in reception_tasks if t.patient_uhid == pat.uhid)
    assert rec_item.phone_number == "+919845012345"

    # 2. Doctor view -> Masked phone number
    doctor_tasks = get_patient_inform_tasks(db, user_role="DOCTOR")
    doc_item = next(t for t in doctor_tasks if t.patient_uhid == pat.uhid)
    assert doc_item.phone_number == "*********2345"
    assert "9845" not in doc_item.phone_number

    # 3. Therapist view -> Masked phone number
    therapist_tasks = get_patient_inform_tasks(db, user_role="THERAPIST")
    ther_item = next(t for t in therapist_tasks if t.patient_uhid == pat.uhid)
    assert ther_item.phone_number == "*********2345"


def test_patients_to_inform_red_threshold_over_60_minutes(db: Session) -> None:
    """PRD Section 8 & Section 13:

    A task that stays To call for more than 60 minutes turns red (is_overdue_red=True).
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient_with_contact(db, prefix="RED")
    now = datetime.datetime.now(datetime.timezone.utc)

    # Create task created 90 minutes ago
    old_time = now - datetime.timedelta(minutes=90)
    task_overdue = PatientInformTask(
        patient_uhid=pat.uhid,
        reason_type="MISSED",
        old_time_desc="09:00",
        new_time_desc="Missed",
        explanation="Patient missed appointment",
        phone_number="+919845012345",
        patient_name=pat.full_name or "Patient",
        primary_language="kn",
        status="TO_CALL",
        due_by=now + datetime.timedelta(minutes=30),
        is_demo=True,
        created_by="supervisor1",
        created_device="DEV-01",
        updated_by="supervisor1",
    )
    db.add(task_overdue)
    db.commit()

    # Manually update created_at to 90 minutes ago
    task_overdue.created_at = old_time
    db.commit()

    tasks = get_patient_inform_tasks(db, user_role="RECEPTION")
    item = next(t for t in tasks if t.patient_uhid == pat.uhid)
    assert item.is_overdue_red is True
