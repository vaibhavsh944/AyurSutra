"""AyurSutra AI Model Registry and Prediction Audit Models.

Implements PRD Section 6.11:
- P0-AI-2: Model registry (name, version, status: SHADOW, APPROVED, DISABLED, approved_by, approved_on)
- P0-AI-3: Kill switch (DISABLED status)
- P0-AI-4: Backend-written model_prediction audit records (input reference, output, confidence, action_taken)
- P0-AI-5: Zero-identifier allow-list enforcement
- P0-AI-7: Reusable advisory badge and advisory_flag=True
- Approval group and approval members for model & clinical governance
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from backend.app.db.base import Base, StandardModelMixin
from pgvector.sqlalchemy import Vector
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
from sqlalchemy.dialects.postgresql import ENUM, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class ApprovalGroup(Base, StandardModelMixin):
    """Clinical and administrative governance approval boards."""

    __tablename__ = "approval_group"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    members: Mapped[list["ApprovalMember"]] = relationship(
        "ApprovalMember", back_populates="group", cascade="all, delete-orphan"
    )


class ApprovalMember(Base, StandardModelMixin):
    """Members assigned to an approval group."""

    __tablename__ = "approval_member"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_approval_member"),)

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_group.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="CASCADE"),
        nullable=False,
    )

    group: Mapped["ApprovalGroup"] = relationship("ApprovalGroup", back_populates="members")


class ModelRegistry(Base):
    """AI Model catalog with lifecycle status and zero-identifier allow-list."""

    __tablename__ = "model_registry"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_model_name_version"),
        CheckConstraint(
            "status IN ('SHADOW', 'APPROVED', 'DISABLED')",
            name="chk_model_registry_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="SHADOW")
    allow_list: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_on: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Standard columns
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_device: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False)
    version_num: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    void_reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ModelPrediction(Base, StandardModelMixin):
    """Audit record of every inference call, output payload, and clinical action."""

    __tablename__ = "model_prediction"
    __table_args__ = (
        CheckConstraint(
            "action_taken IN ('ACCEPT', 'EDIT', 'REJECT', 'DISMISS') OR action_taken IS NULL",
            name="chk_model_pred_action",
        ),
    )

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    input_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    output_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    shown_to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_user.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action_taken: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    advisory_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PrakritiAssessment(Base, StandardModelMixin):
    """Prakriti questionnaire responses, AI suggestion, and doctor verification (PRD Section 10)."""

    __tablename__ = "prakriti_assessment"

    assessment_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    consultation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("consultation.id"), nullable=True, index=True)
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    who_answered: Mapped[str] = mapped_column(String(32), default="PATIENT", nullable=False)  # PATIENT, ATTENDANT
    acute_illness: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    ai_suggestion: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    verified_dosha_primary: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verified_dosha_secondary: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="AI_SUGGESTED_UNVERIFIED", nullable=False, index=True)
    rejection_reason_chip: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified_by_doctor_id: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(nullable=True)
    label_source: Mapped[str] = mapped_column(String(32), default="DOCTOR_INDEPENDENT", nullable=False)
    doctor_first_value: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AiDocument(Base, StandardModelMixin):
    """KLE-approved knowledge document for RAG assistant (PRD Section 11)."""

    __tablename__ = "ai_document"

    title: Mapped[str] = mapped_column(String(256), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # SOP, CONTRAINDICATION_RULES, etc.
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    approved_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    approved_on: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    corpus_type: Mapped[str] = mapped_column(
        ENUM("CLINICAL", "PATIENT_FAQ", name="ai_corpus_type", create_type=False),
        default="CLINICAL",
        server_default="CLINICAL",
        nullable=False,
        index=True,
    )
    source_filename: Mapped[str | None] = mapped_column(String(256), nullable=True)
    authority_tier: Mapped[str] = mapped_column(String(32), default="GENERAL", server_default="GENERAL", nullable=False, index=True)
    authority_weight: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0", nullable=False)
    clinical_domain: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    chunks: Mapped[list["AiChunk"]] = relationship(
        "AiChunk", back_populates="document", cascade="all, delete-orphan", order_by="AiChunk.chunk_index"
    )


class AiChunk(Base, StandardModelMixin):
    """Embedded chunk of an active document with vector and keyword search (PRD Section 11)."""

    __tablename__ = "ai_chunk"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_document.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(1024), nullable=True)
    keywords_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_filename: Mapped[str | None] = mapped_column(String(256), nullable=True)
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clinical_domain: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    authority_priority: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0", nullable=False)
    chunk_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    document: Mapped[AiDocument] = relationship("AiDocument", back_populates="chunks")


class TrainingRun(Base, StandardModelMixin):
    """Log of Prakriti model training pipeline runs and validation metrics (PRD Section 10)."""

    __tablename__ = "training_run"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    dataset_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    refusal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DatasetExportLog(Base, StandardModelMixin):
    """Audit log of anonymized dataset exports for model training (PRD Section 10)."""

    __tablename__ = "dataset_export_log"

    dataset_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    export_path: Mapped[str | None] = mapped_column(String(256), nullable=True)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    exported_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    exported_at: Mapped[datetime] = mapped_column(nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
