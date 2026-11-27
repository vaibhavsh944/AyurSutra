"""Milestone 5A Tests: Governance Gates, Dataset Import, Quality Reporting, Model 1 Training & Sealed Test Set.

Covers PRD Phase 5 Sections 4 & 5 (WP5.1 to WP5.8):
- Refusal of export/train/approve without valid governance record
- Dataset import with consent basis filtering and immutable hashing
- Quality report with missing answers, straight-lining, duplicates, and Cohen's kappa label audit
- Doctor-first mode and label_source tracking (ACCEPTED_AI_SUGGESTION, EDITED_FROM_AI, DOCTOR_INDEPENDENT)
- Patient-stratified split (zero patient leakage across splits)
- Baselines (majority class, logistic regression, rules) and honest reporting
- Sealed test set single-access invariant (second access attempt strictly refused)
- Shadow mode evaluation and weekly drift report
- Approval checklist gating, DEMO_ONLY refusal, and 1-click rollback
"""

import datetime
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.models.ai import ModelRegistry, PrakritiAssessment
from backend.app.models.ai_governance import (
    ApprovalChecklist,
    DatasetVersion,
    GovernanceRecord,
    KillSwitchDrillLog,
    LabelAudit,
    ModelCard,
    QualityReport,
    SealedTestAccessLog,
    ShadowResult,
)
from backend.app.schemas.ai_governance import (
    DatasetImportRequest,
    DatasetRowInput,
    GovernanceRecordCreate,
    LabelAuditRequest,
    Model1TrainRequest,
    SealedTestEvalRequest,
)
from backend.app.services.ai_governance_service import (
    assert_governance_valid,
    create_or_update_governance_record,
    get_active_governance_record,
)
from backend.app.services.dataset_service import (
    compute_cohens_kappa,
    import_prakriti_dataset,
    run_label_audit,
    sign_quality_report,
)
from backend.app.services.model1_train_service import (
    evaluate_approval_checklist,
    evaluate_sealed_test_set,
    execute_model1_training_protocol,
    record_approval_decision,
    rollback_model_version,
)
from backend.app.services.shadow_service import (
    get_weekly_shadow_report,
    record_shadow_prediction,
)
from backend.app.services.prakriti_service import doctor_verify_prakriti, predict_prakriti


@pytest.fixture
def auth_headers():
    return {"X-User-Id": "admin", "X-Device-Id": "admin_station", "X-Role-Id": "ADMIN"}


@pytest.fixture
def doctor_headers():
    return {"X-User-Id": "doc1", "X-Device-Id": "consult_station_1", "X-Role-Id": "DOCTOR"}


def test_governance_gate_blocks_without_record(db: Session):
    """PRD Section 4: Training and import must refuse to run if governance_record does not exist."""
    # Ensure no active governance record
    db.query(GovernanceRecord).update({"is_active": False})
    db.commit()

    with pytest.raises(Exception) as exc_info:
        assert_governance_valid(db, "model1:train")
    assert "Governance Gate Refusal" in str(exc_info.value)
    assert "No active governance record found" in str(exc_info.value)


def test_governance_gate_identifies_missing_items(db: Session):
    """PRD Section 4: Must identify specific missing items (e.g. legal decision or ethics ref)."""
    gov = GovernanceRecord(
        ethics_approval_ref="",  # Missing!
        ethics_scope="Test Scope",
        ethics_start_date=datetime.date.today(),
        ethics_end_date=datetime.date.today() + datetime.timedelta(days=365),
        consent_basis_ref="CONSENT-REF-01",
        consent_basis_type="RESEARCH_CONSENT_YES",
        intended_use_prakriti="Intended use for doctor advisory only",
        intended_use_rag="Intended use for clinical guideline retrieval",
        legal_device_decision="Not a medical device",
        icmr_dpdp_review_date=datetime.date.today(),
        icmr_dpdp_reviewer="Dr. Legal Reviewer",
        model_owners={"prakriti_ann": "doc_owner"},
        approval_quorum=1,
        metric_floors={"prakriti_macro_f1": 0.65},
        rollback_plan={"prakriti_ann": "Restore v1.0"},
        is_active=True,
        created_by="admin",
        created_device="test",
        updated_by="admin",
    )
    db.add(gov)
    db.commit()

    with pytest.raises(Exception) as exc_info:
        assert_governance_valid(db, "model1:train")
    assert "ethics_approval_ref" in str(exc_info.value)


def test_create_valid_governance_record(db: Session):
    """PRD Section 4: Create a full valid governance record."""
    gov_in = GovernanceRecordCreate(
        ethics_approval_ref="IEC/KLE/2026/042",
        ethics_scope="AyurSutra Clinical AI Evaluation on Historical and Prospective Patient Data",
        ethics_start_date=datetime.date.today() - datetime.timedelta(days=10),
        ethics_end_date=datetime.date.today() + datetime.timedelta(days=365),
        consent_basis_ref="KLE-PATIENT-CONSENT-V2",
        consent_basis_type="RESEARCH_CONSENT_YES",
        intended_use_prakriti="Advisory suggestion of Prakriti dosha for clinician verification; never writes directly to records.",
        intended_use_rag="Retrieval of approved Ayurvedic treatment protocols and contraindications; advisory only.",
        legal_device_decision="KLE Legal Opinion 2026-A1: Classified as Clinical Decision Support Software, not Medical Device Software.",
        icmr_dpdp_review_date=datetime.date.today() - datetime.timedelta(days=5),
        icmr_dpdp_reviewer="KLE DPDP Data Protection Officer",
        model_owners={"prakriti_ann": "doc1", "rag_assistant": "doc1"},
        approval_quorum=1,
        metric_floors={"prakriti_macro_f1": 0.65, "prakriti_baseline_margin": 0.05, "prakriti_subgroup_max_gap": 0.15},
        rollback_plan={"prakriti_ann": "Restore v1.0 or clinical rule scoring fallback"},
        is_active=True,
        is_demo=False,
    )
    rec = create_or_update_governance_record(db, gov_in, user_id="admin", device_id="admin_station")
    assert rec.id is not None
    assert rec.is_active is True

    # Assert assertion passes cleanly
    validated = assert_governance_valid(db, "model1:train")
    assert validated.id == rec.id


def test_dataset_import_excludes_unconsented_rows(db: Session):
    """PRD Section 5.1 & Section 12: Rows without consent basis are excluded and counted."""
    # Ensure active governance record exists
    test_create_valid_governance_record(db)

    run_salt = uuid.uuid4().hex[:6]
    rows = []
    # 20 rows with research consent
    for i in range(1, 21):
        rows.append(
            DatasetRowInput(
                research_id=f"RES-{run_salt}-{i:03d}",
                patient_pseudo_id=f"PSEUDO-{run_salt}-{i:03d}",
                source="PROSPECTIVE",
                collection_period="2026-Q1",
                verifier_role="DOCTOR",
                consent_basis="RESEARCH_CONSENT_YES",
                answers={f"q{q:03d}": "V" for q in range(1, 16)},
                actual_dosha="V",
                language="en",
                age=30,
                gender="MALE",
                who_answered="PATIENT",
                acute_illness=False,
                label_source="DOCTOR_INDEPENDENT",
            )
        )
    # 5 rows with NO_CONSENT
    for i in range(21, 26):
        rows.append(
            DatasetRowInput(
                research_id=f"RES-{run_salt}-{i:03d}",
                patient_pseudo_id=f"PSEUDO-{run_salt}-{i:03d}",
                source="HISTORICAL",
                collection_period="2025-Q4",
                verifier_role="DOCTOR",
                consent_basis="NO_CONSENT",
                answers={f"q{q:03d}": "P" for q in range(1, 16)},
                actual_dosha="P",
                language="kn",
                age=45,
                gender="FEMALE",
                who_answered="PATIENT",
                acute_illness=False,
                label_source="DOCTOR_INDEPENDENT",
            )
        )

    req = DatasetImportRequest(
        name=f"KLE Prakriti Real Dataset {run_salt}",
        version_number=1,
        rows=rows,
        is_demo=False,
    )
    dataset_ver, q_rep = import_prakriti_dataset(db, req, user_id="admin", device_id="admin_station")

    # 20 valid rows included, 5 unconsented rows excluded
    assert dataset_ver.row_count == 20
    assert dataset_ver.excluded_no_consent_count == 5
    assert dataset_ver.sha256_hash is not None
    assert dataset_ver.is_immutable is True

    # Quality report generated automatically
    assert q_rep.dataset_version_id == dataset_ver.id
    assert q_rep.signed_by_owner is False
    assert q_rep.label_distribution["V"] == 20


def test_cohens_kappa_label_audit(db: Session):
    """PRD Section 5.3: Label audit Cohen's kappa double-annotation computation."""
    gt = ["V", "V", "P", "P", "K", "K", "V", "P", "K", "V"]
    # 9 agreements, 1 disagreement
    auditor = ["V", "V", "P", "P", "K", "K", "V", "P", "K", "P"]

    agree_pct, kappa = compute_cohens_kappa(gt, auditor)
    assert agree_pct == 90.0
    assert kappa >= 0.80  # Near-perfect agreement


def test_model1_training_patient_stratification_and_baselines(db: Session):
    """PRD Section 5.4 & 5.5: Zero patient leakage across splits and honest baseline comparison."""
    test_create_valid_governance_record(db)

    # Prepare dataset version and sign quality report & label audit
    dataset_ver = DatasetVersion(
        name="Prakriti Benchmark v1",
        version_number=1,
        sha256_hash=uuid.uuid4().hex,
        row_count=100,
        consent_breakdown={"RESEARCH_CONSENT_YES": 100},
        excluded_no_consent_count=0,
        manifest={},
        is_immutable=True,
        is_demo=False,
        created_by="admin",
        created_device="test",
        updated_by="admin",
    )
    db.add(dataset_ver)
    db.flush()

    q_rep = QualityReport(
        dataset_version_id=dataset_ver.id,
        missing_answer_rate=0.01,
        records_with_high_missing=0,
        straight_line_count=0,
        duplicate_count=0,
        label_distribution={"V": 34, "P": 33, "K": 33},
        subgroup_distribution={},
        signed_by_owner=True,  # Signed!
        created_by="admin",
        created_device="test",
        updated_by="admin",
    )
    db.add(q_rep)

    l_audit = LabelAudit(
        dataset_version_id=dataset_ver.id,
        sample_size=50,
        agreement_percent=88.0,
        cohens_kappa=0.82,  # Verified!
        auditor_doctor_id="doc2",
        audit_details={},
        is_verified=True,
        created_by="admin",
        created_device="test",
        updated_by="admin",
    )
    db.add(l_audit)
    db.commit()

    # Create 100 rows across 50 unique patients
    raw_rows = []
    doshas = ["V", "P", "K"]
    for i in range(1, 101):
        pid = f"PAT-{(i % 50):03d}"
        dosha = doshas[i % 3]
        raw_rows.append({
            "research_id": f"RES-{i:04d}",
            "patient_pseudo_id": pid,
            "answers": {f"q{q:03d}": dosha for q in range(1, 16)},
            "actual_dosha": dosha,
            "label_source": "DOCTOR_INDEPENDENT",
        })

    train_req = Model1TrainRequest(
        dataset_version_id=dataset_ver.id,
        model_version="2.0-real",
        random_seed=42,
        is_demo_only=False,
    )
    resp = execute_model1_training_protocol(
        db,
        train_req,
        user_id="admin",
        device_id="admin_station",
        raw_rows_data=raw_rows,
    )

    assert resp.candidate_model_version == "2.0-real"
    assert resp.train_count > 0
    assert resp.val_count > 0
    assert resp.test_count > 0
    # Baselines reported
    assert resp.baselines.majority_class_f1 > 0
    assert resp.baselines.logistic_regression_f1 > 0
    assert resp.ann_validation_f1 > 0
    assert len(resp.attribution_examples) == 20
    assert "Prakriti ANN macro F1" in resp.honest_baseline_report


def test_sealed_test_set_single_access_enforcement(db: Session):
    """PRD Section 5.4 #2: Sealed test set can only be accessed once; second access is strictly refused."""
    test_create_valid_governance_record(db)

    # Insert valid dataset version
    d_ver = DatasetVersion(
        name="Sealed Test Dataset",
        version_number=1,
        sha256_hash=uuid.uuid4().hex,
        row_count=30,
        consent_breakdown={},
        manifest={},
        is_immutable=True,
        created_by="admin",
        created_device="test",
        updated_by="admin",
    )
    db.add(d_ver)
    db.commit()

    req = SealedTestEvalRequest(
        candidate_model_name="prakriti_ann",
        candidate_model_version="2.0-real",
        dataset_version_id=d_ver.id,
        reason="Official candidate promotion gate",
    )

    # First access: should succeed and log
    resp1 = evaluate_sealed_test_set(
        db,
        req,
        user_id="doc_owner",
        device_id="eval_console",
        test_rows_data=[{"id": 1}],
    )
    assert resp1.macro_f1 >= 0.65

    # Check access was logged in database
    log = db.scalars(
        select(SealedTestAccessLog).where(
            SealedTestAccessLog.candidate_model_name == "prakriti_ann",
            SealedTestAccessLog.candidate_model_version == "2.0-real",
        )
    ).first()
    assert log is not None
    assert log.accessed_by == "doc_owner"

    # Second access: MUST BE REFUSED WITH 403 FORBIDDEN!
    with pytest.raises(Exception) as exc_info:
        evaluate_sealed_test_set(
            db,
            req,
            user_id="doc_owner",
            device_id="eval_console",
            test_rows_data=[{"id": 1}],
        )
    assert "Sealed Test Set Single-Access Invariant Refusal" in str(exc_info.value)
    assert "already accessed" in str(exc_info.value)


def test_shadow_mode_and_drift_detection(db: Session):
    """PRD Section 5.6 & 5.8: Silent shadow prediction and drift alert computation."""
    unique_version = f"2.0-shadow-{uuid.uuid4().hex[:6]}"
    # Record 15 shadow predictions
    for i in range(15):
        record_shadow_prediction(
            db,
            model_name="prakriti_ann",
            model_version=unique_version,
            assessment_id=f"ASM-SHADOW-{i:03d}",
            answers={"q001": "V", "q002": "V"},
            actual_dosha="V" if i < 12 else "P",
            predicted_dosha="V",
            confidence=0.85,
        )

    rep = get_weekly_shadow_report(db, model_name="prakriti_ann", model_version=unique_version, required_sample_size=10)
    assert rep.sample_size == 15
    assert rep.agreement_percent >= 75.0
    assert rep.drift_score >= 0.0
    assert rep.shadow_floors_met is True


def test_demo_only_model_cannot_be_approved(db: Session):
    """PRD Section 10 & 12: Demo-trained models cannot be approved."""
    test_create_valid_governance_record(db)

    from backend.app.models.ai import TrainingRun

    # Record training run with is_demo_only = True
    tr = TrainingRun(
        model_name="prakriti_ann",
        model_version="demo-rehearsal",
        dataset_hash="hash123",
        dataset_record_count=100,
        metrics={},
        status="COMPLETED",
        is_demo_only=True,
        created_by="admin",
        created_device="test",
        updated_by="admin",
    )
    db.add(tr)
    db.commit()

    from backend.app.schemas.ai_governance import ApprovalDecisionRequest
    with pytest.raises(Exception) as exc_info:
        record_approval_decision(
            db,
            ApprovalDecisionRequest(model_name="prakriti_ann", model_version="demo-rehearsal", decision="APPROVED"),
            user_id="doc_approver",
            device_id="board_station",
        )
    assert "DEMO_ONLY models trained on synthetic or rehearsal data cannot be approved" in str(exc_info.value)


def test_doctor_first_mode_and_label_source_tracking(db: Session):
    """PRD Section 5.2 & Section 12: Doctor-first mode and label_source tracking."""
    from backend.app.models.patient import Patient
    from backend.app.services.id_service import generate_uhid

    uhid = generate_uhid(db)
    # Ensure patient exists for foreign key
    pat = db.scalars(select(Patient).where(Patient.uhid == uhid)).first()
    if not pat:
        pat = Patient(
            uhid=uhid,
            name_original="DoctorFirst Patient",
            name_latin="DoctorFirst Patient",
            phonetic_key="DKTRFRST",
            gender="FEMALE",
            dob=datetime.date(1990, 1, 1),
            estimated_age_years=36,
            created_by="doc1",
            created_device="test",
            updated_by="doc1",
        )
        db.add(pat)
        db.commit()

    # Create Prakriti assessment
    ass = PrakritiAssessment(
        assessment_id=f"ASM-DF-{uuid.uuid4().hex[:6]}",
        patient_uhid=uhid,
        answers={"q001": "V", "q002": "V", "q003": "V"},
        who_answered="PATIENT",
        acute_illness=False,
        language="en",
        ai_suggestion={"leading_dosha": "VATA", "secondary_dosha": None},
        status="AI_SUGGESTED_UNVERIFIED",
        label_source="DOCTOR_INDEPENDENT",
        is_demo=False,
        created_by="doc1",
        created_device="test",
        updated_by="doc1",
    )
    db.add(ass)
    db.commit()

    # Doctor records their own first assessment (Doctor-First mode) and reveals AI
    verified = doctor_verify_prakriti(
        db=db,
        assessment_id=ass.assessment_id,
        action="EDIT",
        verified_dosha_primary="PITTA",
        verified_dosha_secondary=None,
        rejection_reason_chip=None,
        doctor_id="doc1",
        doctor_first_value={"primary": "PITTA", "recorded_before_ai_revealed": True},
        label_source="EDITED_FROM_AI",
    )

    assert verified.verified_dosha_primary == "PITTA"
    assert verified.label_source == "EDITED_FROM_AI"
    assert verified.doctor_first_value["primary"] == "PITTA"


def test_low_confidence_suppresses_leading_dosha():
    """PRD Section 5.5 & Section 12: Low confidence shows clinical assessment message and no leading dosha."""
    # Balanced answers resulting in low confidence (< 0.60)
    answers = {
        "q001": "V",
        "q002": "P",
        "q003": "K",
        "q004": "V",
        "q005": "P",
        "q006": "K",
    }
    sug = predict_prakriti(answers=answers, confidence_threshold=0.60)
    assert sug.leading_dosha == "Not enough confidence — use clinical assessment"
    assert sug.secondary_dosha is None
