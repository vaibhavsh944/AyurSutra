"""Login Session Model.

PRD Section 6.3 (P0-AUTH-5, P0-AUTH-9) & Section 7:
- Table login_session: user_id, device_id, started, ended, reason,
  session_token_hash, last_activity, idle_timeout_seconds.
- Time CHECK constraint: ended >= started (end time not before start time).
"""

from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import CheckConstraint, DateTime, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column


class LoginSession(Base, StandardModelMixin):
    __tablename__ = "login_session"
    __table_args__ = (
        CheckConstraint(
            "ended IS NULL OR ended >= started",
            name="check_session_time_order",
        ),
    )

    user_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    device_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    session_token_hash: Mapped[str | None] = mapped_column(
        String(64),
        unique=True,
        nullable=True,
        index=True,
        comment="SHA-256 hash of the HttpOnly session cookie token",
    )

    started: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    last_activity: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    idle_timeout_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=600,
        comment="Auto-logout after N idle seconds (120 for tablet, 600 for desktop)",
    )

    ended: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    reason: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="Logout reason: manual, idle_timeout, disabled_device, forced",
    )
