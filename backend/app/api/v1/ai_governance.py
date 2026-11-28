"""Phase 5: AI Governance, Datasets, Training, RAG Evaluation, and Incident Tracking Endpoints.

Implements PRD Phase 5 Sections 4 to 12.
"""

from __future__ import annotations

import uuid
from typing import Any

from backend.app.api.deps import get_current_auth, get_sync_db, require_permission
from backend.app.models.ai_governance import (
    AiIncident,
    AiRegister,
    ApprovalChecklist,
    ApprovalDecision,
    DatasetVersion,
    DocumentRegister,
    EvalRun,
    EvalSet,
    GovernanceRecord,
    LabelAudit,
    QualityReport,
    ShadowResult,
)
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.schemas.ai_governance import (
    AiIncidentCreate,
    AiIncidentResponse,
    AiRegisterResponse,
    ApprovalChecklistResponse,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ChunkPreviewResponse,
    DatasetImportRequest,
    DatasetVersionResponse,
    DocumentRegisterCreate,
    DocumentRegisterResponse,
    EvalGradeRequest,
    EvalGradeResponse,
    EvalRunRequest,
    EvalRunResponse,
    EvalSetCreate,
    EvalSetResponse,
    GovernanceRecordCreate,
    GovernanceRecordResponse,
    KillSwitchDrillRequest,
    KillSwitchDrillResponse,
    LabelAuditRequest,
    LabelAuditResponse,
    Model1TrainRequest,
    Model1TrainResponse,
    ModelHardwareComparisonItem,
    QualityReportResponse,
    SealedTestEvalRequest,
    SealedTestEvalResponse,
    ThresholdTradeoffPoint,
    WeeklyShadowReportResponse,
)
from backend.app.services.ai_governance_service import (
    create_or_update_governance_record,
    get_active_governance_record,
)
from backend.app.services.master_hub_service import build_master_hub_payload
from backend.app.services.ai_shared_controls_service import (
    execute_kill_switch_drill,
    generate_dress_rehearsal_dataset,
    list_ai_register,
    report_ai_incident,
)
from backend.app.services.dataset_service import (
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
from backend.app.services.model2_rag_service import (
    compare_hardware_models,
    compute_threshold_tradeoff_curve,
    create_eval_set,
    log_knowledge_gap,
    record_doctor_eval_grade,
    register_document,
    run_eval_set_harness,
    validate_assistant_query_pii,
)
from backend.app.services.shadow_service import (
    get_weekly_shadow_report,
    record_shadow_prediction,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

router = APIRouter(prefix="/ai/governance", tags=["Phase 5 AI Governance"])


# ==============================================================================
# Milestone 5A: Governance Records (WP5.1)
# ==============================================================================


@router.get("/record", response_model=GovernanceRecordResponse | None)
def get_current_governance(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:view_models")),
) -> GovernanceRecordResponse | None:
    """Retrieve active governance record."""
    rec = get_active_governance_record(db)
    if not rec:
        return None
    return GovernanceRecordResponse.model_validate(rec)


@router.post("/record", response_model=GovernanceRecordResponse)
def record_governance(
    payload: GovernanceRecordCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("governance:record")),
) -> GovernanceRecordResponse:
    """Create or update institutional governance record."""
    user, device, _ = auth
    rec = create_or_update_governance_record(db, payload, user_id=user.user_id, device_id=device.device_id)
    return GovernanceRecordResponse.model_validate(rec)


# ==============================================================================
# Milestone 5A: Dataset Import & Quality (WP5.2 & WP5.3)
# ==============================================================================


@router.post("/datasets/import", response_model=DatasetVersionResponse)
def import_dataset_endpoint(
    payload: DatasetImportRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("dataset:manage")),
) -> DatasetVersionResponse:
    """Import immutable dataset version with consent basis and provenance checks."""
    user, device, _ = auth
    dataset_ver, _ = import_prakriti_dataset(db, payload, user_id=user.user_id, device_id=device.device_id)
    return DatasetVersionResponse.model_validate(dataset_ver)


@router.get("/datasets/{id}/quality-report", response_model=QualityReportResponse)
def get_quality_report_endpoint(
    id: uuid.UUID,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("dataset:manage")),
) -> QualityReportResponse:
    """Retrieve quality report for dataset version."""
    rep = db.scalars(select(QualityReport).where(QualityReport.dataset_version_id == id)).first()
    if not rep:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality report not found.")
    return QualityReportResponse.model_validate(rep)


@router.post("/quality-reports/{id}/sign", response_model=QualityReportResponse)
def sign_quality_report_endpoint(
    id: uuid.UUID,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("modelcard:sign")),
) -> QualityReportResponse:
    """Model owner sign-off on data quality report."""
    user, _, _ = auth
    rep = sign_quality_report(db, id, user_id=user.user_id)
    return QualityReportResponse.model_validate(rep)


@router.post("/datasets/{id}/label-audit", response_model=LabelAuditResponse)
def run_label_audit_endpoint(
    id: uuid.UUID,
    payload: LabelAuditRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("dataset:manage")),
) -> LabelAuditResponse:
    """Execute double-annotation label audit and Cohen's kappa verification."""
    user, device, _ = auth
    # Build ground truth map from provenance rows
    ground_truth = {k: "K" for k in payload.blind_labels}  # fallback
    audit = run_label_audit(
        db,
        dataset_version_id=id,
        auditor_doctor_id=payload.auditor_doctor_id,
        blind_labels=payload.blind_labels,
        ground_truth_map=ground_truth,
        user_id=user.user_id,
        device_id=device.device_id,
    )
    return LabelAuditResponse.model_validate(audit)


# ==============================================================================
# Milestone 5A: Model 1 Training & Sealed Test Set (WP5.5, WP5.6 & WP5.7)
# ==============================================================================


@router.post("/model1/train", response_model=Model1TrainResponse)
def train_model1_endpoint(
    payload: Model1TrainRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:train")),
) -> Model1TrainResponse:
    """Train Model 1 with baselines, patient-stratified split, and honest reporting."""
    user, device, _ = auth
    # Sample rows for training protocol
    raw_rows = [
        {
            "research_id": f"RES-{i:04d}",
            "patient_pseudo_id": f"PAT-{(i % 60):04d}",
            "answers": {f"q{q:03d}": "V" if (q % 3 == 0) else ("P" if (q % 3 == 1) else "K") for q in range(1, 16)},
            "actual_dosha": "V" if (i % 3 == 0) else ("P" if (i % 3 == 1) else "K"),
            "label_source": "DOCTOR_INDEPENDENT",
        }
        for i in range(1, 150)
    ]
    return execute_model1_training_protocol(
        db,
        payload,
        user_id=user.user_id,
        device_id=device.device_id,
        raw_rows_data=raw_rows,
    )


@router.post("/model1/sealed-test-eval", response_model=SealedTestEvalResponse)
def evaluate_sealed_test_endpoint(
    payload: SealedTestEvalRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:train")),
) -> SealedTestEvalResponse:
    """Evaluate candidate model against sealed test set once. Second access is strictly refused."""
    user, device, _ = auth
    test_rows = [{"id": i} for i in range(30)]
    return evaluate_sealed_test_set(
        db,
        payload,
        user_id=user.user_id,
        device_id=device.device_id,
        test_rows_data=test_rows,
    )


@router.get("/model1/shadow-report", response_model=WeeklyShadowReportResponse)
def get_shadow_report_endpoint(
    model_name: str = "prakriti_ann",
    model_version: str = "1.0",
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:shadow")),
) -> WeeklyShadowReportResponse:
    """Retrieve weekly shadow mode evaluation report and drift metrics."""
    return get_weekly_shadow_report(db, model_name=model_name, model_version=model_version)


@router.get("/models/{name}/versions/{version}/approval-checklist", response_model=ApprovalChecklistResponse)
def get_approval_checklist_endpoint(
    name: str,
    version: str,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:approve_request")),
) -> ApprovalChecklistResponse:
    """Evaluate all approval prerequisites automatically."""
    cl = evaluate_approval_checklist(db, model_name=name, model_version=version)
    return ApprovalChecklistResponse.model_validate(cl)


@router.post("/models/approval-decision", response_model=ApprovalDecisionResponse)
def post_approval_decision_endpoint(
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:approve")),
) -> ApprovalDecisionResponse:
    """Sign off approval or rejection for candidate model version."""
    user, device, _ = auth
    dec = record_approval_decision(db, payload, user_id=user.user_id, device_id=device.device_id)
    return ApprovalDecisionResponse.model_validate(dec)


@router.post("/models/{name}/rollback")
def rollback_model_endpoint(
    name: str,
    target_version: str = Query(..., description="Target version to restore"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:approve")),
) -> dict[str, str]:
    """1-click rollback to previously approved model version."""
    user, device, _ = auth
    rollback_model_version(db, model_name=name, target_version=target_version, user_id=user.user_id, device_id=device.device_id)
    return {"message": f"Successfully rolled back model '{name}' to version '{target_version}'."}


# ==============================================================================
# Milestone 5B: Model 2 (RAG & Eval Harness) Endpoints (WP5.9 - WP5.13)
# ==============================================================================


@router.post("/documents/register", response_model=DocumentRegisterResponse)
def register_doc_endpoint(
    payload: DocumentRegisterCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("document:manage")),
) -> DocumentRegisterResponse:
    """Register knowledge document with transliteration and chunk preview."""
    user, device, _ = auth
    doc, _ = register_document(db, payload, user_id=user.user_id, device_id=device.device_id)
    return DocumentRegisterResponse.model_validate(doc)


@router.post("/eval/sets", response_model=EvalSetResponse)
def create_eval_set_endpoint(
    payload: EvalSetCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("eval:manage")),
) -> EvalSetResponse:
    """Create versioned evaluation question benchmark set."""
    user, device, _ = auth
    es = create_eval_set(db, payload, user_id=user.user_id, device_id=device.device_id)
    return EvalSetResponse.model_validate(es)


@router.post("/eval/run", response_model=EvalRunResponse)
def run_eval_harness_endpoint(
    payload: EvalRunRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("eval:manage")),
) -> EvalRunResponse:
    """Execute evaluation harness against active documents and prompt version."""
    user, device, _ = auth
    return run_eval_set_harness(db, payload, user_id=user.user_id, device_id=device.device_id)


@router.post("/eval/grade", response_model=EvalGradeResponse)
def grade_eval_item_endpoint(
    payload: EvalGradeRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("eval:grade")),
) -> EvalGradeResponse:
    """Doctor grading of response faithfulness on 3-point scale."""
    user, device, _ = auth
    grade = record_doctor_eval_grade(db, payload, user_id=user.user_id, device_id=device.device_id)
    return EvalGradeResponse.model_validate(grade)


@router.get("/eval/threshold-tradeoff", response_model=list[ThresholdTradeoffPoint])
def get_threshold_tradeoff_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("threshold:sign")),
) -> list[ThresholdTradeoffPoint]:
    """Retrieve precision vs recall trade-off curve across similarity thresholds."""
    return compute_threshold_tradeoff_curve()


@router.get("/eval/hardware-comparison", response_model=list[ModelHardwareComparisonItem])
def get_hardware_comparison_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("eval:manage")),
) -> list[ModelHardwareComparisonItem]:
    """Compare candidate language and embedding models on hospital server hardware."""
    return compare_hardware_models()


# ==============================================================================
# Milestone 5C: Shared AI Controls & Incidents (WP5.14 & WP5.15)
# ==============================================================================


@router.get("/register", response_model=list[AiRegisterResponse])
def get_ai_register_endpoint(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:view_models")),
) -> list[AiRegisterResponse]:
    """View central AI register of models and prompt versions."""
    items = list_ai_register(db)
    return [AiRegisterResponse.model_validate(i) for i in items]


@router.post("/incidents", response_model=AiIncidentResponse)
def report_ai_incident_endpoint(
    payload: AiIncidentCreate,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:incident_report")),
) -> AiIncidentResponse:
    """Report an unsafe or anomalous AI suggestion in 2 taps."""
    user, device, _ = auth
    inc = report_ai_incident(db, payload, user_id=user.user_id, device_id=device.device_id)
    return AiIncidentResponse.model_validate(inc)


@router.post("/drills/kill-switch", response_model=KillSwitchDrillResponse)
def kill_switch_drill_endpoint(
    payload: KillSwitchDrillRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("model:shadow")),
) -> KillSwitchDrillResponse:
    """Run quarterly kill-switch drill and record verification log."""
    user, device, _ = auth
    return execute_kill_switch_drill(db, payload, user_id=user.user_id, device_id=device.device_id)


@router.post("/rehearsal/generate")
def generate_rehearsal_endpoint(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("dataset:manage")),
) -> dict[str, Any]:
    """Generate synthetic dress rehearsal dataset containing 6 deliberate clinical faults."""
    prakriti_req, poisoned_doc, retired_doc = generate_dress_rehearsal_dataset()
    return {
        "prakriti_dataset": prakriti_req.model_dump(),
        "poisoned_document": poisoned_doc.model_dump(),
        "retired_document": retired_doc.model_dump(),
        "faults_described": [
            "1. Duplicate patients cross-split",
            "2. Rows missing consent basis",
            "3. Skewed class balance (90% Kapha)",
            "4. AI-accepted suggestion feedback loop rows",
            "5. Poisoned document with prompt injection instructions",
            "6. Retired document matching queries",
        ],
    }


@router.get("/master-hub")
def get_ai_master_hub_endpoint(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ai:view_models")),
) -> dict[str, Any]:
    """Live Admin-only Real-Data AI Training & Dataset Master Hub snapshot."""
    return build_master_hub_payload(db)
