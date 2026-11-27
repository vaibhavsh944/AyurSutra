"""Milestone 4A Acceptance Test Suite: Content and Procedure Records (WP4.1 - WP4.6).

Verifies PRD Section 13 Acceptance Tests:
1. Form Import Validation: missing translations, duplicate codes, broken visibility rules refused.
2. Approval Gate: Unapproved form cannot be shown in PRODUCTION.
3. Answer Versioning: Every stored answer carries exact form version, historical display preserved.
4. Examination Required Fields: Blocks sign if missing; skipped fields require reason.
5. Vega Append-Only & Limits: 1-3000ml enforced at DB & API levels, void retains original.
6. Basti Retention Time: Derived from server times, negative/excessive rejected, void retains original.
7. Post-Procedure Vitals: Out-of-range triggers DoctorAlert for on-duty doctor.
8. Shuddhi Assessment: To Assess queue, KLE criteria display, advisory line, doctor grade, addendum.
9. Printable Forms: OPD Panchakarma Chart & Basti Fitness Form in 4 languages with reprint marking.
"""

from __future__ import annotations

import datetime
import uuid
import pytest
from backend.app.core.security import hash_pin
from backend.app.services.id_service import generate_uhid
from backend.app.db.session import SyncSessionLocal
from backend.app.models.clinical import Consultation
from backend.app.models.clinical_depth import (
    BastiEntry,
    ExamRecord,
    FormAnswer,
    PostProcedureVitals,
    ShuddhiAssessment,
    ShuddhiCriteria,
    VegaEntry,
)
from backend.app.models.depth_scheduling import DoctorAlert
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.rules_forms import FormDefinition
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical_depth import (
    BastiEntryCreate,
    ExamRecordCreate,
    FormAnswerItem,
    FormFieldDefinition,
    FormImportRequest,
    FormSchemaDefinition,
    PostProcedureVitalsCreate,
    ShuddhiAddendumCreate,
    ShuddhiAssessmentCreate,
    VegaEntryCreate,
)
from backend.app.services.form_engine import (
    approve_form_definition,
    get_active_form_definition,
    import_form_definition,
    record_examination,
)
from backend.app.services.print_service import execute_print
from backend.app.services.procedure_records import (
    add_basti_entry,
    add_shuddhi_addendum,
    add_vega_entry,
    get_session_vega_entries,
    get_to_assess_sessions,
    record_post_procedure_vitals,
    record_shuddhi_assessment,
    void_basti_entry,
    void_vega_entry,
)
from pydantic import ValidationError
from fastapi import HTTPException


@pytest.fixture
def db():
    session = SyncSessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def doctor_user(db):
    user = db.scalars(select(AppUser).where(AppUser.user_id == "doc_faculty")).first()
    if not user:
        user = AppUser(
            user_id="doc_faculty",
            name="Dr. Anita Desai",
            role_id="DOCTOR",
            language="en",
            active=True,
            pin_hash=hash_pin("123456"),
            on_duty=True,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(user)
        db.commit()
    return user


@pytest.fixture
def supervisor_user(db):
    user = db.scalars(select(AppUser).where(AppUser.user_id == "sup_floor")).first()
    if not user:
        user = AppUser(
            user_id="sup_floor",
            name="Kavita Rao",
            role_id="SUPERVISOR",
            language="en",
            active=True,
            pin_hash=hash_pin("123456"),
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(user)
        db.commit()
    return user


@pytest.fixture
def sample_patient(db):
    uhid = generate_uhid(db)
    patient = Patient(
        uhid=uhid,
        name_original="Ramesh Kumar",
        name_latin="Ramesh Kumar",
        name_latin_status="auto",
        phonetic_key="RMSHKMR",
        gender="MALE",
        dob=datetime.date(1980, 5, 15),
        language="kn",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(patient)
    db.commit()
    return patient


@pytest.fixture
def sample_session(db, sample_patient):
    # Ensure VAMANA procedure exists
    proc = db.get(Procedure, "VAMANA")
    if not proc:
        proc = Procedure(
            code="VAMANA",
            name="Vamana Karma",
            category="SHODHANA",
            duration_minutes=120,
            room_type_required="PANCHAKARMA_DELUXE",
            therapist_count_required=2,
            buffer_after_minutes=15,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(proc)
        db.flush()

    course = Course(
        course_id=f"CRS-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=sample_patient.uhid,
        procedure_code="VAMANA",
        total_sittings=1,
        completed_sittings=0,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(course)
    db.flush()

    room = db.scalars(select(Resource).where(Resource.type == "ROOM")).first()
    therapist = db.scalars(select(Resource).where(Resource.type == "THERAPIST")).first()

    today = datetime.date.today()
    ses = SchedSession(
        session_id=f"SES-{uuid.uuid4().hex[:6].upper()}",
        course_id=course.id,
        sitting_number=1,
        session_date=today,
        start_time=datetime.time(9, 0),
        end_time=datetime.time(11, 0),
        room_id=room.id,
        therapist_id=therapist.id,
        status="IN_PROCEDURE",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(ses)
    db.commit()
    return ses


from sqlalchemy import select


# ==============================================================================
# 1. Form Engine Validation & Approval Tests (WP4.1)
# ==============================================================================

def test_form_import_validation_rejects_missing_translation_duplicate_code_broken_visibility(db, doctor_user):
    """Importing a form with missing translation, duplicate code, or broken visibility is rejected with list of errors."""
    bad_schema = FormSchemaDefinition(
        fields=[
            FormFieldDefinition(
                code="nadi",
                type="single_choice",
                labels={"en": "Pulse", "kn": "ನಾಡಿ"},  # Missing hi, mr
                required=True,
                options=[{"code": "vata", "labels": {"en": "Vata", "kn": "ವಾತ"}}],  # Missing hi, mr
            ),
            FormFieldDefinition(
                code="nadi",  # Duplicate code
                type="text",
                labels={"en": "Pulse Note", "kn": "ಟಿಪ್ಪಣಿ", "hi": "टिप्पणी", "mr": "टीप"},
            ),
            FormFieldDefinition(
                code="sub_pulse",
                type="text",
                labels={"en": "Sub Pulse", "kn": "ಉಪ ನಾಡಿ", "hi": "उप नाड़ी", "mr": "उप नाडी"},
                visibility_rule={"field": "non_existent_field", "op": "eq", "value": "vata"},  # Broken visibility
            ),
            FormFieldDefinition(
                code="bad_type_field",
                type="invalid_type",  # Unknown type
                labels={"en": "Bad", "kn": "ಕೆಟ್ಟ", "hi": "खराब", "mr": "वाईट"},
            ),
        ]
    )

    req = FormImportRequest(
        code="TEST_FORM_ERR",
        version_number=1,
        title="Invalid Form",
        schema_definition=bad_schema,
    )

    resp = import_form_definition(db, req, user_id=doctor_user.user_id, device_id="TEST-DEV")
    assert resp.status == "REJECTED"
    assert len(resp.validation_errors) >= 4
    # Verify specific error messages
    err_str = " ".join(resp.validation_errors)
    assert "Duplicate field code 'nadi'" in err_str
    assert "missing required translations" in err_str
    assert "broken visibility rule referencing non-existent field" in err_str
    assert "Unknown field type 'invalid_type'" in err_str


def test_unapproved_form_version_not_shown_to_doctors_until_approved(db, doctor_user):
    """An unapproved form version cannot be shown to doctors in PRODUCTION."""
    valid_schema = FormSchemaDefinition(
        fields=[
            FormFieldDefinition(
                code="agni",
                type="single_choice",
                labels={"en": "Digestive Fire", "kn": "ಜಠರಾಗ್ನಿ", "hi": "जठराग्नि", "mr": "जठराग्नी"},
                required=True,
                options=[
                    {"code": "sama", "labels": {"en": "Sama", "kn": "ಸಮ", "hi": "सम", "mr": "सम"}},
                    {"code": "visham", "labels": {"en": "Vishama", "kn": "ವಿಷಮ", "hi": "विषम", "mr": "विषम"}},
                ],
            )
        ]
    )

    code = f"EXAM_TEST_{uuid.uuid4().hex[:6]}"
    req = FormImportRequest(code=code, version_number=1, title="Ayurvedic Exam", schema_definition=valid_schema)

    import_resp = import_form_definition(db, req, user_id="admin", device_id="DEV-ADMIN-01")
    assert import_resp.status == "SUCCESS"

    # In production mode (allow_draft=False), active form should be None
    active = get_active_form_definition(db, code, allow_draft=False)
    assert active is None

    # Draft view allowed if explicitly asked
    draft = get_active_form_definition(db, code, allow_draft=True)
    assert draft is not None
    assert draft.status == "DRAFT"

    # Doctor approves form
    approved = approve_form_definition(db, code, 1, doctor=doctor_user, device_id="DEV-DOC-01")
    assert approved.status == "APPROVED"
    assert approved.approved_by == doctor_user.user_id

    # Now visible to production doctors
    active_now = get_active_form_definition(db, code, allow_draft=False)
    assert active_now is not None
    assert active_now.version_number == 1


# ==============================================================================
# 2. Examination Required & Skippable Fields (WP4.2)
# ==============================================================================

def test_examination_required_field_blocks_sign_and_skip_requires_reason(db, doctor_user, sample_patient):
    """A required examination field blocks Sign; a skipped field stores its reason."""
    code = f"EXAM_REQ_{uuid.uuid4().hex[:6]}"
    schema = FormSchemaDefinition(
        fields=[
            FormFieldDefinition(
                code="nadi",
                type="single_choice",
                labels={"en": "Nadi", "kn": "ನಾಡಿ", "hi": "नाड़ी", "mr": "नाडी"},
                required=True,
                options=[{"code": "vata", "labels": {"en": "Vata", "kn": "ವಾತ", "hi": "वात", "mr": "वात"}}],
            ),
            FormFieldDefinition(
                code="sparsha",
                type="text",
                labels={"en": "Sparsha", "kn": "ಸ್ಪರ್ಶ", "hi": "स्पर्श", "mr": "स्पर्श"},
                required=True,
                skippable=True,
            ),
        ]
    )
    import_form_definition(db, FormImportRequest(code=code, version_number=1, title="Pariksha", schema_definition=schema), "admin", "DEV")
    approve_form_definition(db, code, 1, doctor_user, "DEV")

    visit_id = f"V-261123-{uuid.uuid4().hex[:4].upper()}"
    visit = Visit(
        visit_id=visit_id,
        patient_uhid=sample_patient.uhid,
        service_code="OPD_PANCHAKARMA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=1,
        token_colour="GREEN",
        token_symbol="CIRCLE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(visit)
    db.flush()

    cons_id = f"CONS-261123-{uuid.uuid4().hex[:4].upper()}"
    consultation = Consultation(
        consultation_id=cons_id,
        visit_id=visit_id,
        patient_uhid=sample_patient.uhid,
        doctor_id=doctor_user.user_id,
        status="DRAFT",
        created_by=doctor_user.user_id,
        created_device="DEV",
        updated_by=doctor_user.user_id,
    )
    db.add(consultation)
    db.commit()

    # Attempt sign with missing required field 'nadi'
    with pytest.raises(HTTPException) as exc_info:
        record_examination(
            session=db,
            consultation_id=consultation.id,
            patient_uhid=sample_patient.uhid,
            form_code=code,
            form_version=1,
            answers=[FormAnswerItem(field_code="sparsha", value_text="Snigdha")],
            doctor=doctor_user,
            device_id="DEV",
            sign=True,
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "REQUIRED_FIELD_MISSING"

    # Attempt skip without reason
    with pytest.raises(HTTPException) as exc_info2:
        record_examination(
            session=db,
            consultation_id=consultation.id,
            patient_uhid=sample_patient.uhid,
            form_code=code,
            form_version=1,
            answers=[
                FormAnswerItem(field_code="nadi", value_code="vata"),
                FormAnswerItem(field_code="sparsha", is_skipped=True, skip_reason=""),  # empty reason
            ],
            doctor=doctor_user,
            device_id="DEV",
            sign=True,
        )
    assert exc_info2.value.status_code == 400
    assert exc_info2.value.detail["code"] == "SKIP_REASON_REQUIRED"

    # Sign successfully when skippable field has reason
    exam = record_examination(
        session=db,
        consultation_id=consultation.id,
        patient_uhid=sample_patient.uhid,
        form_code=code,
        form_version=1,
        answers=[
            FormAnswerItem(field_code="nadi", value_code="vata"),
            FormAnswerItem(field_code="sparsha", is_skipped=True, skip_reason="Severe burn dressing over extremities"),
        ],
        doctor=doctor_user,
        device_id="DEV",
        sign=True,
    )
    assert exam.status == "SIGNED"
    assert exam.signed_at is not None

    # Verify answers stored with exact form_version
    ans_list = db.scalars(select(FormAnswer).where(FormAnswer.consultation_id == consultation.id)).all()
    assert len(ans_list) == 2
    for a in ans_list:
        assert a.form_version == 1
        if a.field_code == "sparsha":
            assert a.is_skipped is True
            assert a.skip_reason == "Severe burn dressing over extremities"


# ==============================================================================
# 3. Vega Entries: Append-Only, Limits, and Void (WP4.3)
# ==============================================================================

def test_vega_entries_running_number_limits_and_void(db, supervisor_user, sample_session):
    """Vega entries are append-only. Limits (1-3000ml) enforced. Void retains original row."""
    # 1. Add valid entry 1
    v1 = add_vega_entry(
        session=db,
        payload=VegaEntryCreate(session_id=sample_session.id, quantity_ml=350, content_chips=["pitta", "kapha"]),
        user=supervisor_user,
        device_id="TAB-SUP-01",
    )
    assert v1.vega_number == 1
    assert v1.quantity_ml == 350
    assert v1.is_voided is False

    # 2. Add entry 2
    v2 = add_vega_entry(
        session=db,
        payload=VegaEntryCreate(session_id=sample_session.id, quantity_ml=420, content_chips=["kapha"]),
        user=supervisor_user,
        device_id="TAB-SUP-01",
    )
    assert v2.vega_number == 2

    # 3. Reject quantity outside 1 - 3000 ml
    with pytest.raises((HTTPException, ValidationError)):
        add_vega_entry(
            session=db,
            payload=VegaEntryCreate(session_id=sample_session.id, quantity_ml=0),
            user=supervisor_user,
            device_id="TAB-SUP-01",
        )

    with pytest.raises((HTTPException, ValidationError)):
        add_vega_entry(
            session=db,
            payload=VegaEntryCreate(session_id=sample_session.id, quantity_ml=3500),
            user=supervisor_user,
            device_id="TAB-SUP-01",
        )

    # 4. Void entry 2 with mandatory reason
    with pytest.raises(HTTPException):
        void_vega_entry(db, v2.id, reason="", user=supervisor_user, device_id="TAB-SUP-01")

    voided = void_vega_entry(db, v2.id, reason="Measured tare weight incorrectly", user=supervisor_user, device_id="TAB-SUP-01")
    assert voided.is_voided is True
    assert voided.void_reason == "Measured tare weight incorrectly"
    assert voided.voided_at is not None

    # Verify both rows remain in database for auditor visibility
    all_vegas = get_session_vega_entries(db, sample_session.id)
    assert len(all_vegas) == 2
    assert any(v.is_voided for v in all_vegas)
    assert any(not v.is_voided for v in all_vegas)


# ==============================================================================
# 4. Basti Entries: Retention Time Calculation & Negative Rejection (WP4.3)
# ==============================================================================

def test_basti_entry_retention_time_and_negative_rejection(db, supervisor_user, sample_session):
    """Retention time comes from server times and cannot be negative or >24h."""
    now = datetime.datetime.now(datetime.timezone.utc)
    evac_time = now + datetime.timedelta(minutes=45)

    # 1. Valid Basti entry
    basti = add_basti_entry(
        session=db,
        payload=BastiEntryCreate(
            session_id=sample_session.id,
            basti_type="ANUVASANA",
            medicine_name="Mahanarayana Taila",
            quantity_ml=60,
            given_at=now,
            evacuation_at=evac_time,
            evacuation_chips=["satisfactory", "no_flatus"],
        ),
        user=supervisor_user,
        device_id="TAB-SUP-01",
    )
    assert basti.retention_minutes == 45
    assert basti.is_voided is False

    # 2. Negative retention time rejected
    bad_evac = now - datetime.timedelta(minutes=10)
    with pytest.raises(HTTPException) as exc_neg:
        add_basti_entry(
            session=db,
            payload=BastiEntryCreate(
                session_id=sample_session.id,
                basti_type="NIRUHA",
                medicine_name="Dashamoola Kwatha",
                quantity_ml=400,
                given_at=now,
                evacuation_at=bad_evac,
            ),
            user=supervisor_user,
            device_id="TAB-SUP-01",
        )
    assert exc_neg.value.status_code == 400
    assert exc_neg.value.detail["code"] == "NEGATIVE_RETENTION"

    # 3. Void basti entry retains original
    voided = void_basti_entry(db, basti.id, reason="Recorded wrong medicine name", user=supervisor_user, device_id="TAB-SUP-01")
    assert voided.is_voided is True


# ==============================================================================
# 5. Post-Procedure Quick Vitals & Alerts (WP4.4)
# ==============================================================================

def test_out_of_range_post_vitals_triggers_doctor_alert(db, supervisor_user, sample_session):
    """Out-of-range post-procedure vitals alert the on-duty doctor."""
    # Vitals with hypertensive BP (160/105) and low SpO2 (91%)
    payload = PostProcedureVitalsCreate(
        session_id=sample_session.id,
        bp_systolic=160,
        bp_diastolic=105,
        pulse=115,
        spo2=91,
        therapist_notes="Patient complaining of severe dizziness and sweating",
        post_chips=["giddiness", "weakness"],
    )

    vitals = record_post_procedure_vitals(db, payload, user=supervisor_user, device_id="TAB-SUP-01")
    assert vitals.is_out_of_range is True
    assert vitals.alert_sent is True

    # Verify DoctorAlert created
    alert = db.scalars(
        select(DoctorAlert).where(
            DoctorAlert.patient_uhid == sample_session.course.patient_uhid,
            DoctorAlert.alert_type == "OUT_OF_RANGE_POST_VITALS",
        )
    ).first()
    assert alert is not None
    assert "Post-procedure vitals out of range" in alert.message
    assert "BP: 160/105" in alert.message


# ==============================================================================
# 6. Shuddhi Assessment & Criteria Advisory (WP4.5)
# ==============================================================================

def test_shuddhi_assessment_to_assess_queue_and_addendum(db, doctor_user, supervisor_user, sample_session):
    """Completed Vamana session appears on To Assess, doctor grades, change only by addendum."""
    # Complete session and add 8 vega entries
    sample_session.status = "COMPLETED"
    for i in range(8):
        add_vega_entry(
            session=db,
            payload=VegaEntryCreate(session_id=sample_session.id, quantity_ml=300),
            user=supervisor_user,
            device_id="TAB-SUP-01",
        )

    # 1. Session appears in To Assess list
    to_assess = get_to_assess_sessions(db)
    target = next((s for s in to_assess if s["session_id"] == str(sample_session.id)), None)
    assert target is not None
    assert target["vega_count"] == 8
    assert target["total_quantity_ml"] == 2400

    # 2. Add Shuddhi Criteria with numeric rule (>= 8 vegas = PRAVARA)
    crit = db.scalars(select(ShuddhiCriteria).where(ShuddhiCriteria.procedure_code == "VAMANA")).first()
    if not crit:
        crit = ShuddhiCriteria(
            procedure_code="VAMANA",
            version_number=1,
            criteria_text={"pravara": "8+ vegas, bile ended", "madhyama": "5-7 vegas", "avara": "<5 vegas"},
            numeric_rules=[{"metric": "vega_count", "op": ">=", "value": 8, "grade": "PRAVARA"}],
            status="APPROVED",
            approved_by=doctor_user.user_id,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(crit)
        db.commit()

    # 3. Doctor records grade
    assessment = record_shuddhi_assessment(
        session=db,
        payload=ShuddhiAssessmentCreate(session_id=sample_session.id, grade="PRAVARA", notes="Excellent shuddhi"),
        doctor=doctor_user,
        device_id="DEV-DOC-01",
    )
    assert assessment.grade == "PRAVARA"
    assert "Meets criteria for PRAVARA" in assessment.advisory_result

    # Session is now removed from To Assess
    to_assess_after = get_to_assess_sessions(db)
    assert not any(s["session_id"] == str(sample_session.id) for s in to_assess_after)

    # 4. Direct grade change blocked: must use addendum
    with pytest.raises(HTTPException) as exc_dup:
        record_shuddhi_assessment(
            session=db,
            payload=ShuddhiAssessmentCreate(session_id=sample_session.id, grade="MADHYAMA"),
            doctor=doctor_user,
            device_id="DEV-DOC-01",
        )
    assert exc_dup.value.status_code == 409

    # Add dated addendum
    updated = add_shuddhi_addendum(
        session=db,
        assessment_id=assessment.id,
        payload=ShuddhiAddendumCreate(
            addendum_notes="Re-evaluated patient post-rest; slight ama remains.",
            grade="MADHYAMA",
        ),
        doctor=doctor_user,
        device_id="DEV-DOC-01",
    )
    assert updated.grade == "MADHYAMA"
    assert "Re-evaluated patient post-rest" in updated.addendum_notes
    assert updated.addendum_by == doctor_user.user_id


# ==============================================================================
# 7. Print Tests: OPD Chart & Basti Fitness Form in 4 Languages (WP4.6)
# ==============================================================================

def test_print_opd_chart_and_basti_fitness_form_in_four_languages_with_reprint(db, doctor_user):
    """The OPD Panchakarma Chart and Basti Fitness Form print in en, kn, hi, mr with reprint marking."""
    for lang in ["en", "kn", "hi", "mr"]:
        # Print OPD Chart
        p1 = execute_print(
            session=db,
            user=doctor_user,
            device_id="DEV-DOC-01",
            template_name="opd_panchakarma_chart",
            document_type="a4_pdf",
            language=lang,
            context_reference=f"OPD-TEST-{lang}-{uuid.uuid4().hex[:4]}",
            data={
                "uhid": "UHID-DEMO-001",
                "patient_name": "Suresh Rao",
                "age": 52,
                "gender": "M",
                "doctor_name": doctor_user.name,
                "shuddhi_grade": "PRAVARA",
            },
        )
        assert len(p1.pdf_bytes) > 1000
        assert p1.print_log.is_reprint is False

        # Reprint OPD Chart
        p1_reprint = execute_print(
            session=db,
            user=doctor_user,
            device_id="DEV-DOC-01",
            template_name="opd_panchakarma_chart",
            document_type="a4_pdf",
            language=lang,
            context_reference=p1.print_log.context_reference,
            data={"uhid": "UHID-DEMO-001"},
            is_reprint_requested=True,
        )
        assert p1_reprint.print_log.is_reprint is True
        assert p1_reprint.print_log.reprint_count >= 1

        # Print Basti Fitness Form
        p2 = execute_print(
            session=db,
            user=doctor_user,
            device_id="DEV-DOC-01",
            template_name="basti_fitness_form",
            document_type="a4_pdf",
            language=lang,
            context_reference=f"BASTI-TEST-{lang}-{uuid.uuid4().hex[:4]}",
            data={
                "uhid": "UHID-DEMO-002",
                "patient_name": "Ananya Joshi",
                "basti_type": "ANUVASANA",
                "medicine_name": "Ksheerabala 101",
                "quantity_ml": 60,
                "retention_minutes": 180,
            },
        )
        assert len(p2.pdf_bytes) > 1000
        assert p2.print_log.is_reprint is False
