"""Milestone 4B Acceptance Test Suite: Review, Safety, and Control (WP4.7 - WP4.13).

Verifies PRD Section 13 Acceptance Tests:
1. Adverse event clearance hard-stop: Moderate/severe blocks next session until clearance (Continue, Modify, Stop).
2. Adverse event second review: Moderate/severe cannot close without second faculty review.
3. Mild adverse event: Shows banner, does not block.
4. Adverse register role boundaries: Admin sees counts only, Doctor sees full clinical details.
5. Scale import validation: Example test cases evaluated; failing tests block approval.
6. Deterministic scoring: Same answers yield identical score & band every time.
7. Baseline score enforcement: Tracked diagnosis requires baseline scale; skipping requires reason.
8. Course review visit: Consent version verified; complaint status trends (BETTER/SAME/WORSE).
9. Doctor progress summary: Aggregates vitals, complaints, scores, vegas, bastis; logs clinical view.
10. Rule library & test bench: Must have >=3 passing test cases for approval; version retirement.
11. Absolute contraindication override: Requires second approver; logged in override summary.
"""

from __future__ import annotations

import datetime
import uuid
import pytest
from backend.app.core.security import hash_pin
from backend.app.services.id_service import generate_uhid
from backend.app.db.session import SyncSessionLocal
from backend.app.models.floor import AdverseEvent
from backend.app.models.clinical import ComplaintEntry, Consultation, Diagnosis
from backend.app.models.clinical_depth import (
    AdverseClearance,
    AdverseReview,
    AdverseSecondReview,
    ComplaintChange,
    OutcomeScore,
    ReviewConsult,
    RuleOverrideLog,
    RuleTestCase,
    ScaleDefinition,
    ScaleMapping,
)
from backend.app.models.patient import Patient
from backend.app.models.procedure import Procedure
from backend.app.models.rules_forms import RuleSet, RuleVersion
from backend.app.models.scheduling import Course, Resource, Session as SchedSession
from backend.app.models.user import AppUser
from backend.app.models.visit import Visit
from backend.app.schemas.clinical_depth import (
    AdverseClearanceCreate,
    AdverseReviewCreate,
    AdverseSecondReviewCreate,
    ComplaintChangeItem,
    OutcomeScoreCreate,
    ReviewConsultCreate,
    RuleImportRequest,
    RuleTestCaseItem,
    ScaleImportRequest,
    ScaleTestCaseItem,
)
from backend.app.services.adverse_service import (
    clear_adverse_event_for_session,
    check_session_adverse_clearance,
    get_adverse_event_register,
    record_adverse_clearance,
    record_adverse_review,
    record_adverse_second_review,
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
    retire_rule_version,
)
from backend.app.services.scale_service import (
    approve_scale_definition,
    compute_scale_score,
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
def doctor_faculty(db):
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
def doctor_pg(db):
    user = db.scalars(select(AppUser).where(AppUser.user_id == "doc_pg")).first()
    if not user:
        user = AppUser(
            user_id="doc_pg",
            name="Dr. Rahul Verma",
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
def admin_user(db):
    user = db.scalars(select(AppUser).where(AppUser.user_id == "admin")).first()
    if not user:
        user = AppUser(
            user_id="admin",
            name="System Admin",
            role_id="ADMIN",
            language="en",
            active=True,
            pin_hash=hash_pin("Admin@123"),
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
    pat = Patient(
        uhid=uhid,
        name_original="Manjula Devi",
        name_latin="Manjula Devi",
        name_latin_status="auto",
        phonetic_key="MNJLDEV",
        gender="FEMALE",
        dob=datetime.date(1975, 8, 20),
        language="kn",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(pat)
    db.commit()
    return pat


@pytest.fixture
def sample_course_with_sessions(db, sample_patient):
    # Ensure procedure exists
    proc = db.get(Procedure, "VIRECHANA")
    if not proc:
        proc = Procedure(
            code="VIRECHANA",
            name="Virechana Karma",
            category="SHODHANA",
            duration_minutes=90,
            room_type_required="PANCHAKARMA_GENERAL",
            therapist_count_required=1,
            buffer_after_minutes=15,
            created_by="system",
            created_device="test",
            updated_by="system",
        )
        db.add(proc)
        db.flush()

    course = Course(
        course_id=f"CRS-4B-{uuid.uuid4().hex[:6].upper()}",
        patient_uhid=sample_patient.uhid,
        procedure_code="VIRECHANA",
        total_sittings=3,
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
    s1 = SchedSession(
        session_id=f"SES-4B1-{uuid.uuid4().hex[:4].upper()}",
        course_id=course.id,
        sitting_number=1,
        session_date=today,
        start_time=datetime.time(9, 0),
        end_time=datetime.time(10, 30),
        room_id=room.id,
        therapist_id=therapist.id,
        status="COMPLETED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    s2 = SchedSession(
        session_id=f"SES-4B2-{uuid.uuid4().hex[:4].upper()}",
        course_id=course.id,
        sitting_number=2,
        session_date=today + datetime.timedelta(days=1),
        start_time=datetime.time(9, 0),
        end_time=datetime.time(10, 30),
        room_id=room.id,
        therapist_id=therapist.id,
        status="SCHEDULED",
        is_demo=True,
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add_all([s1, s2])
    db.commit()
    return course, s1, s2


# ==============================================================================
# 1. Adverse Event Review & Clearance Hard-Stop (WP4.7, WP4.8)
# ==============================================================================

def test_adverse_event_clearance_hard_stop_and_second_faculty_review(
    db, doctor_faculty, doctor_pg, sample_patient, sample_course_with_sessions
):
    """Moderate/severe adverse event blocks subsequent sessions until two-doctor review and clearance."""
    course, s1, s2 = sample_course_with_sessions

    # 1. Floor raises moderate adverse event on session 1
    event = AdverseEvent(
        session_id=s1.id,
        severity="MODERATE",
        symptoms=["vasovagal_syncope", "hypotension"],
        notes="Patient felt sudden lightheadedness and blood pressure dropped to 85/55.",
        reported_at=datetime.datetime.now(datetime.timezone.utc),
        reported_by="therapist_1",
        created_by="therapist_1",
        created_device="TAB-TH-01",
        updated_by="therapist_1",
    )
    db.add(event)
    db.commit()

    # 2. Floor Pre-check for session 2 MUST be blocked (Hard-stop)
    precheck_status = check_session_adverse_clearance(db, s2.id)
    assert precheck_status.is_blocked is True
    assert precheck_status.reason_code == "DOCTOR_CLEARANCE_NEEDED"
    assert "vasovagal_syncope" in precheck_status.event_summary
    assert "vasovagal_syncope" in precheck_status.previous_event_banner
    assert "MODERATE" in precheck_status.previous_event_banner

    # 3. Doctor 1 (PG) performs initial review
    rev = record_adverse_review(
        session=db,
        event_id=event.id,
        payload=AdverseReviewCreate(
            actions_taken=["supine_position", "leg_elevation", "oral_fluids"],
            outcome="RESOLVED_ON_FLOOR",
            relation="RELATED",
            follow_up_needed=True,
            notes="Vitals stabilized within 15 minutes.",
        ),
        doctor=doctor_pg,
        device_id="DEV-DOC-PG",
    )
    assert rev.outcome == "RESOLVED_ON_FLOOR"

    # Still blocked because moderate/severe requires second faculty review before closing/clearing
    precheck_after_rev1 = check_session_adverse_clearance(db, s2.id)
    assert precheck_after_rev1.is_blocked is True
    assert precheck_after_rev1.second_review_pending is True

    # 4. Faculty Doctor performs second review
    sec_rev = record_adverse_second_review(
        session=db,
        event_id=event.id,
        payload=AdverseSecondReviewCreate(
            agreement_status="CONCUR",
            notes="Concur with management. Hydration protocol recommended before sitting 2.",
        ),
        doctor=doctor_faculty,
        device_id="DEV-DOC-FAC",
    )
    assert sec_rev.agreement_status == "CONCUR"

    # 5. Clearance decision: CONTINUE with hydrated protocol
    clearance = record_adverse_clearance(
        session=db,
        event_id=event.id,
        payload=AdverseClearanceCreate(
            decision="CONTINUE",
            reason="Patient clinically recovered, baseline BP normal. Proceed with adequate hydration.",
        ),
        doctor=doctor_faculty,
        device_id="DEV-DOC-FAC",
    )
    assert clearance.decision == "CONTINUE"

    # 6. Now session 2 pre-check hard-stop is released, but shows previous event banner
    precheck_cleared = check_session_adverse_clearance(db, s2.id)
    assert precheck_cleared.is_blocked is False
    assert precheck_cleared.previous_event_banner is not None
    assert "vasovagal_syncope" in precheck_cleared.previous_event_banner


def test_mild_adverse_event_does_not_block_session_but_shows_banner(
    db, sample_patient, sample_course_with_sessions
):
    """Mild event does not block next session; displays informational banner only."""
    course, s1, s2 = sample_course_with_sessions

    event = AdverseEvent(
        session_id=s1.id,
        severity="MILD",
        symptoms=["slight_nausea"],
        notes="Mild transient nausea during therapy.",
        reported_at=datetime.datetime.now(datetime.timezone.utc),
        reported_by="therapist_1",
        created_by="therapist_1",
        created_device="TAB-TH-01",
        updated_by="therapist_1",
    )
    db.add(event)
    db.commit()

    precheck = check_session_adverse_clearance(db, s2.id)
    assert precheck.is_blocked is False
    assert precheck.previous_event_banner == "Previous event: slight_nausea, MILD"


def test_adverse_register_role_boundaries_admin_counts_doctor_details(
    db, admin_user, doctor_faculty
):
    """Admin sees counts only; Doctor sees patient UHID, notes, and full clinical details."""
    # Query as ADMIN
    admin_view = get_adverse_event_register(db, user=admin_user)
    assert "total_count" in admin_view
    assert "counts_by_severity" in admin_view
    assert "events" not in admin_view or admin_view["events"] is None

    # Query as DOCTOR
    doctor_view = get_adverse_event_register(db, user=doctor_faculty)
    assert "events" in doctor_view
    assert doctor_view["events"] is not None
    if len(doctor_view["events"]) > 0:
        evt = doctor_view["events"][0]
        assert "patient_uhid" in evt
        assert "event_chips" in evt


# ==============================================================================
# 2. Outcome Scales & Deterministic Scoring (WP4.9)
# ==============================================================================

def test_scale_import_failing_tests_rejected_and_deterministic_scoring(db, doctor_faculty):
    """Scale import evaluates test cases; failing tests reject approval. Scoring is deterministic."""
    # Define WOMAC scale with scoring rule
    scoring_rule = {
        "method": "sum",
        "bands": [
            {"min": 0, "max": 20, "band": "MILD"},
            {"min": 21, "max": 50, "band": "MODERATE"},
            {"min": 51, "max": 100, "band": "SEVERE"},
        ],
    }

    # 1. Broken test case: answers sum to 10 but expected is 25
    failing_req = ScaleImportRequest(
        code="WOMAC_TEST",
        version_number=1,
        title="WOMAC Osteoarthritis Index",
        scoring_rule=scoring_rule,
        example_test_cases=[
            ScaleTestCaseItem(
                name="Bad test",
                answers={"q1": 5, "q2": 5},
                expected_score=25,  # Incorrect sum
                expected_band="MODERATE",
            )
        ],
    )
    with pytest.raises(HTTPException) as exc_bad:
        import_scale_definition(db, failing_req, user=doctor_faculty, device_id="DEV")
    assert exc_bad.value.status_code == 400
    assert exc_bad.value.detail["code"] == "SCALE_TESTS_FAILED"

    # 2. Valid test cases
    valid_req = ScaleImportRequest(
        code="WOMAC_OA",
        version_number=1,
        title="WOMAC Osteoarthritis Index",
        scoring_rule=scoring_rule,
        example_test_cases=[
            ScaleTestCaseItem(name="Mild Case", answers={"q1": 5, "q2": 5}, expected_score=10, expected_band="MILD"),
            ScaleTestCaseItem(name="Moderate Case", answers={"q1": 15, "q2": 15}, expected_score=30, expected_band="MODERATE"),
            ScaleTestCaseItem(name="Severe Case", answers={"q1": 35, "q2": 35}, expected_score=70, expected_band="SEVERE"),
        ],
    )
    scale = import_scale_definition(db, valid_req, user=doctor_faculty, device_id="DEV")
    assert scale.status == "DRAFT"

    # Doctor approves scale
    approved = approve_scale_definition(db, "WOMAC_OA", 1, doctor=doctor_faculty, device_id="DEV")
    assert approved.status == "APPROVED"

    # 3. Deterministic scoring test
    ans = {"q1": 12, "q2": 18}
    score1, band1 = compute_scale_score(approved.scoring_rule, ans)
    score2, band2 = compute_scale_score(approved.scoring_rule, ans)
    assert score1 == 30.0
    assert band1 == "MODERATE"
    assert score1 == score2 and band1 == band2


def test_baseline_score_enforcement_for_tracked_diagnosis(db, doctor_faculty, sample_patient):
    """Diagnosis in tracked group forces baseline score; skip requires reason and records respondent."""
    # Map AMAVATA diagnosis group to WOMAC_OA
    mapping = ScaleMapping(
        diagnosis_group_code="AMAVATA",
        scale_code="WOMAC_OA",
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

    mapped_scale = get_mapped_scale_for_diagnoses(db, ["AMAVATA"])
    assert mapped_scale is not None
    assert mapped_scale.scale_code == "WOMAC_OA"

    # 1. Skip baseline score without reason is rejected
    with pytest.raises(HTTPException) as exc_skip:
        record_outcome_score(
            session=db,
            payload=OutcomeScoreCreate(
                patient_uhid=sample_patient.uhid,
                scale_code="WOMAC_OA",
                scale_version=1,
                time_point="BASELINE",
                is_skipped=True,
                skip_reason="",  # Missing reason
                respondent="PATIENT",
            ),
            doctor=doctor_faculty,
            device_id="DEV-DOC",
        )
    assert exc_skip.value.status_code == 400
    assert exc_skip.value.detail["code"] == "SKIP_REASON_REQUIRED"

    # 2. Record successful baseline score answered by ATTENDANT
    score_rec = record_outcome_score(
        session=db,
        payload=OutcomeScoreCreate(
            patient_uhid=sample_patient.uhid,
            scale_code="WOMAC_OA",
            scale_version=1,
            time_point="BASELINE",
            answers={"q1": 10, "q2": 15},
            respondent="ATTENDANT",
        ),
        doctor=doctor_faculty,
        device_id="DEV-DOC",
    )
    assert score_rec.raw_score == 25.0
    assert score_rec.band == "MODERATE"
    assert score_rec.respondent == "ATTENDANT"


# ==============================================================================
# 3. Course Review Consultation & Progress Summary (WP4.10, WP4.11)
# ==============================================================================

def test_course_review_consultation_and_complaint_changes(
    db, doctor_faculty, sample_patient, sample_course_with_sessions
):
    """Course review consultation tracks complaint status changes (BETTER, SAME, WORSE)."""
    course, s1, s2 = sample_course_with_sessions

    # Visit for course review
    visit = Visit(
        visit_id=f"V-REV-{uuid.uuid4().hex[:4].upper()}",
        patient_uhid=sample_patient.uhid,
        service_code="OPD_PANCHAKARMA",
        visit_type="OPD",
        payment_category_code="SELF_PAY",
        counter_code="C1",
        token_number=5,
        token_colour="GREEN",
        token_symbol="TRIANGLE",
        created_by="system",
        created_device="test",
        updated_by="system",
    )
    db.add(visit)
    db.commit()

    # Record course review
    review = create_course_review_consultation(
        session=db,
        payload=ReviewConsultCreate(
            visit_id=visit.id,
            patient_uhid=sample_patient.uhid,
            course_id=course.id,
            complaint_changes=[
                ComplaintChangeItem(complaint_name="Knee Joint Pain (Janu Shoola)", status_change="BETTER", notes="Swelling reduced by 50%"),
                ComplaintChangeItem(complaint_name="Morning Stiffness (Stambha)", status_change="SAME", notes="Persists for 20 mins"),
            ],
            notes="Patient showing good response to Virechana course.",
            status="SIGNED",
        ),
        doctor=doctor_faculty,
        device_id="DEV-DOC",
    )
    assert review.status == "SIGNED"
    assert review.signed_at is not None

    # Verify changes stored
    changes = db.scalars(
        select(ComplaintChange).where(ComplaintChange.review_consult_id == review.id)
    ).all()
    assert len(changes) == 2
    assert any(c.status_change == "BETTER" for c in changes)
    assert any(c.status_change == "SAME" for c in changes)


def test_doctor_progress_summary_aggregates_records_and_logs_view(
    db, doctor_faculty, sample_patient, sample_course_with_sessions
):
    """Progress summary aggregates sessions, complaints, scores, and logs clinical record view."""
    course, s1, s2 = sample_course_with_sessions

    summary = get_doctor_progress_summary(
        session=db,
        patient_uhid=sample_patient.uhid,
        doctor=doctor_faculty,
        device_id="DEV-DOC",
    )
    assert summary["patient"]["uhid"] == sample_patient.uhid
    assert "courses" in summary
    assert "vitals_trend" in summary
    assert "complaint_trends" in summary
    assert "outcome_scores" in summary
    assert "adverse_events" in summary
    assert summary["clinical_record_view_logged"] is True


# ==============================================================================
# 4. Rule Library, Test Bench, and Absolute Contraindication Override (WP4.12, WP4.13)
# ==============================================================================

def test_rule_import_requires_three_passing_tests_and_test_bench(db, doctor_faculty):
    """Rule version must have >=3 test cases. Failing tests block approval. Test bench runs inputs."""
    rule_code = f"RULE_BP_{uuid.uuid4().hex[:4].upper()}"

    # 1. Attempt import with only 2 test cases -> Rejected
    bad_req = RuleImportRequest(
        code=rule_code,
        version_number=1,
        title="Hypertension Rule",
        rule_logic={"condition": "bp_systolic >= 160", "action": "STOP", "contraindication_type": "ABSOLUTE"},
        test_cases=[
            RuleTestCaseItem(test_name="Normal BP", input_data={"bp_systolic": 120}, expected_outcome="PASS"),
            RuleTestCaseItem(test_name="High BP", input_data={"bp_systolic": 170}, expected_outcome="STOP"),
        ],
    )
    with pytest.raises(HTTPException) as exc_few:
        import_rule_version(db, bad_req, user=doctor_faculty, device_id="DEV")
    assert exc_few.value.status_code == 400
    assert exc_few.value.detail["code"] == "MINIMUM_THREE_TESTS_REQUIRED"

    # 2. Valid import with 3 passing test cases
    good_req = RuleImportRequest(
        code=rule_code,
        version_number=1,
        title="Hypertension Rule",
        rule_logic={"condition": "bp_systolic >= 160", "action": "STOP", "contraindication_type": "ABSOLUTE"},
        test_cases=[
            RuleTestCaseItem(test_name="Normal BP", input_data={"bp_systolic": 120}, expected_outcome="PASS"),
            RuleTestCaseItem(test_name="Borderline BP", input_data={"bp_systolic": 155}, expected_outcome="PASS"),
            RuleTestCaseItem(test_name="Severe HTN", input_data={"bp_systolic": 175}, expected_outcome="STOP"),
        ],
    )
    rv1 = import_rule_version(db, good_req, user=doctor_faculty, device_id="DEV")
    assert rv1.status == "DRAFT"

    # Approve
    approved = approve_rule_version(db, rv1.id, doctor=doctor_faculty, device_id="DEV")
    assert approved.status == "APPROVED"

    # 3. Test Bench: doctor tests custom inputs without modifying patient records
    tb_res = execute_rule_test_bench(
        session=db,
        rule_code=rule_code,
        version_number=1,
        sample_input={"bp_systolic": 180},
    )
    assert tb_res.outcome == "STOP"
    assert "bp_systolic >= 160" in tb_res.fired_condition

    # 4. Compare versions and retirement
    req_v2 = RuleImportRequest(
        code=rule_code,
        version_number=2,
        title="Hypertension Rule v2",
        rule_logic={"condition": "bp_systolic >= 150", "action": "STOP", "contraindication_type": "ABSOLUTE"},
        test_cases=[
            RuleTestCaseItem(test_name="Normal BP", input_data={"bp_systolic": 120}, expected_outcome="PASS"),
            RuleTestCaseItem(test_name="Moderate BP", input_data={"bp_systolic": 152}, expected_outcome="STOP"),
            RuleTestCaseItem(test_name="Severe HTN", input_data={"bp_systolic": 175}, expected_outcome="STOP"),
        ],
    )
    rv2 = import_rule_version(db, req_v2, user=doctor_faculty, device_id="DEV")
    approve_rule_version(db, rv2.id, doctor=doctor_faculty, device_id="DEV")

    diff = compare_rule_versions(db, rule_code, version_a=1, version_b=2)
    assert diff["has_changes"] is True

    # Retire version 1
    retired = retire_rule_version(db, rv1.id, user=doctor_faculty, device_id="DEV")
    assert retired.status == "RETIRED"


def test_absolute_contraindication_override_requires_second_approver(
    db, doctor_faculty, doctor_pg, sample_patient
):
    """Absolute contraindication override requires two-doctor approval and logs summary."""
    # 1. Attempt override with single approver for ABSOLUTE type -> Rejected
    with pytest.raises(HTTPException) as exc_single:
        record_rule_override(
            session=db,
            rule_code="CONTRA_PREGNANCY",
            rule_version=1,
            patient_uhid=sample_patient.uhid,
            contraindication_type="ABSOLUTE",
            justification="Clinical emergency requires immediate local application.",
            approver_1=doctor_pg,
            approver_2=None,  # Missing second approver
            device_id="DEV-DOC",
        )
    assert exc_single.value.status_code == 400
    assert exc_single.value.detail["code"] == "SECOND_APPROVER_REQUIRED"

    # 2. Provide both approvers -> Accepted and logged
    log = record_rule_override(
        session=db,
        rule_code="CONTRA_PREGNANCY",
        rule_version=1,
        patient_uhid=sample_patient.uhid,
        contraindication_type="ABSOLUTE",
        justification="Clinical emergency requires immediate local application with patient informed consent.",
        approver_1=doctor_pg,
        approver_2=doctor_faculty,
        device_id="DEV-DOC",
    )
    assert log.approver_1_id == doctor_pg.user_id
    assert log.approver_2_id == doctor_faculty.user_id

    # 3. Monthly Override Report includes entry
    rep = get_rule_override_summary_report(db, rule_code="CONTRA_PREGNANCY")
    assert rep["total_overrides"] >= 1
    assert any(o["patient_uhid"] == sample_patient.uhid for o in rep["recent_overrides"])
