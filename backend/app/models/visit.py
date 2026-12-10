"""Phase 1 Visit, Token, and Registration Timing Models.

PRD Section 4.4, Section 4.6, Section 4.7, Section 6.1, Section 6.3, Section 8, Section 11 (WP1.6):
- Visit: arrival, check-in, token, status (CHECKED_IN, LEFT_WITHOUT_SEEN, VOIDED)
- Token mapping to colour and symbol pattern
- RegistrationTiming: flow measurement for pilot benchmarks
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Visit(Base, StandardModelMixin):
    """Patient hospital visit and arrival check-in.

    PRD Section 4.6 & Section 8:
    Visit ID format: V-YYMMDD-NNNN, one per arrival.
    Token: 1 to 999, restarting daily per counter.
    """

    __tablename__ = "visit"

    visit_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="RESTRICT"), nullable=False, index=True
    )
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    service_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("service.code"), nullable=False
    )
    visit_type: Mapped[str] = mapped_column(String(32), nullable=False)
    priority_reason_code: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("priority_reason.code"), nullable=True
    )
    payment_category_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("payment_category.code"), nullable=False
    )
    counter_code: Mapped[str] = mapped_column(
        String(32), ForeignKey("counter.code"), nullable=False
    )
    token_number: Mapped[int] = mapped_column(Integer, nullable=False)
    token_series: Mapped[str] = mapped_column(String(16), default="MAIN", nullable=False)
    token_colour: Mapped[str] = mapped_column(String(32), nullable=False)
    token_symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("status_definition.code"),
        default="CHECKED_IN",
        nullable=False,
        index=True,
    )
    who_answered: Mapped[str] = mapped_column(String(32), default="PATIENT", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="LIVE", nullable=False)
    check_in_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_paper_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    paper_form_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    flow_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    check_in_pressed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consultation_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consultation_ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    assigned_doctor_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=True, index=True
    )
    consulting_doctor_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("app_user.user_id"), nullable=True, index=True
    )
    department_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duplicate_override_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    reassignment_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)

    timing: Mapped["RegistrationTiming | None"] = relationship(
        "RegistrationTiming", back_populates="visit", uselist=False
    )


class RegistrationTiming(Base, StandardModelMixin):
    """Registration flow duration tracker for pilot measurements.

    PRD Section 4.6 & Section 10:
    Measurement for <30s returning flow and <3min new patient flow.
    """

    __tablename__ = "registration_timing"

    visit_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("visit.visit_id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    flow_started: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    check_in_pressed: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)

    visit: Mapped["Visit"] = relationship("Visit", back_populates="timing")


class DowntimeReconciliation(Base, StandardModelMixin):
    """Paper downtime forms reconciliation record.

    PRD Section 7:
    SUPERVISOR or ADMIN counts paper forms against digital records created.
    Differences are listed and require an explanation.
    """

    __tablename__ = "downtime_reconciliation"

    counter_code: Mapped[str] = mapped_column(
        String(32), ForeignKey("counter.code"), nullable=False, index=True
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    paper_forms_counted: Mapped[int] = mapped_column(Integer, nullable=False)
    digital_records_count: Mapped[int] = mapped_column(Integer, nullable=False)
    difference: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # MATCHED or DISCREPANCY
    reason_for_difference: Mapped[str | None] = mapped_column(String(256), nullable=True)
    supervisor_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
