"""Department Master Model.

PRD Section 5 & Section 12.3:
- Table department: code (unique), names_i18n (JSONB), opd_room_prefix, has_ipd_ward, active.
"""
from typing import Any
import uuid

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column


class Department(Base, StandardModelMixin):
    __tablename__ = "department"

    code: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique department code, e.g. KAYACHIKITSA, PANCHAKARMA",
    )

    names_i18n: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Localized department names (en, kn, hi, mr)",
    )

    opd_room_prefix: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        comment="Prefix for OPD consultation rooms, e.g. PK-, KC-",
    )

    has_ipd_ward: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="True if department operates an IPD ward",
    )

    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether the department is active and taking patient registrations",
    )
