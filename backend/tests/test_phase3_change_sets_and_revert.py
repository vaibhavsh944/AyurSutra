"""Phase 3 Acceptance Tests: WP3.3 (Change Sets, Frozen Rules & Revert Engine).

PRD Section 13 Acceptance:
- Frozen sessions are never moved by an automatic proposal.
- Every proposal includes a plain-language explanation.
- A revert restores every session exactly, and is blocked once an affected session has started.
"""
from __future__ import annotations

import datetime
import uuid

from backend.app.models.depth_scheduling import ScheduleChangeSet, ScheduleChangeSetItem
from backend.app.models.patient import Patient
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
    is_session_frozen,
    revert_schedule_change_set,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from backend.app.services.scheduler_service import (
    SchedulingConstraintError,
    _build_tsrange_str,
    _to_ist_datetime,
)
import pytest
from backend.app.services.id_service import generate_uhid
from sqlalchemy import select
from sqlalchemy.orm import Session


def _create_isolated_patient(db: Session, prefix: str = "CS") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender="FEMALE",
        estimated_age_years=32,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()
    db.refresh(pat)
    return pat


def test_frozen_sessions_rule(db: Session) -> None:
    """PRD Section 5.1 & Acceptance #5:

    Sessions in ARRIVED, IN_PROCEDURE, WASHROOM, CLEANING, HOLD or starting
    within 60m are frozen.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="FRZ")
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
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert room is not None and therapist is not None

    # 1. Session scheduled 5 days from now -> NOT frozen
    far_date = datetime.date.today() + datetime.timedelta(days=5)
    ses_far = SchedSession(
        session_id=generate_session_id(db, far_date),
        course_id=course.id,
        sitting_number=1,
        session_date=far_date,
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
    db.add(ses_far)
    db.commit()
    assert is_session_frozen(db, ses_far) is False

    # 2. Session with status IN_PROCEDURE -> frozen regardless of date
    ses_far.status = "IN_PROCEDURE"
    db.commit()
    assert is_session_frozen(db, ses_far) is True

    # 3. Session with status ARRIVED -> frozen
    ses_far.status = "ARRIVED"
    db.commit()
    assert is_session_frozen(db, ses_far) is True

    # 4. Session starting within freeze window (e.g. 30 minutes from now)
    now_ist = datetime.datetime.now(datetime.timezone.utc)
    today = datetime.date.today()
    cur_time = now_ist.time()
    ses_soon = SchedSession(
        session_id=generate_session_id(db, today),
        course_id=course.id,
        sitting_number=2,
        session_date=today,
        start_time=cur_time,
        end_time=datetime.time(min(23, cur_time.hour + 1), cur_time.minute),
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses_soon)
    db.commit()
    assert is_session_frozen(db, ses_soon, now_ist=now_ist) is True


def test_atomic_change_set_with_diff_and_explanation(db: Session) -> None:
    """WP3.3 & Acceptance:

    Create and apply change set atomically, verify diff items and explanations.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="CHG")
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
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert room is not None and therapist is not None

    offset = 45000 + (uuid.uuid4().int % 2000)
    old_date = datetime.date.today() + datetime.timedelta(days=offset)
    old_start = datetime.time(9, 0)
    old_end = datetime.time(9, 45)

    ses = SchedSession(
        session_id=generate_session_id(db, old_date),
        course_id=course.id,
        sitting_number=1,
        session_date=old_date,
        start_time=old_start,
        end_time=old_end,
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

    # Initial reservation
    st_dt = _to_ist_datetime(old_date, old_start)
    et_dt = _to_ist_datetime(old_date, old_end)
    db.add(
        Reservation(
            session_id=ses.id,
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

    # Apply change set: move by 1 hour later
    new_date = old_date
    new_start = datetime.time(10, 0)
    new_end = datetime.time(10, 45)
    explanation = f"Moved to 10:00 because Room {room.name} is available then."

    cs = create_and_apply_change_set(
        db=db,
        change_type="SUPERVISOR_MOVE",
        explanation=explanation,
        items_data=[
            {
                "session": ses,
                "new_date": new_date,
                "new_start_time": new_start,
                "new_end_time": new_end,
                "explanation": explanation,
            }
        ],
        user_id="supervisor1",
        device_id="DEV-SUP-01",
        is_demo=True,
    )

    assert cs.status == "APPLIED"
    assert cs.can_revert is True
    assert cs.explanation == explanation
    assert len(cs.items) == 1

    item = cs.items[0]
    assert item.old_date == old_date
    assert item.old_start_time == old_start
    assert item.new_start_time == new_start
    assert item.explanation == explanation

    db.refresh(ses)
    assert ses.start_time == new_start
    assert ses.is_changed is True


def test_revert_restores_every_session_exactly(db: Session) -> None:
    """PRD Section 13 Acceptance & WP3.3:

    Revert restores every session exactly, and is blocked once an affected session has started.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="REV")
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
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert room is not None and therapist is not None

    offset = 48000 + (uuid.uuid4().int % 2000)
    original_date = datetime.date.today() + datetime.timedelta(days=offset)
    original_start = datetime.time(9, 30)
    original_end = datetime.time(10, 15)

    ses = SchedSession(
        session_id=generate_session_id(db, original_date),
        course_id=course.id,
        sitting_number=1,
        session_date=original_date,
        start_time=original_start,
        end_time=original_end,
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.commit()

    # Apply move
    moved_start = datetime.time(14, 0)
    moved_end = datetime.time(14, 45)
    cs = create_and_apply_change_set(
        db=db,
        change_type="VIP_INSERTION",
        explanation="Moved to accommodate emergency VIP insertion",
        items_data=[
            {
                "session": ses,
                "new_date": original_date,
                "new_start_time": moved_start,
                "new_end_time": moved_end,
            }
        ],
        user_id="supervisor1",
        device_id="DEV-SUP-01",
        is_demo=True,
    )

    db.refresh(ses)
    assert ses.start_time == moved_start

    # Now revert the change set
    reverted_cs = revert_schedule_change_set(
        db=db,
        change_set_id=cs.change_set_id,
        revert_reason="Supervisor cancelled emergency insertion",
        user_id="supervisor1",
        device_id="DEV-SUP-01",
    )
    assert reverted_cs.status == "REVERTED"
    assert reverted_cs.can_revert is False

    # Check session was restored exactly
    db.refresh(ses)
    assert ses.session_date == original_date
    assert ses.start_time == original_start
    assert ses.end_time == original_end


def test_revert_blocked_if_session_has_started(db: Session) -> None:
    """PRD Section 13 Acceptance:

    A revert is blocked once an affected session has started (e.g. IN_PROCEDURE).
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="BLKR")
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
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert room is not None and therapist is not None

    offset = 800 + (uuid.uuid4().int % 2000)
    d = datetime.date.today() + datetime.timedelta(days=offset)
    ses = SchedSession(
        session_id=generate_session_id(db, d),
        course_id=course.id,
        sitting_number=1,
        session_date=d,
        start_time=datetime.time(8, 0),
        end_time=datetime.time(8, 45),
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.commit()

    # Move session
    cs = create_and_apply_change_set(
        db=db,
        change_type="SUPERVISOR_MOVE",
        explanation="Routine shift",
        items_data=[
            {
                "session": ses,
                "new_date": d,
                "new_start_time": datetime.time(9, 0),
                "new_end_time": datetime.time(9, 45),
            }
        ],
        user_id="supervisor1",
        device_id="DEV-SUP-01",
        is_demo=True,
    )

    # Now session begins: therapist taps Start (IN_PROCEDURE)
    ses.status = "IN_PROCEDURE"
    db.commit()

    # Attempt to revert must raise SchedulingConstraintError
    with pytest.raises(SchedulingConstraintError) as exc_info:
        revert_schedule_change_set(
            db=db,
            change_set_id=cs.change_set_id,
            revert_reason="Attempted late revert",
            user_id="supervisor1",
            device_id="DEV-SUP-01",
        )
    assert "already started" in str(exc_info.value).lower()
