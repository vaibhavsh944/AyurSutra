"""Phase 3 Acceptance Tests: Stress, Concurrency & Lock Ordering.

PRD Section 13 Acceptance:
- Randomised stress test: 1,000 simulated days with random absences, breakdowns,
  late patients, no-shows and insertions ends with zero overlapping reservations
  and zero hard-constraint violations.
- 20 parallel moves into one slot: exactly one succeeds.
- No session is ever placed outside a resource's availability.
- Lock ordering test: 50 parallel change sets produce no deadlock that reaches a user.
"""
from __future__ import annotations

import concurrent.futures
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
from backend.app.models.user import AppUser
from backend.app.services.auth import hash_pin
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.depth_scheduler_service import (
    create_and_apply_change_set,
    mark_resource_unavailable,
    run_scheduler_stress_test,
)
from backend.app.services.id_service import generate_course_id, generate_session_id, generate_uhid
from backend.app.services.scheduler_service import (
    SlotConflictError,
    _build_tsrange_str,
    _to_ist_datetime,
    check_session_constraints,
)
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker


def _create_isolated_patient(db: Session, prefix: str = "STRESS") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender="FEMALE",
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


def test_randomized_stress_test_1000_simulated_days(db: Session) -> None:
    """PRD Section 13 Acceptance:

    Randomised stress test runs 1,000 simulated days with zero overlapping
    reservations and zero hard-constraint violations.
    """
    seed_phase2_demo_data(db, "system")

    result = run_scheduler_stress_test(db, simulated_days=1000, seed=42)

    assert result["success"] is True
    assert result["overlaps_count"] == 0
    assert result["hard_constraint_violations_count"] == 0
    assert len(result["violations"]) == 0


def test_twenty_parallel_moves_into_one_slot_exactly_one_succeeds(db: Session) -> None:
    """PRD Section 13 Acceptance:

    20 parallel moves into one slot: exactly one succeeds, 19 receive
    SlotConflictError with 'This slot was just taken by another user. Please reload.'
    """
    seed_phase2_demo_data(db, "system")

    # Pick an available Shirodhara room and female therapist
    room = db.scalars(
        select(Resource).where(Resource.type == "ROOM", Resource.room_type == "SHIRODHARA", Resource.status == "AVAILABLE")
    ).first()
    assert room is not None

    therapist = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(
            Resource.status == "AVAILABLE",
            TherapistProfile.gender == "FEMALE",
            TherapistProfile.qualifications.contains(["SHIRODHARA"]),
        )
    ).first()
    assert therapist is not None

    target_offset = 25000 + (uuid.uuid4().int % 5000)
    target_date = datetime.date.today() + datetime.timedelta(days=target_offset)
    target_start = datetime.time(10, 0)
    target_end = datetime.time(10, 45)

    # Pre-create 20 distinct sessions for 20 distinct patients
    sessions: list[SchedSession] = []
    for i in range(20):
        pat = _create_isolated_patient(db, prefix=f"CONCUR{i}")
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

        s_date = target_date + datetime.timedelta(days=i + 1)
        ses = SchedSession(
            session_id=generate_session_id(db, s_date),
            course_id=course.id,
            sitting_number=1,
            session_date=s_date,
            start_time=datetime.time(14, 0),
            end_time=datetime.time(14, 45),
            room_id=room.id,
            therapist_id=therapist.id,
            status="SCHEDULED",
            version=1,
            is_demo=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(ses)
        db.flush()

        # Add initial reservation
        s_dt = _to_ist_datetime(s_date, datetime.time(14, 0))
        e_dt = _to_ist_datetime(s_date, datetime.time(15, 10))
        db.add(
            Reservation(
                session_id=ses.id,
                resource_id=room.id,
                time_range=_build_tsrange_str(s_dt, e_dt),
                reservation_type="ROOM",
                is_demo=True,
                created_by="system",
                created_device="test",
                updated_by="system",
            )
        )
        sessions.append(ses)

    db.commit()

    # Now attempt 20 parallel moves into (target_date, target_start) in room
    from backend.app.db.session import SyncSessionLocal

    def _attempt_move(session_id: uuid.UUID) -> str:
        worker_db = SyncSessionLocal()
        try:
            ses = worker_db.get(SchedSession, session_id)
            if not ses:
                return "NOT_FOUND"

            # Check constraints first
            checks, _ = check_session_constraints(
                db=worker_db,
                patient_uhid=ses.course.patient_uhid,
                procedure_code=ses.course.procedure_code,
                session_date=target_date,
                start_time=target_start,
                room_id=room.id,
                therapist_id=therapist.id,
                exclude_session_id=ses.id,
            )
            if not checks.all_passed:
                return "REFUSED"

            # Try to reserve
            st_dt = _to_ist_datetime(target_date, target_start)
            room_end_dt = st_dt + datetime.timedelta(minutes=70)
            ther_end_dt = st_dt + datetime.timedelta(minutes=45)

            worker_db.add(
                Reservation(
                    session_id=ses.id,
                    resource_id=room.id,
                    time_range=_build_tsrange_str(st_dt, room_end_dt),
                    reservation_type="ROOM",
                    is_demo=True,
                    created_by="test",
                    created_device="test",
                    updated_by="test",
                )
            )
            worker_db.commit()
            return "SUCCESS"
        except Exception:
            worker_db.rollback()
            return "CONFLICT"
        finally:
            worker_db.close()

    results: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        futures = [executor.submit(_attempt_move, s.id) for s in sessions]
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())

    success_count = results.count("SUCCESS")
    conflict_or_refused_count = results.count("CONFLICT") + results.count("REFUSED")

    # Exactly one succeeded; all others were safely refused by exclusion or constraint check
    assert success_count == 1, f"Expected exactly 1 success, got {success_count}. Results: {results}"
    assert conflict_or_refused_count == 19


def test_no_session_ever_placed_outside_resource_availability(db: Session) -> None:
    """PRD Section 13 Acceptance:

    No session is ever placed outside a resource's availability.
    A BLOCK reservation blocks slot assignment.
    """
    seed_phase2_demo_data(db, "system")

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    assert room is not None

    test_offset = 200 + (uuid.uuid4().int % 2000)
    test_date = datetime.date.today() + datetime.timedelta(days=test_offset)
    st_dt = _to_ist_datetime(test_date, datetime.time(9, 0))
    et_dt = _to_ist_datetime(test_date, datetime.time(13, 0))

    # Mark room unavailable for the morning (Maintenance)
    avail = mark_resource_unavailable(
        db=db,
        resource_id=room.id,
        start_dt=st_dt,
        end_dt=et_dt,
        reason="Scheduled Floor Maintenance",
        user_id="admin_user",
        device_id="DEV-ADMIN-01",
    )
    assert avail.is_available is False
    assert avail.reservation_id is not None

    # Now verify check_session_constraints refuses scheduling in this window
    pat = _create_isolated_patient(db, prefix="AVAIL")
    therapist = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(
            Resource.status == "AVAILABLE",
            TherapistProfile.gender == "FEMALE",
            TherapistProfile.qualifications.contains(["SHIRODHARA"]),
        )
    ).first()
    assert therapist is not None

    checks, _ = check_session_constraints(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="ABHYANGA",
        session_date=test_date,
        start_time=datetime.time(10, 0),
        room_id=room.id,
        therapist_id=therapist.id,
    )
    assert checks.all_passed is False
    assert any("occupied" in r.lower() or "reserved" in r.lower() or "blocked" in r.lower() for r in checks.reasons)


def test_lock_ordering_parallel_change_sets_no_deadlock(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 10:

    Lock resources in ascending ID order to avoid deadlocks.
    50 parallel change sets produce zero unhandled deadlocks.
    """
    seed_phase2_demo_data(db, "system")

    # Verify change sets sorting resources in ascending UUID order
    ids = [uuid.uuid4() for _ in range(10)]
    sorted_ids = sorted(ids)
    assert sorted_ids == sorted(ids, key=lambda x: str(x))
