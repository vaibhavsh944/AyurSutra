"""Scheduling models for AyurSutra (PRD Phase 2 WP2.7, WP2.8)."""

from __future__ import annotations

import datetime
import uuid
from typing import TYPE_CHECKING, Any

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
)
from sqlalchemy.dialects.postgresql import JSONB, TSTZRANGE
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from backend.app.models.clinical import Consultation
    from backend.app.models.patient import Patient
    from backend.app.models.procedure import Plan, Procedure
    from backend.app.models.user import AppUser


class Resource(Base, StandardModelMixin):
    """Resource master (rooms, therapists, equipment, washrooms)."""

    __tablename__ = "resource"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # ROOM, THERAPIST, EQUIPMENT, WASHROOM
    room_type: Mapped[str | None] = mapped_column(String(64), nullable=True)  # PANCHAKARMA_GENERAL, SHIRODHARA_ROOM, STEAM_ROOM
    floor: Mapped[str | None] = mapped_column(String(32), nullable=True)  # GROUND, FIRST
    is_attached_to_room: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="AVAILABLE", nullable=False, index=True)
    washroom_type: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)  # NONE, ATTACHED, SHARED_POOL
    parent_room_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    shared_washroom_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    therapist_profile: Mapped[TherapistProfile | None] = relationship(
        "TherapistProfile", back_populates="resource", uselist=False, cascade="all, delete-orphan"
    )


class TherapistProfile(Base, StandardModelMixin):
    """Therapist specific profile information (gender, qualifications, shifts)."""

    __tablename__ = "therapist_profile"

    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resource.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True, index=True)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)  # MALE, FEMALE, OTHER
    qualifications: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    shift_start: Mapped[datetime.time] = mapped_column(Time, default=datetime.time(8, 0), nullable=False)
    shift_end: Mapped[datetime.time] = mapped_column(Time, default=datetime.time(17, 0), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    resource: Mapped[Resource] = relationship("Resource", back_populates="therapist_profile")
    user: Mapped[AppUser | None] = relationship("AppUser")


class Course(Base, StandardModelMixin):
    """Treatment course encompassing multiple sittings of a planned procedure."""

    __tablename__ = "course"

    course_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    consultation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("consultation.id"), nullable=True, index=True
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plan.id"), nullable=True)
    procedure_code: Mapped[str] = mapped_column(ForeignKey("procedure.code"), nullable=False)
    total_sittings: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_sittings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", nullable=False, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    sessions: Mapped[list[Session]] = relationship(
        "Session", back_populates="course", cascade="all, delete-orphan", order_by="Session.sitting_number"
    )
    agreement: Mapped[ScheduleAgreement | None] = relationship(
        "ScheduleAgreement", back_populates="course", uselist=False, cascade="all, delete-orphan"
    )


class Session(Base, StandardModelMixin):
    """Individual sitting session of a course."""

    __tablename__ = "session"

    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sitting_number: Mapped[int] = mapped_column(Integer, nullable=False)
    session_date: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    end_time: Mapped[datetime.time] = mapped_column(Time, nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resource.id"), nullable=False, index=True)
    therapist_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resource.id"), nullable=False, index=True)
    equipment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resource.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PROPOSED", nullable=False, index=True)
    hold_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    actual_start_time: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    actual_end_time: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    is_changed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    missed_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    actual_delay_proposed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    course: Mapped[Course] = relationship("Course", back_populates="sessions")
    room: Mapped[Resource] = relationship("Resource", foreign_keys=[room_id])
    therapist: Mapped[Resource] = relationship("Resource", foreign_keys=[therapist_id])
    equipment: Mapped[Resource | None] = relationship("Resource", foreign_keys=[equipment_id])
    reservations: Mapped[list[Reservation]] = relationship(
        "Reservation", back_populates="session", cascade="all, delete-orphan"
    )


class Reservation(Base, StandardModelMixin):
    """Resource and patient reservations with PostgreSQL exclusion constraints (zero overlaps)."""

    __tablename__ = "reservation"

    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=True, index=True
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resource.id", ondelete="CASCADE"), nullable=True, index=True
    )
    patient_uhid: Mapped[str | None] = mapped_column(
        ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=True, index=True
    )
    time_range: Mapped[Any] = mapped_column(TSTZRANGE, nullable=False)
    reservation_type: Mapped[str] = mapped_column(String(32), nullable=False)  # ROOM, THERAPIST, EQUIPMENT, PATIENT
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    session: Mapped[Session] = relationship("Session", back_populates="reservations")


class ScheduleAgreement(Base, StandardModelMixin):
    """Patient agreement record before scheduling."""

    __tablename__ = "schedule_agreement"

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_agreed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    agreed_by_name: Mapped[str] = mapped_column(String(128), nullable=False)
    agreed_at: Mapped[datetime.datetime] = mapped_column(nullable=False)
    chaperone_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    course: Mapped[Course] = relationship("Course", back_populates="agreement")
