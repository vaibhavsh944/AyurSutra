"""Pydantic Schemas for Phase 4 Clinical Depth."""

from __future__ import annotations

import datetime
import uuid
from typing import Any, Literal
from pydantic import BaseModel, Field


# ==============================================================================
# 1. Form Engine Schemas (WP4.1)
# ==============================================================================

class FormFieldDefinition(BaseModel):
    code: str
    type: str  # validated against VALID_FIELD_TYPES in validation engine
    labels: dict[str, str]  # en, kn, hi, mr
    required: bool = False
    skippable: bool = False
    unit: str | None = None
    min_val: float | None = None
    max_val: float | None = None
    options: list[dict[str, Any]] | None = None  # [{code: "...", labels: {...}}]
    visibility_rule: dict[str, Any] | None = None  # {field: "...", op: "eq", value: "..."}


class FormSchemaDefinition(BaseModel):
    sections: list[dict[str, Any]] = Field(default_factory=list)
    fields: list[FormFieldDefinition] = Field(default_factory=list)


class FormImportRequest(BaseModel):
    code: str
    version_number: int
    title: str
    kind: Literal["examination", "scale", "checklist", "procedure", "other"] = "examination"
    schema_definition: FormSchemaDefinition
    effective_date: datetime.date | None = None


class FormImportResponse(BaseModel):
    id: uuid.UUID | None = None
    code: str
    version_number: int
    status: Literal["SUCCESS", "REJECTED"]
    validation_errors: list[str] = Field(default_factory=list)


class FormApproveRequest(BaseModel):
    code: str
    version_number: int
    reason: str | None = None


class FormAnswerItem(BaseModel):
    field_code: str
    value_code: str | None = None
    value_text: str | None = None
    value_number: float | None = None
    unit: str | None = None
    is_skipped: bool = False
    skip_reason: str | None = None


class FormAnswersSubmitRequest(BaseModel):
    consultation_id: uuid.UUID | None = None
    patient_uhid: str
    session_id: uuid.UUID | None = None
    form_code: str
    form_version: int
    answers: list[FormAnswerItem]


# ==============================================================================
# 2. Ayurvedic Examination Schemas (WP4.2)
# ==============================================================================

class ExamRecordCreate(BaseModel):
    consultation_id: uuid.UUID
    patient_uhid: str
    form_code: str
    form_version: int
    notes: str | None = None
    answers: list[FormAnswerItem] = Field(default_factory=list)
    sign: bool = False


class ExamRecordResponse(BaseModel):
    id: uuid.UUID
    consultation_id: uuid.UUID
    patient_uhid: str
    form_code: str
    form_version: int
    doctor_id: str
    notes: str | None
    status: str
    signed_at: datetime.datetime | None
    answers: list[dict[str, Any]] = Field(default_factory=list)


# ==============================================================================
# 3. Procedure Records Schemas (WP4.3, WP4.4)
# ==============================================================================

class VegaEntryCreate(BaseModel):
    session_id: uuid.UUID
    quantity_ml: int = Field(..., ge=1, le=3000)
    content_chips: list[str] = Field(default_factory=list)
    is_offline: bool = False
    device_time: datetime.datetime | None = None


class VegaEntryResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    vega_number: int
    quantity_ml: int
    content_chips: list[str]
    server_time: datetime.datetime
    device_time: datetime.datetime | None
    is_offline: bool
    entered_by: str
    is_voided: bool
    void_reason: str | None


class BastiEntryCreate(BaseModel):
    session_id: uuid.UUID
    basti_type: Literal["ANUVASANA", "NIRUHA"]
    medicine_name: str
    quantity_ml: int
    given_at: datetime.datetime
    evacuation_at: datetime.datetime | None = None
    evacuation_chips: list[str] = Field(default_factory=list)
    notes: str | None = None
    is_offline: bool = False
    device_time: datetime.datetime | None = None


class BastiEntryResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    basti_type: str
    medicine_name: str
    quantity_ml: int
    given_at: datetime.datetime
    evacuation_at: datetime.datetime | None
    retention_minutes: int | None
    evacuation_chips: list[str]
    notes: str | None
    server_time: datetime.datetime
    is_voided: bool
    void_reason: str | None


class VoidEntryRequest(BaseModel):
    reason: str = Field(..., min_length=3)


class PostProcedureVitalsCreate(BaseModel):
    session_id: uuid.UUID
    bp_systolic: int | None = None
    bp_diastolic: int | None = None
    pulse: int | None = None
    temp_c: float | None = None
    spo2: int | None = None
    therapist_notes: str | None = None
    post_chips: list[str] = Field(default_factory=list)


class PostProcedureVitalsResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    bp_systolic: int | None
    bp_diastolic: int | None
    pulse: int | None
    temp_c: float | None
    spo2: int | None
    therapist_notes: str | None
    post_chips: list[str]
    is_out_of_range: bool
    alert_sent: bool
    entered_by: str
    entered_at: datetime.datetime


# ==============================================================================
# 4. Shuddhi Assessment Schemas (WP4.5)
# ==============================================================================

class ShuddhiCriteriaCreate(BaseModel):
    procedure_code: str
    version_number: int
    criteria_text: dict[str, Any]
    numeric_rules: list[dict[str, Any]] | None = None


class ShuddhiAssessmentCreate(BaseModel):
    session_id: uuid.UUID
    grade: Literal["PRAVARA", "MADHYAMA", "AVARA"]
    notes: str | None = None


class ShuddhiAddendumCreate(BaseModel):
    addendum_notes: str = Field(..., min_length=5)
    grade: Literal["PRAVARA", "MADHYAMA", "AVARA"] | None = None


class ShuddhiAssessmentResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    patient_uhid: str
    procedure_code: str
    grade: str
    criteria_version: int
    doctor_id: str
    assessed_at: datetime.datetime
    notes: str | None
    advisory_result: str | None
    addendum_notes: str | None
    addendum_by: str | None
    addendum_at: datetime.datetime | None


# ==============================================================================
# 5. Adverse Events Review & Clearance Schemas (WP4.7, WP4.8)
# ==============================================================================

class AdverseReviewCreate(BaseModel):
    adverse_event_id: uuid.UUID | None = None
    actions_taken: list[str] = Field(default_factory=list)
    outcome: Literal["RESOLVED_ON_FLOOR", "OBSERVATION", "EMERGENCY", "OTHER"]
    relation: Literal["RELATED", "POSSIBLY_RELATED", "UNRELATED", "UNKNOWN"]
    follow_up_needed: bool = False
    notes: str | None = None


class AdverseSecondReviewCreate(BaseModel):
    adverse_event_id: uuid.UUID | None = None
    agreement_status: Literal["CONCUR", "MODIFY", "ESCALATE"] = "CONCUR"
    notes: str | None = None


class AdverseClearanceCreate(BaseModel):
    adverse_event_id: uuid.UUID | None = None
    decision: Literal["CONTINUE", "MODIFY_PLAN", "STOP_COURSE"]
    reason: str = Field(..., min_length=5)


class AdversePrecheckStatusResponse(BaseModel):
    is_blocked: bool
    reason_code: str | None = None
    event_summary: str | None = None
    previous_event_banner: str | None = None
    second_review_pending: bool = False


class AdverseEventFullResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    patient_uhid: str | None = None
    symptoms: list[str]
    severity: str
    notes: str | None
    reported_by: str
    reported_at: datetime.datetime
    is_closed: bool
    review: dict[str, Any] | None = None
    second_review: dict[str, Any] | None = None
    clearance: dict[str, Any] | None = None


# ==============================================================================
# 6. Outcome Scales and Scores Schemas (WP4.9)
# ==============================================================================

class ScaleTestCaseItem(BaseModel):
    name: str
    answers: dict[str, Any]
    expected_score: float
    expected_band: str | None = None


class ScaleImportRequest(BaseModel):
    code: str
    version_number: int
    title: str
    description: str | None = None
    schema_definition: dict[str, Any] | None = None
    scoring_rule: dict[str, Any]  # {"method": "sum"|"weighted_sum", "bands": [...]}
    example_test_cases: list[ScaleTestCaseItem] = Field(default_factory=list)


class ScaleMappingCreate(BaseModel):
    diagnosis_group_code: str
    scale_code: str
    scale_version: int
    time_points: list[str] = Field(default_factory=lambda: ["BASELINE"])


class OutcomeScoreCreate(BaseModel):
    patient_uhid: str
    consultation_id: uuid.UUID | None = None
    scale_code: str
    scale_version: int
    time_point: Literal["BASELINE", "MID", "FINAL"] = "BASELINE"
    answers: dict[str, Any] = Field(default_factory=dict)
    respondent: Literal["PATIENT", "ATTENDANT"] = "PATIENT"
    is_skipped: bool = False
    skip_reason: str | None = None


class OutcomeScoreResponse(BaseModel):
    id: uuid.UUID
    patient_uhid: str
    scale_code: str
    scale_version: int
    time_point: str
    raw_score: float | None
    band: str | None
    respondent: str
    is_skipped: bool
    skip_reason: str | None
    doctor_id: str
    recorded_at: datetime.datetime


# ==============================================================================
# 7. Review Consultation Schemas (WP4.10)
# ==============================================================================

class ComplaintChangeItem(BaseModel):
    complaint_id: uuid.UUID | None = None
    complaint_name: str
    status_change: Literal["BETTER", "SAME", "WORSE"]
    notes: str | None = None


class ReviewConsultCreate(BaseModel):
    visit_id: uuid.UUID
    patient_uhid: str
    course_id: uuid.UUID | None = None
    vitals_id: uuid.UUID | None = None
    notes: str | None = None
    complaints: list[ComplaintChangeItem] = Field(default_factory=list)
    complaint_changes: list[ComplaintChangeItem] = Field(default_factory=list)
    status: Literal["DRAFT", "SIGNED"] = "DRAFT"
    sign: bool = False


class ReviewConsultResponse(BaseModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    patient_uhid: str
    doctor_id: str
    course_id: uuid.UUID | None
    notes: str | None
    status: str
    signed_at: datetime.datetime | None
    complaints: list[dict[str, Any]] = Field(default_factory=list)


# ==============================================================================
# 8. Rules Engine & Test Bench Schemas (WP4.12, WP4.13)
# ==============================================================================

class RuleTestCaseItem(BaseModel):
    test_name: str
    input_data: dict[str, Any]
    expected_outcome: Literal["PASS", "WARN", "STOP"]
    description: str | None = None


class RuleImportRequest(BaseModel):
    code: str | None = None
    rule_set_code: str | None = None
    version_number: int
    title: str | None = None
    definition: dict[str, Any] | None = None
    rule_logic: dict[str, Any] | None = None
    test_cases: list[RuleTestCaseItem] = Field(default_factory=list)


class RuleTestBenchRequest(BaseModel):
    rule_set_code: str
    version_number: int
    sample_input: dict[str, Any] = Field(default_factory=dict)
    input_data: dict[str, Any] = Field(default_factory=dict)


class RuleTestBenchResponse(BaseModel):
    outcome: str
    fired_condition: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class RuleOverrideCreate(BaseModel):
    rule_code: str
    rule_version_id: uuid.UUID | None = None
    rule_version: int = 1
    patient_uhid: str | None = None
    consultation_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    contraindication_type: Literal["ABSOLUTE", "RELATIVE"] = "RELATIVE"
    justification: str = Field(..., min_length=5)
    second_approver_id: str | None = None
