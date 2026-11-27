"""Registered Device Model.

PRD Section 6.3 (P0-AUTH-4, P0-AUTH-7) & Section 7:
- Table device: id, name, type (desktop, tablet, wall_screen, printer_host),
  location, status (active, disabled), token_hash, last_seen, queue_count.
"""

from datetime import datetime

from backend.app.db.base import Base, StandardColumnsMixin
from sqlalchemy import CheckConstraint, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class Device(Base, StandardColumnsMixin):
    __tablename__ = "device"
    __table_args__ = (
        CheckConstraint(
            "type IN ('desktop', 'tablet', 'wall_screen', 'printer_host')",
            name="check_device_type",
        ),
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="check_device_status",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        comment="Unique device identifier (e.g., DEV-DESK-01)",
    )

    name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="desktop, tablet, wall_screen, printer_host",
    )

    location: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="Physical location in the hospital",
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="active",
        index=True,
        comment="active or disabled",
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="SHA-256 hash of device secret token",
    )

    last_seen: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    queue_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
