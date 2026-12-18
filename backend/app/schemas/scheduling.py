"""Pydantic schemas for AyurSutra Scheduling (PRD Phase 2 WP2.7, WP2.8)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, Field


class ConstraintCheckResult(BaseModel):
    """Status of the six clinical & operational scheduling constraints."""

    room_type_ok: bool
    time_window_ok: bool
    therapist_qualified_ok: bool
    gender_match_ok: bool
    equipment_ok: bool
    occupancy_buffer_ok: bool
    all_passed: bool
    reasons: list[str] = Field(default_factory=list)


class ProposedSessionItem(BaseModel):
    id: uuid.UUID | None = None
    sitting_number: int
    session_date: datetime.date
    weekday: str = ""
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    planned_duration_minutes: int = 30
    planned_bath_minutes: int = 10
    planned_cleaning_minutes: int = 10
    room_id: uuid.UUID
    room_name: str
    room_code: str
    therapist_id: uuid.UUID
    therapist_name: str
    equipment_id: uuid.UUID | None = None
    equipment_name: str | None = None
    status: str
    version: int
    matches_patient_availability: bool = True
    checks: ConstraintCheckResult


class CourseProposalResponse(BaseModel):
    course_id: str
    patient_uhid: str
    patient_name: str
    patient_gender: str
    procedure_code: str
    procedure_name: str
    total_sittings: int
    doctor_ordered_sittings: int | None = None
    frequency: str = "DAILY"
    custom_duration_minutes: int | None = None
    effective_duration_minutes: int = 30
    effective_bath_minutes: int = 10
    fixed_cleaning_minutes: int = 10
    booking_source: str = "DOCTOR_ORDER"
    availability_sync_status: str = "SYNCED"
    patient_availability: dict[str, Any] | None = None
    next_matching_dates: list[dict[str, str]] = Field(default_factory=list)
    status: str
    sessions: list[ProposedSessionItem]
    feasible: bool
    blocking_reason: str | None = None
    partial_scheduled: bool = False
    scheduled_count: int = 0
    unscheduled_sittings: list[dict[str, Any]] = Field(default_factory=list)


class EditSessionRequest(BaseModel):
    session_date: datetime.date
    start_time: str  # HH:MM
    room_id: uuid.UUID
    therapist_id: uuid.UUID
    equipment_id: uuid.UUID | None = None
    version: int


class AcceptCourseRequest(BaseModel):
    patient_agreed: bool = True
    agreed_by_name: str
    chaperone_name: str | None = None
    notes: str | None = None


class NeedsSchedulingItem(BaseModel):
    course_id: str
    patient_uhid: str
    patient_name: str
    patient_gender: str
    consultation_id: uuid.UUID | None
    procedure_code: str
    procedure_name: str
    total_sittings: int
    doctor_ordered_sittings: int | None = None
    created_at: datetime.datetime
    doctor_name: str | None = None
    priority: str = "ROUTINE"
    frequency: str = "DAILY"
    preferred_start_date: datetime.date | None = None
    preferred_window: str = "MORNING"
    supervisor_notes: str | None = None
    clarification_notes: str | None = None
    status: str = "PROPOSED"
    scheduled_sittings: int = 0
    scheduling_mode: str = "EARLIEST_COMPATIBLE"
    preferred_therapist_id: uuid.UUID | None = None
    depends_on_course_id: str | None = None
    booking_source: str = "DOCTOR_ORDER"
    custom_duration_minutes: int | None = None
    custom_bath_minutes: int | None = None
    effective_duration_minutes: int = 30
    availability_sync_status: str = "SYNCED"
    availability_synced_at: datetime.datetime | None = None
    conflicting_scheduled_count: int = 0
    matching_dates_preview: list[dict[str, str]] = Field(default_factory=list)
    patient_availability: dict[str, Any] | None = None


class FeasibleSlotItem(BaseModel):
    session_date: datetime.date
    start_time: str
    end_time: str
    room_id: uuid.UUID
    room_name: str
    therapist_id: uuid.UUID
    therapist_name: str
    equipment_id: uuid.UUID | None = None


class HospitalTimingsConfig(BaseModel):
    open_time: str = "08:00"
    break_start: str = "13:00"
    break_end: str = "14:00"
    close_time: str = "18:00"
    default_duration_minutes: int = 30
    fixed_cleaning_minutes: int = 10
    default_bath_minutes: int = 10


class HospitalTimingsUpdate(BaseModel):
    open_time: str | None = None
    break_start: str | None = None
    break_end: str | None = None
    close_time: str | None = None
    default_duration_minutes: int | None = Field(default=None, ge=10, le=180)
    default_bath_minutes: int | None = Field(default=None, ge=0, le=60)


class CourseDurationUpdate(BaseModel):
    custom_duration_minutes: int = Field(..., ge=10, le=180)
    custom_bath_minutes: int | None = Field(default=None, ge=0, le=60)
    notes: str | None = None


class SessionDurationUpdate(BaseModel):
    planned_duration_minutes: int = Field(..., ge=10, le=180)
    planned_bath_minutes: int | None = Field(default=None, ge=0, le=60)
    notes: str | None = None


class CoursePlanConfigUpdate(BaseModel):
    total_sittings: int | None = Field(default=None, ge=1, le=30)
    frequency: str | None = None  # DAILY, ALTERNATE_DAY, WEEKLY, AVAILABLE_DAYS
    preferred_start_date: datetime.date | None = None
    preferred_window: str | None = None  # MORNING, AFTERNOON, ANY
    custom_duration_minutes: int | None = Field(default=None, ge=10, le=180)
    custom_bath_minutes: int | None = Field(default=None, ge=0, le=60)
    preferred_therapist_id: uuid.UUID | None = None
    supervisor_notes: str | None = None


class StaffNotificationItem(BaseModel):
    id: uuid.UUID
    target_role: str
    kind: str
    priority: str
    title: str
    message: str
    patient_uhid: str | None = None
    course_code: str | None = None
    room_id: uuid.UUID | None = None
    room_name: str | None = None
    session_id: uuid.UUID | None = None
    next_session_id: uuid.UUID | None = None
    action_type: str | None = None
    action_payload: dict[str, Any] = Field(default_factory=dict)
    is_read: bool
    resolved_at: datetime.datetime | None = None
    created_at: datetime.datetime


class QueueNextPatientRequest(BaseModel):
    completed_session_id: uuid.UUID | None = None
    next_session_id: uuid.UUID | None = None
    notes: str | None = None
