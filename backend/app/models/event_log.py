"""Event Log and Daily Event Anchor Models.

PRD Section 6.4 (P0-LOG-1 to P0-LOG-7) & Section 7:
- Table event_log: Append-only, tamper-evident audit log with hash chaining.
- Table event_anchor: Daily cryptographic anchor checkpoint.
"""

import uuid
from datetime import date, datetime
from typing import Any

from backend.app.db.base import Base
from sqlalchemy import BigInteger, Date, DateTime, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column


class EventLog(Base):
    """Append-only audit log table recording all system mutations.

    Tamper evidence is guaranteed via database trigger computing SHA-256
    hash chains under transaction advisory locks.
    """

    __tablename__ = "event_log"

    sequence_num: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        unique=True,
        nullable=False,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    server_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    user_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    device_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    entity_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    entity_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )

    action: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    old_value: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    new_value: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    reason_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="live",
        server_default=text("'live'"),
    )

    request_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    prev_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="0000000000000000000000000000000000000000000000000000000000000000",
    )

    row_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="0000000000000000000000000000000000000000000000000000000000000000",
    )


class EventAnchor(Base):
    """Daily audit anchor table storing the state checkpoint of the hash chain."""

    __tablename__ = "event_anchor"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    day: Mapped[date] = mapped_column(
        Date,
        unique=True,
        nullable=False,
    )

    anchor_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    first_sequence_num: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    last_sequence_num: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    first_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    last_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    last_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    total_events: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
