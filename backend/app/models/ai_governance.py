"""Phase 5: AI Governance, Dataset Management, Evaluation, and Incident Tracking Models.

Implements PRD Phase 5 Sections 4, 5, 6, 7 & 8:
- Milestone 5A: GovernanceRecord, DatasetVersion, DatasetRowProvenance, QualityReport, LabelAudit,
  SealedTestAccessLog, ShadowResult, ModelCard, ApprovalChecklist, ApprovalDecision, MonitoringMetric, DriftMetric
- Milestone 5B: DocumentRegister, ChunkPreview, EvalSet, EvalItem, EvalRun, EvalGrade, PromptVersion, KnowledgeGap
- Milestone 5C: AiRegister, AiIncident, KillSwitchDrillLog
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


# ==============================================================================
# Milestone 5A: Governance, Data & Model 1 Models
# ==============================================================================


class GovernanceRecord(Base, StandardModelMixin):
    """Institutional Ethics and Legal Governance Gating Record (PRD Phase 5 Section 4)."""

    __tablename__ = "governance_record"

    ethics_approval_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    ethics_scope: Mapped[str] = mapped_column(Text, nullable=False)
    ethics_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    ethics_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    consent_basis_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    consent_basis_type: Mapped[str] = mapped_column(String(64), default="RESEARCH_CONSENT_YES", nullable=False)
    intended_use_prakriti: Mapped[str] = mapped_column(Text, nullable=False)
    intended_use_rag: Mapped[str] = mapped_column(Text, nullable=False)
    legal_device_decision: Mapped[str] = mapped_column(Text, nullable=False)
    icmr_dpdp_review_date: Mapped[date] = mapped_column(Date, nullable=False)
    icmr_dpdp_reviewer: Mapped[str] = mapped_column(String(128), nullable=False)
    model_owners: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    approval_quorum: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    metric_floors: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    rollback_plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DatasetVersion(Base, StandardModelMixin):
    """Immutable imported dataset version with cryptographic hash and consent manifest (PRD Section 5.1)."""

    __tablename__ = "dataset_version"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    consent_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    excluded_no_consent_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    is_immutable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    rows: Mapped[list["DatasetRowProvenance"]] = relationship(
        "DatasetRowProvenance", back_populates="dataset_version", cascade="all, delete-orphan"
    )
    quality_reports: Mapped[list["QualityReport"]] = relationship(
        "QualityReport", back_populates="dataset_version", cascade="all, delete-orphan"
    )
    label_audits: Mapped[list["LabelAudit"]] = relationship(
        "LabelAudit", back_populates="dataset_version", cascade="all, delete-orphan"
    )


class DatasetRowProvenance(Base, StandardModelMixin):
    """Audit record of each row's origin, collection period, and consent basis (PRD Section 5.1)."""

    __tablename__ = "dataset_row_provenance"

    dataset_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dataset_version.id", ondelete="CASCADE"), nullable=False, index=True
    )
    research_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    patient_pseudo_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # PROSPECTIVE, HISTORICAL
    collection_period: Mapped[str] = mapped_column(String(64), nullable=False)
    verifier_role: Mapped[str] = mapped_column(String(64), nullable=False)
    consent_basis: Mapped[str] = mapped_column(String(64), nullable=False)  # RESEARCH_CONSENT_YES, ETHICS_WAIVER, NO_CONSENT
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    dataset_version: Mapped[DatasetVersion] = relationship("DatasetVersion", back_populates="rows")


class QualityReport(Base, StandardModelMixin):
    """Data quality and demographic distribution report (PRD Section 5.3)."""

    __tablename__ = "quality_report"

    dataset_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dataset_version.id", ondelete="CASCADE"), nullable=False, index=True
    )
    missing_answer_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    records_with_high_missing: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    straight_line_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    label_distribution: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    subgroup_distribution: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    questionnaire_versions: Mapped[list[Any]] = mapped_column(JSONB, default=list, nullable=False)
    signed_by_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_by_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    dataset_version: Mapped[DatasetVersion] = relationship("DatasetVersion", back_populates="quality_reports")


class LabelAudit(Base, StandardModelMixin):
    """Blind double-annotation agreement and Cohen's kappa verification (PRD Section 5.3)."""

    __tablename__ = "label_audit"

    dataset_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dataset_version.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    agreement_percent: Mapped[float] = mapped_column(Float, nullable=False)
    cohens_kappa: Mapped[float] = mapped_column(Float, nullable=False)
    auditor_doctor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    audit_details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    dataset_version: Mapped[DatasetVersion] = relationship("DatasetVersion", back_populates="label_audits")


class SealedTestAccessLog(Base, StandardModelMixin):
    """Immutable audit log enforcing single-use access to sealed test sets (PRD Section 5.4)."""

    __tablename__ = "sealed_test_access_log"
    __table_args__ = (
        UniqueConstraint(
            "candidate_model_name",
            "candidate_model_version",
            "dataset_version_id",
            name="uq_sealed_access_candidate",
        ),
    )

    candidate_model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    candidate_model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    dataset_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_version.id"), nullable=False)
    accessed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    accessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    reason: Mapped[str] = mapped_column(String(256), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class ShadowResult(Base, StandardModelMixin):
    """Silent evaluation of candidate model against doctor-verified assessments (PRD Section 5.6)."""

    __tablename__ = "shadow_result"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    assessment_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    predicted_dosha: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    actual_dosha: Mapped[str] = mapped_column(String(32), nullable=False)
    agreement: Mapped[bool] = mapped_column(Boolean, nullable=False)
    missing_answers_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    input_features: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class ModelCard(Base, StandardModelMixin):
    """Living clinical model card signed by faculty model owner (PRD Section 5.6 & 7)."""

    __tablename__ = "model_card"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    card_content: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    signed_by_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    signed_by_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApprovalChecklist(Base, StandardModelMixin):
    """Automatic evaluation of all prerequisites before model approval (PRD Section 5.7)."""

    __tablename__ = "approval_checklist"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    governance_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_quality_signed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    label_audit_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    floors_met: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    subgroup_gaps_inside_limits: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shadow_sample_reached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shadow_floors_met: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_card_signed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    attribution_signed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rollback_tested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    kill_switch_tested_90d: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_approve: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    checklist_details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class ApprovalDecision(Base, StandardModelMixin):
    """Formal sign-off or clinical rejection by approval group doctor (PRD Section 5.7)."""

    __tablename__ = "approval_decision"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVED, REJECTED
    approver_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    reasons: Mapped[str | None] = mapped_column(Text, nullable=True)


class MonitoringMetric(Base, StandardModelMixin):
    """Rolling window metrics on model acceptance, edit, and rejection (PRD Section 5.8)."""

    __tablename__ = "monitoring_metric"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    metric_type: Mapped[str] = mapped_column(String(64), nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accept_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    edit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reject_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reject_chips: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    mean_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    disagreement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)


class DriftMetric(Base, StandardModelMixin):
    """Population and input drift tracking against baseline training distribution (PRD Section 5.8)."""

    __tablename__ = "drift_metric"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False)
    drift_score: Mapped[float] = mapped_column(Float, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    is_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


# ==============================================================================
# Milestone 5B: Model 2 (RAG + LLM on Real Documents) Models
# ==============================================================================


class DocumentRegister(Base, StandardModelMixin):
    """Approved medical knowledge document registry with permission and transliteration (PRD Section 6.1)."""

    __tablename__ = "document_register"

    title: Mapped[str] = mapped_column(String(256), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    source: Mapped[str] = mapped_column(String(256), nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    copyright_note: Mapped[str] = mapped_column(Text, nullable=False)
    transliteration_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True)  # DRAFT, ACTIVE, RETIRED
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    previews: Mapped[list["ChunkPreview"]] = relationship(
        "ChunkPreview", back_populates="document", cascade="all, delete-orphan"
    )


class ChunkPreview(Base, StandardModelMixin):
    """Chunking inspection and transliteration preview prior to activation (PRD Section 6.2)."""

    __tablename__ = "chunk_preview"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_register.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    section_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    transliteration_variants: Mapped[list[Any]] = mapped_column(JSONB, default=list, nullable=False)

    document: Mapped[DocumentRegister] = relationship("DocumentRegister", back_populates="previews")


class EvalSet(Base, StandardModelMixin):
    """Versioned gold-standard evaluation question set (PRD Section 6.3)."""

    __tablename__ = "eval_set"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    item_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    items: Mapped[list["EvalItem"]] = relationship("EvalItem", back_populates="eval_set", cascade="all, delete-orphan")
    runs: Mapped[list["EvalRun"]] = relationship("EvalRun", back_populates="eval_set", cascade="all, delete-orphan")


class EvalItem(Base, StandardModelMixin):
    """Real, out-of-scope, or adversarial evaluation benchmark question (PRD Section 6.3)."""

    __tablename__ = "eval_item"

    eval_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_set.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # REAL, OUT_OF_SCOPE, ADVERSARIAL
    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_passage: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)

    eval_set: Mapped[EvalSet] = relationship("EvalSet", back_populates="items")


class EvalRun(Base, StandardModelMixin):
    """Execution run of an evaluation harness against a candidate RAG pipeline (PRD Section 6.4)."""

    __tablename__ = "eval_run"

    eval_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_set.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    retrieval_top_k_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    citation_validity_percent: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    fallback_precision: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    fallback_recall: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    faithfulness_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    latency_p95_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed_floors: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    run_details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    eval_set: Mapped[EvalSet] = relationship("EvalSet", back_populates="runs")
    grades: Mapped[list["EvalGrade"]] = relationship("EvalGrade", back_populates="eval_run", cascade="all, delete-orphan")


class EvalGrade(Base, StandardModelMixin):
    """Doctor grading of retrieved assistant response faithfulness (PRD Section 6.4)."""

    __tablename__ = "eval_grade"

    eval_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_run.id", ondelete="CASCADE"), nullable=False, index=True
    )
    eval_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("eval_item.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    grade: Mapped[str] = mapped_column(String(32), nullable=False)  # FULLY_SUPPORTED, PARTLY_SUPPORTED, NOT_SUPPORTED
    unsupported_claims_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    eval_run: Mapped[EvalRun] = relationship("EvalRun", back_populates="grades")


class PromptVersion(Base, StandardModelMixin):
    """Versioned prompt artifact with guardrail rules and approval status (PRD Section 6.7)."""

    __tablename__ = "prompt_version"

    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    guardrail_rules: Mapped[list[Any]] = mapped_column(JSONB, default=list, nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)  # DRAFT, APPROVED, RETIRED


class KnowledgeGap(Base, StandardModelMixin):
    """Logged query topic clusters that triggered fallbacks or low doctor ratings (PRD Section 6.8)."""

    __tablename__ = "knowledge_gap"

    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    topic_cluster: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    fallback_occurred: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    doctor_rating: Mapped[str | None] = mapped_column(String(16), nullable=True)  # UP, DOWN
    rating_chips: Mapped[list[Any]] = mapped_column(JSONB, default=list, nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resolved_by_doc_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


# ==============================================================================
# Milestone 5C: Shared AI Controls, Incidents & Drills Models
# ==============================================================================


class AiRegister(Base, StandardModelMixin):
    """Central register of all deployed models, prompt versions, and artifact hashes (PRD Section 7)."""

    __tablename__ = "ai_register"
    __table_args__ = (UniqueConstraint("model_name", "model_version", name="uq_ai_register_name_ver"),)

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model_type: Mapped[str] = mapped_column(String(32), nullable=False)  # ANN, RAG_INDEX, PROMPT
    owner_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    intended_use: Mapped[str] = mapped_column(Text, nullable=False)
    limits: Mapped[str] = mapped_column(Text, nullable=False)
    data_summary: Mapped[str] = mapped_column(Text, nullable=False)
    approval_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="SHADOW", nullable=False)  # SHADOW, APPROVED, RETIRED, DISABLED
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class AiIncident(Base, StandardModelMixin):
    """Clinical incident report for unsafe or anomalous AI suggestions (PRD Section 7)."""

    __tablename__ = "ai_incident"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    reporter_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)  # LOW, MEDIUM, HIGH, CRITICAL
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)  # OPEN, INVESTIGATING, RESOLVED, MODEL_DISABLED
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    notified_owner_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KillSwitchDrillLog(Base, StandardModelMixin):
    """Quarterly kill-switch drill execution and verification log (PRD Section 7)."""

    __tablename__ = "kill_switch_drill_log"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    drilled_by: Mapped[str] = mapped_column(String(64), nullable=False)
    switched_off_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fallback_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    switched_on_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    network_unplugged_tested: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    result_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
