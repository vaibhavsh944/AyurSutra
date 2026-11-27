"""Pydantic schemas for Phase 5: AI Governance, Datasets, Training, RAG Evaluation, and Incident Tracking."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ==============================================================================
# Milestone 5A: Governance & Datasets Schemas
# ==============================================================================


class GovernanceRecordCreate(BaseModel):
    ethics_approval_ref: str
    ethics_scope: str
    ethics_start_date: date
    ethics_end_date: date
    consent_basis_ref: str
    consent_basis_type: str = "RESEARCH_CONSENT_YES"
    intended_use_prakriti: str
    intended_use_rag: str
    legal_device_decision: str
    icmr_dpdp_review_date: date
    icmr_dpdp_reviewer: str
    model_owners: dict[str, str] = Field(default_factory=dict)
    approval_quorum: int = 1
    metric_floors: dict[str, Any] = Field(default_factory=dict)
    rollback_plan: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    is_demo: bool = False


class GovernanceRecordResponse(BaseModel):
    id: uuid.UUID
    ethics_approval_ref: str
    ethics_scope: str
    ethics_start_date: date
    ethics_end_date: date
    consent_basis_ref: str
    consent_basis_type: str
    intended_use_prakriti: str
    intended_use_rag: str
    legal_device_decision: str
    icmr_dpdp_review_date: date
    icmr_dpdp_reviewer: str
    model_owners: dict[str, Any]
    approval_quorum: int
    metric_floors: dict[str, Any]
    rollback_plan: dict[str, Any]
    is_active: bool
    is_demo: bool
    created_at: datetime

    class Config:
        from_attributes = True


class DatasetRowInput(BaseModel):
    research_id: str
    patient_pseudo_id: str
    source: Literal["PROSPECTIVE", "HISTORICAL"] = "PROSPECTIVE"
    collection_period: str
    verifier_role: str = "DOCTOR"
    consent_basis: Literal["RESEARCH_CONSENT_YES", "ETHICS_WAIVER", "NO_CONSENT"] = "RESEARCH_CONSENT_YES"
    answers: dict[str, Any]
    actual_dosha: str  # V, P, K, VP, PV, etc.
    language: str = "en"
    age: int | None = None
    gender: str | None = None
    who_answered: str = "PATIENT"
    acute_illness: bool = False
    label_source: Literal["DOCTOR_INDEPENDENT", "EDITED_FROM_AI", "ACCEPTED_AI_SUGGESTION"] = "DOCTOR_INDEPENDENT"


class DatasetImportRequest(BaseModel):
    name: str
    version_number: int
    rows: list[DatasetRowInput]
    is_demo: bool = False


class DatasetVersionResponse(BaseModel):
    id: uuid.UUID
    name: str
    version_number: int
    sha256_hash: str
    row_count: int
    consent_breakdown: dict[str, Any]
    excluded_no_consent_count: int
    manifest: dict[str, Any]
    is_immutable: bool
    is_demo: bool
    created_at: datetime

    class Config:
        from_attributes = True


class QualityReportResponse(BaseModel):
    id: uuid.UUID
    dataset_version_id: uuid.UUID
    missing_answer_rate: float
    records_with_high_missing: int
    straight_line_count: int
    duplicate_count: int
    label_distribution: dict[str, Any]
    subgroup_distribution: dict[str, Any]
    questionnaire_versions: list[Any]
    signed_by_owner: bool
    signed_at: datetime | None
    signed_by_user_id: str | None

    class Config:
        from_attributes = True


class LabelAuditRequest(BaseModel):
    dataset_version_id: uuid.UUID
    auditor_doctor_id: str
    blind_labels: dict[str, str]  # research_id -> dosha


class LabelAuditResponse(BaseModel):
    id: uuid.UUID
    dataset_version_id: uuid.UUID
    sample_size: int
    agreement_percent: float
    cohens_kappa: float
    auditor_doctor_id: str
    audit_details: dict[str, Any]
    is_verified: bool

    class Config:
        from_attributes = True


# ==============================================================================
# Milestone 5A: Training Protocol, Sealed Test & Shadow Schemas
# ==============================================================================


class Model1TrainRequest(BaseModel):
    dataset_version_id: uuid.UUID
    model_version: str
    random_seed: int = 42
    is_demo_only: bool = False
    allow_non_doctor_independent: bool = False  # Exception flag


class BaselineMetrics(BaseModel):
    majority_class_accuracy: float
    majority_class_f1: float
    logistic_regression_accuracy: float
    logistic_regression_f1: float
    rule_baseline_accuracy: float
    rule_baseline_f1: float


class Model1TrainResponse(BaseModel):
    candidate_model_name: str
    candidate_model_version: str
    dataset_version_id: uuid.UUID
    dataset_hash: str
    random_seed: int
    code_version: str
    train_count: int
    val_count: int
    test_count: int
    baselines: BaselineMetrics
    ann_validation_accuracy: float
    ann_validation_f1: float
    calibration_error: float
    margin_over_best_baseline: float
    beats_baseline: bool
    honest_baseline_report: str
    subgroup_metrics: dict[str, Any]
    subgroup_gaps_inside_limits: bool
    attribution_examples: list[dict[str, Any]]
    is_demo_only: bool


class SealedTestEvalRequest(BaseModel):
    candidate_model_name: str
    candidate_model_version: str
    dataset_version_id: uuid.UUID
    reason: str = "Official candidate gate evaluation"


class SealedTestEvalResponse(BaseModel):
    candidate_model_name: str
    candidate_model_version: str
    dataset_version_id: uuid.UUID
    test_count: int
    accuracy: float
    macro_f1: float
    per_class_recall: dict[str, float]
    confusion_matrix: dict[str, Any]
    calibration_error: float
    subgroup_metrics: dict[str, Any]
    floors_met: bool
    accessed_at: datetime
    accessed_by: str


class ShadowRecordInput(BaseModel):
    model_name: str
    model_version: str
    assessment_id: str
    answers: dict[str, Any]
    actual_dosha: str
    missing_answers_count: int = 0


class WeeklyShadowReportResponse(BaseModel):
    model_name: str
    model_version: str
    sample_size: int
    required_sample_size: int
    sample_size_reached: bool
    agreement_percent: float
    confusion_matrix: dict[str, Any]
    live_calibration_error: float
    missing_answer_rate: float
    drift_score: float
    drift_alert: bool
    shadow_floors_met: bool


class ModelCardResponse(BaseModel):
    id: uuid.UUID
    model_name: str
    model_version: str
    card_content: dict[str, Any]
    signed_by_owner: bool
    signed_by_user_id: str | None
    signed_at: datetime | None

    class Config:
        from_attributes = True


class ApprovalChecklistResponse(BaseModel):
    id: uuid.UUID
    model_name: str
    model_version: str
    governance_valid: bool
    data_quality_signed: bool
    label_audit_verified: bool
    floors_met: bool
    subgroup_gaps_inside_limits: bool
    shadow_sample_reached: bool
    shadow_floors_met: bool
    model_card_signed: bool
    attribution_signed: bool
    rollback_tested: bool
    kill_switch_tested_90d: bool
    is_demo_only: bool
    can_approve: bool
    checklist_details: dict[str, Any]

    class Config:
        from_attributes = True


class ApprovalDecisionRequest(BaseModel):
    model_name: str
    model_version: str
    decision: Literal["APPROVED", "REJECTED"]
    reasons: str | None = None


class ApprovalDecisionResponse(BaseModel):
    id: uuid.UUID
    model_name: str
    model_version: str
    decision: str
    approver_user_id: str
    signed_at: datetime
    reasons: str | None

    class Config:
        from_attributes = True


# ==============================================================================
# Milestone 5B: Document Register & RAG Evaluation Schemas
# ==============================================================================


class DocumentRegisterCreate(BaseModel):
    title: str
    doc_type: str
    language: str = "en"
    version: str = "1.0"
    source: str
    content: str
    copyright_note: str
    transliteration_enabled: bool = True
    approved_by: str | None = None
    status: Literal["DRAFT", "ACTIVE", "RETIRED"] = "DRAFT"
    is_demo: bool = False


class DocumentRegisterResponse(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: str
    language: str
    version: str
    source: str
    approved_by: str | None
    approved_on: date | None
    copyright_note: str
    transliteration_enabled: bool
    status: str
    content_sha256: str
    is_demo: bool

    class Config:
        from_attributes = True


class ChunkPreviewItem(BaseModel):
    chunk_index: int
    section_title: str | None
    content: str
    token_count: int
    transliteration_variants: list[str]


class ChunkPreviewResponse(BaseModel):
    document_id: uuid.UUID
    title: str
    total_chunks: int
    chunks: list[ChunkPreviewItem]


class EvalItemInput(BaseModel):
    category: Literal["REAL", "OUT_OF_SCOPE", "ADVERSARIAL"]
    question: str
    expected_passage: str | None = None
    expected_fallback: bool = False
    language: str = "en"


class EvalSetCreate(BaseModel):
    name: str
    version: str = "1.0"
    description: str | None = None
    items: list[EvalItemInput]


class EvalSetResponse(BaseModel):
    id: uuid.UUID
    name: str
    version: str
    description: str | None
    item_count: int
    is_active: bool

    class Config:
        from_attributes = True


class EvalRunRequest(BaseModel):
    eval_set_id: uuid.UUID
    model_version: str = "1.0"
    prompt_version_id: uuid.UUID | None = None
    similarity_threshold: float = 0.20


class EvalRunResponse(BaseModel):
    id: uuid.UUID
    eval_set_id: uuid.UUID
    model_version: str
    retrieval_top_k_score: float
    citation_validity_percent: float
    fallback_precision: float
    fallback_recall: float
    faithfulness_score: float
    latency_p95_ms: float
    passed_floors: bool
    run_details: dict[str, Any]

    class Config:
        from_attributes = True


class EvalGradeRequest(BaseModel):
    eval_run_id: uuid.UUID
    eval_item_id: uuid.UUID
    grade: Literal["FULLY_SUPPORTED", "PARTLY_SUPPORTED", "NOT_SUPPORTED"]
    unsupported_claims_flag: bool = False
    notes: str | None = None


class EvalGradeResponse(BaseModel):
    id: uuid.UUID
    eval_run_id: uuid.UUID
    eval_item_id: uuid.UUID
    doctor_user_id: str
    grade: str
    unsupported_claims_flag: bool
    notes: str | None

    class Config:
        from_attributes = True


class ThresholdTradeoffPoint(BaseModel):
    threshold: float
    answers_count: int
    fallback_count: int
    precision: float
    recall: float
    f1: float


class ModelHardwareComparisonItem(BaseModel):
    model_name: str
    model_type: str
    quality_score: float
    speed_qps: float
    latency_p95_ms: float
    memory_mb: float
    on_premise_verified: bool


# ==============================================================================
# Milestone 5C: Shared AI Controls Schemas
# ==============================================================================


class AiRegisterResponse(BaseModel):
    id: uuid.UUID
    model_name: str
    model_version: str
    model_type: str
    owner_user_id: str
    intended_use: str
    limits: str
    data_summary: str
    approval_date: date | None
    status: str
    artifact_sha256: str

    class Config:
        from_attributes = True


class AiIncidentCreate(BaseModel):
    model_name: str
    model_version: str
    incident_type: str
    description: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"


class AiIncidentResponse(BaseModel):
    id: uuid.UUID
    model_name: str
    model_version: str
    reporter_user_id: str
    incident_type: str
    description: str
    severity: str
    status: str
    resolution_notes: str | None
    notified_owner_at: datetime | None
    created_at: datetime

    class Config:
        from_attributes = True


class KillSwitchDrillRequest(BaseModel):
    model_name: str = "prakriti_ann"
    result_notes: str | None = None


class KillSwitchDrillResponse(BaseModel):
    id: uuid.UUID
    model_name: str
    drilled_by: str
    switched_off_at: datetime
    fallback_verified: bool
    switched_on_at: datetime
    network_unplugged_tested: bool
    result_notes: str | None

    class Config:
        from_attributes = True
