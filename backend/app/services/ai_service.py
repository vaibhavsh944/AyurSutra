"""AyurSutra AI Service Integration and Governance Layer.

Implements PRD Section 6.11:
- P0-AI-1: Isolated AI container communication with no external routing.
- P0-AI-2: Model registry (SHADOW, APPROVED, DISABLED). Only APPROVED output shown to doctors.
- P0-AI-3: Kill switch: ADMIN sets model DISABLED in 1 click, effective at once (returns MODEL_DISABLED).
- P0-AI-4: Backend writes model_prediction audit rows.
- P0-AI-5: Zero-identifier contract: enforces allow-list and rejects any patient identifiers.
- P0-AI-6: Handling stub /predict and MODEL_NOT_LOADED.
- P0-AI-7: Every AI output flagged advisory=True with AdvisoryBadge.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from backend.app.models.ai import ModelPrediction, ModelRegistry
from backend.app.models.user import AppUser
from backend.app.services.audit import sync_log_event
from sqlalchemy import select
from sqlalchemy.orm import Session

# P0-AI-5: Strict prohibited identifier keywords that can never appear in AI payloads
FORBIDDEN_IDENTIFIER_FIELDS: frozenset[str] = frozenset(
    {
        "name",
        "patient_name",
        "first_name",
        "last_name",
        "uhid",
        "phone",
        "phone_number",
        "mobile",
        "address",
        "street",
        "pincode",
        "email",
        "aadhar",
        "national_id",
        "dob",
        "date_of_birth",
    }
)


def validate_ai_input_payload(model: ModelRegistry, payload: dict[str, Any]) -> None:
    """Enforce Zero-Identifier Contract and model allow-list (PRD P0-AI-5).

    Raises ValueError if:
    1. Any prohibited identifier key is present.
    2. Any key is not explicitly present in the model's allow-list.
    """
    allowed_keys = set(model.allow_list or [])

    for key in payload.keys():
        key_lower = key.strip().lower()
        if key_lower in FORBIDDEN_IDENTIFIER_FIELDS:
            raise ValueError(
                f"Zero-identifier violation: Input contains forbidden patient identifier '{key}'"
            )
        if key not in allowed_keys:
            raise ValueError(
                f"Allow-list violation: Field '{key}' is not allowed for model '{model.name}'. Allowed: {sorted(allowed_keys)}"
            )


def list_models(session: Session) -> list[ModelRegistry]:
    """List all active (non-voided) registered models and their lifecycle status."""
    stmt = (
        select(ModelRegistry)
        .where(ModelRegistry.voided_at.is_(None))
        .order_by(ModelRegistry.name, ModelRegistry.created_at.desc())
    )
    return list(session.scalars(stmt).all())


def get_model_by_name(session: Session, name: str) -> ModelRegistry | None:
    """Retrieve active model by name, preferring APPROVED non-demo model, then NIMHANS candidate."""
    from sqlalchemy import case

    stmt = (
        select(ModelRegistry)
        .where(ModelRegistry.name == name, ModelRegistry.voided_at.is_(None))
        .order_by(
            case((ModelRegistry.is_demo.is_(False), 0), else_=1),
            case((ModelRegistry.status == "APPROVED", 0), else_=1),
            case((ModelRegistry.version.ilike("%nimhans%"), 0), else_=1),
            ModelRegistry.created_at.desc(),
        )
    )
    return session.scalars(stmt).first()


def kill_switch(
    session: Session,
    model_name: str,
    admin_user_id: str,
    device_id: str,
) -> ModelRegistry:
    """Immediately disable a model in one click (PRD P0-AI-3).

    Effective at once. Any subsequent call returns MODEL_DISABLED.
    """
    model = get_model_by_name(session, model_name)
    if not model:
        raise ValueError(f"Model '{model_name}' not found in registry")

    old_status = model.status
    model.status = "DISABLED"
    model.updated_at = datetime.now(UTC)
    model.updated_by = admin_user_id
    model.version_num = model.version_num + 1

    # Log to tamper-evident audit log in the SAME transaction (P0-LOG-3: atomic coupling)
    sync_log_event(
        session=session,
        entity_type="model_registry",
        entity_id=str(model.id),
        action="AI_KILL_SWITCH",
        user_id=admin_user_id,
        device_id=device_id,
        old_value={"name": model.name, "status": old_status},
        new_value={"name": model.name, "status": "DISABLED"},
        source="live",
    )

    session.commit()
    session.refresh(model)

    return model


def approve_model(
    session: Session,
    model_name: str,
    approver_user_id: str,
    device_id: str,
) -> ModelRegistry:
    """Approve a model for clinical display to doctors (PRD P0-AI-2, Phase 2 Section 10 & 15)."""
    model = get_model_by_name(session, model_name)
    if not model:
        raise ValueError(f"Model '{model_name}' not found in registry")

    # PRD Phase 2 Section 10 & 15: A DEMO model cannot be approved
    if getattr(model, "is_demo", False) or "demo" in (model.version or "").lower() or "demo" in (model.description or "").lower():
        raise ValueError(f"Model '{model_name}' version '{model.version}' is a DEMO model and cannot be approved.")

    old_status = model.status
    now_utc = datetime.now(UTC)
    model.status = "APPROVED"
    approver_uuid: uuid.UUID | None = None
    if isinstance(approver_user_id, uuid.UUID):
        approver_uuid = approver_user_id
    elif isinstance(approver_user_id, str):
        try:
            approver_uuid = uuid.UUID(approver_user_id)
        except ValueError:
            u = session.scalars(select(AppUser).where(AppUser.user_id == approver_user_id)).first()
            if u:
                approver_uuid = u.id

    model.approved_by = approver_uuid
    model.approved_on = now_utc
    model.updated_at = now_utc
    model.updated_by = str(approver_user_id)
    model.version_num = model.version_num + 1

    sync_log_event(
        session=session,
        entity_type="model_registry",
        entity_id=str(model.id),
        action="AI_MODEL_APPROVED",
        user_id=str(approver_user_id),
        device_id=device_id,
        old_value={"name": model.name, "status": old_status},
        new_value={"name": model.name, "status": "APPROVED", "approved_on": now_utc.isoformat()},
        source="live",
    )

    session.commit()
    session.refresh(model)

    return model


def set_model_shadow(
    session: Session,
    model_name: str,
    user_id: str,
    device_id: str,
) -> ModelRegistry:
    """Put model into silent SHADOW evaluation mode (PRD P0-AI-2)."""
    model = get_model_by_name(session, model_name)
    if not model:
        raise ValueError(f"Model '{model_name}' not found in registry")

    old_status = model.status
    now_utc = datetime.now(UTC)
    model.status = "SHADOW"
    model.updated_at = now_utc
    model.updated_by = str(user_id)
    model.version_num = model.version_num + 1

    sync_log_event(
        session=session,
        entity_type="model_registry",
        entity_id=str(model.id),
        action="AI_MODEL_SHADOW",
        user_id=str(user_id),
        device_id=device_id,
        old_value={"name": model.name, "status": old_status},
        new_value={"name": model.name, "status": "SHADOW"},
        source="live",
    )

    session.commit()
    session.refresh(model)

    return model


async def query_ai_container(
    ai_service_url: str,
    model_name: str,
    inputs: dict[str, Any],
) -> tuple[dict[str, Any], float | None, str]:
    """Query isolated AI service container (PRD P0-AI-1 & P0-AI-6)."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(
                f"{ai_service_url.rstrip('/')}/predict",
                json={"model_name": model_name, "inputs": inputs},
            )
            data = resp.json()
            if resp.status_code == 200:
                return data.get("output", data), data.get("confidence", 0.85), "SUCCESS"
            else:
                return data, None, data.get("status", "MODEL_NOT_LOADED")
    except Exception:
        # AI service unreachable or offline; return stub response
        return (
            {
                "status": "MODEL_NOT_LOADED",
                "message": "AI service offline or stub returned. Falling back to operational rules.",
            },
            None,
            "MODEL_NOT_LOADED",
        )


async def predict_advisory(
    session: Session,
    model_name: str,
    inputs: dict[str, Any],
    user_id: str,
    device_id: str,
    ai_service_url: str = "http://127.0.0.1:8100",
    input_reference: str | None = None,
) -> dict[str, Any]:
    """Execute AI inference advisory flow with full governance checks.

    1. Check Model Registry status. If DISABLED -> return MODEL_DISABLED immediately (P0-AI-3).
    2. Enforce Zero-Identifier allow-list contract (P0-AI-5).
    3. Query isolated AI container.
    4. Write model_prediction audit row with model version, input, output, confidence (P0-AI-4).
    5. Check SHADOW mode: if SHADOW, do NOT show to doctor (P0-AI-2).
    6. Return result with advisory_flag=True (P0-AI-7).
    """
    model = get_model_by_name(session, model_name)
    if not model:
        raise ValueError(f"Model '{model_name}' not found in registry")

    # P0-AI-3: Kill switch takes effect immediately
    if model.status == "DISABLED":
        return {
            "status": "MODEL_DISABLED",
            "fallback_to_rules": True,
            "model": model.name,
            "version": model.version,
            "message": "Model is DISABLED via kill switch. Operational rules fallback active.",
        }

    # P0-AI-5: Zero-identifier contract check
    validate_ai_input_payload(model, inputs)

    # Query AI Service
    raw_output, confidence, service_status = await query_ai_container(
        ai_service_url=ai_service_url,
        model_name=model_name,
        inputs=inputs,
    )

    safe_ref = input_reference or f"ref-{uuid.uuid4().hex[:12]}"
    now_utc = datetime.now(UTC)
    parsed_user_id = uuid.UUID(user_id) if isinstance(user_id, str) and len(user_id) == 36 else None

    # P0-AI-4: Backend writes model_prediction row
    pred = ModelPrediction(
        model_name=model.name,
        model_version=model.version,
        input_reference=safe_ref,
        input_payload=inputs,
        output_payload=raw_output,
        confidence=confidence,
        shown_to_user_id=parsed_user_id,
        action_taken=None,
        action_reason=None,
        advisory_flag=True,  # P0-AI-7
        created_at=now_utc,
        created_by=str(user_id),
        created_device=device_id,
        updated_at=now_utc,
        updated_by=str(user_id),
        version=1,
    )
    session.add(pred)
    session.commit()
    session.refresh(pred)

    # Log to audit log
    sync_log_event(
        session=session,
        entity_type="model_prediction",
        entity_id=str(pred.id),
        action="INFERENCE",
        user_id=str(user_id),
        device_id=device_id,
        old_value=None,
        new_value={
            "model": model.name,
            "version": model.version,
            "status": model.status,
            "confidence": confidence,
            "service_status": service_status,
        },
        source="live",
    )

    # P0-AI-2: Only APPROVED output is shown to doctors. SHADOW runs silently.
    if model.status == "SHADOW":
        return {
            "status": "SHADOW_LOGGED",
            "shown_to_doctor": False,
            "prediction_id": str(pred.id),
            "model": model.name,
            "version": model.version,
            "fallback_to_rules": True,
            "message": "Model is in silent SHADOW evaluation. Output recorded for audit but suppressed from clinical view.",
        }

    # Model is APPROVED: show advisory with AdvisoryBadge metadata
    return {
        "status": "ADVISORY_READY",
        "shown_to_doctor": True,
        "prediction_id": str(pred.id),
        "model": model.name,
        "version": model.version,
        "advisory": raw_output,
        "confidence": confidence,
        "advisory_flag": True,
        "fallback_to_rules": service_status == "MODEL_NOT_LOADED",
        "message": "Advisory recommendation generated. Doctor confirmation required.",
    }


def record_prediction_action(
    session: Session,
    prediction_id: str,
    action_taken: str,
    action_reason: str | None,
    user_id: str,
    device_id: str,
) -> ModelPrediction:
    """Record doctor action taken on AI advisory output (Accept, Edit, Reject, reason)."""
    valid_actions = {"ACCEPT", "EDIT", "REJECT", "DISMISS"}
    action_upper = action_taken.strip().upper()
    if action_upper not in valid_actions:
        raise ValueError(f"Invalid action '{action_taken}'. Must be one of {valid_actions}")

    pred = session.get(ModelPrediction, uuid.UUID(prediction_id))
    if not pred:
        raise ValueError(f"Prediction record '{prediction_id}' not found")

    old_action = pred.action_taken
    pred.action_taken = action_upper
    pred.action_reason = action_reason
    pred.updated_at = datetime.now(UTC)
    pred.updated_by = str(user_id)
    pred.version = pred.version + 1

    session.commit()
    session.refresh(pred)

    sync_log_event(
        session=session,
        entity_type="model_prediction",
        entity_id=str(pred.id),
        action=f"ACTION_{action_upper}",
        user_id=str(user_id),
        device_id=device_id,
        old_value={"action_taken": old_action},
        new_value={"action_taken": action_upper, "action_reason": action_reason},
        source="live",
    )

    return pred
