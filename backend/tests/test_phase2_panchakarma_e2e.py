"""End-to-end tests for Phase 2 Panchakarma Workflows (Doctor -> Supervisor -> Patient Portal -> Therapist)."""

import datetime
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.patient import Patient, PatientContact
from backend.app.models.patient_app import PatientFamilyAccount, PatientFamilyMember
from backend.app.models.scheduling import (
    Course,
    PatientAvailability,
    RescheduleRequest,
    Resource,
    RoomMaintenance,
    Session as SchedSession,
    TherapistProfile,
)
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import AllergyStatusUpdate, ConsultationUpdate, DiagnosisEntryCreate, PlanCreate, VitalsCreate
from backend.app.api.v1.patient_app import (
    PatientAvailabilityPortalIn,
    PatientRescheduleRequestIn,
    acknowledge_patient_session,
    get_patient_panchakarma_schedule,
    submit_patient_reschedule_request,
    save_patient_panchakarma_availability,
)
from backend.app.api.v1.scheduling import ReviewRescheduleRequest, review_reschedule_request
from backend.app.services.clinical_service import (
    get_doctor_panchakarma_courses,
    record_allergy_status,
    record_vitals,
    save_consultation,
    sign_consultation,
    update_course_order_by_doctor,
)
from backend.app.api.v1.depth_scheduling import get_therapist_roster
from backend.app.services.depth_scheduler_service import publish_next_day_roster
from backend.app.services.floor_service import perform_precheck, record_procedure_consent, record_session_tap
from backend.app.services.id_service import generate_uhid, generate_visit_id
from backend.app.services.scheduler_service import accept_course_and_reserve, create_or_get_course_proposal, get_feasible_slots_for_session


def _make_patient_with_portal(db: Session, name: str = "PK E2E Patient", gender: str = "FEMALE") -> tuple[Patient, PatientFamilyAccount]:
    uhid = generate_uhid(db)
    phone = f"99{uuid.uuid4().hex[:8]}"
    # Keep digits only for phone matching
    digits_phone = "98" + str(int(uuid.uuid4().hex[:8], 16) % 100000000).zfill(8)
    pat = Patient(
        uhid=uhid,
        name_original=name,
        name_latin=name,
        phonetic_key="pke2e",
        gender=gender,
        estimated_age_years=36,
        dob_estimated=True,
        language="en",
        status="ACTIVE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.flush()

    db.add(
        PatientContact(
            patient_uhid=uhid,
            phone=f"+91{digits_phone}",
            whose_phone="SELF",
            is_primary=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
    )

    acc = PatientFamilyAccount(
        id=uuid.uuid4(),
        primary_phone=digits_phone,
        otp_verified_at=datetime.datetime.now(datetime.timezone.utc),
        language="en",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(acc)
    db.flush()

    db.add(
        PatientFamilyMember(
            id=uuid.uuid4(),
            family_group_id=acc.id,
            full_name=name,
            age_years=36,
            gender=gender,
            relationship="SELF",
            linked_uhid=uhid,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
    )
    db.commit()
    return pat, acc


def test_doctor_to_supervisor_patient_therapist_panchakarma_e2e(db: Session):
    """Verify complete Doctor Plan -> Auto Course -> Proposal -> Accept -> Patient Acknowledge/Reschedule -> Therapist Complete."""
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doctor_01")).first()
    sup = db.scalars(select(AppUser).where(AppUser.user_id == "supervisor_01")).first()
    ther_user = db.scalars(select(AppUser).where(AppUser.user_id == "therapist_01")).first()
    assert doc and sup and ther_user
    ther_prof = db.scalars(select(TherapistProfile).where(TherapistProfile.user_id == ther_user.user_id)).first()
    pat_gender = ther_prof.gender if ther_prof else "MALE"

    pat, acc = _make_patient_with_portal(db, "Panchakarma E2E", pat_gender)
    visit = Visit(
        visit_id=generate_visit_id(db),
        patient_uhid=pat.uhid,
        service_code="OPD_GENERAL",
        department_code="KAYACHIKITSA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=77,
        token_series="MAIN",
        token_colour="Blue",
        token_symbol="Triangle",
        assigned_doctor_id=doc.user_id,
        status="IN_CONSULTATION",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(visit)
    db.commit()

    start_d = datetime.date.today() + datetime.timedelta(days=55)

    # 1. Doctor records allergies, saves & signs consultation with KATI_BASTI PlanCreate
    record_allergy_status(
        session=db,
        user=doc,
        device_id="doc_ws",
        uhid=pat.uhid,
        payload=AllergyStatusUpdate(status="NO_KNOWN", notes="No known allergies"),
    )
    consult = save_consultation(
        session=db,
        user=doc,
        device_id="doc_ws",
        visit_id=visit.visit_id,
        payload=ConsultationUpdate(
            examination_notes="Low back spasm",
            advice_notes="Warm oil therapy",
            diagnoses=[DiagnosisEntryCreate(diagnosis_code="KATISULA", is_primary=True, diagnosis_type="CONFIRMED")],
            plans=[
                PlanCreate(
                    procedure_code="KATI_BASTI",
                    number_of_sittings=3,
                    frequency="DAILY",
                    start_date=start_d,
                    preferred_start_window="MORNING",
                    medicine_or_oil_text="Mahanarayana Taila",
                    special_instructions="Check warmth tolerance",
                )
            ],
        ),
    )
    sign_res = sign_consultation(
        session=db,
        user=doc,
        device_id="doc_ws",
        consultation_id=consult.consultation_id,
    )
    assert sign_res.status == "SIGNED"

    # Course(PROPOSED) should exist and be visible in Doctor Progress Dashboard
    doc_courses = get_doctor_panchakarma_courses(db, doctor_id=doc.user_id, patient_uhid=pat.uhid)
    assert len(doc_courses) == 1
    course_row = doc_courses[0]
    assert course_row["procedure_code"] == "KATI_BASTI"
    assert course_row["status"] == "PROPOSED"
    assert course_row["total_sittings"] == 3

    # 2. Doctor updates course order sittings (simulate clarification turnaround)
    upd = update_course_order_by_doctor(
        session=db,
        course_id=course_row["course_id"],
        user=doc,
        total_sittings=2,
        frequency="DAILY",
        supervisor_notes="Adjusted to 2 initial sittings",
        device_id="doc_ws",
    )
    assert upd.total_sittings == 2

    # 3. Supervisor generates proposal & accepts course
    proposal = create_or_get_course_proposal(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="KATI_BASTI",
        total_sittings=2,
        user_id=sup.user_id,
        device_id="sup_ws",
        course_id=course_row["course_id"],
    )
    assert proposal.scheduled_count == 2
    assert proposal.partial_scheduled is False

    accepted = accept_course_and_reserve(
        db=db,
        course_id=course_row["course_id"],
        patient_agreed=True,
        agreed_by_name=pat.name_original,
        chaperone_name=None,
        notes="Agreed with patient",
        user_id=sup.user_id,
        device_id="sup_ws",
    )
    assert accepted.status == "SCHEDULED"

    # 4. Publish Roster & verify assigned Therapist sees assigned session
    ses_1 = sorted(accepted.sessions, key=lambda s: s.sitting_number)[0]
    assigned_prof = db.scalars(
        select(TherapistProfile).where(TherapistProfile.resource_id == ses_1.therapist_id)
    ).first()
    assigned_ther = (
        db.scalars(select(AppUser).where(AppUser.user_id == assigned_prof.user_id)).first()
        if (assigned_prof and assigned_prof.user_id)
        else ther_user
    ) or ther_user
    publish_next_day_roster(
        db=db,
        roster_date=ses_1.session_date,
        user_id=sup.user_id,
        force_incomplete_accept=True,
    )
    ther_roster = get_therapist_roster(
        roster_date=ses_1.session_date,
        include_all_therapists=False,
        db=db,
        auth=(assigned_ther, None, None),  # type: ignore[arg-type]
    )
    assert any(item.session_id == ses_1.id for item in ther_roster)

    # 5. Patient Portal: view schedule, set availability, acknowledge & request reschedule on sitting #2
    portal_sched = get_patient_panchakarma_schedule(account=acc, db=db)
    assert any(c["course_id"] == course_row["course_id"] for c in portal_sched["courses"])

    avail_res = save_patient_panchakarma_availability(
        body=PatientAvailabilityPortalIn(
            available_days=["MON", "TUE", "WED", "THU", "FRI", "SAT"],
            preferred_start_time="08:00",
            preferred_end_time="16:00",
            blocked_dates=[],
            notes="Morning preferred",
        ),
        account=acc,
        db=db,
    )
    assert avail_res["patient_uhid"] == pat.uhid

    ack_res = acknowledge_patient_session(session_id=ses_1.id, account=acc, db=db)
    assert ack_res["patient_acknowledged"] is True

    ses_2 = sorted(accepted.sessions, key=lambda s: s.sitting_number)[1]
    new_req_date = ses_2.session_date + datetime.timedelta(days=2)
    if new_req_date.weekday() == 6:  # Skip Sunday (outside MON-SAT patient availability)
        new_req_date = new_req_date + datetime.timedelta(days=1)
    resched_out = submit_patient_reschedule_request(
        session_id=ses_2.id,
        body=PatientRescheduleRequestIn(
            preferred_date=new_req_date.isoformat(),
            preferred_window="MORNING",
            reason="Family transport constraint",
        ),
        account=acc,
        db=db,
    )
    assert resched_out["status"] == "PENDING"

    # Supervisor picks a free feasible slot and approves reschedule request
    alt_slots = get_feasible_slots_for_session(db=db, session_id=ses_2.id, search_date=new_req_date)
    assert len(alt_slots) >= 1
    chosen = alt_slots[-1]
    fake_dev = type("Dev", (), {"id": "sup_ws"})()
    rev_out = review_reschedule_request(
        request_id=resched_out["request_id"],
        payload=ReviewRescheduleRequest(
            action="APPROVE",
            new_date=chosen.session_date,
            new_start_time=chosen.start_time,
            room_id=chosen.room_id,
            therapist_id=chosen.therapist_id,
            review_notes="Approved shift",
        ),
        db=db,
        auth=(sup, fake_dev, None),  # type: ignore[arg-type]
    )
    assert rev_out["status"] == "APPROVED"

    # 6. Supervisor records consent, Therapist records vitals, runs precheck & transitions to COMPLETED on sitting #1
    consent = record_procedure_consent(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="KATI_BASTI",
        consent_text="Informed consent for Kati Basti therapy",
        signer_name=pat.name_original,
        signer_relation="SELF",
        witness_name=sup.name,
        course_id=accepted.id,
        session_id=ses_1.id,
        user_id=sup.user_id,
        device_id="sup_ws",
    )
    vitals = record_vitals(
        session=db,
        user=assigned_ther,
        device_id="ther_tab",
        visit_id=visit.visit_id,
        payload=VitalsCreate(
            weight_kg=62.0,
            height_cm=164.0,
            systolic_bp=118,
            diastolic_bp=78,
            pulse_bpm=74,
            temperature_val=36.8,
            temperature_unit="C",
            spo2_percent=99,
        ),
    )
    pre = perform_precheck(
        db=db,
        session_id=ses_1.id,
        identity_confirmed=True,
        last_meal_time=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3),
        last_meal_type="LIGHT",
        consent_id=consent.id,
        vitals_id=vitals.id,
        notes="Patient fit for Kati Basti",
        user_id=assigned_ther.user_id,
        device_id="ther_tab",
    )
    assert pre.passed is True

    for ev in ["ARRIVED", "START", "END", "CLEANING_DONE", "ROOM_READY"]:
        record_session_tap(
            db=db,
            session_id=ses_1.id,
            event_type=ev,
            user_id=assigned_ther.user_id,
            device_id="ther_tab",
        )

    db.refresh(accepted)
    assert accepted.completed_sittings == 1


def test_partial_scheduling_honesty_with_blocked_date(db: Session):
    """Patient blocked dates prevent full scheduling and yield honest PARTIAL status instead of silent failure."""
    doc = db.scalars(select(AppUser).where(AppUser.user_id == "doctor_01")).first()
    sup = db.scalars(select(AppUser).where(AppUser.user_id == "supervisor_01")).first()
    assert doc and sup

    pat, acc = _make_patient_with_portal(db, "Partial Honesty Patient", "FEMALE")
    # Pick a clean future weekday far from existing test reservations, and block the subsequent 40 days
    base_day = datetime.date.today() + datetime.timedelta(days=95)
    blocked_days = [(base_day + datetime.timedelta(days=k)).isoformat() for k in range(1, 41)]

    save_patient_panchakarma_availability(
        body=PatientAvailabilityPortalIn(
            available_days=["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"],
            preferred_start_time="08:00",
            preferred_end_time="16:30",
            blocked_dates=blocked_days,
            notes="Available only on day 1; travelling next 40 days",
        ),
        account=acc,
        db=db,
    )

    course = Course(
        course_id=f"CRS-TST-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=pat.uhid,
        procedure_code="KATI_BASTI",
        total_sittings=2,
        completed_sittings=0,
        status="PROPOSED",
        doctor_id=doc.user_id,
        frequency="DAILY",
        preferred_start_date=base_day,
        preferred_window="MORNING",
        created_by=doc.user_id,
        created_device="test",
        updated_by=doc.user_id,
    )
    db.add(course)
    db.commit()

    prop = create_or_get_course_proposal(
        db=db,
        patient_uhid=pat.uhid,
        procedure_code="KATI_BASTI",
        total_sittings=2,
        user_id=sup.user_id,
        device_id="sup_ws",
        course_id=course.course_id,
    )
    assert prop.partial_scheduled is True
    assert prop.scheduled_count == 1
    assert len(prop.unscheduled_sittings) == 1

    accepted = accept_course_and_reserve(
        db=db,
        course_id=course.course_id,
        patient_agreed=True,
        agreed_by_name=pat.name_original,
        chaperone_name=None,
        notes="Partial schedule accepted",
        user_id=sup.user_id,
        device_id="sup_ws",
    )
    assert accepted.status == "PARTIAL"
