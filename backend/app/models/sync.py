"""AyurSutra Offline Queue Synchronization and Conflict Models.

Implements PRD Section 6.7a:
- P0-LIVE-2: Offline queue framework (idempotency key, device time, server time, offline-synced source)
- P0-LIVE-3: Not synced counter & per-device counts
- P0-LIVE-4: Conflict list on version mismatch
"""

from datetime import datetime
from typing import Any

from backend.app.db.base import Base, StandardModelMixin
from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class OfflineSyncLog(Base, StandardModelMixin):
    """Immutable audit of offline queue sync operations."""

    __tablename__ = "offline_sync_log"
    __table_args__ = (
        CheckConstraint(
            "status IN ('APPLIED', 'DUPLICATE_IGNORED', 'CONFLICT_RECORDED')",
            name="chk_offline_sync_status",
        ),
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False)


class SyncConflict(Base, StandardModelMixin):
    """Unresolved version mismatch conflicts from offline queued actions."""

    __tablename__ = "sync_conflict"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'RESOLVED', 'DISCARDED')",
            name="chk_sync_conflict_status",
        ),
    )

    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    expected_version: Mapped[int] = mapped_column(Integer, nullable=False)
    server_version: Mapped[int] = mapped_column(Integer, nullable=False)
    device_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    server_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    resolved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
