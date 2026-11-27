"""System Setting Model.

PRD Section 6.10 (P0-SET-1, P0-SET-2) & Section 7:
- Table setting: key, value, default, status (assumed or confirmed), confirmed_by, confirmed_on.
- Inherits standard columns and void-with-reason pattern.
"""

from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column


class Setting(Base, StandardModelMixin):
    __tablename__ = "setting"

    key: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique setting configuration key",
    )

    value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Current active value",
    )

    default_value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Factory default value",
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="assumed",
        comment="Configuration status: assumed or confirmed",
    )

    confirmed_by: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        comment="User ID who confirmed this setting",
    )

    confirmed_on: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when confirmed",
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Configuration description",
    )
