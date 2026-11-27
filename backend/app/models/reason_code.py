"""Reason Code Model.

PRD Section 6.7 (P0-LANG-4) & Section 7:
- Table reason_code: list, code, translations.
- Used by overrides, voids, holds.
- Inherits standard columns and void-with-reason pattern.
"""

from typing import Any

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class ReasonCode(Base, StandardModelMixin):
    __tablename__ = "reason_code"
    __table_args__ = (UniqueConstraint("list", "code", name="uq_reason_code_list_code"),)

    list: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="Category of reason: void, override, hold, cancellation",
    )

    code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="Standard machine-readable reason code",
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="English fallback description",
    )

    translations: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        default=dict,
        comment="Translations by language code: kn, hi, mr",
    )
