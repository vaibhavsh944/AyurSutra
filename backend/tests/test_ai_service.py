"""Automated Test Suite for AI Service Shell, Registry, Kill Switch, and Predictions.

Implements and verifies PRD Section 6.11 (P0-AI-1 to P0-AI-7) & Section 11 Acceptance Tests:
- [ ] A DISABLED model returns MODEL_DISABLED within one request of the switch (P0-AI-3)
- [ ] A field not on the allow-list is rejected (P0-AI-5)
- [ ] Kill switch test passes
- [ ] Only APPROVED output is shown to doctors. SHADOW runs silently and logs (P0-AI-2)
- [ ] Zero-identifier contract: names, UHID, phone, and address are strictly rejected (P0-AI-5)
- [ ] Advisory flag is attached to all predictions (P0-AI-7)
"""

from collections.abc import Generator

import pytest
from ai_service.app.main import app as ai_app
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.ai import ModelPrediction, ModelRegistry
from backend.app.models.event_log import EventLog
from backend.app.models.user import AppUser
from backend.app.services.ai_service import validate_ai_input_payload
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_client = TestClient(app)
ai_client = TestClient(ai_app)

# Use the existing shared test device from other test suites
DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _ensure_user(db: Session, role: str) -> str:
    """Create test user if needed and return a session cookie."""
    user_id = f"test_{role.lower()}_ai"
    pin = "Test@123"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Test {role} AI",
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

    res = backend_client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Login failed for {role}: {res.text}"
    cookie = res.cookies.get(COOKIE_NAME)
    assert cookie is not None
    return str(cookie)


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def _set_model_status(db: Session, model_name: str, new_status: str) -> None:
    """Directly set model status via DB for test setup (not testing this path)."""
    model = db.scalars(select(ModelRegistry).where(ModelRegistry.name == model_name)).first()
    assert model is not None, f"Model {model_name} not found"
    model.status = new_status
    model.version_num = model.version_num + 1
    db.commit()


# ─── 1. AI Container Endpoints ─────────────────────────────────────────────


def test_ai_container_health_and_models() -> None:
    """P0-AI-6: /health, /models, stub /predict returns MODEL_NOT_LOADED."""
    h = ai_client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "healthy"
    assert h.json()["service"] == "ayursutra-ai-service"

    m = ai_client.get("/models")
    assert m.status_code == 200
    assert m.json()["status"] == "no_models_enabled"

    p = ai_client.post(
        "/predict",
        json={"model_name": "dosha_recommender", "inputs": {"prakriti": "Vata"}},
    )
    assert p.status_code == 503
    assert p.json()["status"] == "MODEL_NOT_LOADED"


# ─── 2. Zero-Identifier Allow-List ──────────────────────────────────────────


def test_zero_identifier_allow_list_rejections(db: Session) -> None:
    """P0-AI-5 & Section 11: Forbidden PII fields and non-allowed fields both rejected."""
    model = db.scalars(
        select(ModelRegistry).where(ModelRegistry.name == "dosha_recommender")
    ).first()
    assert model is not None

    # Valid
    valid = {
        "prakriti": "Pitta",
        "vikriti": "Vata",
        "age_group": "adult",
        "season": "sharad",
        "symptom_tags": ["joint_pain"],
    }
    validate_ai_input_payload(model, valid)  # must not raise

    # Forbidden: uhid
    with pytest.raises(ValueError, match="forbidden patient identifier"):
        validate_ai_input_payload(model, {**valid, "uhid": "AS-0001234"})

    # Forbidden: patient name
    with pytest.raises(ValueError, match="forbidden patient identifier"):
        validate_ai_input_payload(model, {**valid, "name": "Patient Name"})

    # Forbidden: phone
    with pytest.raises(ValueError, match="forbidden patient identifier"):
        validate_ai_input_payload(model, {**valid, "phone": "+919876543210"})

    # Forbidden: address
    with pytest.raises(ValueError, match="forbidden patient identifier"):
        validate_ai_input_payload(model, {**valid, "address": "Main St"})

    # Allow-list violation: not-declared field
    with pytest.raises(ValueError, match="Allow-list violation"):
        validate_ai_input_payload(model, {**valid, "salary": 50000})


def test_allow_list_violation_via_api(db: Session) -> None:
    """P0-AI-5: HTTP 422 when input contains a field not in the model's allow-list."""
    doctor_cookie = _ensure_user(db, "DOCTOR")
    res = backend_client.post(
        "/api/v1/ai/predict",
        json={
            "model_name": "dosha_recommender",
            "inputs": {"uhid": "AS-0001234-5"},  # forbidden PII
        },
        cookies={COOKIE_NAME: doctor_cookie},
        headers=_headers(),
    )
    assert res.status_code == 422
    assert "forbidden patient identifier" in res.json()["detail"].lower()


# ─── 3. Kill Switch (P0-AI-3) ───────────────────────────────────────────────


def test_kill_switch_immediate_effect(db: Session) -> None:
    """P0-AI-3 & Section 11: DISABLED model returns MODEL_DISABLED within one request."""
    admin_cookie = _ensure_user(db, "ADMIN")
    doctor_cookie = _ensure_user(db, "DOCTOR")

    # Ensure APPROVED for pre-condition
    _set_model_status(db, "dosha_recommender", "APPROVED")

    valid_payload = {
        "model_name": "dosha_recommender",
        "inputs": {"prakriti": "Vata", "vikriti": "Pitta"},
    }

    # 1. APPROVED → doctor gets ADVISORY_READY
    res_before = backend_client.post(
        "/api/v1/ai/predict",
        json=valid_payload,
        cookies={COOKIE_NAME: doctor_cookie},
        headers=_headers(),
    )
    assert res_before.status_code == 200
    assert res_before.json()["status"] == "ADVISORY_READY"
    assert res_before.json()["shown_to_doctor"] is True
    assert res_before.json()["advisory_flag"] is True

    # 2. ADMIN fires Kill Switch and verifies immediate MODEL_DISABLED, then restores
    try:
        kill_res = backend_client.post(
            "/api/v1/ai/models/dosha_recommender/kill-switch",
            cookies={COOKIE_NAME: admin_cookie},
            headers=_headers(),
        )
        assert kill_res.status_code == 200
        assert kill_res.json()["status"] == "DISABLED"
        assert "disabled at once" in kill_res.json()["message"]

        # Verify AI_KILL_SWITCH event in audit log
        db.expire_all()
        event = db.scalars(
            select(EventLog)
            .where(EventLog.action == "AI_KILL_SWITCH")
            .order_by(EventLog.sequence_num.desc())
        ).first()
        assert event is not None, "AI_KILL_SWITCH event should be recorded in event_log"
        assert event.entity_type == "model_registry"

        # 3. Next request -> MODEL_DISABLED within ONE request
        res_after = backend_client.post(
            "/api/v1/ai/predict",
            json=valid_payload,
            cookies={COOKIE_NAME: doctor_cookie},
            headers=_headers(),
        )
        assert res_after.status_code == 200
        data_after = res_after.json()
        assert data_after["status"] == "MODEL_DISABLED"
        assert data_after["fallback_to_rules"] is True
        assert data_after["shown_to_doctor"] is False
    finally:
        _set_model_status(db, "dosha_recommender", "APPROVED")


# ─── 4. SHADOW Mode (P0-AI-2) ───────────────────────────────────────────────


def test_shadow_mode_suppresses_output_but_logs(db: Session) -> None:
    """P0-AI-2: SHADOW model runs silently, logs to model_prediction, not shown to doctor."""
    admin_cookie = _ensure_user(db, "ADMIN")
    doctor_cookie = _ensure_user(db, "DOCTOR")

    # Set to SHADOW via API
    shadow_res = backend_client.post(
        "/api/v1/ai/models/dosha_recommender/shadow",
        cookies={COOKIE_NAME: admin_cookie},
        headers=_headers(),
    )
    assert shadow_res.status_code == 200
    assert shadow_res.json()["status"] == "SHADOW"

    res = backend_client.post(
        "/api/v1/ai/predict",
        json={
            "model_name": "dosha_recommender",
            "inputs": {"prakriti": "Kapha", "season": "sharad"},
            "input_reference": "ref-anon-shadow-test",
        },
        cookies={COOKIE_NAME: doctor_cookie},
        headers=_headers(),
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SHADOW_LOGGED"
    assert data["shown_to_doctor"] is False
    assert data["fallback_to_rules"] is True
    pred_id = data["prediction_id"]
    assert pred_id is not None

    # Verify model_prediction row recorded with advisory_flag=True
    import uuid

    pred = db.get(ModelPrediction, uuid.UUID(pred_id))
    assert pred is not None
    assert pred.model_name == "dosha_recommender"
    assert pred.advisory_flag is True


# ─── 5. Doctor Action Feedback (P0-AI-4) ────────────────────────────────────


def test_doctor_action_feedback_recorded(db: Session) -> None:
    """P0-AI-4: Doctor records Accept/Edit/Reject on AI advisory output."""
    _ensure_user(db, "ADMIN")
    doctor_cookie = _ensure_user(db, "DOCTOR")

    # Re-approve model
    _set_model_status(db, "dosha_recommender", "APPROVED")

    pred_res = backend_client.post(
        "/api/v1/ai/predict",
        json={
            "model_name": "dosha_recommender",
            "inputs": {"prakriti": "Vata-Pitta", "age_group": "adult"},
        },
        cookies={COOKIE_NAME: doctor_cookie},
        headers=_headers(),
    )
    assert pred_res.status_code == 200
    pred_id = pred_res.json()["prediction_id"]
    assert pred_id is not None

    action_res = backend_client.post(
        f"/api/v1/ai/predictions/{pred_id}/action",
        json={"action_taken": "ACCEPT", "action_reason": "Matches classical Lakshanas"},
        cookies={COOKIE_NAME: doctor_cookie},
        headers=_headers(),
    )
    assert action_res.status_code == 200
    assert action_res.json()["action_taken"] == "ACCEPT"
    assert action_res.json()["action_reason"] == "Matches classical Lakshanas"

    import uuid

    pred = db.get(ModelPrediction, uuid.UUID(pred_id))
    assert pred is not None
    assert pred.action_taken == "ACCEPT"
