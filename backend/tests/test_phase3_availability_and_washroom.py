"""Phase 3 Acceptance Tests: WP3.1 (Availability) & WP3.2 (Washrooms).

PRD Section 13 Acceptance:
- No session is ever placed outside a resource's availability.
- A shared washroom is never double-booked; an attached washroom blocks its room.
- Session segments (THERAPY, WASHROOM, CLEANING, BUFFER) are calculated properly.
"""
from __future__ import annotations

import datetime
import uuid

from backend.app.models.depth_scheduling import ResourceAvailability, SessionSegment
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
    calculate_session_segments,
    is_resource_available_for_window,
    mark_resource_unavailable,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from backend.app.services.scheduler_service import (
    _build_tsrange_str,
    _to_ist_datetime,
    check_session_constraints,
)
from backend.app.services.id_service import generate_uhid
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


def _create_isolated_patient(db: Session, prefix: str = "WASH") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender="MALE",
        estimated_age_years=40,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()
    db.refresh(pat)
    return pat


def test_resource_availability_one_off_block(db: Session) -> None:
    """WP3.1: Marking a resource unavailable creates a BLOCK reservation and

    calendar entry, preventing scheduling.
    """
    seed_phase2_demo_data(db, "system")

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    assert room is not None

    test_offset = 300 + (uuid.uuid4().int % 2000)
    test_date = datetime.date.today() + datetime.timedelta(days=test_offset)
    start_dt = _to_ist_datetime(test_date, datetime.time(9, 0))
    end_dt = _to_ist_datetime(test_date, datetime.time(12, 0))

    # Mark unavailable
    avail = mark_resource_unavailable(
        db=db,
        resource_id=room.id,
        start_dt=start_dt,
        end_dt=end_dt,
        reason="Scheduled painting",
        user_id="supervisor1",
        device_id="DEV-01",
    )
    assert avail.is_available is False
    assert avail.reservation_id is not None

    # Check via is_resource_available_for_window
    is_avail, reason = is_resource_available_for_window(db, room.id, start_dt, end_dt)
    assert is_avail is False
    assert "painting" in reason.lower()

    # Outside the window, it should be available
    outside_st = _to_ist_datetime(test_date, datetime.time(14, 0))
    outside_et = _to_ist_datetime(test_date, datetime.time(16, 0))
    is_avail_outside, _ = is_resource_available_for_window(db, room.id, outside_st, outside_et)
    assert is_avail_outside is True


def test_weekly_recurring_unavailability(db: Session) -> None:
    """WP3.1: Weekly recurring unavailability (e.g.

    weekly maintenance or shift breaks)
    is respected.
    """
    seed_phase2_demo_data(db, "system")

    therapist = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert therapist is not None

    # Add weekly lunch break on Wednesdays from 13:00 to 14:00
    weekly_break = ResourceAvailability(
        resource_id=therapist.id,
        recurrence_type="WEEKLY",
        day_of_week=2,  # Wednesday
        start_time=datetime.time(13, 0),
        end_time=datetime.time(14, 0),
        is_available=False,
        reason="Weekly Wednesday Staff Conference",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(weekly_break)
    db.commit()

    # Find next Wednesday
    today = datetime.date.today()
    days_ahead = (2 - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    wednesday = today + datetime.timedelta(days=days_ahead)

    st = _to_ist_datetime(wednesday, datetime.time(13, 15))
    et = _to_ist_datetime(wednesday, datetime.time(13, 45))
    is_avail, reason = is_resource_available_for_window(db, therapist.id, st, et)
    assert is_avail is False
    assert "Staff Conference" in reason


def test_session_segments_attached_washroom(db: Session) -> None:
    """WP3.2: For attached washrooms, room is held for therapy, washroom and

    cleaning.
    """
    seed_phase2_demo_data(db, "system")

    room = db.scalars(
        select(Resource).where(
            Resource.type == "ROOM",
            Resource.washroom_type == "ATTACHED",
            Resource.status == "AVAILABLE",
        )
    ).first()
    if not room:
        # If no room explicitly marked ATTACHED, set one
        room = db.scalars(select(Resource).where(Resource.type == "ROOM")).first()
        assert room is not None
        room.washroom_type = "ATTACHED"
        db.commit()

    pat = _create_isolated_patient(db, prefix="ATT")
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

    therapist = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert therapist is not None

    offset = 400 + (uuid.uuid4().int % 2000)
    test_date = datetime.date.today() + datetime.timedelta(days=offset)
    ses = SchedSession(
        session_id=generate_session_id(db, test_date),
        course_id=course.id,
        sitting_number=1,
        session_date=test_date,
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
    db.add(ses)
    db.flush()

    segments = calculate_session_segments(
        db=db,
        session_id=ses.id,
        room_id=room.id,
        procedure_code="ABHYANGA",
        start_time=datetime.time(10, 0),
        is_demo=True,
    )
    assert len(segments) == 3  # THERAPY, WASHROOM, CLEANING
    seg_types = [s.segment_type for s in segments]
    assert seg_types == ["THERAPY", "WASHROOM", "CLEANING"]

    # In attached washroom, all segments hold the room itself
    for s in segments:
        assert s.resource_id == room.id


def test_session_segments_shared_washroom_pool(db: Session) -> None:
    """WP3.2: For shared washroom rooms, WASHROOM segment holds a resource from

    the shared washroom pool.
    """
    seed_phase2_demo_data(db, "system")

    # Ensure a shared washroom resource exists
    shared_wr = db.scalars(
        select(Resource).where(Resource.type == "WASHROOM", Resource.washroom_type == "SHARED_POOL")
    ).first()
    if not shared_wr:
        shared_wr = Resource(
            code=f"WASH-{uuid.uuid4().hex[:4].upper()}",
            type="WASHROOM",
            name="Shared Washroom Pool West",
            washroom_type="SHARED_POOL",
            status="AVAILABLE",
            is_demo=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(shared_wr)
        db.flush()

    room = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")
    ).first()
    assert room is not None
    room.washroom_type = "SHARED_POOL"
    db.commit()

    therapist = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE")
    ).first()
    assert therapist is not None

    pat = _create_isolated_patient(db, prefix="SHR")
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

    offset = 500 + (uuid.uuid4().int % 2000)
    test_date = datetime.date.today() + datetime.timedelta(days=offset)
    ses = SchedSession(
        session_id=generate_session_id(db, test_date),
        course_id=course.id,
        sitting_number=1,
        session_date=test_date,
        start_time=datetime.time(11, 0),
        end_time=datetime.time(11, 45),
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

    segments = calculate_session_segments(
        db=db,
        session_id=ses.id,
        room_id=room.id,
        procedure_code="ABHYANGA",
        start_time=datetime.time(11, 0),
        is_demo=True,
    )
    assert len(segments) == 3
    wash_seg = next(s for s in segments if s.segment_type == "WASHROOM")
    assert wash_seg.resource_id == shared_wr.id
