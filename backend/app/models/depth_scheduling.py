"""Phase 3: Scheduler Depth and Daily Operations SQLAlchemy Models.

PRD References:
- Section 4: Resource Availability & Washroom Segments (WP3.1, WP3.2)
- Section 5: Schedule Change Sets & Reverts (WP3.3, WP3.4, WP3.5, WP3.6)
- Section 5.6: Procedure Dependencies and Gap Rules (WP3.4)
- Section 7: Next-Day Roster Publishing (WP3.10)
- Section 8: Patients to Inform Tasks (WP3.11)
- Section 9: Integrity Check Logs (WP3.12)
"""
from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any
import uuid

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Time
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from backend.app.models.patient import Patient
    from backend.app.models.procedure import Procedure
    from backend.app.models.scheduling import Course, Reservation, Resource, Session
    from backend.app.models.user import AppUser


class ResourceAvailability(Base, StandardModelMixin):
    """Availability calendar for therapists, rooms, washrooms, and equipment.

    PRD Section 4.1:
    Weekly shift patterns, breaks, planned leave, maintenance windows,
    and one-off unavailable periods with a reason. Unavailable periods
    are stored as reservations of type BLOCK.
    """

    __tablename__ = "resource_availability"

    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resource.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day_of_week: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0=Mon, 6=Sun
    start_time: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    start_datetime: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_datetime: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recurrence_type: Mapped[str] = mapped_column(
        String(32), default="WEEKLY", nullable=False
    )  # WEEKLY, ONE_OFF, LEAVE, MAINTENANCE, BREAK
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reservation.id", ondelete="SET NULL"), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    resource: Mapped[Resource] = relationship("Resource", foreign_keys=[resource_id])
    reservation: Mapped[Reservation | None] = relationship("Reservation", foreign_keys=[reservation_id])


class SessionSegment(Base, StandardModelMixin):
    """Separate bookable segments within a therapy session.

    PRD Section 4.2:
    - THERAPY: Room, therapist, equipment, patient (start to planned end)
    - WASHROOM: Attached (room itself) or Shared (from pool)
    - CLEANING: Room (+ washroom if shared needs cleaning)
    - BUFFER: Room
    """

    __tablename__ = "session_segment"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    segment_type: Mapped[str] = mapped_column(String(32), nullable=False)  # THERAPY, WASHROOM, CLEANING, BUFFER
    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resource.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    start_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    end_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reservation.id", ondelete="SET NULL"), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    session: Mapped[Session] = relationship("Session")
    resource: Mapped[Resource] = relationship("Resource", foreign_keys=[resource_id])
    reservation: Mapped[Reservation | None] = relationship("Reservation", foreign_keys=[reservation_id])


class ScheduleChangeSet(Base, StandardModelMixin):
    """Atomic change set capturing schedule edits, moves, swaps, or cascades.

    PRD Section 5.1:
    Every change is stored as a change_set with old and new values.
    Can be reverted by supervisor until any affected session has started.
    """

    __tablename__ = "schedule_change_set"

    change_set_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    change_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # ABSENCE, BREAKDOWN, VIP_INSERT, LATE_OVERRUN, PLAN_CHANGE, MOVE, SWAP, REVERT
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", nullable=False)  # PROPOSED, APPLIED, REVERTED
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    can_revert: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reverted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reverted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revert_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    items: Mapped[list[ScheduleChangeSetItem]] = relationship(
        "ScheduleChangeSetItem", back_populates="change_set", cascade="all, delete-orphan"
    )


class ScheduleChangeSetItem(Base, StandardModelMixin):
    """Individual session modification inside a change set."""

    __tablename__ = "schedule_change_set_item"

    change_set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schedule_change_set.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    old_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    old_start_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    old_end_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    old_room_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    old_therapist_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    new_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    new_start_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    new_end_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    new_room_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    new_therapist_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    change_set: Mapped[ScheduleChangeSet] = relationship("ScheduleChangeSet", back_populates="items")
    session: Mapped[Session] = relationship("Session")


class ProcedureDependency(Base, StandardModelMixin):
    """Clinical procedure sequencing dependencies and gap rules.

    PRD Section 5.6:
    A procedure that must follow another is stored as a dependency row.
    Never places a dependent session before predecessor completes.
    """

    __tablename__ = "procedure_dependency"

    procedure_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("procedure.code", ondelete="RESTRICT"), nullable=False, index=True
    )
    predecessor_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("procedure.code", ondelete="RESTRICT"), nullable=False
    )
    min_gap_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_gap_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DoctorAlert(Base, StandardModelMixin):
    """Clinical alerts sent to doctors when course sequencing or gaps are broken.

    PRD Section 5.2 & Section 5.6:
    Doctor sees Course order affected or Max gap broken alert with old and new dates.
    """

    __tablename__ = "doctor_alert"

    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("app_user.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("course.id", ondelete="CASCADE"), nullable=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session.id", ondelete="SET NULL"), nullable=True
    )
    alert_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # COURSE_ORDER_AFFECTED, MAX_GAP_EXCEEDED, ATTENTION_NEEDED
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False)  # OPEN, ACKNOWLEDGED, RESOLVED
    acknowledged_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PatientInformTask(Base, StandardModelMixin):
    """Reception queue tasks for contacting patients whose schedules changed.

    PRD Section 8:
    Full phone number visible to reception only.
    Turns red after 60 minutes uncalled.
    """

    __tablename__ = "patient_inform_task"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session.id", ondelete="SET NULL"), nullable=True
    )
    change_set_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("schedule_change_set.id", ondelete="SET NULL"), nullable=True
    )
    reason_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # SCHEDULE_CHANGE, MISSED_SESSION, DELAY_OVERRUN, CLINIC_CLOSED, ROSTER_CHANGE
    old_time_desc: Mapped[str] = mapped_column(String(128), nullable=False)
    new_time_desc: Mapped[str] = mapped_column(String(128), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    patient_name: Mapped[str] = mapped_column(String(128), nullable=False)
    primary_language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="TO_CALL", nullable=False, index=True
    )  # TO_CALL, CALLED, NOT_REACHABLE, INFORMED, VISIT_PLANNED
    due_by: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    called_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    caller_user_id: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True)
    outcome_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RosterPublish(Base, StandardModelMixin):
    """Next-day roster snapshots and publish logs.

    PRD Section 7:
    Published at 17:00, locks snapshot, marks subsequent changes as CHANGED.
    """

    __tablename__ = "roster_publish"

    roster_date: Mapped[datetime.date] = mapped_column(Date, unique=True, nullable=False, index=True)
    published_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    snapshot_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class IntegrityCheckLog(Base, StandardModelMixin):
    """Nightly schedule integrity scan results.

    PRD Section 9:
    Scans for overlapping reservations, availability violations,
    unqualified therapists, retired procedures, or orphaned reservations.
    Never repairs silently.
    """

    __tablename__ = "integrity_check_log"

    checked_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    checked_by: Mapped[str] = mapped_column(String(64), nullable=False)
    issues_found_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    issues: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="CLEAN", nullable=False)  # CLEAN, ISSUES_FOUND
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class StaffNotification(Base, StandardModelMixin):
    """Persistent operational notifications for Panchakarma Supervisor, Therapists & Doctors."""

    __tablename__ = "staff_notification"

    target_role: Mapped[str] = mapped_column(String(32), default="SUPERVISOR", nullable=False, index=True)
    target_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(16), default="NORMAL", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    patient_uhid: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("course.id", ondelete="SET NULL"), nullable=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session.id", ondelete="SET NULL"), nullable=True
    )
    room_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resource.id", ondelete="SET NULL"), nullable=True
    )
    next_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session.id", ondelete="SET NULL"), nullable=True
    )
    action_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    action_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    dedup_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
