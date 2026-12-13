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
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    room_id: uuid.UUID
    room_name: str
    room_code: str
    therapist_id: uuid.UUID
    therapist_name: str
    equipment_id: uuid.UUID | None = None
    equipment_name: str | None = None
    status: str
    version: int
    checks: ConstraintCheckResult


class CourseProposalResponse(BaseModel):
    course_id: str
    patient_uhid: str
    patient_name: str
    patient_gender: str
    procedure_code: str
    procedure_name: str
    total_sittings: int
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
