"""Role Model.

PRD Section 6.3 & Section 7:
- Table role: codes, descriptions. Roles are rows in the database.
"""

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column


class Role(Base, StandardModelMixin):
    __tablename__ = "role"

    role_id: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Role code: ADMIN, DOCTOR, SUPERVISOR, THERAPIST, RECEPTION, ACCOUNTANT",
    )

    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
