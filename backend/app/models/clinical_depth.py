"""Phase 4 Clinical Depth Data Models (PRD Phase 4).

Covers:
- Form Engine: FormVersionStatus, FormImportLog, FormAnswer
- Examination: ExamRecord
- Procedure Records: ProcedureFormBinding, VegaEntry, BastiEntry, PostProcedureVitals
- Shuddhi: ShuddhiCriteria, ShuddhiAssessment
- Adverse Events: AdverseReview, AdverseSecondReview, AdverseClearance
- Outcome Scores: ScaleDefinition, ScaleMapping, OutcomeScore
- Review Consultation: ReviewConsult, ComplaintChange
- Rules Engine: RuleTestCase, RuleTestRun, RuleOverrideLog
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from backend.app.db.base import Base, StandardColumnsMixin, StandardModelMixin
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


# ==============================================================================
# 1. Form Engine Models (WP4.1)
# ==============================================================================

class FormVersionStatus(Base, StandardModelMixin):
    """Audit log of form version status transitions."""

    __tablename__ = "form_version_status"

    form_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    changed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FormImportLog(Base, StandardModelMixin):
    """Audit log of imported form definitions with validation results."""

    __tablename__ = "form_import_log"

    file_name: Mapped[str] = mapped_column(String(256), nullable=False)
    form_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    validation_errors: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="SUCCESS", nullable=False)
    imported_by: Mapped[str] = mapped_column(String(64), nullable=False)
    imported_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FormAnswer(Base, StandardModelMixin):
    """Answer to a form field, stamped with exact form version."""

    __tablename__ = "form_answer"

    consultation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=True, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("session.id", ondelete="SET NULL"), nullable=True, index=True
    )
    form_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    form_version: Mapped[int] = mapped_column(Integer, nullable=False)
    field_code: Mapped[str] = mapped_column(String(64), nullable=False)
    value_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_number: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_skipped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_by: Mapped[str] = mapped_column(String(64), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 2. Ayurvedic Examination (WP4.2)
# ==============================================================================

class ExamRecord(Base, StandardModelMixin):
    """Ayurvedic clinical examination record linked to a consultation."""

    __tablename__ = "exam_record"

    consultation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    form_code: Mapped[str] = mapped_column(String(64), nullable=False)
    form_version: Mapped[int] = mapped_column(Integer, nullable=False)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)  # DRAFT, SIGNED
    signed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 3. Procedure Records: Bindings, Vega, Basti (WP4.3)
# ==============================================================================

class ProcedureFormBinding(Base, StandardModelMixin):
    """Links procedure types in ProcedureMaster to appropriate recording screens."""

    __tablename__ = "procedure_form_binding"

    procedure_code: Mapped[str] = mapped_column(
        ForeignKey("procedure.code", ondelete="CASCADE"), primary_key=True, nullable=False
    )
    form_type: Mapped[str] = mapped_column(String(32), primary_key=True, nullable=False)  # VEGA, BASTI, OTHER
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class VegaEntry(Base, StandardModelMixin):
    """Append-only vega count and quantity entries for Vamana and Virechana."""

    __tablename__ = "vega_entry"
    __table_args__ = (
        CheckConstraint("quantity_ml >= 1 AND quantity_ml <= 3000", name="chk_vega_qty"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vega_number: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_ml: Mapped[int] = mapped_column(Integer, nullable=False)
    content_chips: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    server_time: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    device_time: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_offline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    entered_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    is_voided: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    void_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BastiEntry(Base, StandardModelMixin):
    """Append-only Basti administration and retention entries."""

    __tablename__ = "basti_entry"
    __table_args__ = (
        CheckConstraint(
            "retention_minutes IS NULL OR (retention_minutes >= 0 AND retention_minutes <= 1440)",
            name="chk_basti_retention",
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    basti_type: Mapped[str] = mapped_column(String(32), nullable=False)  # ANUVASANA, NIRUHA
    medicine_name: Mapped[str] = mapped_column(String(128), nullable=False)
    quantity_ml: Mapped[int] = mapped_column(Integer, nullable=False)
    given_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    evacuation_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retention_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evacuation_chips: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    server_time: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    device_time: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_offline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    entered_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    is_voided: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    void_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 4. Post-Procedure Quick Vitals (WP4.4)
# ==============================================================================

class PostProcedureVitals(Base, StandardModelMixin):
    """Post-procedure vitals and quick observation chips."""

    __tablename__ = "post_procedure_vitals"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bp_systolic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bp_diastolic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pulse: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temp_c: Mapped[float | None] = mapped_column(Numeric(4, 1), nullable=True)
    spo2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    therapist_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    post_chips: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    is_out_of_range: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    alert_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    entered_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    entered_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 5. Shuddhi Criteria and Assessment (WP4.5)
# ==============================================================================

class ShuddhiCriteria(Base, StandardModelMixin):
    """Versioned shuddhi grading criteria text and numeric rules."""

    __tablename__ = "shuddhi_criteria"
    __table_args__ = (
        UniqueConstraint("procedure_code", "version_number", name="uq_shuddhi_criteria_ver"),
    )

    procedure_code: Mapped[str] = mapped_column(ForeignKey("procedure.code"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    criteria_text: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    numeric_rules: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)  # DRAFT, APPROVED, RETIRED
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ShuddhiAssessment(Base, StandardModelMixin):
    """Doctor shuddhi assessment grading (PRAVARA, MADHYAMA, AVARA)."""

    __tablename__ = "shuddhi_assessment"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    procedure_code: Mapped[str] = mapped_column(ForeignKey("procedure.code"), nullable=False)
    grade: Mapped[str] = mapped_column(String(32), nullable=False)  # PRAVARA, MADHYAMA, AVARA
    criteria_version: Mapped[int] = mapped_column(Integer, nullable=False)
    criteria_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shuddhi_criteria.id", ondelete="SET NULL"), nullable=True
    )
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    assessed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    advisory_result: Mapped[str | None] = mapped_column(String(64), nullable=True)
    addendum_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    addendum_by: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True)
    addendum_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 6. Adverse Event Review, Second Review, and Clearance (WP4.7, WP4.8)
# ==============================================================================

class AdverseReview(Base, StandardModelMixin):
    """Doctor clinical review and management of an adverse floor event."""

    __tablename__ = "adverse_review"

    adverse_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("adverse_event.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    reviewed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    actions_taken: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    outcome: Mapped[str] = mapped_column(String(64), nullable=False)
    relation: Mapped[str] = mapped_column(String(64), nullable=False)
    follow_up_needed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AdverseSecondReview(Base, StandardModelMixin):
    """Mandatory second faculty review for moderate and severe adverse events."""

    __tablename__ = "adverse_second_review"

    adverse_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("adverse_event.id", ondelete="CASCADE"), nullable=False, index=True
    )
    faculty_doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    reviewed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    agreement_status: Mapped[str] = mapped_column(String(32), default="CONCUR", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AdverseClearance(Base, StandardModelMixin):
    """Doctor clearance permitting subsequent course sessions after an adverse event."""

    __tablename__ = "adverse_clearance"

    adverse_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("adverse_event.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # CONTINUE, MODIFY_PLAN, STOP_COURSE
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    cleared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 7. Outcome Scales, Mappings, and Baseline Scores (WP4.9)
# ==============================================================================

class ScaleDefinition(Base, StandardColumnsMixin):
    """Deterministic clinical outcome scale definition with scoring rules and tests."""

    __tablename__ = "scale_definition"

    code: Mapped[str] = mapped_column(String(64), primary_key=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, primary_key=True, nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    schema: Mapped[str] = mapped_column(Text, nullable=False)  # JSON questions & options
    scoring_rule: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    example_test_cases: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ScaleMapping(Base, StandardModelMixin):
    """Links diagnosis groups to outcome scales and time points."""

    __tablename__ = "scale_mapping"

    diagnosis_group_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    scale_code: Mapped[str] = mapped_column(String(64), nullable=False)
    scale_version: Mapped[int] = mapped_column(Integer, nullable=False)
    time_points: Mapped[list[str]] = mapped_column(JSONB, default=lambda: ["BASELINE"], nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class OutcomeScore(Base, StandardModelMixin):
    """Patient outcome score record, deterministic score and band."""

    __tablename__ = "outcome_score"

    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    consultation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scale_code: Mapped[str] = mapped_column(String(64), nullable=False)
    scale_version: Mapped[int] = mapped_column(Integer, nullable=False)
    time_point: Mapped[str] = mapped_column(String(32), default="BASELINE", nullable=False)  # BASELINE, MID, FINAL
    raw_score: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    band: Mapped[str | None] = mapped_column(String(64), nullable=True)
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    respondent: Mapped[str] = mapped_column(String(32), default="PATIENT", nullable=False)  # PATIENT, ATTENDANT
    is_skipped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    recorded_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 8. Review Consultation & Complaint Changes (WP4.10)
# ==============================================================================

class ReviewConsult(Base, StandardModelMixin):
    """Short course review consultation."""

    __tablename__ = "review_consult"

    visit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("visit.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id", ondelete="SET NULL"), nullable=True
    )
    vitals_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("vitals.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)  # DRAFT, SIGNED
    signed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ComplaintChange(Base, StandardModelMixin):
    """Trend evaluation for an individual complaint during course review."""

    __tablename__ = "complaint_change"

    review_consult_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("review_consult.id", ondelete="CASCADE"), nullable=False, index=True
    )
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    complaint_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status_change: Mapped[str] = mapped_column(String(32), nullable=False)  # BETTER, SAME, WORSE
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ==============================================================================
# 9. Rules Engine: Test Cases, Test Runs, Override Logs (WP4.12, WP4.13)
# ==============================================================================

class RuleTestCase(Base, StandardModelMixin):
    """Test case fixture supplied with rule version import."""

    __tablename__ = "rule_test_case"

    rule_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rule_version.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_name: Mapped[str] = mapped_column(String(128), nullable=False)
    input_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    expected_outcome: Mapped[str] = mapped_column(String(32), nullable=False)  # PASS, WARN, STOP
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RuleTestRun(Base, StandardModelMixin):
    """Execution log of rule test cases."""

    __tablename__ = "rule_test_run"

    rule_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rule_version.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    passed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RuleOverrideLog(Base, StandardModelMixin):
    """Tamper-evident audit of clinical and operational rule overrides."""

    __tablename__ = "rule_override_log"

    rule_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rule_version.id", ondelete="SET NULL"), nullable=True
    )
    patient_uhid: Mapped[str | None] = mapped_column(ForeignKey("patient.uhid"), nullable=True)
    consultation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("consultation.id"), nullable=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("session.id"), nullable=True)
    contraindication_type: Mapped[str] = mapped_column(String(32), default="RELATIVE", nullable=False)  # ABSOLUTE, RELATIVE
    doctor_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    second_approver_id: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True)
    override_reason: Mapped[str] = mapped_column(Text, nullable=False)
    overridden_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    @property
    def approver_1_id(self) -> str:
        return self.doctor_id

    @property
    def approver_2_id(self) -> str | None:
        return self.second_approver_id

    @property
    def justification(self) -> str:
        return self.override_reason
