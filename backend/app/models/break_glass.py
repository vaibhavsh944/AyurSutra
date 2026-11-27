"""Break-Glass Emergency Access Model.

PRD Section 5.2 & Section 6.4:
- A DOCTOR may open a record outside their list by choosing Emergency Access with a reason.
- Records doctor, patient, reason, reason_code, device, and timestamp.
- Tamper-evident event_log also records the emergency_access action.
"""

from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column


class BreakGlassLog(Base, StandardModelMixin):
    __tablename__ = "break_glass_log"

    doctor_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("app_user.user_id"),
        nullable=False,
        index=True,
    )

    patient_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Mandatory reason for emergency record access",
    )

    reason_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="Coded emergency reason if selected from list",
    )

    device_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
