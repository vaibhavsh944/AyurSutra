"""Print Log Model.

PRD Section 6.9 (P0-PRINT-2) & Section 7:
- Records every print event.
- Tracks reprints, marking is_reprint=True and linking original print ID.
- Stores content checksum and context reference.
"""

import uuid

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class PrintLog(Base, StandardModelMixin):
    """Immutable audit trail for physical document prints and reprints."""

    __tablename__ = "print_log"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    template_name: Mapped[str] = mapped_column(String(64), nullable=False)
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    is_reprint: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reprint_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    original_print_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("print_log.id", ondelete="SET NULL"),
        nullable=True,
    )
    context_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    content_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
