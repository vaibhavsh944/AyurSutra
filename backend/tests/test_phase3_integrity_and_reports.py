"""Phase 3 Acceptance Tests: WP3.12 (Integrity Check & Reports).

PRD Section 13 Acceptance:
- Removing a therapist's qualification flags their future sessions and moves none.
- The integrity check detects a deliberately injected overlap (owner role) and repairs nothing.
- A procedure without duration cannot be scheduled and is listed.
- Utilisation and duration reports produce valid metrics.
"""
from __future__ import annotations

import datetime
import uuid

from backend.app.models.depth_scheduling import IntegrityCheckLog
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
from backend.app.services.demo_service import seed_phase2_demo_data
from backend.app.services.depth_scheduler_service import (
    generate_duration_report,
    generate_utilisation_report,
    run_schedule_integrity_check,
)
from backend.app.services.id_service import generate_course_id, generate_session_id
from backend.app.services.scheduler_service import (
    SchedulingConstraintError,
    _build_tsrange_str,
    _to_ist_datetime,
    check_session_constraints,
)
from backend.app.services.id_service import generate_uhid
import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session


def _create_isolated_patient(db: Session, prefix: str = "INT") -> Patient:
    pat = Patient(
        uhid=generate_uhid(db),
        name_original=f"Patient {prefix}",
        name_latin=f"Patient {prefix}",
        phonetic_key="PTNT",
        gender="FEMALE",
        estimated_age_years=28,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()
    db.refresh(pat)
    return pat


def test_removing_therapist_qualification_flags_future_sessions_moves_none(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 9:

    Removing a therapist's qualification flags their future sessions in Attention
    needed and moves none.
    """
    seed_phase2_demo_data(db, "system")

    # Pick a therapist who currently has SHIRODHARA
    therapist = db.scalars(
        select(Resource)
        .join(TherapistProfile, Resource.id == TherapistProfile.resource_id)
        .where(Resource.status == "AVAILABLE", TherapistProfile.gender == "FEMALE")
    ).first()
    assert therapist is not None

    profile = db.scalars(select(TherapistProfile).where(TherapistProfile.resource_id == therapist.id)).first()
    assert profile is not None
    profile.qualifications = ["ABHYANGA", "SHIRODHARA"]
    db.commit()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "SHIRODHARA")).first()
    assert room is not None

    offset = 1400 + (uuid.uuid4().int % 2000)
    future_date = datetime.date.today() + datetime.timedelta(days=offset)
    pat = _create_isolated_patient(db, prefix="QLF")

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
        session_id=generate_session_id(db, future_date),
        course_id=course.id,
        sitting_number=1,
        session_date=future_date,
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
    db.commit()

    # Admin removes SHIRODHARA from therapist's qualifications
    new_quals = [q for q in profile.qualifications if q != "SHIRODHARA"]
    profile.qualifications = new_quals
    db.commit()

    # Run integrity check
    report = run_schedule_integrity_check(db, user_id="admin")

    assert report.status == "ISSUES_FOUND"
    qual_issues = [i for i in report.issues if i.category == "QUALIFICATION" and i.session_id == str(ses.id)]
    assert len(qual_issues) == 1
    assert "lacks qualification for SHIRODHARA" in qual_issues[0].description

    # Verify session was NOT moved or changed automatically (still SCHEDULED, same therapist)
    db.refresh(ses)
    assert ses.status == "SCHEDULED"
    assert ses.therapist_id == therapist.id
    assert ses.start_time == datetime.time(11, 0)


def test_integrity_check_detects_deliberately_injected_overlap_and_repairs_nothing(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 9:

    The integrity check detects a deliberately injected overlap (owner role) and
    repairs nothing.
    """
    seed_phase2_demo_data(db, "system")

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    assert room is not None

    offset = 1500 + (uuid.uuid4().int % 2000)
    overlap_date = datetime.date.today() + datetime.timedelta(days=offset)
    st = _to_ist_datetime(overlap_date, datetime.time(10, 0))
    et = _to_ist_datetime(overlap_date, datetime.time(11, 0))

    # Temporarily drop exclusion constraint to deliberately inject overlap as owner role
    from sqlalchemy import create_engine
    owner_engine = create_engine("postgresql+psycopg2://ayursutra_admin:ayursutra_secure_pass@127.0.0.1:5439/ayursutra")
    with owner_engine.connect() as oconn:
        oconn.execute(text("ALTER TABLE reservation DROP CONSTRAINT IF EXISTS ex_reservation_resource;"))
        oconn.commit()

    try:
        r1 = Reservation(
            session_id=None,
            resource_id=room.id,
            time_range=_build_tsrange_str(st, et),
            reservation_type="BLOCK",
            is_demo=True,
            created_by="admin",
            created_device="test",
            updated_by="admin",
        )
        r2 = Reservation(
            session_id=None,
            resource_id=room.id,
            time_range=_build_tsrange_str(st, et),
            reservation_type="BLOCK",
            is_demo=True,
            created_by="admin",
            created_device="test",
            updated_by="admin",
        )
        db.add(r1)
        db.add(r2)
        db.commit()

        # Run integrity check
        report = run_schedule_integrity_check(db, user_id="admin")

        assert report.status == "ISSUES_FOUND"
        overlap_issues = [i for i in report.issues if i.category == "OVERLAP" and i.resource_id == str(room.id)]
        assert len(overlap_issues) >= 1

        # Check neither reservation was silently repaired or removed
        db.refresh(r1)
        db.refresh(r2)
        assert r1.id is not None
        assert r2.id is not None
    finally:
        # Clean up injected rows and restore exclusion constraint via owner role
        db.execute(
            delete(Reservation).where(
                Reservation.resource_id == room.id,
                Reservation.reservation_type == "BLOCK",
                Reservation.created_by == "admin",
            )
        )
        db.commit()
        with owner_engine.connect() as oconn:
            oconn.execute(text(
                "ALTER TABLE reservation ADD CONSTRAINT ex_reservation_resource "
                "EXCLUDE USING gist (resource_id WITH =, time_range WITH &&) "
                "WHERE (voided_at IS NULL AND resource_id IS NOT NULL);"
            ))
            oconn.commit()
        owner_engine.dispose()


def test_procedure_without_duration_cannot_be_scheduled(db: Session) -> None:
    """PRD Section 13 Acceptance & Section 9:

    A procedure without duration cannot be scheduled and is listed.
    """
    seed_phase2_demo_data(db, "system")

    # Pick or configure a procedure with standard_duration_minutes = None or 0
    proc = db.scalars(select(Procedure).where(Procedure.code == "ABHYANGA")).first()
    assert proc is not None

    orig_dur = proc.standard_duration_minutes
    proc.standard_duration_minutes = None
    db.commit()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.status == "AVAILABLE")).first()
    therapist = db.scalars(
        select(Resource).join(TherapistProfile, Resource.id == TherapistProfile.resource_id).where(Resource.status == "AVAILABLE")
    ).first()

    pat = _create_isolated_patient(db, prefix="NODUR")
    test_date = datetime.date.today() + datetime.timedelta(days=3)

    try:
        with pytest.raises(SchedulingConstraintError) as exc_info:
            check_session_constraints(
                db=db,
                patient_uhid=pat.uhid,
                procedure_code="ABHYANGA",
                session_date=test_date,
                start_time=datetime.time(10, 0),
                room_id=room.id,
                therapist_id=therapist.id,
            )
        assert "cannot be scheduled" in str(exc_info.value).lower()
    finally:
        proc.standard_duration_minutes = orig_dur
        db.commit()


def test_utilisation_and_duration_reports(db: Session) -> None:
    """PRD Section 11 & Section 13:

    Utilisation reports (planned, actual, idle, overrun minutes) and procedure duration stats.
    """
    seed_phase2_demo_data(db, "system")

    today = datetime.date.today()
    util_report = generate_utilisation_report(db, start_date=today, end_date=today + datetime.timedelta(days=6))

    assert len(util_report) > 0
    for item in util_report:
        assert item.resource_id is not None
        assert item.planned_minutes >= 0
        assert item.actual_minutes >= 0
        assert item.idle_minutes >= 0
        assert item.overrun_minutes >= 0
        assert 0.0 <= item.utilisation_percent <= 100.0

    dur_report = generate_duration_report(db, start_date=today, end_date=today + datetime.timedelta(days=6))
    assert len(dur_report) > 0
    for item in dur_report:
        assert item.procedure_code is not None
        assert item.standard_duration_minutes > 0
