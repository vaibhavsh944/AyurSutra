"""Floor operations models for AyurSutra (PRD Phase 2 WP2.9, WP2.10, WP2.11)."""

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
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from backend.app.models.clinical import Vitals
    from backend.app.models.patient import Patient
    from backend.app.models.procedure import Procedure
    from backend.app.models.scheduling import Course, Session
    from backend.app.models.user import AppUser


class SessionEvent(Base, StandardModelMixin):
    """Append-only audit log of floor state changes and events."""

    __tablename__ = "session_event"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str] = mapped_column(String(32), nullable=False)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    server_time: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False, index=True
    )
    device_time: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    is_offline_sync: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ProcedureConsent(Base, StandardModelMixin):
    """Informed consent recorded prior to procedure commencement."""

    __tablename__ = "procedure_consent"

    patient_uhid: Mapped[str] = mapped_column(ForeignKey("patient.uhid"), nullable=False, index=True)
    procedure_code: Mapped[str] = mapped_column(ForeignKey("procedure.code"), nullable=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("course.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("session.id", ondelete="SET NULL"), nullable=True
    )
    consent_text: Mapped[str] = mapped_column(Text, nullable=False)
    signer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    signer_relation: Mapped[str] = mapped_column(String(64), default="SELF", nullable=False)
    witness_name: Mapped[str] = mapped_column(String(128), nullable=False)
    signed_at: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Precheck(Base, StandardModelMixin):
    """Pre-procedure safety check performed by supervisor tablet."""

    __tablename__ = "precheck"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    identity_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_meal_time: Mapped[datetime.datetime] = mapped_column(nullable=False)
    last_meal_type: Mapped[str] = mapped_column(String(64), nullable=False)  # HEAVY, LIGHT, FASTING
    consent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("procedure_consent.id", ondelete="SET NULL"), nullable=True
    )
    vitals_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("vitals.id", ondelete="SET NULL"), nullable=True
    )
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failure_reasons: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    performed_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    performed_at: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Hold(Base, StandardModelMixin):
    """Hold record for delayed or suspended sessions."""

    __tablename__ = "hold"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(String(128), nullable=False)
    hold_started_at: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    hold_expires_at: Mapped[datetime.datetime] = mapped_column(nullable=False)
    resolved_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AdverseEvent(Base, StandardModelMixin):
    """Adverse event flag and report for clinical incidents on the floor."""

    __tablename__ = "adverse_event"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session.id", ondelete="CASCADE"), nullable=False, index=True
    )
    symptoms: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)  # MILD, MODERATE, SEVERE
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reported_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    reported_at: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False, index=True
    )
    acknowledged_by: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    reviewed_by_doctor_id: Mapped[str | None] = mapped_column(ForeignKey("app_user.user_id"), nullable=True)
    reviewed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    session: Mapped["Session"] = relationship("Session")

    @property
    def event_chips(self) -> list[str]:
        return self.symptoms or []

    @event_chips.setter
    def event_chips(self, val: list[str]) -> None:
        self.symptoms = val

    @property
    def patient_uhid(self) -> str | None:
        if self.session and self.session.course:
            return self.session.course.patient_uhid
        return None

    @property
    def procedure_code(self) -> str | None:
        if self.session and self.session.course:
            return self.session.course.procedure_code
        return None

    @property
    def occurred_at(self) -> datetime.datetime:
        return self.reported_at


class DailyRegisterLog(Base, StandardModelMixin):
    """Daily procedure register log and generated PDF tracking."""

    __tablename__ = "daily_register_log"

    register_date: Mapped[datetime.date] = mapped_column(Date, unique=True, nullable=False, index=True)
    generated_at: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    generated_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    session_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    adverse_event_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pdf_path: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Closeout(Base, StandardModelMixin):
    """Floor day closeout audit record."""

    __tablename__ = "closeout"

    closeout_date: Mapped[datetime.date] = mapped_column(Date, unique=True, nullable=False, index=True)
    closed_at: Mapped[datetime.datetime] = mapped_column(
        default=lambda: datetime.datetime.now(datetime.timezone.utc), nullable=False
    )
    closed_by: Mapped[str] = mapped_column(ForeignKey("app_user.user_id"), nullable=False)
    unfinished_sessions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unreviewed_adverse_events_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
