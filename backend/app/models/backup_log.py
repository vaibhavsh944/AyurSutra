"""AyurSutra Backup Log Model.

Implements PRD Section 6.12 (P0-OPS-1 & P0-OPS-2):
- Records every pg_dump backup attempt, WAL archiving events, and restore tests.
"""

from datetime import datetime

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column


class BackupLog(Base, StandardModelMixin):
    """Audit record for database backups and restore tests."""

    __tablename__ = "backup_log"
    __table_args__ = (
        CheckConstraint(
            "backup_type IN ('FULL', 'WAL', 'RESTORE_TEST')",
            name="chk_backup_log_type",
        ),
        CheckConstraint(
            "status IN ('SUCCESS', 'FAILED', 'IN_PROGRESS', 'RESTORE_VERIFIED', 'RESTORE_FAILED')",
            name="chk_backup_log_status",
        ),
    )

    backup_type: Mapped[str] = mapped_column(String(32), nullable=False, default="FULL")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="IN_PROGRESS")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    backup_file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    backup_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    restore_test_db: Mapped[str | None] = mapped_column(String(128), nullable=True)
    restore_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    chain_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
