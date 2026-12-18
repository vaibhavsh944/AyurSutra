"""Phase 2 Procedure Master and Safety Rule Models (Milestone 2A).

PRD Phase 2 Section 7 & 12:
- Procedure: Procedure Master catalogue (room type, time window, duration, fitness flag)
- FitnessChecklistItem: Checklist questions for fitness-checked procedures (Vamana, Virechana, Basti)
- ChecklistResponse: Doctor responses to fitness checklist items
- Plan: Treatment plan (procedure, sittings, time window override, status)
- OverrideRecord: Logged overrides for allergy, time window, contraindication, or vital limits
"""

import datetime
import uuid
from datetime import time
from typing import Any

from backend.app.db.base import Base, StandardColumnsMixin, StandardModelMixin
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, Time
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Procedure(Base, StandardColumnsMixin):
    """Procedure Master catalogue.

    PRD Section 7:
    - code, names in 4 languages
    - room type needed, allowed time window, standard duration
    - rest days between sittings, qualified therapist group, equipment
    - is_fitness_checked flag
    Fail-closed: procedure missing room type, window or duration cannot be scheduled.
    """

    __tablename__ = "procedure"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(256), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(256), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(256), nullable=True)
    name_mr: Mapped[str | None] = mapped_column(String(256), nullable=True)

    room_type_needed: Mapped[str | None] = mapped_column(String(64), nullable=True)
    allowed_time_window_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    allowed_time_window_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    standard_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rest_days_between: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    qualified_therapist_group: Mapped[str] = mapped_column(String(64), default="ANY", nullable=False)
    equipment_needed: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prep_buffer_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    depends_on_procedure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    requires_attached_washroom: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_bath_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    allow_direct_booking: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    is_fitness_checked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    checklist_items: Mapped[list["FitnessChecklistItem"]] = relationship(
        "FitnessChecklistItem", back_populates="procedure", cascade="all, delete-orphan"
    )


class FitnessChecklistItem(Base, StandardModelMixin):
    """Checklist item for fitness-checked procedure."""

    __tablename__ = "fitness_checklist_item"

    procedure_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("procedure.code", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_code: Mapped[str] = mapped_column(String(64), nullable=False)
    question_text_en: Mapped[str] = mapped_column(Text, nullable=False)
    question_text_kn: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_text_hi: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_text_mr: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_absolute_contraindication: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    procedure: Mapped["Procedure"] = relationship("Procedure", back_populates="checklist_items")


class Plan(Base, StandardModelMixin):
    """Treatment plan ordered during consultation.

    PRD Section 6.3 & Section 8.3:
    Signed plans appear on the supervisor's Needs Scheduling list.
    """

    __tablename__ = "plan"

    consultation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consultation.id", ondelete="CASCADE"), nullable=False, index=True
    )
    procedure_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("procedure.code", ondelete="RESTRICT"), nullable=False
    )
    number_of_sittings: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    frequency: Mapped[str] = mapped_column(String(32), default="DAILY", nullable=False)
    start_date: Mapped[datetime.date | None] = mapped_column(nullable=True)
    end_date: Mapped[datetime.date | None] = mapped_column(nullable=True)
    contraindications_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_start_window: Mapped[str | None] = mapped_column(String(32), nullable=True)
    medicine_or_oil_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    needs_ground_floor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    time_window_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    time_window_override_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    custom_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_slot_time: Mapped[datetime.time | None] = mapped_column(nullable=True)
    preferred_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    preferred_therapist_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PLANNED", nullable=False)  # PLANNED, APPROVED, SCHEDULED, COMPLETED, CANCELLED
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    checklist_responses: Mapped[list["ChecklistResponse"]] = relationship(
        "ChecklistResponse", back_populates="plan", cascade="all, delete-orphan"
    )


class ChecklistResponse(Base, StandardModelMixin):
    """Fitness checklist response for a planned procedure."""

    __tablename__ = "checklist_response"

    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("plan.id", ondelete="CASCADE"), nullable=False, index=True
    )
    checklist_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fitness_checklist_item.id", ondelete="RESTRICT"), nullable=False
    )
    response_value: Mapped[bool] = mapped_column(Boolean, nullable=False)  # True = Fit/Clear, False = Contraindication
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    plan: Mapped["Plan"] = relationship("Plan", back_populates="checklist_responses")


class OverrideRecord(Base, StandardModelMixin):
    """Clinical safety override record.

    PRD Section 7:
    - Every override is logged and listed for supervisor.
    - Single doctor for standard override; second approver required for absolute contraindications.
    - Records the rule version that produced it.
    """

    __tablename__ = "override_record"

    override_type: Mapped[str] = mapped_column(String(32), nullable=False)  # ALLERGY, TIME_WINDOW, CONTRAINDICATION, VITAL_LIMIT, GENDER_MATCH
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)    # prescription, plan, session
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reason_chip: Mapped[str] = mapped_column(String(128), nullable=False)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    doctor_id: Mapped[str] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=False)
    second_approver_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("app_user.user_id"), nullable=True)
    rule_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
