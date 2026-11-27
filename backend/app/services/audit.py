"""AyurSutra Audit Service: Event Logging, Tamper-Evident Hash Chain, and Verification.

PRD Section 6.4 (P0-LOG-1 to P0-LOG-7):
- P0-LOG-1: Append-only event_log table.
- P0-LOG-2: Required audit fields.
- P0-LOG-3: Atomic transaction coupling (if log fails, change fails).
- P0-LOG-4: Tamper evidence via hash chain serialized by advisory lock.
- P0-LOG-5: Daily anchor checkpoints & verification command to detect tampering.
- P0-LOG-6: Application role has INSERT/SELECT only.
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.app.models.event_log import EventAnchor, EventLog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

IST = timezone(timedelta(hours=5, minutes=30))
GENESIS_HASH = "0000000000000000000000000000000000000000000000000000000000000000"


@dataclass
class VerificationResult:
    """Result of hash chain verification."""

    is_valid: bool
    total_events_checked: int = 0
    first_sequence_num: int | None = None
    last_sequence_num: int | None = None
    last_hash: str | None = None
    error_type: str | None = None  # "PREV_HASH_MISMATCH", "ROW_HASH_MISMATCH", "EMPTY_CHAIN"
    failed_sequence_num: int | None = None
    failed_event_id: uuid.UUID | None = None
    expected_hash: str | None = None
    actual_hash: str | None = None
    message: str = "Hash chain verification passed."


def compute_canonical_row_hash(
    prev_hash: str,
    server_time: datetime,
    user_id: str | None,
    device_id: str | None,
    entity_type: str,
    entity_id: str,
    action: str,
    old_value: dict[str, Any] | None,
    new_value: dict[str, Any] | None,
    reason_code: str | None,
    source: str,
    request_id: str | None,
) -> str:
    """Compute the deterministic SHA-256 hash matching the PostgreSQL trigger format."""
    # Ensure UTC ISO-8601 formatting with 6-digit microsecond precision
    utc_time = server_time.astimezone(UTC)
    time_str = utc_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    old_val_str = (
        json.dumps(old_value, sort_keys=True, separators=(", ", ": "))
        if old_value is not None
        else ""
    )
    new_val_str = (
        json.dumps(new_value, sort_keys=True, separators=(", ", ": "))
        if new_value is not None
        else ""
    )

    canonical_str = (
        f"{prev_hash}|"
        f"{time_str}|"
        f"{user_id or ''}|"
        f"{device_id or ''}|"
        f"{entity_type}|"
        f"{entity_id}|"
        f"{action}|"
        f"{old_val_str}|"
        f"{new_val_str}|"
        f"{reason_code or ''}|"
        f"{source}|"
        f"{request_id or ''}"
    )

    return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()


# --- Synchronous Event Logging (for CLI, background jobs, sync transactions) ---


def sync_log_event(
    session: Session,
    entity_type: str,
    entity_id: str,
    action: str,
    user_id: str | None = None,
    device_id: str | None = None,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    reason_code: str | None = None,
    source: str = "live",
    request_id: str | None = None,
    server_time: datetime | None = None,
) -> EventLog:
    """Log an audit event synchronously within the current transaction (P0-LOG-3)."""
    now = server_time or datetime.now(IST)
    event = EventLog(
        server_time=now,
        user_id=user_id,
        device_id=device_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        old_value=old_value,
        new_value=new_value,
        reason_code=reason_code,
        source=source,
        request_id=request_id,
    )
    session.add(event)
    session.flush()
    return event


# --- Asynchronous Event Logging (for FastAPI endpoints) ---


async def async_log_event(
    session: AsyncSession,
    entity_type: str,
    entity_id: str,
    action: str,
    user_id: str | None = None,
    device_id: str | None = None,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    reason_code: str | None = None,
    source: str = "live",
    request_id: str | None = None,
    server_time: datetime | None = None,
) -> EventLog:
    """Log an audit event asynchronously within the current transaction (P0-LOG-3)."""
    now = server_time or datetime.now(IST)
    event = EventLog(
        server_time=now,
        user_id=user_id,
        device_id=device_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        old_value=old_value,
        new_value=new_value,
        reason_code=reason_code,
        source=source,
        request_id=request_id,
    )
    session.add(event)
    await session.flush()
    return event


# --- Verification Engine (P0-LOG-5) ---


def verify_event_chain(
    session: Session,
    start_sequence_num: int = 1,
    end_sequence_num: int | None = None,
) -> VerificationResult:
    """Re-walk the audit log hash chain and report the first break (P0-LOG-5).

    Verifies:
    1. prev_hash of row 1 equals GENESIS_HASH (or previous row's row_hash).
    2. prev_hash of row i equals row_hash of row i-1.
    3. row_hash equals SHA-256 of canonical row payload.
    """
    # Fetch rows using raw text casting for JSONB to ensure bit-exact string comparison
    query = """
    SELECT
        sequence_num,
        event_id,
        server_time,
        to_char(server_time AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') as time_str,
        user_id,
        device_id,
        entity_type,
        entity_id,
        action,
        old_value::text as old_val_str,
        new_value::text as new_val_str,
        reason_code,
        source,
        request_id,
        prev_hash,
        row_hash
    FROM event_log
    WHERE sequence_num >= :start_seq
    """
    params: dict[str, Any] = {"start_seq": start_sequence_num}
    if end_sequence_num is not None:
        query += " AND sequence_num <= :end_seq"
        params["end_seq"] = end_sequence_num

    query += " ORDER BY sequence_num ASC;"

    result = session.execute(text(query), params)
    rows = result.fetchall()

    if not rows:
        return VerificationResult(
            is_valid=True,
            total_events_checked=0,
            message="No events found in specified sequence range.",
        )

    # Determine expected starting hash
    expected_prev_hash = GENESIS_HASH
    if start_sequence_num > 1:
        prev_row = session.execute(
            text("SELECT row_hash FROM event_log WHERE sequence_num = :seq;"),
            {"seq": start_sequence_num - 1},
        ).fetchone()
        if prev_row:
            expected_prev_hash = prev_row[0]

    for row in rows:
        seq = row.sequence_num
        event_id = row.event_id
        actual_prev_hash = row.prev_hash
        actual_row_hash = row.row_hash

        # 1. Verify prev_hash matches previous row_hash
        if actual_prev_hash != expected_prev_hash:
            return VerificationResult(
                is_valid=False,
                total_events_checked=rows.index(row),
                failed_sequence_num=seq,
                failed_event_id=event_id,
                error_type="PREV_HASH_MISMATCH",
                expected_hash=expected_prev_hash,
                actual_hash=actual_prev_hash,
                message=f"Hash chain broken at sequence {seq}: prev_hash {actual_prev_hash} does not match expected {expected_prev_hash}",
            )

        # 2. Verify row_hash matches canonical data hash
        canonical_str = (
            f"{actual_prev_hash}|"
            f"{row.time_str}|"
            f"{row.user_id or ''}|"
            f"{row.device_id or ''}|"
            f"{row.entity_type}|"
            f"{row.entity_id}|"
            f"{row.action}|"
            f"{row.old_val_str or ''}|"
            f"{row.new_val_str or ''}|"
            f"{row.reason_code or ''}|"
            f"{row.source}|"
            f"{row.request_id or ''}"
        )
        computed_hash = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()

        if actual_row_hash != computed_hash:
            return VerificationResult(
                is_valid=False,
                total_events_checked=rows.index(row),
                failed_sequence_num=seq,
                failed_event_id=event_id,
                error_type="ROW_HASH_MISMATCH",
                expected_hash=computed_hash,
                actual_hash=actual_row_hash,
                message=f"Tampering detected at sequence {seq} (event {event_id}): row content was altered after hash creation!",
            )

        # Chain advances
        expected_prev_hash = actual_row_hash

    return VerificationResult(
        is_valid=True,
        total_events_checked=len(rows),
        first_sequence_num=rows[0].sequence_num,
        last_sequence_num=rows[-1].sequence_num,
        last_hash=rows[-1].row_hash,
        message=f"Verified unbroken hash chain of {len(rows)} events.",
    )


# --- Daily Anchor Job (P0-LOG-5) ---


def create_daily_anchor(
    session: Session,
    target_date: date | None = None,
    backup_dir: Path | str | None = None,
) -> EventAnchor | None:
    """Create a daily cryptographic anchor checkpoint and persist to anchor file."""
    if target_date is None:
        target_date = datetime.now(IST).date()

    # Query all events up to the end of target_date in IST
    start_ts = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=IST)
    end_ts = start_ts + timedelta(days=1)

    events_stmt = (
        select(EventLog)
        .where(
            EventLog.server_time >= start_ts,
            EventLog.server_time < end_ts,
        )
        .order_by(EventLog.sequence_num.asc())
    )
    events = list(session.scalars(events_stmt).all())

    if not events:
        return None

    first_event = events[0]
    last_event = events[-1]

    # Check if anchor for this day already exists
    anchor = session.scalars(select(EventAnchor).where(EventAnchor.day == target_date)).first()
    if anchor is None:
        anchor = EventAnchor(
            day=target_date,
            first_sequence_num=first_event.sequence_num,
            last_sequence_num=last_event.sequence_num,
            first_event_id=first_event.event_id,
            last_event_id=last_event.event_id,
            last_hash=last_event.row_hash,
            total_events=len(events),
        )
        session.add(anchor)
    else:
        anchor.first_sequence_num = first_event.sequence_num
        anchor.last_sequence_num = last_event.sequence_num
        anchor.first_event_id = first_event.event_id
        anchor.last_event_id = last_event.event_id
        anchor.last_hash = last_event.row_hash
        anchor.total_events = len(events)
        anchor.anchor_time = datetime.now(IST)

    session.flush()

    # Persist anchor record to backup directory (P0-LOG-5)
    target_backup_dir = Path(backup_dir) if backup_dir else Path("deploy/backup/anchors")
    target_backup_dir.mkdir(parents=True, exist_ok=True)
    anchor_file = target_backup_dir / f"anchor-{target_date.isoformat()}.json"

    anchor_payload = {
        "day": target_date.isoformat(),
        "anchor_time": anchor.anchor_time.isoformat(),
        "first_sequence_num": anchor.first_sequence_num,
        "last_sequence_num": anchor.last_sequence_num,
        "first_event_id": str(anchor.first_event_id),
        "last_event_id": str(anchor.last_event_id),
        "last_hash": anchor.last_hash,
        "total_events": anchor.total_events,
    }

    with open(anchor_file, "w", encoding="utf-8") as f:
        json.dump(anchor_payload, f, indent=2)

    return anchor
