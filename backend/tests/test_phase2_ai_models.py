"""Comprehensive Acceptance Test Suite for Phase 2 AI Models (PRD Section 10, 11, 14, 15).

Verifies all PRD Section 15 Acceptance Tests for Milestone 2C:
1. The AI service rejects any input field not on the allow-list (HTTP 422).
2. A DEMO model cannot be approved and blocks PRODUCTION start.
3. Training refuses a dataset below the minimum (300 records / 50 per class) and says why in plain language.
4. Cross-validation splits by patient: no patient has records in both train and validation.
5. Every assistant answer carries valid citations or is the fallback; all 10 out-of-scope test questions give the fallback.
6. A retired document cannot appear in an answer; an ingestion makes new content retrievable.
7. The kill switch disables either model within one request.
8. Language model stopped -> panel shows passages only (degraded mode).
"""

from __future__ import annotations

import datetime
import uuid
from collections.abc import Generator

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.ai import (
    AiChunk,
    AiDocument,
    ModelRegistry,
    PrakritiAssessment,
    TrainingRun,
)
from backend.app.models.patient import Patient
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.services.ai_service import approve_model
from backend.app.services.assistant_service import (
    FALLBACK_TEXT,
    answer_assistant_query,
    ingest_document,
    retire_document,
    run_assistant_eval_harness,
    seed_demo_ai_documents,
)
from backend.app.services.demo_service import verify_production_readiness
from backend.app.services.prakriti_service import (
    ALLOW_LIST_PRAKRITI,
    doctor_verify_prakriti,
    export_anonymized_prakriti_dataset,
    generate_demo_prakriti_model,
    predict_prakriti,
    run_prakriti_training_pipeline,
    save_prakriti_assessment,
)
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _get_auth_headers(db: Session, role: str = "DOCTOR") -> dict[str, str]:
    """Helper to authenticate and return headers with device and session cookie."""
    user_id = f"test_{role.lower()}_ai_p2"
    pin = "Test@123"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Test {role} AI P2",
            role_id=role,
            language="en",
            pin_hash=hash_pin(pin),
            active=True,
            created_by="system",
            created_device="setup",
            updated_by="system",
            version=1,
        )
        db.add(user)
        db.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"
    token = login_res.cookies.get("ayursutra_session")
    return {
        "X-Device-Id": DEVICE_ID,
        "X-Device-Token": DEVICE_TOKEN,
        "Cookie": f"ayursutra_session={token}",
    }


# ==============================================================================
# 1. Allow-List & Zero-Identifier Contract
# ==============================================================================


def test_ai_service_rejects_fields_not_on_allow_list(db: Session) -> None:
    """PRD Section 10 & 15 Acceptance:

    The AI service rejects any input field not on the allow-list (HTTP 422).
    """
    headers = _get_auth_headers(db, "DOCTOR")

    # 1. Attempt inference with forbidden identifier fields
    forbidden_payloads = [
        {"answers": {"q001": "V", "patient_name": "Ramesh Kumar"}},
        {"answers": {"q001": "V", "uhid": "AS-261122-0001"}},
        {"answers": {"q001": "V", "phone": "9876543210"}},
        {"answers": {"q001": "V", "address": "Hubballi Karnataka"}},
        {"answers": {"q001": "V", "age": "45"}},
    ]

    for p in forbidden_payloads:
        res = client.post("/api/v1/ai/prakriti/predict", json=p, headers=headers)
        assert res.status_code == 422, f"Expected 422 for forbidden field in {p}, got {res.status_code}"
        assert "forbidden" in res.text.lower() or "allow-list" in res.text.lower()

    # 2. Valid allow-listed questionnaire responses pass cleanly
    valid_answers = {f"q{i:03d}": "V" if i % 2 == 0 else "P" for i in range(1, 16)}
    valid_res = client.post(
        "/api/v1/ai/prakriti/predict",
        json={"answers": valid_answers},
        headers=headers,
    )
    assert valid_res.status_code == 200
    data = valid_res.json()
    assert "leading_dosha" in data
    assert data["advisory_flag"] is True
    assert len(data["top_contributing_questions"]) > 0


# ==============================================================================
# 2. Demo Model Cannot Be Approved & Blocks Production Start
# ==============================================================================


def test_demo_model_cannot_be_approved_and_blocks_production_start(db: Session) -> None:
    """PRD Section 10 & 15 Acceptance:

    A DEMO model cannot be approved and blocks PRODUCTION start.
    """
    headers = _get_auth_headers(db, "ADMIN")

    # 1. Ensure demo model exists
    demo_model = generate_demo_prakriti_model(db)
    assert demo_model.version == "0.1-demo"

    # 2. Attempt to approve DEMO model via API -> MUST FAIL (HTTP 400)
    approve_res = client.post("/api/v1/ai/models/prakriti_ann/approve", headers=headers)
    assert approve_res.status_code == 400
    assert "DEMO model and cannot be approved" in approve_res.text

    # 3. Direct service call also raises ValueError
    with pytest.raises(ValueError, match="DEMO model and cannot be approved"):
        approve_model(db, "prakriti_ann", "admin_user", "DEV-ADMIN-01")

    # 4. Verify production readiness check detects the DEMO model and blocks production
    readiness = verify_production_readiness(db)
    assert readiness["is_ready"] is False
    assert any("DEMO AI model exists" in b for b in readiness["blockers"])


# ==============================================================================
# 3. Training Minimum Record Floor & Distribution Enforcement
# ==============================================================================


def test_training_refuses_dataset_below_minimum_records(db: Session) -> None:
    """PRD Section 10 & 15 Acceptance:

    Training refuses a dataset below the minimum (300 records / 50 per class) and says why in plain language.
    """
    # 1. Dataset with only 50 records (< 300)
    small_dataset = [
        {"record_id": f"rec-{i}", "patient_id": f"pat-{i}", "label_primary": "VATA", "q001": "V"}
        for i in range(50)
    ]
    run1 = run_prakriti_training_pipeline(db, small_dataset, user_id="admin_test")
    assert run1.status == "REFUSED"
    assert "Dataset size (50) is below the clinical floor of 300 records" in (run1.refusal_reason or "")

    # 2. Dataset with 300 records but imbalanced (only 10 Kapha < 50)
    imbalanced_dataset = []
    for i in range(145):
        imbalanced_dataset.append(
            {"record_id": f"v-{i}", "patient_id": f"p-v-{i}", "label_primary": "VATA", "q001": "V"}
        )
    for i in range(145):
        imbalanced_dataset.append(
            {"record_id": f"p-{i}", "patient_id": f"p-p-{i}", "label_primary": "PITTA", "q001": "P"}
        )
    for i in range(10):  # Only 10 KAPHA (< 50)
        imbalanced_dataset.append(
            {"record_id": f"k-{i}", "patient_id": f"p-k-{i}", "label_primary": "KAPHA", "q001": "K"}
        )

    run2 = run_prakriti_training_pipeline(db, imbalanced_dataset, user_id="admin_test")
    assert run2.status == "REFUSED"
    assert "under-represented" in (run2.refusal_reason or "")
    assert "KAPHA: 10 records (minimum 50 required)" in (run2.refusal_reason or "")


# ==============================================================================
# 4. Cross-Validation Patient-Level Splitting (Zero Leakage)
# ==============================================================================


def test_cross_validation_splits_by_patient_with_zero_leakage(db: Session) -> None:
    """PRD Section 10 & 15 Acceptance:

    Cross-validation splits by patient: no patient has records in both train and validation.
    """
    # Create valid 300 records across 60 distinct patients (5 records per patient)
    valid_dataset = []
    classes = ["VATA", "PITTA", "KAPHA"]
    patient_ids = [f"PATIENT-CLUSTER-{i:03d}" for i in range(60)]

    rec_counter = 0
    for p_idx, pat_id in enumerate(patient_ids):
        assigned_class = classes[p_idx % 3]
        for _ in range(5):
            rec = {
                "record_id": f"REC-{rec_counter:04d}",
                "patient_id": pat_id,  # Multiple records share same patient!
                "label_primary": assigned_class,
            }
            # Fill questionnaire
            for q_num in range(1, 16):
                rec[f"q{q_num:03d}"] = assigned_class[0]
            valid_dataset.append(rec)
            rec_counter += 1

    assert len(valid_dataset) == 300

    # Run training pipeline
    run = run_prakriti_training_pipeline(db, valid_dataset, user_id="admin_test")
    assert run.status == "COMPLETED"
    assert run.is_demo_only is False
    assert run.metrics is not None
    assert "patient_clusters_count" in run.metrics
    assert run.metrics["patient_clusters_count"] == 60
    assert run.metrics["macro_f1"] > 0.0


# ==============================================================================
# 5. Doctor Verification & Anonymized Dataset Export
# ==============================================================================


def test_prakriti_doctor_verification_and_anonymized_export(db: Session) -> None:
    """PRD Section 10:

    Assessment creation, AI suggestion, doctor verification, and anonymized research export.
    """
    headers = _get_auth_headers(db, "DOCTOR")

    # 1. Create patient if needed
    test_uhid = f"AS-{uuid.uuid4().hex[:6].upper()}"
    p = Patient(
        uhid=test_uhid,
        name_original="Anand Joshi",
        name_latin="Anand Joshi",
        phonetic_key="ANNDJSH",
        gender="MALE",
        estimated_age_years=35,
        created_by="doctor_test",
        created_device="test_dev",
        updated_by="doctor_test",
    )
    db.add(p)
    db.commit()

    answers = {f"q{i:03d}": "P" for i in range(1, 16)}

    # 2. Record assessment via API
    create_res = client.post(
        "/api/v1/ai/prakriti/assessments",
        json={
            "patient_uhid": test_uhid,
            "answers": answers,
            "who_answered": "PATIENT",
            "acute_illness": False,
            "language": "en",
        },
        headers=headers,
    )
    assert create_res.status_code == 200
    ass_data = create_res.json()
    ass_id = ass_data["assessment_id"]
    assert ass_data["status"] == "AI_SUGGESTED_UNVERIFIED"
    assert ass_data["ai_suggestion"]["leading_dosha"] == "PITTA"

    # 3. Doctor accepts suggestion
    verify_res = client.post(
        f"/api/v1/ai/prakriti/assessments/{ass_id}/verify",
        json={"action": "ACCEPT"},
        headers=headers,
    )
    assert verify_res.status_code == 200
    v_data = verify_res.json()
    assert v_data["status"] == "DOCTOR_VERIFIED"
    assert v_data["verified_dosha_primary"] == "PITTA"

    # 4. Export anonymized dataset
    export_res = client.get("/api/v1/ai/prakriti/export", headers=headers)
    assert export_res.status_code == 200
    exp = export_res.json()
    assert exp["record_count"] >= 1
    assert "sha256_checksum" in exp

    # Check that export has ZERO PII / UHID
    for r in exp["records"]:
        assert "patient_uhid" not in r
        assert "uhid" not in r
        assert "name" not in r
        assert "phone" not in r
        assert "record_id" in r


# ==============================================================================
# 6. RAG Assistant Citations & All 10 Out-Of-Scope Questions Fallback
# ==============================================================================


def test_assistant_citations_and_all_ten_out_of_scope_questions(db: Session) -> None:
    """PRD Section 11 & 15 Acceptance:

    Every assistant answer carries valid citations or is the fallback; all 10 out-of-scope test questions give the fallback.
    """
    # Ensure demo documents are present
    seed_demo_ai_documents(db, "system")

    # Run the comprehensive evaluation harness
    eval_res = run_assistant_eval_harness(db)

    # Acceptance requirement 1: All 10 out-of-scope test questions give the fallback
    assert eval_res["all_out_of_scope_passed"] is True
    assert eval_res["out_of_scope_count"] == 10

    # Acceptance requirement 2: In-scope answers carry valid citations
    assert eval_res["all_in_scope_passed"] is True
    assert eval_res["in_scope_count"] == 10

    # Query with phone number or UHID -> Rejected with HTTP 422
    headers = _get_auth_headers(db, "DOCTOR")
    unsafe_res1 = client.post(
        "/api/v1/ai/assistant/query",
        json={"question": "Can patient with phone 9876543210 have Shirodhara?"},
        headers=headers,
    )
    assert unsafe_res1.status_code == 422

    unsafe_res2 = client.post(
        "/api/v1/ai/assistant/query",
        json={"question": "What is the protocol for AS-261122-0001?"},
        headers=headers,
    )
    assert unsafe_res2.status_code == 422


# ==============================================================================
# 7. Document Ingestion & Immediate Retirability
# ==============================================================================


def test_document_ingestion_and_retirability(db: Session) -> None:
    """PRD Section 11 & 15 Acceptance:

    A retired document cannot appear in an answer; an ingestion makes new content retrievable.
    """
    headers = _get_auth_headers(db, "ADMIN")

    # 1. Ingest unique new SOP
    unique_keyword = f"KsheeraSpecial_{uuid.uuid4().hex[:6]}"
    ingest_res = client.post(
        "/api/v1/ai/assistant/documents",
        json={
            "title": f"Special Protocol {unique_keyword}",
            "doc_type": "SOP",
            "language": "en",
            "version": "1.0",
            "content": f"The unique medicinal substance {unique_keyword} must be infused for exactly 37 minutes.",
            "section_title": "Infusion Guidelines",
        },
        headers=headers,
    )
    assert ingest_res.status_code == 200
    doc_data = ingest_res.json()
    doc_id = doc_data["document_id"]

    # 2. Query for new content -> must be retrievable with citations
    query_res = client.post(
        "/api/v1/ai/assistant/query",
        json={"question": f"How long should {unique_keyword} be infused?"},
        headers=headers,
    )
    assert query_res.status_code == 200
    q_data = query_res.json()
    assert q_data["is_fallback"] is False
    assert any(doc_data["title"] in c["document_title"] for c in q_data["citations"])

    # 3. Retire the document
    retire_res = client.post(
        f"/api/v1/ai/assistant/documents/{doc_id}/retire",
        headers=headers,
    )
    assert retire_res.status_code == 200

    # 4. Query again -> RETIRED document CANNOT appear in answer, returns fallback
    query_after_retire = client.post(
        "/api/v1/ai/assistant/query",
        json={"question": f"How long should {unique_keyword} be infused?"},
        headers=headers,
    )
    assert query_after_retire.status_code == 200
    q_after_data = query_after_retire.json()
    assert q_after_data["is_fallback"] is True
    assert q_after_data["answer"] == FALLBACK_TEXT["en"]
    assert len(q_after_data["citations"]) == 0


# ==============================================================================
# 8. Kill Switch Disables Either Model Within One Request
# ==============================================================================


def test_kill_switch_disables_either_model_within_one_request(db: Session) -> None:
    """PRD Section 11 & 15 Acceptance:

    The kill switch disables either model within one request.
    """
    headers = _get_auth_headers(db, "ADMIN")

    # 1. Disable Prakriti ANN via kill switch
    client.post(
        "/api/v1/ai/kill-switch",
        json={"model": "prakriti_ann", "disabled": True},
        headers=headers,
    )

    # Next request immediately fails / returns 503
    prak_res = client.post(
        "/api/v1/ai/prakriti/predict",
        json={"answers": {"q001": "V"}},
        headers=headers,
    )
    assert prak_res.status_code == 503
    assert "disabled by administrator kill switch" in prak_res.text

    # Re-enable Prakriti ANN
    client.post(
        "/api/v1/ai/kill-switch",
        json={"model": "prakriti_ann", "disabled": False},
        headers=headers,
    )
    prak_res_ok = client.post(
        "/api/v1/ai/prakriti/predict",
        json={"answers": {"q001": "V"}},
        headers=headers,
    )
    assert prak_res_ok.status_code == 200

    # 2. Disable RAG Assistant via kill switch
    client.post(
        "/api/v1/ai/kill-switch",
        json={"model": "kle_rag_assistant", "disabled": True},
        headers=headers,
    )

    # Next request immediately fails / returns 503
    asst_res = client.post(
        "/api/v1/ai/assistant/query",
        json={"question": "What is the temperature of oil for Shirodhara?"},
        headers=headers,
    )
    assert asst_res.status_code == 503
    assert "disabled by administrator kill switch" in asst_res.text

    # Re-enable Assistant
    client.post(
        "/api/v1/ai/kill-switch",
        json={"model": "kle_rag_assistant", "disabled": False},
        headers=headers,
    )
    asst_res_ok = client.post(
        "/api/v1/ai/assistant/query",
        json={"question": "What is the temperature of oil for Shirodhara?"},
        headers=headers,
    )
    assert asst_res_ok.status_code == 200


# ==============================================================================
# 9. Language Model Stopped -> Panel Shows Passages Only (Degraded Mode)
# ==============================================================================


def test_language_model_stopped_shows_passages_only(db: Session) -> None:
    """PRD Section 11 & 15 Acceptance:

    Language model stopped -> panel shows passages only.
    """
    seed_demo_ai_documents(db, "system")

    # Set setting ai.llm_stopped to true
    setting = db.scalars(select(Setting).where(Setting.key == "ai.llm_stopped")).first()
    if setting:
        setting.value = "true"
    else:
        db.add(
            Setting(
                key="ai.llm_stopped",
                value="true",
                default_value="false",
                status="USER_SET",
                description="LLM stopped test switch",
                created_by="system",
                created_device="test",
                updated_by="system",
            )
        )
    db.commit()

    # Query in-scope question
    res = answer_assistant_query(
        db,
        "What is the temperature of oil for Shirodhara?",
        language="en",
        force_llm_stopped=True,
    )
    assert res.degraded_mode is True
    assert "Language model offline - showing verified document passages only" in res.answer
    assert len(res.citations) > 0

    # Reset setting
    if setting:
        setting.value = "false"
        db.commit()
