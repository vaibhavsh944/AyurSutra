"""AyurSutra Rule Sets and Form Definitions Data Models.

Implements PRD Section 6.10:
- P0-SET-3: rule_set and rule_version (DRAFT, APPROVED, RETIRED; approver & date stored)
- P0-SET-4: form_definition table (versioned schemas so every stored answer carries form version)
"""

import uuid
from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class RuleSet(Base, StandardModelMixin):
    """Catalog of operational and clinical rule families."""

    __tablename__ = "rule_set"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    versions: Mapped[list["RuleVersion"]] = relationship(
        "RuleVersion", back_populates="rule_set", cascade="all, delete-orphan"
    )


class RuleVersion(Base, StandardModelMixin):
    """Versioned logic definitions for clinical and business rules."""

    __tablename__ = "rule_version"
    __table_args__ = (
        UniqueConstraint("rule_set_id", "version_number", name="uq_rule_version_num"),
        CheckConstraint(
            "status IN ('DRAFT', 'APPROVED', 'RETIRED')",
            name="chk_rule_version_status",
        ),
    )

    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rule_set.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    rule_set: Mapped["RuleSet"] = relationship("RuleSet", back_populates="versions")


class FormDefinition(Base, StandardModelMixin):
    """Versioned form definitions ensuring historical answers carry exact schema version."""

    __tablename__ = "form_definition"
    __table_args__ = (
        UniqueConstraint("code", "version_number", name="uq_form_def_version"),
        CheckConstraint(
            "status IN ('DRAFT', 'APPROVED', 'PUBLISHED', 'RETIRED')",
            name="chk_form_def_status",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    schema: Mapped[str] = mapped_column(Text, nullable=False)  # JSON schema representation
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="examination")
    effective_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
