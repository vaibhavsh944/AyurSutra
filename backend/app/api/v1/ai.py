"""AI Model Registry and Inference Governance API Endpoints.

Implements PRD Section 6.11 (P0-AI-1 to P0-AI-7) and PRD Phase 2 Section 10 & 11:
- GET /models: View models and status (P0-AI-2)
- POST /models/{name}/kill-switch: 1-click immediate kill switch (P0-AI-3)
- POST /models/{name}/approve: Model approval gate (P0-AI-2, Phase 2 Section 10)
- POST /predict: Inference pipeline enforcing zero-identifiers & allow-list (P0-AI-4, P0-AI-5, P0-AI-7)
- POST /predictions/{id}/action: Doctor feedback (Accept, Edit, Reject, Reason) (P0-AI-4)
- Model 1 (Prakriti ANN): questions, predict, assessments, verify, train, export (Phase 2 Section 10)
- Model 2 (KLE RAG Assistant): query, ingest, retire, eval (Phase 2 Section 11)
"""

from __future__ import annotations

import uuid
from typing import Any

from backend.app.api.deps import get_current_auth, get_sync_db, require_permission
from backend.app.models.ai import ModelRegistry
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.setting import Setting
from backend.app.models.user import AppUser
from backend.app.schemas.ai import (
    ActionRecordRequest,
    AssistantQueryRequest,
    AssistantQueryResponse,
    CitationChip,
    DatasetExportResponse,
    DocumentIngestionRequest,
    KillSwitchResponse,
    ModelListResponse,
    ModelRegistryItem,
    PrakritiAssessmentCreate,
    PrakritiAssessmentResponse,
    PrakritiDoctorVerifyRequest,
    PrakritiInferenceRequest,
    PrakritiQuestion,
    PrakritiSuggestion,
    PredictAdvisoryRequest,
    PredictAdvisoryResponse,
    TrainingRunResponse,
)
from backend.app.services.ai_service import (
    approve_model,
    kill_switch,
    list_models,
    predict_advisory,
    record_prediction_action,
    set_model_shadow,
)
from backend.app.services.assistant_service import (
    answer_assistant_query,
    ingest_document,
    retire_document,
    run_assistant_eval_harness,
    seed_demo_ai_documents,
)
from backend.app.services.prakriti_service import (
    ALLOW_LIST_PRAKRITI,
    doctor_verify_prakriti,
    export_anonymized_prakriti_dataset,
    get_prakriti_questions,
    predict_prakriti,
    run_prakriti_training_pipeline,
    save_prakriti_assessment,
    validate_inference_allow_list,
)
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/ai", tags=["AI Governance"])


# ==============================================================================
# Phase 0 AI Endpoints (P0-AI-1 to P0-AI-7)
# ==============================================================================


@router.get("/models", response_model=ModelListResponse)
def get_all_models(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:view_models")),
    db: Session = Depends(get_sync_db),
) -> ModelListResponse:
    """List all registered AI models and their current lifecycle status (P0-AI-2)."""
    models = list_models(db)
    items = [
        ModelRegistryItem(
            id=m.id,
            name=m.name,
            version=m.version,
            description=m.description,
            status=m.status,
            allow_list=m.allow_list or [],
            approved_by=m.approved_by,
            approved_on=m.approved_on,
        )
        for m in models
    ]
    return ModelListResponse(models=items, count=len(items))


@router.post("/models/{name}/kill-switch", response_model=KillSwitchResponse)
def trigger_kill_switch(
    name: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:kill_switch")),
    db: Session = Depends(get_sync_db),
) -> KillSwitchResponse:
    """One-click kill switch to disable model immediately (P0-AI-3).

    Subsequent calls for this model return MODEL_DISABLED and fall back to rules.
    """
    user, device, _ = auth
    try:
        model = kill_switch(
            session=db,
            model_name=name,
            admin_user_id=str(user.id),
            device_id=device.id,
        )

        # Synchronize setting toggle only for the targeted Model 1 (Prakriti) or Model 2 (RAG/Assistant)
        name_low = name.lower()
        setting_key: str | None = None
        if "prakriti" in name_low:
            setting_key = "ai.kill_switch_prakriti"
        elif any(k in name_low for k in ("rag", "assistant", "faq")):
            setting_key = "ai.kill_switch_assistant"

        if setting_key:
            st = db.scalars(select(Setting).where(Setting.key == setting_key)).first()
            if st:
                st.value = "true"
                st.updated_by = str(user.id)
            else:
                db.add(
                    Setting(
                        key=setting_key,
                        value="true",
                        default_value="false",
                        status="USER_SET",
                        description=f"Kill switch for {name}",
                        created_by=str(user.id),
                        created_device=device.id,
                        updated_by=str(user.id),
                    )
                )
            db.commit()

        return KillSwitchResponse(
            model=model.name,
            status=model.status,
            message=f"Model '{name}' disabled at once via kill switch. Operational rules fallback active.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e


@router.post("/models/{name}/approve", response_model=KillSwitchResponse)
def approve_model_endpoint(
    name: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:approve_model")),
    db: Session = Depends(get_sync_db),
) -> KillSwitchResponse:
    """Approve a model from SHADOW to APPROVED (P0-AI-2, Phase 2 Section 10 & 15)."""
    user, device, _ = auth
    try:
        model = approve_model(
            session=db,
            model_name=name,
            approver_user_id=str(user.id),
            device_id=device.id,
        )
        return KillSwitchResponse(
            model=model.name,
            status=model.status,
            message=f"Model '{name}' approved for clinical advisory display.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


@router.post("/models/{name}/shadow", response_model=KillSwitchResponse)
def shadow_model_endpoint(
    name: str,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:approve_model")),
    db: Session = Depends(get_sync_db),
) -> KillSwitchResponse:
    """Return model to silent SHADOW evaluation (P0-AI-2)."""
    user, device, _ = auth
    try:
        model = set_model_shadow(
            session=db,
            model_name=name,
            user_id=str(user.id),
            device_id=device.id,
        )
        return KillSwitchResponse(
            model=model.name,
            status=model.status,
            message=f"Model '{name}' set to silent SHADOW evaluation.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e


@router.post("/predict", response_model=PredictAdvisoryResponse)
async def predict_advisory_endpoint(
    payload: PredictAdvisoryRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:predict")),
    db: Session = Depends(get_sync_db),
) -> PredictAdvisoryResponse:
    """Execute AI inference request under strict governance.

    PRD Section 6.11:
    - Zero-identifier allow-list enforcement (P0-AI-5). Rejects UHID, name, phone, address.
    - If DISABLED, returns MODEL_DISABLED within 1 request of switch (P0-AI-3).
    - If SHADOW, logs silently and returns shown_to_doctor=False (P0-AI-2).
    - If APPROVED, returns advisory output with advisory_flag=True (P0-AI-7).
    """
    user, device, _ = auth
    try:
        result = await predict_advisory(
            session=db,
            model_name=payload.model_name,
            inputs=payload.inputs,
            user_id=str(user.id),
            device_id=device.id,
            input_reference=payload.input_reference,
        )
        return PredictAdvisoryResponse(
            status=result["status"],
            shown_to_doctor=result.get("shown_to_doctor", False),
            prediction_id=result.get("prediction_id"),
            model=result.get("model", payload.model_name),
            version=result.get("version", "0.0.0"),
            advisory=result.get("advisory"),
            confidence=result.get("confidence"),
            advisory_flag=result.get("advisory_flag", True),
            fallback_to_rules=result.get("fallback_to_rules", True),
            message=result.get("message", ""),
        )
    except ValueError as e:
        # Zero-identifier or allow-list violation
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e


@router.post("/predictions/{prediction_id}/action", response_model=dict)
def record_action_endpoint(
    prediction_id: str,
    payload: ActionRecordRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:predict")),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Record clinical action taken on an AI advisory (P0-AI-4).

    Accept, Edit, Reject, Dismiss with mandatory or optional reason.
    """
    user, device, _ = auth
    try:
        pred = record_prediction_action(
            session=db,
            prediction_id=prediction_id,
            action_taken=payload.action_taken,
            action_reason=payload.action_reason,
            user_id=str(user.id),
            device_id=device.id,
        )
        return {
            "prediction_id": str(pred.id),
            "action_taken": pred.action_taken,
            "action_reason": pred.action_reason,
            "updated_at": pred.updated_at.isoformat() if pred.updated_at else None,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


# ==============================================================================
# Model 1: Prakriti ANN Endpoints (PRD Phase 2 Section 10)
# ==============================================================================


@router.get(
    "/prakriti/questions",
    response_model=list[PrakritiQuestion],
    summary="Get Prakriti 21-question NIMHANS BPI questionnaire",
)
def get_prakriti_questions_endpoint(
    language: str = "en",
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> list[PrakritiQuestion]:
    """Return all 21 NIMHANS BPI Prakriti questionnaire questions translated into target language."""
    return get_prakriti_questions(language=language)


@router.post(
    "/prakriti/predict",
    response_model=PrakritiSuggestion,
    summary="Inference for Prakriti ANN (zero-identifier)",
)
def predict_prakriti_endpoint(
    payload: PrakritiInferenceRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> PrakritiSuggestion:
    """Predict Prakriti using neural model under strict zero-identifier allow-list."""
    # Enforce allow-list validation (rejects any non-allow-listed keys with 422)
    validate_inference_allow_list(payload.answers)

    # Check kill switch
    kill_switch = db.scalars(select(Setting).where(Setting.key == "ai.kill_switch_prakriti")).first()
    if kill_switch and kill_switch.value and kill_switch.value.lower() == "true":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Prakriti AI model is currently disabled by administrator kill switch.",
        )

    margin_setting = db.scalars(select(Setting).where(Setting.key == "prakriti.dual_type_margin")).first()
    margin = float(margin_setting.value) if margin_setting and margin_setting.value else 0.10
    return predict_prakriti(answers=payload.answers, dual_type_margin=margin, is_demo=True)


@router.post(
    "/prakriti/assessments",
    response_model=PrakritiAssessmentResponse,
    summary="Record Prakriti assessment and get AI suggestion",
)
def create_prakriti_assessment_endpoint(
    payload: PrakritiAssessmentCreate,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> PrakritiAssessmentResponse:
    """Save questionnaire responses, compute suggestion, and log to audit."""
    user, device, _ = auth
    ass = save_prakriti_assessment(
        db=db,
        patient_uhid=payload.patient_uhid,
        answers=payload.answers,
        who_answered=payload.who_answered,
        acute_illness=payload.acute_illness,
        language=payload.language,
        consultation_id=payload.consultation_id,
        user_id=str(user.user_id),
        device_id=device.id,
    )
    return PrakritiAssessmentResponse(
        assessment_id=ass.assessment_id,
        patient_uhid=ass.patient_uhid,
        consultation_id=ass.consultation_id,
        answers=ass.answers,
        who_answered=ass.who_answered,
        acute_illness=ass.acute_illness,
        language=ass.language,
        ai_suggestion=PrakritiSuggestion(**ass.ai_suggestion) if ass.ai_suggestion else None,
        verified_dosha_primary=ass.verified_dosha_primary,
        verified_dosha_secondary=ass.verified_dosha_secondary,
        status=ass.status,
        rejection_reason_chip=ass.rejection_reason_chip,
        verified_by_doctor_id=ass.verified_by_doctor_id,
        verified_at=ass.verified_at,
        label_source=ass.label_source or "DOCTOR_INDEPENDENT",
        doctor_first_value=ass.doctor_first_value,
    )


@router.post(
    "/prakriti/assessments/{assessment_id}/verify",
    response_model=PrakritiAssessmentResponse,
    summary="Doctor verify Prakriti suggestion",
)
def verify_prakriti_assessment_endpoint(
    assessment_id: str,
    payload: PrakritiDoctorVerifyRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> PrakritiAssessmentResponse:
    """Doctor verifies (ACCEPT, EDIT, REJECT) the Prakriti suggestion."""
    user, _, _ = auth
    ass = doctor_verify_prakriti(
        db=db,
        assessment_id=assessment_id,
        action=payload.action,
        verified_dosha_primary=payload.verified_dosha_primary,
        verified_dosha_secondary=payload.verified_dosha_secondary,
        rejection_reason_chip=payload.rejection_reason_chip,
        doctor_id=str(user.user_id),
        doctor_first_value=payload.doctor_first_value,
        label_source=payload.label_source,
    )
    return PrakritiAssessmentResponse(
        assessment_id=ass.assessment_id,
        patient_uhid=ass.patient_uhid,
        consultation_id=ass.consultation_id,
        answers=ass.answers,
        who_answered=ass.who_answered,
        acute_illness=ass.acute_illness,
        language=ass.language,
        ai_suggestion=PrakritiSuggestion(**ass.ai_suggestion) if ass.ai_suggestion else None,
        verified_dosha_primary=ass.verified_dosha_primary,
        verified_dosha_secondary=ass.verified_dosha_secondary,
        status=ass.status,
        rejection_reason_chip=ass.rejection_reason_chip,
        verified_by_doctor_id=ass.verified_by_doctor_id,
        verified_at=ass.verified_at,
        label_source=ass.label_source or "DOCTOR_INDEPENDENT",
        doctor_first_value=ass.doctor_first_value,
    )


@router.post(
    "/prakriti/train",
    response_model=TrainingRunResponse,
    summary="Train Prakriti neural network",
)
def train_prakriti_model_endpoint(
    records: list[dict[str, Any]] | None = None,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> TrainingRunResponse:
    """Train new Prakriti model. Enforces clinical record floor and patient-level splitting."""
    user, _, _ = auth
    if records is None:
        export_data = export_anonymized_prakriti_dataset(db, str(user.user_id))
        records = export_data["records"]

    run = run_prakriti_training_pipeline(db, records, user_id=str(user.user_id))
    return TrainingRunResponse(
        model_name=run.model_name,
        model_version=run.model_version,
        dataset_hash=run.dataset_hash,
        dataset_record_count=run.dataset_record_count,
        status=run.status,
        metrics=run.metrics or {},
        refusal_reason=run.refusal_reason,
        is_demo_only=run.is_demo_only,
    )


@router.get(
    "/prakriti/export",
    response_model=DatasetExportResponse,
    summary="Export anonymized Prakriti dataset",
)
def export_prakriti_dataset_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> DatasetExportResponse:
    """Export doctor-verified Prakriti records without any PII or UHID."""
    user, _, _ = auth
    export_dict = export_anonymized_prakriti_dataset(db, str(user.user_id))
    return DatasetExportResponse(**export_dict)


# ==============================================================================
# Model 2: Knowledge Retrieval (RAG Assistant) Endpoints (PRD Phase 2 Section 11)
# ==============================================================================


@router.post(
    "/assistant/query",
    response_model=AssistantQueryResponse,
    summary="Query RAG clinical assistant",
)
def assistant_query_endpoint(
    payload: AssistantQueryRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> AssistantQueryResponse:
    """Query KLE clinical knowledge base strictly with citations and fallbacks."""
    user, _, _ = auth
    return answer_assistant_query(
        db=db,
        query=payload.question,
        language=payload.language,
        user_id=str(user.user_id),
    )


@router.post("/assistant/documents", summary="Ingest approved clinical SOP or document")
def ingest_document_endpoint(
    payload: DocumentIngestionRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Ingest, chunk, and index an approved clinical document."""
    user, device, _ = auth
    doc = ingest_document(
        db=db,
        title=payload.title,
        doc_type=payload.doc_type,
        content=payload.content,
        language=payload.language,
        version=payload.version,
        approved_by=str(user.user_id),
        section_title=payload.section_title,
        is_demo=False,
        user_id=str(user.user_id),
        device_id=device.id,
    )
    return {
        "document_id": str(doc.id),
        "title": doc.title,
        "doc_type": doc.doc_type,
        "version": doc.version,
        "status": doc.status,
    }


@router.post("/assistant/documents/{document_id}/retire", summary="Retire document from search")
def retire_document_endpoint(
    document_id: uuid.UUID,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Retire document so it immediately ceases to appear in assistant answers."""
    user, _, _ = auth
    retire_document(db, document_id, str(user.user_id))
    return {"status": "success", "document_id": str(document_id), "retired": True}


@router.get("/assistant/eval", summary="Run RAG assistant evaluation harness")
def run_assistant_eval_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Run automated evaluation test suite with in-scope and out-of-scope queries."""
    from backend.app.models.ai import AiDocument
    has_kle_sop = db.scalars(
        select(AiDocument.id).where(
            AiDocument.title == "KLE SOP: Shirodhara Protocol",
            AiDocument.status == "ACTIVE",
            AiDocument.voided_at.is_(None),
        )
    ).first()
    if not has_kle_sop:
        seed_demo_ai_documents(db, "system")
    return run_assistant_eval_harness(db)


class KillSwitchToggleRequest(BaseModel):
    model: str  # prakriti_ann or kle_rag_assistant
    disabled: bool  # True to disable, False to enable


@router.post("/kill-switch", summary="Toggle AI model kill switch")
def toggle_kill_switch_endpoint(
    payload: KillSwitchToggleRequest,
    auth: tuple[AppUser, Device, LoginSession] = Depends(get_current_auth),
    db: Session = Depends(get_sync_db),
) -> dict[str, Any]:
    """Immediate 1-click kill switch disabling AI model within one request (PRD Section 11 & Section 15)."""
    user, _, _ = auth
    model_lower = payload.model.lower()
    setting_key = f"ai.kill_switch_{'prakriti' if 'prakriti' in model_lower else 'assistant'}"
    st = db.scalars(select(Setting).where(Setting.key == setting_key)).first()
    val_str = "true" if payload.disabled else "false"
    if st:
        st.value = val_str
        st.updated_by = str(user.user_id)
    else:
        st = Setting(
            key=setting_key,
            value=val_str,
            default_value="false",
            status="USER_SET",
            description=f"Kill switch for {payload.model}",
            created_by=str(user.user_id),
            created_device="admin_console",
            updated_by=str(user.user_id),
        )
        db.add(st)

    # Also update model registry if present
    mod = db.scalars(select(ModelRegistry).where(ModelRegistry.name == payload.model)).first()
    if mod:
        mod.status = "DISABLED" if payload.disabled else "SHADOW"
        mod.updated_by = str(user.user_id)

    db.commit()
    return {
        "model": payload.model,
        "disabled": payload.disabled,
        "message": f"Kill switch for '{payload.model}' set to disabled={payload.disabled}.",
    }
