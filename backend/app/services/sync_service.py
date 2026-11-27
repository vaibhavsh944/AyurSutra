"""AyurSutra Offline Queue Synchronization Service.

Implements PRD Section 6.7a:
- P0-LIVE-2: Offline queue framework for tablets
  (idempotency key, device time vs server time, source offline-synced, ignore duplicates)
- P0-LIVE-3: Not synced counter tracking per device
- P0-LIVE-4: Conflict list on version mismatch (no silent overwrite)
- P0-LIVE-5: Offline alert for devices offline > 5 minutes
"""

import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from backend.app.models.business_record import BusinessRecord
from backend.app.models.device import Device
from backend.app.models.sync import OfflineSyncLog, SyncConflict
from backend.app.services.audit import sync_log_event
from sqlalchemy import select, update
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))


def process_offline_queue(
    db: Session,
    device_id: str,
    user_id: str,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Process ordered batch of offline queued items from a tablet (P0-LIVE-2, P0-LIVE-4)."""
    server_time = datetime.now(UTC)
    results: list[dict[str, Any]] = []
    applied_count = 0
    duplicate_count = 0
    conflict_count = 0

    # Touch device last_seen
    db.execute(
        update(Device).where(Device.id == device_id).values(last_seen=server_time, queue_count=0)
    )

    for item in items:
        idempotency_key = item.get("idempotency_key")
        if not idempotency_key:
            raise ValueError("Every offline queue item must include an idempotency_key.")

        device_time_raw = item.get("device_time")
        if isinstance(device_time_raw, str):
            device_time = datetime.fromisoformat(device_time_raw)
        elif isinstance(device_time_raw, datetime):
            device_time = device_time_raw
        else:
            device_time = server_time

        action_type = item.get("action_type", "tap_action")
        entity_type = item.get("entity_type", "business_record")
        entity_id = item.get("entity_id", str(uuid.uuid4()))
        expected_version = int(item.get("expected_version", 1))
        payload = item.get("payload", {})

        # 1. Idempotency Check (P0-LIVE-2: 'ignores duplicates by idempotency key')
        existing_log = db.scalars(
            select(OfflineSyncLog).where(OfflineSyncLog.idempotency_key == idempotency_key)
        ).first()

        if existing_log:
            results.append(
                {
                    "idempotency_key": idempotency_key,
                    "status": "DUPLICATE_IGNORED",
                    "message": "Action previously processed; duplicate ignored.",
                }
            )
            duplicate_count += 1
            continue

        # 2. Find entity and verify version (Optimistic concurrency / version mismatch check)
        entity: BusinessRecord | None = None
        if entity_type == "business_record":
            try:
                entity_uuid = uuid.UUID(entity_id)
                entity = db.scalars(
                    select(BusinessRecord).where(BusinessRecord.id == entity_uuid)
                ).first()
            except ValueError:
                entity = None

        server_version = entity.version if entity else 1

        # 3. Version Mismatch Conflict Check (P0-LIVE-4)
        if entity and server_version != expected_version:
            # Conflict detected: do not apply silently!
            conflict = SyncConflict(
                idempotency_key=idempotency_key,
                device_id=device_id,
                user_id=user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                expected_version=expected_version,
                server_version=server_version,
                device_payload=payload,
                server_payload={"notes": entity.notes, "version": entity.version},
                status="PENDING",
            )
            db.add(conflict)

            # Record in offline_sync_log
            sync_log = OfflineSyncLog(
                idempotency_key=idempotency_key,
                device_id=device_id,
                user_id=user_id,
                device_time=device_time,
                server_time=server_time,
                action_type=action_type,
                entity_type=entity_type,
                entity_id=entity_id,
                payload=payload,
                status="CONFLICT_RECORDED",
            )
            db.add(sync_log)

            # Audit event log
            sync_log_event(
                session=db,
                entity_type=entity_type,
                entity_id=entity_id,
                action="sync_conflict_detected",
                user_id=user_id,
                device_id=device_id,
                source="offline-synced",
                old_value={"version": server_version},
                new_value={
                    "expected_version": expected_version,
                    "device_time": device_time.isoformat(),
                    "server_time": server_time.isoformat(),
                },
            )

            results.append(
                {
                    "idempotency_key": idempotency_key,
                    "status": "CONFLICT_RECORDED",
                    "expected_version": expected_version,
                    "server_version": server_version,
                    "conflict_id": str(conflict.id),
                }
            )
            conflict_count += 1
            continue

        # 4. Apply Change Successfully (P0-LIVE-2)
        old_val_data: dict[str, Any] = {}
        if entity:
            old_val_data = {"notes": entity.notes, "version": entity.version}
            if "notes" in payload:
                entity.notes = str(payload["notes"])
            if "name" in payload:
                entity.name = str(payload["name"])
            entity.version += 1
            entity.updated_by = user_id
            server_version = entity.version

        # Record in offline_sync_log
        sync_log = OfflineSyncLog(
            idempotency_key=idempotency_key,
            device_id=device_id,
            user_id=user_id,
            device_time=device_time,
            server_time=server_time,
            action_type=action_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload,
            status="APPLIED",
        )
        db.add(sync_log)

        # Audit event log with source='offline-synced'
        sync_log_event(
            session=db,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action_type,
            user_id=user_id,
            device_id=device_id,
            source="offline-synced",
            old_value=old_val_data,
            new_value={
                **payload,
                "device_time": device_time.isoformat(),
                "server_time": server_time.isoformat(),
                "applied_version": server_version,
            },
        )

        results.append(
            {
                "idempotency_key": idempotency_key,
                "status": "APPLIED",
                "device_time": device_time.isoformat(),
                "server_time": server_time.isoformat(),
                "version": server_version,
            }
        )
        applied_count += 1

    db.commit()

    return {
        "total_submitted": len(items),
        "applied_count": applied_count,
        "duplicate_count": duplicate_count,
        "conflict_count": conflict_count,
        "results": results,
    }


def get_pending_conflicts(db: Session) -> list[dict[str, Any]]:
    """Retrieve all pending sync conflicts for supervisor review (P0-LIVE-4)."""
    stmt = (
        select(SyncConflict)
        .where(SyncConflict.status == "PENDING")
        .order_by(SyncConflict.created_at.desc())
    )
    conflicts = db.scalars(stmt).all()
    return [
        {
            "id": str(c.id),
            "idempotency_key": c.idempotency_key,
            "device_id": c.device_id,
            "user_id": c.user_id,
            "entity_type": c.entity_type,
            "entity_id": c.entity_id,
            "expected_version": c.expected_version,
            "server_version": c.server_version,
            "device_payload": c.device_payload,
            "server_payload": c.server_payload,
            "status": c.status,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in conflicts
    ]


def resolve_conflict(
    db: Session,
    conflict_id: uuid.UUID,
    user_id: str,
    action: str,
    notes: str | None = None,
) -> dict[str, Any]:
    """Resolve a conflict as either RESOLVED or DISCARDED."""
    conflict = db.scalars(select(SyncConflict).where(SyncConflict.id == conflict_id)).first()
    if not conflict:
        raise ValueError(f"Conflict with ID {conflict_id} not found.")

    if action not in ("RESOLVED", "DISCARDED"):
        raise ValueError("Resolution action must be 'RESOLVED' or 'DISCARDED'.")

    conflict.status = action
    conflict.resolved_by = user_id
    conflict.resolved_at = datetime.now(UTC)
    conflict.resolution_notes = notes

    sync_log_event(
        session=db,
        entity_type="sync_conflict",
        entity_id=str(conflict.id),
        action="conflict_resolved",
        user_id=user_id,
        new_value={"resolution": action, "notes": notes},
    )
    db.commit()
    db.refresh(conflict)

    return {
        "id": str(conflict.id),
        "status": conflict.status,
        "resolved_by": conflict.resolved_by,
        "resolved_at": conflict.resolved_at.isoformat() if conflict.resolved_at else None,
        "resolution_notes": conflict.resolution_notes,
    }


def get_device_queues(db: Session) -> list[dict[str, Any]]:
    """Retrieve queue count and last seen time for each device (P0-LIVE-3)."""
    devices = db.scalars(select(Device).order_by(Device.id)).all()
    now = datetime.now(UTC)
    output: list[dict[str, Any]] = []
    for d in devices:
        last_seen = d.last_seen
        is_offline = (now - last_seen).total_seconds() > 300 if last_seen is not None else True
        output.append(
            {
                "device_id": d.id,
                "name": d.name,
                "type": d.type,
                "status": d.status,
                "queue_count": getattr(d, "queue_count", 0),
                "last_seen": last_seen.isoformat() if last_seen is not None else None,
                "is_offline": is_offline,
            }
        )
    return output


def get_offline_devices_alert(db: Session, threshold_minutes: int = 5) -> list[dict[str, Any]]:
    """Report active devices that have not synced or pinged for > threshold_minutes (P0-LIVE-5)."""
    cutoff = datetime.now(UTC) - timedelta(minutes=threshold_minutes)
    stmt = (
        select(Device)
        .where(Device.status == "active", Device.last_seen < cutoff)
        .order_by(Device.last_seen.asc())
    )
    offline_devs = db.scalars(stmt).all()
    output: list[dict[str, Any]] = []
    for d in offline_devs:
        last_seen = d.last_seen
        minutes_offline = (
            round((datetime.now(UTC) - last_seen).total_seconds() / 60, 1)
            if last_seen is not None
            else None
        )
        output.append(
            {
                "device_id": d.id,
                "name": d.name,
                "type": d.type,
                "last_seen": last_seen.isoformat() if last_seen is not None else None,
                "minutes_offline": minutes_offline,
            }
        )
    return output
