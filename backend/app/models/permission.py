"""Permission and Role-Permission Models.

PRD Section 5.2 & Section 7:
- Table permission: code (resource:action), description.
- Table role_permission: role_id, permission_code.
- Roles are data, not code. Adding roles and permissions requires no deployment.
"""

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column


class Permission(Base, StandardModelMixin):
    __tablename__ = "permission"

    code: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
        comment="Permission code in resource:action format (e.g., patient:create, clinical:view)",
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )


class RolePermission(Base, StandardModelMixin):
    __tablename__ = "role_permission"
    __table_args__ = (UniqueConstraint("role_id", "permission_code", name="uq_role_permission"),)

    role_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("role.role_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    permission_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("permission.code", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
