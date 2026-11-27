"""Phase 1 Consent Form Version, Attachment, and Consent Record Models.

PRD Section 4.5, Section 8, Section 11 (WP1.5):
- Attachment: files stored on server disk (signature, audio, thumb impressions, documents)
- ConsentFormVersion: DRAFT, ACTIVE, RETIRED; legal wording supplied by KLE legal
- ConsentRecord: Append-only consent records and withdrawals
- Production Guard check
"""

import uuid
from datetime import UTC, datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Attachment(Base, StandardModelMixin):
    """File attachment stored encrypted on server disk.

    PRD Section 8 & Section 10:
    Signatures and consent files are encrypted on disk and listed in backup.
    """

    __tablename__ = "attachment"

    type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class ConsentFormVersion(Base, StandardModelMixin):
    """Versioned legal consent wording supplied by KLE legal team.

    PRD Section 4.5:
    Statuses: DRAFT, ACTIVE, RETIRED.
    Production guard: Refuses to start in production mode if any active version is TEST ONLY.
    """

    __tablename__ = "consent_form_version"

    consent_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_tag: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    audio_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attachment.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE", nullable=False, index=True)
    is_test_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    audio_attachment: Mapped["Attachment | None"] = relationship("Attachment")


class ConsentRecord(Base, StandardModelMixin):
    """Append-only patient consent grant or withdrawal.

    PRD Section 4.5:
    Withdrawal is a new row and takes effect from that moment.
    Current status of each consent type is the latest row.
    """

    __tablename__ = "consent_record"

    patient_uhid: Mapped[str] = mapped_column(
        String(32), ForeignKey("patient.uhid", ondelete="CASCADE"), nullable=False, index=True
    )
    consent_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    form_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consent_form_version.id"), nullable=False
    )
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    given_by_name: Mapped[str] = mapped_column(String(256), nullable=False)
    relation: Mapped[str] = mapped_column(String(64), nullable=False)
    representative_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    witness_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    signed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE", nullable=False, index=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    signature_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attachment.id"), nullable=True
    )

    form_version: Mapped["ConsentFormVersion"] = relationship("ConsentFormVersion")
    signature_attachment: Mapped["Attachment | None"] = relationship("Attachment")
