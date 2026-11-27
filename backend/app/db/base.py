"""SQLAlchemy Base Declarative Model and Standard Column Mixins.

PRD Section 6.2:
- P0-DB-3: Standard columns on every business table: id, created_at, created_by,
  created_device, updated_at, updated_by, version (integer).
- P0-DB-4: Nothing is deleted. Business tables carry voided_at, voided_by,
  and void_reason_code.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative Base class for all AyurSutra database models."""

    pass


class StandardColumnsMixin:
    """Standard columns and void-with-reason pattern mixin.

    Every business table inherits these columns:
    - created_at: timestamptz when record was inserted.
    - created_by: User ID of creator (audit trail).
    - created_device: Registered device ID of creator (audit trail).
    - updated_at: timestamptz of last update.
    - updated_by: User ID of updater.
    - version: integer sequence counter for optimistic locking (mismatch returns 409).
    - voided_at: timestamptz when record was voided (NULL if active).
    - voided_by: User ID who voided the record (NULL if active).
    - void_reason_code: Coded reason for voiding (NULL if active).
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    created_by: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    created_device: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )

    updated_by: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )

    # Void pattern (P0-DB-4): never delete rows
    voided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    voided_by: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        default=None,
    )

    void_reason_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        default=None,
    )

    @property
    def is_voided(self) -> bool:
        """Returns True if the record has been voided."""
        return self.voided_at is not None


class StandardModelMixin(StandardColumnsMixin):
    """StandardModelMixin providing standard columns plus UUID primary key."""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
