"""Phase 5 Hospital Operations E2E Tests (Shuddhi, Dietician, Ayush Suraksha, Nurse, IPD, Discharge, Follow-Up)."""

from __future__ import annotations

import datetime
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.v1.clinical_depth import (
    clear_adverse_event,
    get_adverse_register,
    review_adverse_event,
    second_review_adverse_event,
)
from backend.app.api.v1.diet import (
    DietPlanCreateIn,
    DietPlanUpdateIn,
    create_diet_plan,
    list_diet_candidates,
    list_diet_plans,
    update_diet_plan,
)
from backend.app.api.v1.followup import (
    FollowUpStatusIn,
    checkin_from_followup,
    list_followups,
    update_followup_status,
)
from backend.app.api.v1.ipd import (
    BedStatusIn,
    ClearanceSettingIn,
    DischargeIn,
    IpdAdmissionCreateIn,
    MarAdministerIn,
    MarCreateIn,
    NurseObservationIn,
    NursingTaskCompleteIn,
    NursingTaskCreateIn,
    administer_mar_entry,
    admit_patient,
    complete_nursing_task,
    create_nursing_task,
    get_admission_detail,
    get_wards_and_beds,
    mark_billing_cleared,
    record_nurse_observation,
    save_or_finalize_discharge,
    schedule_mar_entry,
    update_bed_status,
    update_clearance_setting,
)
from backend.app.api.v1.patient_app import download_patient_discharge_pdf, get_patient_care_summary
from backend.app.models.clinical import Consultation
from backend.app.models.clinical_depth import ShuddhiAssessment
from backend.app.models.device import Device
from backend.app.models.floor import AdverseEvent
from backend.app.models.hospital_ops import Bed, DietPlan, DischargeSummary, FollowUpPlan, IpdAdmission
from backend.app.models.login_session import LoginSession
from backend.app.models.patient import Patient, PatientContact
from backend.app.models.patient_app import PatientFamilyAccount, PatientFamilyMember
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical import AllergyStatusUpdate, ConsultationUpdate, DiagnosisEntryCreate, VitalsCreate
from backend.app.schemas.clinical_depth import (
    AdverseClearanceCreate,
    AdverseReviewCreate,
    AdverseSecondReviewCreate,
    ShuddhiAssessmentCreate,
)
from backend.app.schemas.floor import AdverseEventCreate
from backend.app.services.adverse_service import check_session_adverse_clearance
from backend.app.services.clinical_service import (
    record_allergy_status,
    record_vitals,
    save_consultation,
    sign_consultation,
)
from backend.app.services.floor_service import raise_adverse_event
from backend.app.services.id_service import generate_uhid, generate_visit_id
from backend.app.services.procedure_records import (
    get_shuddhi_assessments,
    get_to_assess_sessions,
    record_shuddhi_assessment,
)


def _dummy_auth(db: Session, user_id: str) -> tuple[AppUser, Device, LoginSession]:
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    assert user is not None, f"Seeded user '{user_id}' missing"
    dev = db.scalars(select(Device)).first()
    assert dev is not None, "Seeded device missing"
    return user, dev, LoginSession(
        user_id=user.user_id,
        device_id=dev.id,
        session_token_hash=f"tok-{uuid.uuid4().hex}",
        created_by=user.user_id,
        created_device=dev.id,
        updated_by=user.user_id,
    )


def _create_test_patient_with_portal(db: Session, name: str = "Phase5 Test Patient", gender: str = "FEMALE") -> tuple[Patient, PatientFamilyAccount]:
    uhid = generate_uhid(db)
    digits = "97" + str(int(uuid.uuid4().hex[:8], 16) % 100000000).zfill(8)
    pat = Patient(
        uhid=uhid,
        name_original=name,
        name_latin=name,
        phonetic_key="phasefive",
        gender=gender,
        estimated_age_years=38,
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
            phone=f"+91{digits}",
            whose_phone="SELF",
            is_primary=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
    )
    acc = PatientFamilyAccount(
        id=uuid.uuid4(),
        primary_phone=digits,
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
            age_years=38,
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


def test_shuddhi_dietician_samsarjana_and_patient_portal(db: Session):
    """4.1 & 4.2: Doctor Shuddhi grading -> Dietician auto Samsarjana Krama -> Patient Portal visibility."""
    doc, dev, _ = _dummy_auth(db, "doctor_01")
    diet_auth = _dummy_auth(db, "dietician_01")
    pat, acc = _create_test_patient_with_portal(db, name="Samsarjana Patient")

    room = db.scalars(select(Resource).where(Resource.type == "ROOM")).first()
    ther_res = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()
    assert room is not None and ther_res is not None

    course = Course(
        course_id=f"CRS-P5-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=pat.uhid,
        procedure_code="VAMANA",
        doctor_id=doc.user_id,
        total_sittings=1,
        completed_sittings=1,
        status="COMPLETED",
        created_by=doc.user_id,
        created_device=dev.id,
        updated_by=doc.user_id,
    )
    db.add(course)
    db.flush()
    ses = SchedSession(
        session_id=f"SES-P5-{uuid.uuid4().hex[:6].upper()}",
        course_id=course.id,
        sitting_number=1,
        session_date=datetime.date.today(),
        start_time=datetime.time(9, 0),
        end_time=datetime.time(10, 0),
        room_id=room.id,
        therapist_id=ther_res.id,
        status="COMPLETED",
        created_by=doc.user_id,
        created_device=dev.id,
        updated_by=doc.user_id,
    )
    db.add(ses)
    db.commit()

    pending = get_to_assess_sessions(db)
    assert any(item["session_id"] == str(ses.id) for item in pending)

    assess = record_shuddhi_assessment(
        session=db,
        payload=ShuddhiAssessmentCreate(session_id=ses.id, grade="PRAVARA", notes="8 vegas classical Samyak"),
        doctor=doc,
        device_id=dev.id,
    )
    assert assess.grade == "PRAVARA"
    all_assess = get_shuddhi_assessments(db, patient_uhid=pat.uhid)
    assert len(all_assess) == 1 and all_assess[0]["patient_name"] == "Samsarjana Patient"

    candidates = list_diet_candidates(auth=diet_auth, db=db)
    assert any(c["patient_uhid"] == pat.uhid and c["shuddhi_grade"] == "PRAVARA" for c in candidates)

    created_diet = create_diet_plan(
        payload=DietPlanCreateIn(
            patient_uhid=pat.uhid,
            shuddhi_assessment_id=assess.id,
            plan_type="SAMSARJANA_KRAMA",
            shuddhi_grade="PRAVARA",
        ),
        auth=diet_auth,
        db=db,
    )
    assert created_diet["duration_days"] == 7
    assert created_diet["annakala_count"] == 3
    assert len(created_diet["meals"]) == 7

    update_diet_plan(
        plan_id=created_diet["plan_id"],
        payload=DietPlanUpdateIn(notes="Confirmed patient understands lukewarm Ushnodaka intake"),
        auth=diet_auth,
        db=db,
    )
    plans = list_diet_plans(patient_uhid=pat.uhid, auth=diet_auth, db=db)
    assert len(plans) == 1 and "Ushnodaka" in (plans[0]["notes"] or "")

    summary = get_patient_care_summary(account=acc, db=db)
    assert any(dp["plan_id"] == created_diet["plan_id"] and len(dp["meals"]) == 7 for dp in summary["diet_plans"])


def test_ayush_suraksha_hold_senior_faculty_clearance_and_admin_masking(db: Session):
    """4.3: Adverse event sets HOLD -> same doctor blocked on 2nd review -> Senior Faculty clears -> Admin counts-only."""
    doc_auth = _dummy_auth(db, "doctor_01")
    faculty_auth = _dummy_auth(db, "doc_faculty")
    ther_user, dev, _ = _dummy_auth(db, "therapist_01")
    admin_auth = _dummy_auth(db, "admin")
    pat, _ = _create_test_patient_with_portal(db, name="Suraksha Patient")

    room = db.scalars(select(Resource).where(Resource.type == "ROOM")).first()
    ther_res = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()
    course = Course(
        course_id=f"CRS-AE-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=pat.uhid,
        procedure_code="VIRECHANA",
        doctor_id="doctor_01",
        total_sittings=1,
        status="SCHEDULED",
        created_by="doctor_01",
        created_device=dev.id,
        updated_by="doctor_01",
    )
    db.add(course)
    db.flush()
    ses = SchedSession(
        session_id=f"SES-AE-{uuid.uuid4().hex[:6].upper()}",
        course_id=course.id,
        sitting_number=1,
        session_date=datetime.date.today(),
        start_time=datetime.time(11, 0),
        end_time=datetime.time(12, 0),
        room_id=room.id,
        therapist_id=ther_res.id,
        status="ARRIVED",
        created_by="supervisor_01",
        created_device=dev.id,
        updated_by="supervisor_01",
    )
    db.add(ses)
    db.commit()

    ae = raise_adverse_event(
        db=db,
        session_id=ses.id,
        symptoms=["FAINTING"],
        severity="MODERATE",
        notes="Transient syncope",
        user_id=ther_user.user_id,
        device_id=dev.id,
    )
    db.refresh(ses)
    assert ses.status == "HOLD"

    pre = check_session_adverse_clearance(db, ses.id)
    assert pre.is_blocked is True

    admin_view = get_adverse_register(auth=admin_auth, db=db)
    assert admin_view["events"] is None
    assert admin_view["total_count"] >= 1

    review_adverse_event(
        event_id=ae.id,
        payload=AdverseReviewCreate(
            adverse_event_id=ae.id,
            actions_taken=["Supine positioning", "Hydration"],
            outcome="RESOLVED_ON_FLOOR",
            relation="POSSIBLY_RELATED",
            follow_up_needed=True,
        ),
        auth=doc_auth,
        db=db,
    )

    with pytest.raises(HTTPException) as same_doc_err:
        second_review_adverse_event(
            event_id=ae.id,
            payload=AdverseSecondReviewCreate(adverse_event_id=ae.id, agreement_status="CONCUR"),
            auth=doc_auth,
            db=db,
        )
    assert same_doc_err.value.status_code in (400, 403, 409)

    second_review_adverse_event(
        event_id=ae.id,
        payload=AdverseSecondReviewCreate(adverse_event_id=ae.id, agreement_status="CONCUR", notes="Reviewed vitals"),
        auth=faculty_auth,
        db=db,
    )

    clear_adverse_event(
        event_id=ae.id,
        payload=AdverseClearanceCreate(
            adverse_event_id=ae.id,
            decision="CONTINUE",
            reason="Patient recovered completely, safe to resume.",
        ),
        auth=faculty_auth,
        db=db,
    )
    db.refresh(ses)
    assert ses.status == "SCHEDULED"
    assert ses.hold_reason is None


def test_ipd_double_occupancy_nursing_discharge_and_followup_flow(db: Session):
    """4.4 - 4.7: Admit + double-occupancy block + Nurse Vitals/MAR/Tasks + Billing Clearance Discharge + PDF + Bed release + Follow-Up Check-in."""
    doc_auth = _dummy_auth(db, "doctor_01")
    nurse_auth = _dummy_auth(db, "nurse_01")
    admin_auth = _dummy_auth(db, "admin")
    rec_auth = _dummy_auth(db, "reception_01")

    pat1, acc1 = _create_test_patient_with_portal(db, name="IPD Patient One", gender="FEMALE")
    pat2, _ = _create_test_patient_with_portal(db, name="IPD Patient Two", gender="FEMALE")

    ward_board = get_wards_and_beds(auth=doc_auth, db=db)
    female_ward = next((w for w in ward_board["wards"] if w["gender_restriction"] in ("FEMALE", "ANY")), None)
    assert female_ward is not None
    avail_bed = next((b for b in female_ward["beds"] if b["status"] == "AVAILABLE"), None)
    assert avail_bed is not None

    adm = admit_patient(
        payload=IpdAdmissionCreateIn(
            patient_uhid=pat1.uhid,
            bed_id=uuid.UUID(avail_bed["id"]),
            attending_doctor_id="doctor_01",
            reason="Inpatient Virechana preparation",
        ),
        auth=doc_auth,
        db=db,
    )
    assert adm["status"] == "ADMITTED"

    # Double occupancy attempt on same bed must return 409 Conflict
    with pytest.raises(HTTPException) as dup_bed:
        admit_patient(
            payload=IpdAdmissionCreateIn(
                patient_uhid=pat2.uhid,
                bed_id=uuid.UUID(avail_bed["id"]),
                reason="Concurrent bed request",
            ),
            auth=doc_auth,
            db=db,
        )
    assert dup_bed.value.status_code == 409

    # Nurse observations, MAR, and task completion
    obs = record_nurse_observation(
        admission_ref=adm["admission_id"],
        payload=NurseObservationIn(systolic_bp=152, diastolic_bp=94, pulse_bpm=88, temperature_c=36.9, spo2_percent=98, shift_notes="BP borderline high"),
        auth=nurse_auth,
        db=db,
    )
    assert len(obs["abnormal_flags"]) >= 1

    mar = schedule_mar_entry(
        admission_ref=adm["admission_id"],
        payload=MarCreateIn(medicine_name="Triphala Churna", dose="5g", scheduled_time="HS"),
        auth=doc_auth,
        db=db,
    )
    adm_mar = administer_mar_entry(
        mar_id=uuid.UUID(mar["id"]),
        payload=MarAdministerIn(status="GIVEN", notes="Taken with warm water"),
        auth=nurse_auth,
        db=db,
    )
    assert adm_mar["status"] == "GIVEN"

    detail = get_admission_detail(admission_ref=adm["admission_id"], auth=nurse_auth, db=db)
    for t in detail["tasks"]:
        if t["status"] == "PENDING":
            complete_nursing_task(task_id=uuid.UUID(t["id"]), payload=NursingTaskCompleteIn(), auth=nurse_auth, db=db)

    # Enforce configurable billing clearance setting
    update_clearance_setting(payload=ClearanceSettingIn(enabled=True), auth=admin_auth, db=db)
    try:
        fup_date = datetime.date.today() + datetime.timedelta(days=14)
        with pytest.raises(HTTPException) as clr_err:
            save_or_finalize_discharge(
                admission_ref=adm["admission_id"],
                payload=DischargeIn(
                    diagnosis_summary="Vataja Gridhrasi",
                    treatment_given="Snehana, Swedana, Virechana",
                    followup_date=fup_date,
                    finalize=True,
                ),
                auth=doc_auth,
                db=db,
            )
        assert clr_err.value.status_code == 409

        mark_billing_cleared(admission_ref=adm["admission_id"], auth=rec_auth, db=db)
        dis = save_or_finalize_discharge(
            admission_ref=adm["admission_id"],
            payload=DischargeIn(
                diagnosis_summary="Vataja Gridhrasi",
                treatment_given="Snehana, Swedana, Virechana",
                diet_advice="Follow 7-day Samsarjana Krama",
                followup_date=fup_date,
                followup_instructions="Review at Kayachikitsa OPD",
                finalize=True,
            ),
            auth=doc_auth,
            db=db,
        )
        assert dis["status"] == "FINALIZED"
        assert dis["bed_status"] == "CLEANING"
    finally:
        update_clearance_setting(payload=ClearanceSettingIn(enabled=False), auth=admin_auth, db=db)

    # Nurse transitions bed CLEANING -> AVAILABLE
    bed_out = update_bed_status(bed_id=uuid.UUID(avail_bed["id"]), payload=BedStatusIn(status="AVAILABLE"), auth=nurse_auth, db=db)
    assert bed_out["status"] == "AVAILABLE"

    # Patient Portal shows Finalized Discharge + Follow-up + generates valid PDF bytes
    portal_summary = get_patient_care_summary(account=acc1, db=db)
    assert any(ds["discharge_id"] == dis["discharge_id"] for ds in portal_summary["discharge_summaries"])
    assert len(portal_summary["followups"]) >= 1

    pdf_resp = download_patient_discharge_pdf(discharge_id=dis["discharge_id"], account=acc1, db=db)
    assert pdf_resp.body.startswith(b"%PDF-")

    # Reception Follow-up Tracker -> Remind -> Check-In
    fups = list_followups(patient_uhid=pat1.uhid, auth=rec_auth, db=db)
    assert len(fups) >= 1
    fup_id = fups[0]["followup_id"]
    update_followup_status(followup_ref=fup_id, payload=FollowUpStatusIn(status="REMINDED"), auth=rec_auth, db=db)
    ci = checkin_from_followup(followup_ref=fup_id, auth=rec_auth, db=db)
    assert ci["status"] == "CHECKED_IN"
    assert ci["token_number"] >= 1


def test_consultation_sign_auto_creates_followup_plan(db: Session):
    """4.7: Doctor signing consultation with follow_up_date automatically creates FollowUpPlan."""
    doc, dev, _ = _dummy_auth(db, "doctor_01")
    rec_auth = _dummy_auth(db, "reception_01")
    pat, _ = _create_test_patient_with_portal(db, name="OPD FollowUp Patient", gender="MALE")

    from backend.app.models.reference import Counter, PaymentCategory, Service
    from backend.app.services.visit_service import create_visit

    svc = db.scalars(select(Service)).first()
    pay = db.scalars(select(PaymentCategory)).first()
    cnt = db.scalars(select(Counter)).first()
    visit = create_visit(
        db=db,
        patient_uhid=pat.uhid,
        service_code=svc.code,
        visit_type="OPD",
        payment_category_code=pay.code,
        counter_code=cnt.code,
        user_id=doc.user_id,
        device_id=dev.id,
        user_permissions={"visit:create"},
        department_code="KAYACHIKITSA",
        assigned_doctor_id=doc.user_id,
        allow_duplicate_encounter=True,
        duplicate_override_reason="Test",
    )
    visit_id = visit.visit_id

    record_allergy_status(db, doc, dev.id, pat.uhid, AllergyStatusUpdate(status="NO_KNOWN_ALLERGIES"))
    record_vitals(
        db,
        doc,
        dev.id,
        visit_id,
        VitalsCreate(
            systolic_bp=120,
            diastolic_bp=80,
            pulse_bpm=72,
            temperature_val=36.8,
            weight_kg=62.0,
            height_cm=168.0,
            spo2_percent=98,
        ),
    )
    fup_date = datetime.date.today() + datetime.timedelta(days=7)
    from backend.app.models.clinical import Diagnosis
    dx = db.scalars(select(Diagnosis)).first()
    consult = save_consultation(
        db,
        doc,
        dev.id,
        visit_id,
        ConsultationUpdate(
            examination_notes="Normal pulse",
            advice_notes="Warm water intake",
            follow_up_date=fup_date,
            diagnoses=[DiagnosisEntryCreate(diagnosis_code=dx.code, is_primary=True, diagnosis_type="CONFIRMED")],
            prescriptions=[],
            plans=[],
        ),
    )
    sign_consultation(db, doc, dev.id, consult.consultation_id)

    fups = list_followups(patient_uhid=pat.uhid, auth=rec_auth, db=db)
    assert len(fups) == 1
    assert fups[0]["source_type"] == "OPD_CONSULTATION"
    assert fups[0]["recommended_date"] == fup_date.isoformat()
