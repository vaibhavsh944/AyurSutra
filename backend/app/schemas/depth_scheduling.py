"""Phase 3: Scheduler Depth and Daily Operations Pydantic Schemas.

PRD References:
- Section 4: Resource Availability & Washroom Segments
- Section 5: Daily Changes, Absence, VIP Insertion, Overruns, Plan Changes
- Section 6: Supervisor Day Planner Timeline
- Section 7: Next-Day Roster
- Section 8: Patients to Inform
- Section 9: Integrity Checks
- Section 11: Reports
"""
from __future__ import annotations

import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field


# ==============================================================================
# 1. Availability Calendars & Washroom Segments (WP3.1 & WP3.2)
# ==============================================================================


class ResourceAvailabilityCreate(BaseModel):
    resource_id: uuid.UUID
    day_of_week: int | None = None  # 0=Mon, 6=Sun
    start_time: datetime.time | None = None
    end_time: datetime.time | None = None
    start_datetime: datetime.datetime | None = None
    end_datetime: datetime.datetime | None = None
    recurrence_type: str = "WEEKLY"  # WEEKLY, ONE_OFF, LEAVE, MAINTENANCE, BREAK
    is_available: bool = True
    reason: str | None = None


class ResourceAvailabilityItem(BaseModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    resource_name: str
    resource_type: str
    day_of_week: int | None
    start_time: datetime.time | None
    end_time: datetime.time | None
    start_datetime: datetime.datetime | None
    end_datetime: datetime.datetime | None
    recurrence_type: str
    is_available: bool
    reason: str | None


class SessionSegmentItem(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    segment_type: str  # THERAPY, WASHROOM, CLEANING, BUFFER
    resource_id: uuid.UUID
    resource_name: str
    start_time: datetime.time
    end_time: datetime.time


# ==============================================================================
# 2. Timeline Planner (WP3.7)
# ==============================================================================


class TimelineBlock(BaseModel):
    session_id: uuid.UUID
    course_id: uuid.UUID
    sitting_number: int
    patient_uhid: str
    patient_first_name: str  # Zero-PII safe for wall screens
    patient_name: str  # Full name for supervisor
    procedure_code: str
    procedure_name: str
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    status: str  # PROPOSED, SCHEDULED, ARRIVED, IN_PROCEDURE, WASHROOM, CLEANING, ROOM_READY, HOLD, COMPLETED, MISSED, CANCELLED
    is_changed: bool = False
    is_frozen: bool = False
    hold_reason: str | None = None
    delay_minutes: int = 0
    planned_duration_minutes: int = 30
    planned_bath_minutes: int = 10
    planned_cleaning_minutes: int = 10
    bath_extended_minutes: int = 0
    booking_source: str = "DOCTOR_ORDER"
    therapist_id: uuid.UUID
    therapist_name: str
    room_id: uuid.UUID
    room_name: str
    segments: list[SessionSegmentItem] = Field(default_factory=list)
    explanation: str | None = None


class TimelineRoomRow(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_name: str
    room_type: str | None
    floor: str | None
    washroom_type: str  # ATTACHED, SHARED_POOL, NONE
    blocks: list[TimelineBlock] = Field(default_factory=list)


class DayPlannerResponse(BaseModel):
    planner_date: datetime.date
    rooms: list[TimelineRoomRow]
    needs_scheduling_count: int
    needs_decision_count: int
    attention_needed_count: int
    patients_to_inform_count: int
    hospital_timings: dict[str, Any] | None = None


# ==============================================================================
# 3. Move, Swap & Change Sets (WP3.3)
# ==============================================================================


class MoveSessionCandidate(BaseModel):
    session_date: datetime.date
    start_time: datetime.time
    end_time: datetime.time
    room_id: uuid.UUID
    room_name: str
    therapist_id: uuid.UUID
    therapist_name: str
    explanation: str


class MoveSessionProposalResponse(BaseModel):
    session_id: uuid.UUID
    current_date: datetime.date
    current_start_time: datetime.time
    current_room_name: str
    current_therapist_name: str
    feasible_options: list[MoveSessionCandidate]
    blocking_reasons: list[str] = Field(default_factory=list)


class MoveSessionExecuteRequest(BaseModel):
    session_id: uuid.UUID
    new_date: datetime.date
    new_start_time: datetime.time
    new_room_id: uuid.UUID
    new_therapist_id: uuid.UUID
    reason: str


class SwapSessionsRequest(BaseModel):
    session_a_id: uuid.UUID
    session_b_id: uuid.UUID
    reason: str


class ChangeSetItemResponse(BaseModel):
    session_id: uuid.UUID
    sitting_number: int
    patient_name: str
    old_date: datetime.date
    old_start_time: str
    old_end_time: str
    old_room_name: str | None
    old_therapist_name: str | None
    new_date: datetime.date
    new_start_time: str
    new_end_time: str
    new_room_name: str | None
    new_therapist_name: str | None
    explanation: str | None


class ChangeSetResponse(BaseModel):
    change_set_id: str
    change_type: str
    status: str
    explanation: str
    can_revert: bool
    reverted_at: datetime.datetime | None = None
    items: list[ChangeSetItemResponse] = Field(default_factory=list)


class RevertChangeSetRequest(BaseModel):
    reason: str


# ==============================================================================
# 4. Absence & Breakdown Handling (WP3.5)
# ==============================================================================


class ResourceAbsenceRequest(BaseModel):
    resource_id: uuid.UUID
    start_datetime: datetime.datetime
    end_datetime: datetime.datetime | None = None  # None = open-ended / full day
    reason: str


class AffectedSessionResolution(BaseModel):
    session_id: uuid.UUID
    sitting_number: int
    patient_name: str
    patient_gender: str
    procedure_name: str
    current_date: datetime.date
    current_start_time: datetime.time
    current_end_time: datetime.time
    is_frozen: bool
    status: str
    proposed_solution: MoveSessionCandidate | None = None
    solution_tier: str | None = None  # SAME_TIME, SAME_DAY_LATER, ANOTHER_DAY, NEEDS_DECISION
    needs_decision_reason: str | None = None


class AbsenceHandlingResponse(BaseModel):
    resource_id: uuid.UUID
    resource_name: str
    resource_type: str
    affected_sessions_count: int
    sessions: list[AffectedSessionResolution]
    change_set_id: str | None = None


class ApplyAbsenceSolutionRequest(BaseModel):
    change_set_id: str
    override_frozen: bool = False


# ==============================================================================
# 5. VIP / Emergency Insertion (WP3.6)
# ==============================================================================


class VipInsertRequest(BaseModel):
    patient_uhid: str
    procedure_code: str
    earliest_time: datetime.datetime
    preferred_therapist_id: uuid.UUID | None = None
    chaperone_name: str | None = None
    reason: str = "Emergency/VIP Clinical Priority"


class CascadeMovedSession(BaseModel):
    session_id: uuid.UUID
    patient_name: str
    procedure_name: str
    old_start: str
    new_start: str
    delay_minutes: int
    days_moved: int
    explanation: str


class CascadeOption(BaseModel):
    option_index: int
    cost: int
    patients_affected: int
    total_delay_minutes: int
    days_moved: int
    explanation: str
    vip_start_time: str
    vip_room_name: str
    vip_therapist_name: str
    moved_sessions: list[CascadeMovedSession]


class VipInsertPreviewResponse(BaseModel):
    patient_uhid: str
    patient_name: str
    procedure_code: str
    procedure_name: str
    options: list[CascadeOption]
    recommended_option_index: int


class ConfirmVipInsertRequest(BaseModel):
    patient_uhid: str
    procedure_code: str
    session_date: datetime.date | None = None
    selected_option: CascadeOption
    chaperone_name: str | None = None


# ==============================================================================
# 6. Overruns & Delay Proposals (WP3.8)
# ==============================================================================


class OverrunTileItem(BaseModel):
    session_id: uuid.UUID
    sitting_number: int
    room_code: str
    room_name: str
    therapist_name: str
    patient_first_name: str
    procedure_name: str
    planned_end_time: str
    overrun_minutes: int
    suggested_delay_minutes: int
    downstream_sessions_count: int


class DownstreamDelayItem(BaseModel):
    session_id: uuid.UUID
    patient_name: str
    old_start_time: str
    new_start_time: str
    delay_minutes: int


class DelayProposalResponse(BaseModel):
    overrunning_session_id: uuid.UUID
    room_name: str
    overrun_minutes: int
    affected_downstream_sessions: list[DownstreamDelayItem]


class ApproveDelayProposalRequest(BaseModel):
    session_id: uuid.UUID
    delay_minutes: int
    apply_downstream: bool = True


# ==============================================================================
# 7. Plan Changes & Gaps (WP3.9 & WP3.4)
# ==============================================================================


class PlanChangePreviewRequest(BaseModel):
    course_id: uuid.UUID
    new_total_sittings: int
    min_gap_days: int | None = None
    max_gap_days: int | None = None
    reason_chip: str
    notes: str | None = None


class PlanChangePreviewResponse(BaseModel):
    course_id: uuid.UUID
    procedure_name: str
    old_sittings: int
    new_sittings: int
    sessions_to_add: int
    sessions_to_remove: int
    sessions_to_move: int
    gap_effects: list[str] = Field(default_factory=list)
    impact_explanation: str
    can_proceed: bool


class PlanChangeConfirmRequest(BaseModel):
    course_id: uuid.UUID
    new_total_sittings: int
    min_gap_days: int | None = None
    max_gap_days: int | None = None
    reason_chip: str
    notes: str | None = None


# ==============================================================================
# 8. Roster Publishing & Therapist Next-Day List (WP3.10)
# ==============================================================================


class RosterPublishRequest(BaseModel):
    roster_date: datetime.date
    force_incomplete_accept: bool = False


class RosterPublishResponse(BaseModel):
    roster_date: datetime.date
    published_at: datetime.datetime
    published_by_name: str
    total_sessions_published: int
    rooms_count: int
    therapists_count: int
    unresolved_needs_decision_count: int
    is_locked: bool


class TherapistRosterItem(BaseModel):
    session_id: uuid.UUID
    session_code: str | None = None
    course_id: str | None = None
    patient_uhid: str | None = None
    sitting_number: int
    total_sittings: int = 1
    patient_token: int
    patient_first_name: str
    procedure_code: str | None = None
    procedure_name: str
    room_id: uuid.UUID | None = None
    room_name: str
    therapist_id: uuid.UUID | None = None
    therapist_name: str | None = None
    session_date: datetime.date | None = None
    start_time: str
    end_time: str
    status: str
    is_changed: bool = False
    hold_reason: str | None = None
    patient_acknowledged: bool = False
    booking_source: str = "DOCTOR_ORDER"
    planned_duration_minutes: int = 30
    planned_bath_minutes: int = 10
    planned_cleaning_minutes: int = 10
    bath_extended_minutes: int = 0
    progress_rating: str | None = None
    therapist_progress_notes: str | None = None
    patient_next_step: str | None = None
    course_completed_sittings: int = 0


# ==============================================================================
# 9. Patients to Inform List (WP3.11)
# ==============================================================================


class PatientInformTaskItem(BaseModel):
    id: uuid.UUID
    patient_uhid: str
    patient_name: str
    phone_number: str  # Masked e.g. "******1234" unless RECEPTION role
    reason_type: str
    old_time_desc: str
    new_time_desc: str
    explanation: str
    primary_language: str
    status: str  # TO_CALL, CALLED, NOT_REACHABLE, INFORMED, VISIT_PLANNED
    due_by: datetime.datetime
    is_overdue_red: bool = False
    outcome_notes: str | None = None


class RecordCallOutcomeRequest(BaseModel):
    status: str  # CALLED, NOT_REACHABLE, INFORMED, VISIT_PLANNED
    outcome_notes: str


# ==============================================================================
# 10. Integrity Checks & Reports (WP3.12)
# ==============================================================================


class IntegrityIssueItem(BaseModel):
    severity: str  # ERROR, WARNING
    category: str  # OVERLAP, AVAILABILITY, QUALIFICATION, RETIRED_PROCEDURE, ORPHAN_RESERVATION, GAP_VIOLATION
    resource_id: str | None = None
    session_id: str | None = None
    description: str


class IntegrityCheckResponse(BaseModel):
    checked_at: datetime.datetime
    checked_by: str
    issues_found_count: int
    status: str  # CLEAN, ISSUES_FOUND
    issues: list[IntegrityIssueItem]


class UtilisationReportItem(BaseModel):
    resource_id: str
    resource_code: str
    resource_name: str
    resource_type: str
    planned_minutes: int
    actual_minutes: int
    idle_minutes: int
    overrun_minutes: int
    utilisation_percent: float


class DurationReportItem(BaseModel):
    procedure_code: str
    procedure_name: str
    standard_duration_minutes: int
    actual_avg_duration_minutes: float
    actual_min_duration_minutes: int
    actual_max_duration_minutes: int
    total_completed_sittings: int
