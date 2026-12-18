"""Pydantic schemas for AyurSutra Floor Operations (PRD Phase 2 WP2.9, WP2.10, WP2.11)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, Field


class PrecheckRequest(BaseModel):
    identity_confirmed: bool = True
    last_meal_time: datetime.datetime
    last_meal_type: str = "LIGHT"  # HEAVY, LIGHT, FASTING
    consent_id: uuid.UUID | None = None
    vitals_id: uuid.UUID | None = None
    arrival_bp_sys: int | None = None
    arrival_bp_dia: int | None = None
    arrival_pulse: int | None = None
    arrival_temp_c: float | None = None
    auto_confirm_consent: bool = False
    notes: str | None = None


class PrecheckResponse(BaseModel):
    session_id: uuid.UUID
    passed: bool
    failure_reasons: list[str] = Field(default_factory=list)
    action_taken: str  # PRECHECK_PASSED or PLACED_ON_HOLD


class ProcedureConsentCreate(BaseModel):
    patient_uhid: str
    procedure_code: str
    course_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    consent_text: str
    signer_name: str
    signer_relation: str = "SELF"  # SELF, SPOUSE, PARENT, CHILD, SIBLING, GUARDIAN
    witness_name: str


class HoldRequest(BaseModel):
    reason: str
    hold_minutes: int = 15


class HoldResolveRequest(BaseModel):
    resolution_notes: str | None = None


class AdverseEventCreate(BaseModel):
    session_id: uuid.UUID
    symptoms: list[str] = Field(..., min_length=1)
    severity: str = "MILD"  # MILD, MODERATE, SEVERE
    notes: str | None = None


class AdverseEventDoctorReview(BaseModel):
    review_notes: str
    action_taken: str = "REVIEWED_AND_CLOSED"


class AdverseEventResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    symptoms: list[str]
    severity: str
    notes: str | None
    reported_by: str
    reported_at: datetime.datetime
    is_closed: bool
    reviewed_by_doctor_id: str | None = None
    reviewed_at: datetime.datetime | None = None
    emergency_contact: str | None = None


class SessionEventCreate(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    session_id: uuid.UUID
    event_type: str  # ARRIVED, START, END, WRONG_PATIENT, NEED_HELP, ADVERSE_EVENT, WASHROOM_IN, WASHROOM_OUT, CLEANING_START, CLEANING_DONE, ROOM_READY
    notes: str | None = None
    device_time: datetime.datetime | None = None


class OfflineSyncBatch(BaseModel):
    events: list[SessionEventCreate]


class BoardTileItem(BaseModel):
    room_id: str | None = None
    room_code: str
    room_name: str
    status: str  # AVAILABLE, IN_PROCEDURE, CLEANING, ROOM_READY, HOLD
    elapsed_minutes: int | None = None
    cleaning_remaining_seconds: int | None = None
    therapy_remaining_seconds: int | None = None
    current_token: int | None = None
    current_patient_first_name: str | None = None  # Zero-PII: first name only!
    procedure_name: str | None = None
    therapist_name: str | None = None
    has_adverse_event: bool = False
    next_session_id: str | None = None
    next_patient_token: int | None = None
    next_patient_first_name: str | None = None
    next_patient_time: str | None = None


class ExtendBathRequest(BaseModel):
    extra_minutes: int = Field(10, ge=5, le=60)
    reason: str = "Patient taking extended bath in washroom"


class TherapistProgressUpdateRequest(BaseModel):
    progress_rating: str = "ON_TRACK"  # ON_TRACK, MILD_DISCOMFORT, NEEDS_DOCTOR_REVIEW
    therapist_progress_notes: str | None = None
    patient_next_step: str | None = None
    actual_bath_minutes: int | None = Field(default=None, ge=0, le=120)
    next_patient_token: int | None = None
    next_patient_first_name: str | None = None


class CloseoutCheckResponse(BaseModel):
    closeout_date: datetime.date
    can_close: bool
    unfinished_sessions_count: int
    unreviewed_adverse_events_count: int
    blockers: list[str] = Field(default_factory=list)


class CloseoutSubmitRequest(BaseModel):
    notes: str | None = None
    override_reason: str | None = None
