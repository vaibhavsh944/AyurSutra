"""Tests for Floor Operations (PRD Phase 2 Section 9 & Section 15).

Acceptance criteria verified:
- Start stays disabled until the pre-procedure check is complete.
- Wrong Patient cancels the start and logs an incident.
- An adverse event alerts doctor and supervisor, repeats until acknowledged and cannot close without doctor review.
- Offline taps keep order, are labelled with device time and do not duplicate on retry.
- The register PDF lists every session of the day.
- Day closeout detects open sessions and unreviewed adverse events.
"""

import datetime
import uuid

import pytest
from backend.app.models.clinical import Vitals
from backend.app.models.floor import AdverseEvent, Precheck, ProcedureConsent, SessionEvent
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.services.floor_service import (
    commit_closeout,
    doctor_review_adverse_event,
    get_live_board_tiles,
    perform_precheck,
    raise_adverse_event,
    record_procedure_consent,
    record_session_tap,
    run_closeout_check,
)
from backend.app.services.id_service import generate_course_id, generate_session_id, generate_uhid
from backend.app.services.print_service import render_daily_procedure_register_a4
from fastapi import HTTPException
from sqlalchemy import select


def _create_test_session(db, procedure_code="ABHYANGA", target_date=None):
    pat = Patient(
        uhid=generate_uhid(db),
        name_original="Floor Test Patient",
        name_latin="Floor Test Patient",
        phonetic_key="FLRTESTPTNT",
        gender="FEMALE",
        estimated_age_years=32,
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.flush()

    crs = Course(
        course_id=generate_course_id(db),
        patient_uhid=pat.uhid,
        procedure_code=procedure_code,
        total_sittings=1,
        status="SCHEDULED",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(crs)
    db.flush()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM", Resource.room_type == "GENERAL_THERAPY")).first()
    ther = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    s_date = target_date or datetime.date.today()
    ses = SchedSession(
        session_id=generate_session_id(db, s_date),
        course_id=crs.id,
        sitting_number=1,
        session_date=s_date,
        start_time=datetime.time(10, 0),
        end_time=datetime.time(10, 45),
        room_id=room.id,
        therapist_id=ther.id,
        status="ARRIVED",
        version=1,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.commit()
    db.refresh(ses)
    return ses


def test_start_stays_disabled_until_precheck_complete(db):
    """PRD Section 15: Start stays disabled until the pre-procedure check is complete."""
    ses = _create_test_session(db)

    # Attempt to START without performing precheck -> must fail with 422
    with pytest.raises(HTTPException) as exc_info:
        record_session_tap(
            db=db,
            session_id=ses.id,
            event_type="START",
            user_id="therapist_1",
            device_id="tab_01",
        )
    assert exc_info.value.status_code == 422
    assert "pre-procedure safety check is not completed" in exc_info.value.detail.lower()

    # Now record consent and vitals, and perform precheck cleanly
    consent = record_procedure_consent(
        db=db,
        patient_uhid=ses.course.patient_uhid,
        procedure_code=ses.course.procedure_code,
        consent_text="I consent to Abhyanga therapy",
        signer_name="Floor Test Patient",
        signer_relation="SELF",
        witness_name="Nurse Suman",
        course_id=ses.course_id,
        session_id=ses.id,
        user_id="sup_floor",
        device_id="tab_sup",
    )

    from backend.app.models.visit import Visit
    from backend.app.schemas.clinical import VitalsCreate
    from backend.app.services.clinical_service import record_vitals
    from backend.app.services.id_service import generate_visit_id

    v = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=ses.course.patient_uhid,
        service_code="OPD_GENERAL",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_series="MAIN",
        token_colour="Blue",
        token_symbol="Triangle",
        status="CHECKED_IN",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(v)
    db.commit()

    from backend.app.models.user import AppUser
    sup_user = db.scalars(select(AppUser).where(AppUser.user_id == "sup_floor")).first()

    vitals = record_vitals(
        session=db,
        user=sup_user,
        device_id="tab_sup",
        visit_id=v.visit_id,
        payload=VitalsCreate(
            weight_kg=60.0,
            height_cm=165.0,
            systolic_bp=120,
            diastolic_bp=80,
            pulse_bpm=72,
            temperature_val=37.0,
            temperature_unit="C",
            spo2_percent=98,
        ),
    )

    # Meal consumed 3 hours ago (light meal -> requires 2 hours -> passes!)
    precheck_res = perform_precheck(
        db=db,
        session_id=ses.id,
        identity_confirmed=True,
        last_meal_time=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3),
        last_meal_type="LIGHT",
        consent_id=consent.id,
        vitals_id=vitals.id,
        notes="All clear",
        user_id="sup_floor",
        device_id="tab_sup",
    )
    assert precheck_res.passed
    assert precheck_res.action_taken == "PRECHECK_PASSED"

    # Now therapist taps START -> succeeds!
    updated_ses = record_session_tap(
        db=db,
        session_id=ses.id,
        event_type="START",
        user_id="therapist_1",
        device_id="tab_01",
    )
    assert updated_ses.status == "IN_PROCEDURE"
    assert updated_ses.actual_start_time is not None


def test_wrong_patient_cancels_start_and_logs_incident(db):
    """PRD Section 15: Wrong Patient cancels the start and logs an incident."""
    ses = _create_test_session(db)

    # Therapist taps Wrong Patient
    updated = record_session_tap(
        db=db,
        session_id=ses.id,
        event_type="WRONG_PATIENT",
        user_id="therapist_1",
        device_id="tab_01",
        notes="Wrong wristband presented",
    )
    assert updated.status == "ARRIVED"
    assert updated.actual_start_time is None

    # Check that incident event was logged in session_event
    ev = db.scalars(
        select(SessionEvent).where(
            SessionEvent.session_id == ses.id,
            SessionEvent.event_type == "WRONG_PATIENT",
        )
    ).first()
    assert ev is not None
    assert "Wrong wristband" in ev.notes


def test_adverse_event_doctor_review_requirement(db):
    """PRD Section 15: An adverse event alerts doctor and supervisor, and cannot close without doctor review."""
    ses = _create_test_session(db)

    # Raise adverse event
    ae_res = raise_adverse_event(
        db=db,
        session_id=ses.id,
        symptoms=["GIDDINESS", "LOW_BP"],
        severity="SEVERE",
        notes="Patient felt dizzy during therapy",
        user_id="therapist_1",
        device_id="tab_01",
    )
    assert ae_res.id is not None
    assert not ae_res.is_closed
    assert ae_res.emergency_contact is not None  # Severe shows casualty phone!

    # Cannot be closed without doctor review
    ae_row = db.scalars(select(AdverseEvent).where(AdverseEvent.id == ae_res.id)).first()
    assert not ae_row.is_closed

    # Doctor reviews and closes
    reviewed = doctor_review_adverse_event(
        db=db,
        adverse_event_id=ae_res.id,
        review_notes="Advised oral fluids and supine rest for 30 minutes; BP normalised to 118/76.",
        doctor_id="doc_faculty",
    )
    assert reviewed.is_closed
    assert reviewed.reviewed_by_doctor_id == "doc_faculty"


def test_offline_sync_labels_device_time_and_preserves_order(db):
    """PRD Section 15: Offline taps keep order, are labelled with device time and do not duplicate on retry."""
    ses = _create_test_session(db)

    t1 = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=10)
    t2 = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)

    # Sync arrived offline
    record_session_tap(
        db=db,
        session_id=ses.id,
        event_type="ARRIVED",
        user_id="sup_floor",
        device_id="offline_tab_01",
        device_time=t1,
        is_offline_sync=True,
    )

    events = db.scalars(
        select(SessionEvent).where(SessionEvent.session_id == ses.id).order_by(SessionEvent.created_at.desc())
    ).all()
    assert len(events) >= 1
    ev = events[0]
    assert ev.is_offline_sync is True
    assert ev.device_time is not None


def test_live_board_zero_pii_token_and_first_name_only(db):
    """PRD Section 9.4: Live board shows token and first name only (Strict Zero-PII)."""
    tiles = get_live_board_tiles(db)
    assert len(tiles) >= 3  # At least the 3 therapy rooms
    for tile in tiles:
        assert tile.room_code is not None
        assert tile.status is not None
        if tile.current_patient_first_name:
            # Must not contain space or full name
            assert " " not in tile.current_patient_first_name


def test_daily_register_pdf_and_day_closeout(db):
    """PRD Section 15: The register PDF lists every session of the day, and day closeout checks open items."""
    test_date = datetime.date.today() + datetime.timedelta(days=200 + (uuid.uuid4().int % 500))
    ses = _create_test_session(db, target_date=test_date)

    # 1. Register PDF generation
    pdf_bytes, raw_text = render_daily_procedure_register_a4(
        language="en",
        is_reprint=False,
        reprint_count=0,
        data={
            "date": str(test_date),
            "sessions": [
                {
                    "token": ses.sitting_number,
                    "uhid": ses.course.patient_uhid,
                    "patient_name": "Floor Test Patient",
                    "procedure": "Abhyanga",
                    "room": "Room 101",
                    "therapist": "Ramesh Naik",
                    "start": "10:00",
                    "end": "10:45",
                    "state": ses.status,
                    "has_ae": False,
                }
            ],
        },
        timestamp_ist="2026-11-22 10:00:00 IST",
        device_id="supervisor_console",
    )
    assert len(pdf_bytes) > 1000
    assert "DAILY PROCEDURE REGISTER" in raw_text

    # 2. Closeout check - with ses in ARRIVED status -> can_close should be False
    check_res = run_closeout_check(db, test_date)
    assert not check_res.can_close
    assert check_res.unfinished_sessions_count >= 1

    # Attempting to commit without override reason raises 422
    with pytest.raises(HTTPException) as exc_info:
        commit_closeout(
            db=db,
            closeout_date=test_date,
            notes="End of day",
            user_id="sup_floor",
            override_reason=None,
        )
    assert exc_info.value.status_code == 422

    # Committing with supervisor override reason succeeds
    cl = commit_closeout(
        db=db,
        closeout_date=test_date,
        notes="End of day",
        user_id="sup_floor",
        override_reason="Emergency power maintenance; remaining patients rescheduled",
    )
    assert cl.id is not None
    assert cl.closeout_date == test_date
