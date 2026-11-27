"""AyurSutra Code Systems and Translations Data Models.

Implements PRD Section 6.7:
- P0-LANG-3: code_system, code, code_translation tables for clinical values
- P0-LANG-4: reason_code table for override, void, hold, cancel reasons
- P0-LANG-5: Never invent clinical values; only store approved values / synthetic tests
"""

import uuid
from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class CodeSystem(Base, StandardModelMixin):
    """Catalog of coding systems (e.g., AYUR_DIAGNOSIS, AYUR_PROCEDURE, AYUR_MEDICINE)."""

    __tablename__ = "code_system"

    system_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    system_name: Mapped[str] = mapped_column(String(128), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    codes: Mapped[list["Code"]] = relationship(
        "Code", back_populates="system", cascade="all, delete-orphan"
    )


class Code(Base, StandardModelMixin):
    """Clinical and operational concepts in AyurSutra."""

    __tablename__ = "code"
    __table_args__ = (UniqueConstraint("system_id", "code", name="uq_code_system_code"),)

    system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("code_system.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_en: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    system: Mapped["CodeSystem"] = relationship("CodeSystem", back_populates="codes")
    translations: Mapped[list["CodeTranslation"]] = relationship(
        "CodeTranslation", back_populates="code_rel", cascade="all, delete-orphan"
    )


class CodeTranslation(Base, StandardModelMixin):
    """Multilingual translations for AyurSutra codes (Kannada, Hindi, Marathi)."""

    __tablename__ = "code_translation"
    __table_args__ = (
        UniqueConstraint("code_id", "language", name="uq_code_translation_lang"),
        CheckConstraint(
            "language IN ('kn', 'hi', 'mr')",
            name="chk_code_translation_language",
        ),
        CheckConstraint(
            "review_status IN ('machine', 'reviewed_by_native_speaker')",
            name="chk_code_translation_review_status",
        ),
    )

    code_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("code.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    language: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    translated_text: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="machine")
    reviewer_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    code_rel: Mapped["Code"] = relationship("Code", back_populates="translations")
