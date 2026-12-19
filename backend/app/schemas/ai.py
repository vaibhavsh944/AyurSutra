"""Pydantic schemas for AyurSutra AI: Model Registry, Inference Governance, Model 1 (Prakriti) and Model 2 (RAG Assistant)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, Field


# ==============================================================================
# Phase 0 AI Schemas (Model Registry & Advisory Inference)
# ==============================================================================


class ModelRegistryItem(BaseModel):
    id: uuid.UUID
    name: str
    version: str
    description: str | None = None
    status: str
    allow_list: list[str] = Field(default_factory=list)
    approved_by: uuid.UUID | None = None
    approved_on: datetime.datetime | None = None


class ModelListResponse(BaseModel):
    models: list[ModelRegistryItem]
    count: int


class KillSwitchResponse(BaseModel):
    model: str
    status: str
    message: str


class PredictAdvisoryRequest(BaseModel):
    model_name: str
    inputs: dict[str, Any]
    input_reference: str | None = None


class PredictAdvisoryResponse(BaseModel):
    status: str
    shown_to_doctor: bool
    prediction_id: str | None = None
    model: str
    version: str
    advisory: dict[str, Any] | None = None
    confidence: float | None = None
    advisory_flag: bool = True
    fallback_to_rules: bool = True
    message: str = ""


class ActionRecordRequest(BaseModel):
    action_taken: str  # ACCEPT, EDIT, REJECT, DISMISS
    action_reason: str | None = None


# ==============================================================================
# Phase 2 Model 1: Prakriti ANN Schemas
# ==============================================================================


class PrakritiOption(BaseModel):
    code: str  # V, P, K
    text_en: str
    text_kn: str
    text_hi: str
    text_mr: str


class PrakritiQuestion(BaseModel):
    id: str  # q001 .. q015
    category: str
    text_en: str
    text_kn: str
    text_hi: str
    text_mr: str
    options: list[PrakritiOption]


class PrakritiInferenceRequest(BaseModel):
    """Prakriti inference request strictly enforcing zero-identifier allow-list (PRD Section 10 & 15)."""

    answers: dict[str, str] = Field(
        ...,
        description="Questionnaire answers mapped from question ID to option code (e.g. {'q001': 'V', 'q002': 'P'}). Only allow-listed question IDs permitted.",
    )


class PrakritiSuggestion(BaseModel):
    leading_dosha: str
    vata_prob: float
    pitta_prob: float
    kapha_prob: float
    is_dual_type: bool
    secondary_dosha: str | None = None
    top_contributing_questions: list[str] = Field(default_factory=list)
    advisory_flag: bool = True
    is_demo_model: bool = False


class PrakritiAssessmentCreate(BaseModel):
    patient_uhid: str
    consultation_id: uuid.UUID | None = None
    answers: dict[str, str]
    who_answered: str = "PATIENT"  # PATIENT, ATTENDANT
    acute_illness: bool = False
    language: str = "en"


class PrakritiDoctorVerifyRequest(BaseModel):
    action: str  # ACCEPT, EDIT, REJECT
    verified_dosha_primary: str | None = None  # VATA, PITTA, KAPHA
    verified_dosha_secondary: str | None = None
    rejection_reason_chip: str | None = None
    doctor_first_value: dict[str, Any] | None = None
    label_source: str | None = None


class PrakritiAssessmentResponse(BaseModel):
    assessment_id: str
    patient_uhid: str
    consultation_id: uuid.UUID | None
    answers: dict[str, str]
    who_answered: str
    acute_illness: bool
    language: str
    ai_suggestion: PrakritiSuggestion | None
    verified_dosha_primary: str | None
    verified_dosha_secondary: str | None
    status: str
    rejection_reason_chip: str | None
    verified_by_doctor_id: str | None
    verified_at: datetime.datetime | None
    label_source: str = "DOCTOR_INDEPENDENT"
    doctor_first_value: dict[str, Any] | None = None


# ==============================================================================
# Phase 2 Model 2: KLE RAG Assistant Schemas
# ==============================================================================


class AssistantQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)
    language: str = "en"  # en, kn, hi, mr


class CitationChip(BaseModel):
    document_title: str
    version: str
    section: str | None = None
    chunk_id: uuid.UUID
    passage_text: str
    source_filename: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    page_label: str | None = None
    clinical_domain: str | None = None
    authority_tier: str | None = None
    score: float | None = None


class AssistantQueryResponse(BaseModel):
    answer: str
    citations: list[CitationChip] = Field(default_factory=list)
    is_fallback: bool
    degraded_mode: bool = False
    outcome: str  # ANSWERED, FALLBACK, REJECTED
    model_version: str
    advisory_badge: bool = True


class DocumentIngestionRequest(BaseModel):
    title: str
    doc_type: str  # SOP, CONTRAINDICATION_RULES, FITNESS_CRITERIA, PATHYA_HANDOUT, CLASSICAL_TEXT
    language: str = "en"
    version: str = "1.0"
    content: str
    section_title: str | None = None


class TrainingRunResponse(BaseModel):
    model_name: str
    model_version: str
    dataset_hash: str
    dataset_record_count: int
    status: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    refusal_reason: str | None = None
    is_demo_only: bool = False


class DatasetExportResponse(BaseModel):
    dataset_type: str
    record_count: int
    sha256_checksum: str
    exported_at: datetime.datetime
    records: list[dict[str, Any]]
