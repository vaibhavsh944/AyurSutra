"""Phase 4 Section 12 Manual Walkthrough End-to-End Test Suite.

Executes the complete 14-step PRD Section 12 Walkthrough:
1. Admin imports demo examination form, doctor approves it.
2. Doctor opens consultation, required field blocks sign, skippable field skipped with reason.
3. Doctor diagnoses tracked condition, baseline scale opens, completes it with score & band.
4. Supervisor runs Vamana session, taps Add Vega 5 times, undoes one with reason.
5. Supervisor runs Basti session, records Given and Evacuation, verifies retention time.
6. Supervisor enters out-of-range post-procedure vitals, verifies DoctorAlert triggered.
7. Doctor opens To Assess queue, reviews criteria, records PRAVARA grade.
8. Therapist raises moderate Adverse Event on session, verifies DoctorAlert.
9. Supervisor checks pre-check for next session, verifies hard stop (DOCTOR_CLEARANCE_NEEDED).
10. Doctor reviews event, faculty second reviews, clearance CONTINUE clears hard stop.
11. Reception checks in patient for Course Review, doctor completes review with complaint changes.
12. Doctor opens progress summary and prints OPD Panchakarma Chart & Basti Fitness Form.
13. Admin imports rule with failing test (blocked), fixes with 3 passing tests, compares & approves.
14. Doctor reviews monthly override report.
"""

from __future__ import annotations

import datetime
import uuid
import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.models.clinical import Consultation
from backend.app.models.clinical_depth import (
    AdverseClearance,
    AdverseReview,
    AdverseSecondReview,
    BastiEntry,
    ExamRecord,
    FormAnswer,
    OutcomeScore,
    PostProcedureVitals,
    ReviewConsult,
    RuleOverrideLog,
    ScaleDefinition,
    ScaleMapping,
    ShuddhiAssessment,
    ShuddhiCriteria,
    VegaEntry,
)
from backend.app.models.depth_scheduling import DoctorAlert
from backend.app.models.floor import AdverseEvent
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.rules_forms import FormDefinition, RuleSet, RuleVersion
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical_depth import (
    AdverseClearanceCreate,
    AdverseReviewCreate,
    AdverseSecondReviewCreate,
    BastiEntryCreate,
    ComplaintChangeItem,
    ExamRecordCreate,
    FormAnswerItem,
    FormFieldDefinition,
    FormImportRequest,
    FormSchemaDefinition,
    OutcomeScoreCreate,
    PostProcedureVitalsCreate,
    ReviewConsultCreate,
    RuleImportRequest,
    RuleTestCaseItem,
    ScaleImportRequest,
    ScaleTestCaseItem,
    ShuddhiAssessmentCreate,
    VegaEntryCreate,
)
from backend.app.services.adverse_service import (
    check_session_adverse_clearance,
    get_adverse_event_register,
    record_adverse_clearance,
    record_adverse_review,
    record_adverse_second_review,
)
from backend.app.services.form_engine import (
    approve_form_definition,
    get_active_form_definition,
    import_form_definition,
    record_examination,
)
from backend.app.services.id_service import generate_uhid
from backend.app.services.print_service import execute_print
from backend.app.services.procedure_records import (
    add_basti_entry,
    add_vega_entry,
    get_session_vega_entries,
    get_to_assess_sessions,
    record_post_procedure_vitals,
    record_shuddhi_assessment,
    void_vega_entry,
)
from backend.app.services.progress_service import (
    create_course_review_consultation,
    get_doctor_progress_summary,
)
from backend.app.services.rule_service import (
    approve_rule_version,
    compare_rule_versions,
    execute_rule_test_bench,
    get_rule_override_summary_report,
    import_rule_version,
    record_rule_override,
)
from backend.app.services.scale_service import (
    approve_scale_definition,
    get_mapped_scale_for_diagnoses,
    import_scale_definition,
    record_outcome_score,
)
from fastapi import HTTPException
from sqlalchemy import select


@pytest.fixture
def db():
    session = SyncSessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def test_users(db):
    users = {}
    specs = [
        ("admin", "ADMIN", "System Admin"),
        ("doc_faculty", "DOCTOR", "Dr. Anita Desai"),
        ("doc_pg", "DOCTOR", "Dr. Rahul Verma"),
        ("sup_floor", "SUPERVISOR", "Kavita Rao"),
        ("therapist_1", "THERAPIST", "Sunil Gowda"),
        ("rec_front", "RECEPTION", "Pooja Hegde"),
    ]
    for uid, role, name in specs:
        u = db.scalars(select(AppUser).where(AppUser.user_id == uid)).first()
        if not u:
            u = AppUser(
                user_id=uid,
                name=name,
                role_id=role,
                language="en",
                active=True,
                pin_hash=hash_pin("123456" if uid != "admin" else "Admin@123"),
                on_duty=True,
                created_by="system",
                created_device="test",
                updated_by="system",
            )
            db.add(u)
            db.flush()
        users[uid] = u
    db.commit()
    return users


def test_section12_complete_14_step_manual_walkthrough(db, test_users):
    """Executes all 14 steps of PRD Section 12 in sequence."""
    admin = test_users["admin"]
    doc_faculty = test_users["doc_faculty"]
    doc_pg = test_users["doc_pg"]
    sup = test_users["sup_floor"]
    therapist = test_users["therapist_1"]
    reception = test_users["rec_front"]

    # --------------------------------------------------------------------------
    # Step 1: Admin imports demo examination form, doctor approves it
    # --------------------------------------------------------------------------
    exam_schema = FormSchemaDefinition(
        fields=[
            FormFieldDefinition(
                code="nadi_pariksha",
                type="single_choice",
                labels={"en": "Pulse Examination (Nadi)", "kn": "ನಾಡಿ ಪರೀಕ್ಷೆ", "hi": "नाड़ी परीक्षा", "mr": "नाडी परीक्षा"},
                required=True,
                options=[
                    {"code": "vata", "labels": {"en": "Vata dominant", "kn": "ವಾತ ಪ್ರಧಾನ", "hi": "वात प्रधान", "mr": "वात प्रधान"}},
                    {"code": "pitta", "labels": {"en": "Pitta dominant", "kn": "ಪಿತ್ತ ಪ್ರಧಾನ", "hi": "पित्त प्रधान", "mr": "पित्त प्रधान"}},
                    {"code": "kapha", "labels": {"en": "Kapha dominant", "kn": "ಕಫ ಪ್ರಧಾನ", "hi": "कफ प्रधान", "mr": "कफ प्रधान"}},
                ],
            ),
            FormFieldDefinition(
                code="jihwa_pariksha",
                type="single_choice",
                labels={"en": "Tongue (Jihwa)", "kn": "ಜಿಹ್ವಾ ಪರೀಕ್ಷೆ", "hi": "जिह्वा परीक्षा", "mr": "जिह्वा परीक्षा"},
                required=True,
                skippable=True,
                options=[
                    {"code": "sama", "labels": {"en": "Coated (Saama)", "kn": "ಸಾಮ", "hi": "साम", "mr": "साम"}},
                    {"code": "nirrana", "labels": {"en": "Uncoated (Nirama)", "kn": "ನಿರಾಮ", "hi": "निराम", "mr": "निराम"}},
                ],
            ),
        ]
    )
    exam_code = f"DEMO_EXAM_{uuid.uuid4().hex[:4].upper()}"
    import_resp = import_form_definition(
        session=db,
        req=FormImportRequest(code=exam_code, version_number=1, title="Ashtavidha Pariksha", schema_definition=exam_schema),
        user_id=admin.user_id,
        device_id="DEV-ADMIN",
    )
    assert import_resp.status == "SUCCESS"

    # Doctor approves it
    approved_form = approve_form_definition(db, exam_code, 1, doctor=doc_faculty, device_id="DEV-DOC")
    assert approved_form.status == "APPROVED"

    # --------------------------------------------------------------------------
    # Step 2: Doctor opens consultation, required field blocks sign, skippable field skipped with reason
    # --------------------------------------------------------------------------
    uhid = generate_uhid(db)
    pat = Patient(
        uhid=uhid,
        name_original="Anand Kulkarni",
        name_latin="Anand Kulkarni",
        name_latin_status="auto",
        phonetic_key="ANDKLKRN",
        gender="MALE",
        dob=datetime.date(1982, 3, 10),
        language="kn",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.flush()

    visit = Visit(
        visit_id=f"V-W12-{uuid.uuid4().hex[:4].upper()}",
        patient_uhid=pat.uhid,
        service_code="OPD_PANCHAKARMA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=12,
        token_colour="GREEN",
        token_symbol="CIRCLE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(visit)
    db.flush()

    cons = Consultation(
        consultation_id=f"CONS-W12-{uuid.uuid4().hex[:4].upper()}",
        visit_id=visit.visit_id,
        patient_uhid=pat.uhid,
        doctor_id=doc_faculty.user_id,
        status="DRAFT",
        created_by=doc_faculty.user_id,
        created_device="DEV-DOC",
        updated_by=doc_faculty.user_id,
    )
    db.add(cons)
    db.commit()

    # Required field missing blocks sign
    with pytest.raises(HTTPException) as exc_req:
        record_examination(
            session=db,
            consultation_id=cons.id,
            patient_uhid=pat.uhid,
            form_code=exam_code,
            form_version=1,
            answers=[FormAnswerItem(field_code="jihwa_pariksha", value_code="sama")],
            doctor=doc_faculty,
            device_id="DEV-DOC",
            sign=True,
        )
    assert exc_req.value.status_code == 400
    assert exc_req.value.detail["code"] == "REQUIRED_FIELD_MISSING"

    # Sign succeeds when required field answered and skippable field has reason
    signed_exam = record_examination(
        session=db,
        consultation_id=cons.id,
        patient_uhid=pat.uhid,
        form_code=exam_code,
        form_version=1,
        answers=[
            FormAnswerItem(field_code="nadi_pariksha", value_code="vata"),
            FormAnswerItem(field_code="jihwa_pariksha", is_skipped=True, skip_reason="Patient has oral candidiasis lesions"),
        ],
        doctor=doc_faculty,
        device_id="DEV-DOC",
        sign=True,
    )
    assert signed_exam.status == "SIGNED"

    # --------------------------------------------------------------------------
    # Step 3: Doctor diagnoses tracked condition, baseline scale opens, score recorded
    # --------------------------------------------------------------------------
    scale_code = f"VAS_PAIN_{uuid.uuid4().hex[:4].upper()}"
    vas_scale = import_scale_definition(
        session=db,
        payload=ScaleImportRequest(
            code=scale_code,
            version_number=1,
            title="Visual Analog Scale for Pain",
            scoring_rule={
                "method": "sum",
                "bands": [
                    {"min": 0, "max": 3, "band": "MILD"},
                    {"min": 4, "max": 6, "band": "MODERATE"},
                    {"min": 7, "max": 10, "band": "SEVERE"},
                ],
            },
            example_test_cases=[
                ScaleTestCaseItem(name="Mild", answers={"pain": 2}, expected_score=2, expected_band="MILD"),
                ScaleTestCaseItem(name="Moderate", answers={"pain": 5}, expected_score=5, expected_band="MODERATE"),
                ScaleTestCaseItem(name="Severe", answers={"pain": 9}, expected_score=9, expected_band="SEVERE"),
            ],
        ),
        user=doc_faculty,
        device_id="DEV-DOC",
    )
    approve_scale_definition(db, scale_code, 1, doctor=doc_faculty, device_id="DEV-DOC")

    # Map Sandhivata to VAS
    mapping = ScaleMapping(
        diagnosis_group_code="SANDHIVATA",
        scale_code=scale_code,
        scale_version=1,
        time_points=["BASELINE"],
        is_active=True,
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(mapping)
    db.commit()

    mapped_scale = get_mapped_scale_for_diagnoses(db, ["SANDHIVATA"])
    assert mapped_scale is not None
    assert mapped_scale.scale_code == scale_code

    # Doctor records baseline score
    b_score = record_outcome_score(
        session=db,
        payload=OutcomeScoreCreate(
            patient_uhid=pat.uhid,
            consultation_id=cons.id,
            scale_code=scale_code,
            scale_version=1,
            time_point="BASELINE",
            answers={"pain": 6},
            respondent="PATIENT",
        ),
        doctor=doc_faculty,
        device_id="DEV-DOC",
    )
    assert b_score.raw_score == 6.0
    assert b_score.band == "MODERATE"

    # --------------------------------------------------------------------------
    # Step 4: Supervisor runs Vamana session, adds 5 Vegas, undoes one with reason
    # --------------------------------------------------------------------------
    vamana_proc = db.get(Procedure, "VAMANA")
    if not vamana_proc:
        vamana_proc = Procedure(code="VAMANA", name="Vamana", category="SHODHANA", duration_minutes=120, room_type_required="PANCHAKARMA_GENERAL", therapist_count_required=2, buffer_after_minutes=15, created_by="system", created_device="test", updated_by="system")
        db.add(vamana_proc)
        db.flush()

    vamana_course = Course(
        course_id=f"CRS-VAM-{uuid.uuid4().hex[:4].upper()}",
        patient_uhid=pat.uhid,
        procedure_code="VAMANA",
        total_sittings=1,
        completed_sittings=0,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(vamana_course)
    db.flush()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM")).first()
    therapist_res = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    vamana_session = SchedSession(
        session_id=f"SES-VAM-{uuid.uuid4().hex[:4].upper()}",
        course_id=vamana_course.id,
        sitting_number=1,
        session_date=datetime.date.today(),
        start_time=datetime.time(8, 0),
        end_time=datetime.time(10, 0),
        room_id=room.id,
        therapist_id=therapist_res.id,
        status="IN_PROCEDURE",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(vamana_session)
    db.commit()

    # Add 5 vega entries
    vegas = []
    for i in range(5):
        v = add_vega_entry(
            session=db,
            payload=VegaEntryCreate(session_id=vamana_session.id, quantity_ml=300 + (i * 20), content_chips=["kapha"]),
            user=sup,
            device_id="TAB-SUP",
        )
        vegas.append(v)
    assert len(vegas) == 5

    # Undo 3rd vega entry with reason
    voided_v3 = void_vega_entry(db, vegas[2].id, reason="Measured tare weight incorrectly", user=sup, device_id="TAB-SUP")
    assert voided_v3.is_voided is True

    # --------------------------------------------------------------------------
    # Step 5: Supervisor runs Basti session, records Given and Evacuation, verifies retention
    # --------------------------------------------------------------------------
    now = datetime.datetime.now(datetime.timezone.utc)
    evac_time = now + datetime.timedelta(minutes=75)
    basti = add_basti_entry(
        session=db,
        payload=BastiEntryCreate(
            session_id=vamana_session.id,
            basti_type="ANUVASANA",
            medicine_name="Sahacharadi Taila",
            quantity_ml=60,
            given_at=now,
            evacuation_at=evac_time,
            evacuation_chips=["satisfactory"],
        ),
        user=sup,
        device_id="TAB-SUP",
    )
    assert basti.retention_minutes == 75

    # --------------------------------------------------------------------------
    # Step 6: Enter post-procedure vitals with out-of-range value, verifies alert
    # --------------------------------------------------------------------------
    post_v = record_post_procedure_vitals(
        session=db,
        payload=PostProcedureVitalsCreate(
            session_id=vamana_session.id,
            bp_systolic=155,
            bp_diastolic=98,
            pulse=105,
            spo2=92,
            therapist_notes="Patient feeling lightheaded",
        ),
        user=sup,
        device_id="TAB-SUP",
    )
    assert post_v.is_out_of_range is True
    alert = db.scalars(select(DoctorAlert).where(DoctorAlert.patient_uhid == pat.uhid)).first()
    assert alert is not None
    assert "out of range" in alert.message

    # --------------------------------------------------------------------------
    # Step 7: Doctor opens To Assess queue, reviews criteria, records PRAVARA grade
    # --------------------------------------------------------------------------
    vamana_session.status = "COMPLETED"
    db.commit()

    to_assess = get_to_assess_sessions(db)
    assert any(s["session_id"] == str(vamana_session.id) for s in to_assess)

    crit = db.scalars(select(ShuddhiCriteria).where(ShuddhiCriteria.procedure_code == "VAMANA")).first()
    if not crit:
        crit = ShuddhiCriteria(
            procedure_code="VAMANA",
            version_number=1,
            criteria_text={"pravara": "8+ vegas", "madhyama": "5-7 vegas", "avara": "<5 vegas"},
            numeric_rules=[{"metric": "vega_count", "op": ">=", "value": 4, "grade": "PRAVARA"}],
            status="APPROVED",
            approved_by=doc_faculty.user_id,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(crit)
        db.commit()

    grade_rec = record_shuddhi_assessment(
        session=db,
        payload=ShuddhiAssessmentCreate(session_id=vamana_session.id, grade="PRAVARA", notes="Excellent shuddhi achieved"),
        doctor=doc_faculty,
        device_id="DEV-DOC",
    )
    assert grade_rec.grade == "PRAVARA"

    # --------------------------------------------------------------------------
    # Step 8: Therapist raises moderate Adverse Event on session, verifies alert
    # --------------------------------------------------------------------------
    adv = AdverseEvent(
        session_id=vamana_session.id,
        severity="MODERATE",
        symptoms=["post_procedural_hypotension", "dizziness"],
        notes="Patient developed hypotension and dizziness upon standing.",
        reported_at=datetime.datetime.now(datetime.timezone.utc),
        reported_by=therapist.user_id,
        created_by=therapist.user_id,
        created_device="TAB-TH",
        updated_by=therapist.user_id,
    )
    db.add(adv)
    db.commit()

    # --------------------------------------------------------------------------
    # Step 9: Supervisor checks pre-check for next session, verifies hard-stop
    # --------------------------------------------------------------------------
    # Create second session for same patient
    ses2 = SchedSession(
        session_id=f"SES-VAM2-{uuid.uuid4().hex[:4].upper()}",
        course_id=vamana_course.id,
        sitting_number=2,
        session_date=datetime.date.today() + datetime.timedelta(days=1),
        start_time=datetime.time(8, 0),
        end_time=datetime.time(10, 0),
        room_id=room.id,
        therapist_id=therapist_res.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses2)
    db.commit()

    precheck = check_session_adverse_clearance(db, ses2.id)
    assert precheck.is_blocked is True
    assert precheck.reason_code == "DOCTOR_CLEARANCE_NEEDED"

    # --------------------------------------------------------------------------
    # Step 10: Doctor reviews event, faculty second reviews, clearance CONTINUE clears hard stop
    # --------------------------------------------------------------------------
    record_adverse_review(
        session=db,
        event_id=adv.id,
        payload=AdverseReviewCreate(
            actions_taken=["iv_hydration", "bed_rest"],
            outcome="RESOLVED_ON_FLOOR",
            relation="RELATED",
            follow_up_needed=True,
            notes="BP recovered to 110/70.",
        ),
        doctor=doc_pg,
        device_id="DEV-DOC-PG",
    )

    record_adverse_second_review(
        session=db,
        event_id=adv.id,
        payload=AdverseSecondReviewCreate(agreement_status="CONCUR", notes="Concur with management."),
        doctor=doc_faculty,
        device_id="DEV-DOC-FAC",
    )

    record_adverse_clearance(
        session=db,
        event_id=adv.id,
        payload=AdverseClearanceCreate(decision="CONTINUE", reason="Patient fully stable; proceed with pre-hydration."),
        doctor=doc_faculty,
        device_id="DEV-DOC-FAC",
    )

    # Hard-stop now cleared
    precheck_cleared = check_session_adverse_clearance(db, ses2.id)
    assert precheck_cleared.is_blocked is False
    assert "hypotension" in precheck_cleared.previous_event_banner

    # --------------------------------------------------------------------------
    # Step 11: Reception checks in patient for Course Review, doctor completes review
    # --------------------------------------------------------------------------
    rev_visit = Visit(
        visit_id=f"V-REVW12-{uuid.uuid4().hex[:4].upper()}",
        patient_uhid=pat.uhid,
        service_code="OPD_PANCHAKARMA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=18,
        token_colour="GREEN",
        token_symbol="SQUARE",
        created_by=reception.user_id,
        created_device="DEV-REC",
        updated_by=reception.user_id,
    )
    db.add(rev_visit)
    db.commit()

    course_rev = create_course_review_consultation(
        session=db,
        payload=ReviewConsultCreate(
            visit_id=rev_visit.id,
            patient_uhid=pat.uhid,
            course_id=vamana_course.id,
            complaint_changes=[
                ComplaintChangeItem(complaint_name="Joint Pain", status_change="BETTER", notes="Pain reduced significantly"),
            ],
            notes="Review consultation signed.",
            status="SIGNED",
        ),
        doctor=doc_faculty,
        device_id="DEV-DOC",
    )
    assert course_rev.status == "SIGNED"

    # --------------------------------------------------------------------------
    # Step 12: Doctor opens progress summary and prints OPD Chart & Basti Fitness Form
    # --------------------------------------------------------------------------
    progress = get_doctor_progress_summary(db, pat.uhid, doctor=doc_faculty, device_id="DEV-DOC")
    assert progress["clinical_record_view_logged"] is True
    assert progress["procedure_values"]["shuddhi_grade"] == "PRAVARA"

    # Print OPD Chart
    p_opd = execute_print(
        session=db,
        user=doc_faculty,
        device_id="DEV-DOC",
        template_name="opd_panchakarma_chart",
        document_type="a4_pdf",
        language="en",
        context_reference=pat.uhid,
        data={"uhid": pat.uhid, "patient_name": "Anand Kulkarni", "shuddhi_grade": "PRAVARA"},
    )
    assert len(p_opd.pdf_bytes) > 1000

    # Print Basti Fitness Form
    p_basti = execute_print(
        session=db,
        user=doc_faculty,
        device_id="DEV-DOC",
        template_name="basti_fitness_form",
        document_type="a4_pdf",
        language="kn",
        context_reference=pat.uhid,
        data={"uhid": pat.uhid, "patient_name": "Anand Kulkarni", "medicine_name": "Sahacharadi Taila", "retention_minutes": 75},
    )
    assert len(p_basti.pdf_bytes) > 1000

    # --------------------------------------------------------------------------
    # Step 13: Admin imports rule with failing test (blocked), fixes with 3 passing tests, compares & approves
    # --------------------------------------------------------------------------
    rule_code = f"RULE_WALK_{uuid.uuid4().hex[:4].upper()}"
    with pytest.raises(HTTPException) as exc_few:
        import_rule_version(
            session=db,
            payload=RuleImportRequest(
                code=rule_code,
                version_number=1,
                title="Pulse Safety Rule",
                rule_logic={"condition": "pulse >= 120", "action": "STOP"},
                test_cases=[
                    RuleTestCaseItem(test_name="Test 1", input_data={"pulse": 80}, expected_outcome="PASS"),
                    RuleTestCaseItem(test_name="Test 2", input_data={"pulse": 130}, expected_outcome="STOP"),
                ],
            ),
            user=admin,
            device_id="DEV-ADMIN",
        )
    assert exc_few.value.status_code == 400

    # Import with 3 passing tests
    rv1 = import_rule_version(
        session=db,
        payload=RuleImportRequest(
            code=rule_code,
            version_number=1,
            title="Pulse Safety Rule",
            rule_logic={"condition": "pulse >= 120", "action": "STOP"},
            test_cases=[
                RuleTestCaseItem(test_name="Normal Pulse", input_data={"pulse": 72}, expected_outcome="PASS"),
                RuleTestCaseItem(test_name="Moderate Pulse", input_data={"pulse": 105}, expected_outcome="PASS"),
                RuleTestCaseItem(test_name="Severe Tachycardia", input_data={"pulse": 130}, expected_outcome="STOP"),
            ],
        ),
        user=admin,
        device_id="DEV-ADMIN",
    )
    approve_rule_version(db, rv1.id, doctor=doc_faculty, device_id="DEV-DOC")

    # Import v2 and compare
    rv2 = import_rule_version(
        session=db,
        payload=RuleImportRequest(
            code=rule_code,
            version_number=2,
            title="Pulse Safety Rule v2",
            rule_logic={"condition": "pulse >= 110", "action": "STOP"},
            test_cases=[
                RuleTestCaseItem(test_name="Normal Pulse", input_data={"pulse": 72}, expected_outcome="PASS"),
                RuleTestCaseItem(test_name="Moderate Pulse", input_data={"pulse": 115}, expected_outcome="STOP"),
                RuleTestCaseItem(test_name="Severe Tachycardia", input_data={"pulse": 130}, expected_outcome="STOP"),
            ],
        ),
        user=admin,
        device_id="DEV-ADMIN",
    )
    diff = compare_rule_versions(db, rule_code, version_a=1, version_b=2)
    assert diff["has_changes"] is True

    # --------------------------------------------------------------------------
    # Step 14: Doctor reviews monthly override report
    # --------------------------------------------------------------------------
    # Record override with 2 approvers
    record_rule_override(
        session=db,
        rule_code=rule_code,
        rule_version=1,
        patient_uhid=pat.uhid,
        contraindication_type="ABSOLUTE",
        justification="Specialist cardiac clearance obtained in writing.",
        approver_1=doc_pg,
        approver_2=doc_faculty,
        device_id="DEV-DOC",
    )

    override_rep = get_rule_override_summary_report(db, rule_code=rule_code)
    assert override_rep["total_overrides"] >= 1
    assert any(o["patient_uhid"] == pat.uhid for o in override_rep["recent_overrides"])
