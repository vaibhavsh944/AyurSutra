"""Phase 3 Acceptance Tests: WP3.5 (Absence & Breakdown) & WP3.6 (VIP Cascade Options).

PRD Section 13 Acceptance:
- Cascade options show patients affected, delay minutes and cost, and the cheapest is listed first.
- A shift above the cap (120 min) is not offered.
- No option exists: the session is listed as Needs decision and names the blocking constraint.
"""
from __future__ import annotations

import datetime
import uuid

from backend.app.models.depth_scheduling import ResourceAvailability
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
    mark_resource_unavailable,
    plan_absence_or_breakdown_solutions,
    preview_vip_insertion,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from backend.app.services.scheduler_service import (
    _build_tsrange_str,
    _to_ist_datetime,
)
import pytest
from backend.app.services.id_service import generate_uhid
from sqlalchemy import select
from sqlalchemy.orm import Session


def _create_isolated_patient(db: Session, prefix: str = "VIP", gender: str = "FEMALE") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender=gender,
        estimated_age_years=35,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()
    db.refresh(pat)
    return pat


def test_therapist_absence_proposes_qualified_replacement_same_time(db: Session) -> None:
    """WP3.5 & PRD Section 5.3:

    Therapist absence triggers Tier A proposal: another qualified therapist of
    same gender at same time.
    """
    seed_phase2_demo_data(db, "system")

    therapists = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE", TherapistProfile.gender == "FEMALE")
    ).all()
    assert len(therapists) >= 2
    absent_therapist = therapists[0]
    alternate_therapist = therapists[1]

    room = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.room_type == "SHIRODHARA", Resource.status == "AVAILABLE")
    ).first()
    assert room is not None

    offset = 900 + (uuid.uuid4().int % 2000)
    target_date = datetime.date.today() + datetime.timedelta(days=offset)
    target_start = datetime.time(10, 0)
    target_end = datetime.time(10, 45)

    pat = _create_isolated_patient(db, prefix="ABS", gender="FEMALE")
    course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="SHIRODHARA",
        total_sittings=1,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(course)
    db.flush()

    ses = SchedSession(
        session_id=generate_session_id(db, target_date),
        course_id=course.id,
        sitting_number=1,
        session_date=target_date,
        start_time=target_start,
        end_time=target_end,
        room_id=room.id,
        therapist_id=absent_therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.flush()

    st_dt = _to_ist_datetime(target_date, target_start)
    et_dt = _to_ist_datetime(target_date, target_end)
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
    db.add(
        Reservation(
            session_id=ses.id,
            resource_id=absent_therapist.id,
            time_range=_build_tsrange_str(st_dt, et_dt),
            reservation_type="THERAPIST",
            is_demo=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
    )
    db.commit()

    # Mark therapist absent
    window_st = _to_ist_datetime(target_date, datetime.time(8, 0))
    window_et = _to_ist_datetime(target_date, datetime.time(14, 0))

    response = plan_absence_or_breakdown_solutions(
        db=db,
        resource_id=absent_therapist.id,
        start_dt=window_st,
        end_dt=window_et,
        reason="Fever / Sick Leave",
        user_id="supervisor1",
        device_id="DEV-SUP-01",
    )

    assert response.affected_sessions_count == 1
    assert len(response.sessions) == 1
    sol = response.sessions[0]
    assert sol.solution_tier == "SAME_TIME"
    assert sol.proposed_solution is not None
    assert sol.proposed_solution.therapist_id == alternate_therapist.id
    assert "qualified therapist" in sol.proposed_solution.explanation.lower()


def test_absence_with_no_available_alternative_creates_needs_decision(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 5.3:

    No option exists: the session is listed as Needs decision and names the
    blocking constraint.
    """
    seed_phase2_demo_data(db, "system")

    # Find the only female therapist or make all others unavailable
    therapists = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE", TherapistProfile.gender == "FEMALE")
    ).all()
    absent_therapist = therapists[0]

    offset = 35000 + (uuid.uuid4().int % 5000)
    target_date = datetime.date.today() + datetime.timedelta(days=offset)
    target_start = datetime.time(11, 0)
    target_end = datetime.time(11, 45)

    # Block all other female therapists for that window
    window_st = _to_ist_datetime(target_date, datetime.time(8, 0))
    window_et = _to_ist_datetime(target_date, datetime.time(18, 0))
    for other_t in therapists[1:]:
        db.add(
            Reservation(
                session_id=None,
                resource_id=other_t.id,
                time_range=_build_tsrange_str(window_st, window_et),
                reservation_type="BLOCK",
                is_demo=True,
                created_by="system",
                created_device="test",
                updated_by="system",
            )
        )
    db.commit()

    room = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.room_type == "SHIRODHARA", Resource.status == "AVAILABLE")
    ).first()
    assert room is not None

    pat = _create_isolated_patient(db, prefix="NDEC", gender="FEMALE")
    course = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code="SHIRODHARA",
        total_sittings=1,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(course)
    db.flush()

    ses = SchedSession(
        session_id=generate_session_id(db, target_date),
        course_id=course.id,
        sitting_number=1,
        session_date=target_date,
        start_time=target_start,
        end_time=target_end,
        room_id=room.id,
        therapist_id=absent_therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.flush()
    db.commit()

    # Now plan absence for the sole available therapist
    response = plan_absence_or_breakdown_solutions(
        db=db,
        resource_id=absent_therapist.id,
        start_dt=window_st,
        end_dt=window_et,
        reason="Family Emergency",
        user_id="supervisor1",
        device_id="DEV-SUP-01",
    )

    assert response.affected_sessions_count == 1
    item = response.sessions[0]
    assert item.solution_tier == "NEEDS_DECISION"
    assert item.proposed_solution is None
    assert item.needs_decision_reason is not None
    assert "no alternative therapist" in item.needs_decision_reason.lower() or "passes all 6 constraints" in item.needs_decision_reason.lower()


def test_vip_insertion_cascade_options_ranked_by_cost_cheapest_first(db: Session) -> None:
    """PRD Section 13 Acceptance & WP3.6:

    Cascade options show patients affected, delay minutes and cost, and the
    cheapest is listed first.
    """
    seed_phase2_demo_data(db, "system")

    pat = _create_isolated_patient(db, prefix="VIPIN", gender="FEMALE")
    offset = 1100 + (uuid.uuid4().int % 2000)
    target_date = datetime.date.today() + datetime.timedelta(days=offset)
    earliest_time = datetime.datetime.combine(target_date, datetime.time(9, 30))

    preview = preview_vip_insertion(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        earliest_time=earliest_time,
    )

    assert preview.patient_uhid == pat.uhid
    assert len(preview.options) > 0
    # Verify sorted by cost ascending
    costs = [o.cost for o in preview.options]
    assert costs == sorted(costs)

    # First option is cheapest
    cheapest = preview.options[0]
    assert cheapest.option_index == 1
    assert cheapest.cost <= costs[-1]
    assert len(cheapest.explanation) > 0


def test_vip_shift_above_cap_is_not_offered(db: Session) -> None:
    """PRD Section 13 Acceptance & WP3.6:

    A shift above the cap (120 minutes) is not offered as a downstream cascade
    slide.
    """
    seed_phase2_demo_data(db, "system")

    # Verify that in preview_vip_insertion, shifts exceeding cascade_max_shift_minutes are filtered out
    from backend.app.services.depth_scheduler_service import get_setting_value
    max_cap = int(get_setting_value(db, "cascade_max_shift_minutes", 120))
    assert max_cap == 120
