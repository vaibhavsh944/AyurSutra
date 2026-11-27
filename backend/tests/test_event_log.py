"""AyurSutra Phase 0 WP0.3 Event Log and Tamper-Evidence Tests.

Verifies:
- PRD Section 6.4 (P0-LOG-1 to P0-LOG-7) & Section 11 Acceptance Tests:
  1. Application role cannot UPDATE or DELETE event_log.
  2. Automatic tamper-evident SHA-256 hash chaining via advisory-locked database trigger.
  3. Editing one event_log row directly (as owner) is caught by the verify command.
  4. Event log write failure rolls back the business change (P0-LOG-3).
  5. Daily anchor generation and file export (P0-LOG-5).
  6. Concurrency load test: 50 simultaneous writers produce an unbroken hash chain with p95 < 300ms.
"""

import json
import time
import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg2
import pytest
from backend.app.core.config import get_settings
from backend.app.db.session import SyncSessionLocal
from backend.app.models.business_record import BusinessRecord
from backend.app.models.event_log import EventLog
from backend.app.services.audit import (
    GENESIS_HASH,
    create_daily_anchor,
    sync_log_event,
    verify_event_chain,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

settings = get_settings()
IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provides a synchronous database session connected as ayursutra_app."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# --- 1. Security & Role Permissions Tests (P0-LOG-6 & Acceptance Test) ---


def test_app_role_cannot_update_event_log() -> None:
    """Verify ayursutra_app cannot UPDATE event_log."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_APP_USER,
        password=settings.DB_APP_PASSWORD,
    )
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege) as exc_info:
        cur.execute("UPDATE event_log SET action = 'illegal_update';")
    assert "permission denied for table event_log" in str(exc_info.value).lower()
    conn.close()


def test_app_role_cannot_delete_event_log() -> None:
    """Verify ayursutra_app cannot DELETE from event_log."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_APP_USER,
        password=settings.DB_APP_PASSWORD,
    )
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege) as exc_info:
        cur.execute("DELETE FROM event_log WHERE sequence_num = 1;")
    assert "permission denied for table event_log" in str(exc_info.value).lower()
    conn.close()


def test_app_role_cannot_truncate_event_log() -> None:
    """Verify ayursutra_app cannot TRUNCATE event_log."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_APP_USER,
        password=settings.DB_APP_PASSWORD,
    )
    cur = conn.cursor()
    with pytest.raises(psycopg2.errors.InsufficientPrivilege) as exc_info:
        cur.execute("TRUNCATE TABLE event_log;")
    assert "permission denied for table event_log" in str(exc_info.value).lower()
    conn.close()


# --- 2. Tamper-Evident Hash Chain & Trigger Tests (P0-LOG-4) ---


def test_hash_chain_sequential_linking(db_session: Session) -> None:
    """Verify consecutive events form an unbroken cryptographic hash chain."""
    initial_verification = verify_event_chain(db_session)
    start_seq = (initial_verification.last_sequence_num or 0) + 1

    events_to_create = 5
    created_events: list[EventLog] = []

    for i in range(events_to_create):
        ev = sync_log_event(
            session=db_session,
            entity_type="test_entity",
            entity_id=f"TEST-{i}",
            action="create",
            user_id="USR-100",
            device_id="DEV-100",
            new_value={"step": i, "desc": f"event {i}"},
            source="live",
            request_id=f"REQ-{i}",
        )
        db_session.commit()
        created_events.append(ev)

    # Re-query rows to verify chaining
    for i, ev in enumerate(created_events):
        db_session.refresh(ev)
        assert len(ev.row_hash) == 64
        assert len(ev.prev_hash) == 64

        if ev.sequence_num == 1:
            assert ev.prev_hash == GENESIS_HASH
        elif i > 0:
            assert ev.prev_hash == created_events[i - 1].row_hash

    # Verify chain
    result = verify_event_chain(db_session, start_sequence_num=start_seq)
    assert result.is_valid is True
    assert result.total_events_checked == events_to_create


# --- 3. Tamper Detection Acceptance Tests (PRD Section 11) ---


def test_tamper_detection_edited_row_caught(db_session: Session) -> None:
    """Verify editing one event_log row directly (as owner) is caught by verify command."""
    # 1. Create a row to tamper with
    ev = sync_log_event(
        session=db_session,
        entity_type="tamper_target",
        entity_id="TAMPER-001",
        action="legitimate_action",
        new_value={"amount": 1000},
    )
    db_session.commit()
    db_session.refresh(ev)
    tamper_seq = ev.sequence_num
    tamper_id = ev.event_id

    # Baseline: verify chain is valid before tampering
    res_before = verify_event_chain(
        db_session, start_sequence_num=tamper_seq, end_sequence_num=tamper_seq
    )
    assert res_before.is_valid is True

    # 2. Tamper with the row directly using owner connection
    conn_owner = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_OWNER_USER,
        password=settings.DB_OWNER_PASSWORD,
    )
    conn_owner.autocommit = True
    with conn_owner.cursor() as cur:
        # Illegally alter action without updating row_hash
        cur.execute(
            "UPDATE event_log SET action = 'tampered_action' WHERE sequence_num = %s;",
            (tamper_seq,),
        )
    conn_owner.close()

    # 3. Execute verify command
    res_after = verify_event_chain(
        db_session, start_sequence_num=tamper_seq, end_sequence_num=tamper_seq
    )

    # MUST detect tamper!
    assert res_after.is_valid is False
    assert res_after.error_type == "ROW_HASH_MISMATCH"
    assert res_after.failed_sequence_num == tamper_seq
    assert res_after.failed_event_id == tamper_id
    assert "tampering detected" in res_after.message.lower()

    # 4. Restore row to legitimate state
    conn_owner = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        dbname=settings.POSTGRES_DB,
        user=settings.DB_OWNER_USER,
        password=settings.DB_OWNER_PASSWORD,
    )
    conn_owner.autocommit = True
    with conn_owner.cursor() as cur:
        cur.execute(
            "UPDATE event_log SET action = 'legitimate_action' WHERE sequence_num = %s;",
            (tamper_seq,),
        )
    conn_owner.close()

    # Verify restored state passes
    res_restored = verify_event_chain(
        db_session, start_sequence_num=tamper_seq, end_sequence_num=tamper_seq
    )
    assert res_restored.is_valid is True


# --- 4. Atomic Transaction Coupling Tests (P0-LOG-3 & Acceptance Test) ---


def test_event_log_write_failure_rolls_back_business_change(db_session: Session) -> None:
    """Verify event log write failure rolls back the business change (P0-LOG-3)."""
    now = datetime.now(IST)
    unique_name = f"Patient-{uuid.uuid4().hex[:8]}"

    # Initial record insertion
    patient = BusinessRecord(
        name=unique_name,
        phone="+919876543210",
        age=30,
        start_time=now,
        end_time=now + timedelta(hours=1),
    )
    db_session.add(patient)
    db_session.commit()
    patient_id = patient.id

    # Now attempt a transaction: modify business record + invalid event_log row
    try:
        # Step 1: Business update
        patient.name = "Tampered Uncommitted Name"
        db_session.flush()

        # Step 2: Event log insert that violates CHECK constraint (source must be live/back-entered/offline-synced)
        # Using raw insert to trigger DB CHECK constraint violation
        db_session.execute(
            text("""
            INSERT INTO event_log (entity_type, entity_id, action, source)
            VALUES ('patient', :pid, 'update', 'INVALID_SOURCE_CODE');
            """),
            {"pid": str(patient_id)},
        )
        db_session.commit()
        pytest.fail("Transaction should have failed on invalid source constraint!")
    except IntegrityError:
        db_session.rollback()

    # Verify business record was ROLLED BACK
    db_session.expire_all()
    queried = db_session.get(BusinessRecord, patient_id)
    assert queried is not None
    assert queried.name == unique_name  # Original name preserved, not "Tampered Uncommitted Name"!

    # Cleanup
    db_session.delete(queried)
    db_session.commit()


# --- 5. Daily Anchor Tests (P0-LOG-5) ---


def test_daily_anchor_generation_and_file_export(db_session: Session, tmp_path: Path) -> None:
    """Verify daily anchor is created in event_anchor table and exported to anchor file."""
    today = datetime.now(IST).date()

    # Log an event for today
    sync_log_event(
        session=db_session,
        entity_type="anchor_test",
        entity_id="ANCHOR-1",
        action="create",
    )
    db_session.commit()

    # Create daily anchor targeting tmp_path
    anchor = create_daily_anchor(session=db_session, target_date=today, backup_dir=tmp_path)
    db_session.commit()

    assert anchor is not None
    assert anchor.day == today
    assert anchor.total_events >= 1
    assert len(anchor.last_hash) == 64

    # Check anchor backup file
    anchor_file = tmp_path / f"anchor-{today.isoformat()}.json"
    assert anchor_file.exists()

    with open(anchor_file, encoding="utf-8") as f:
        data = json.load(f)

    assert data["day"] == today.isoformat()
    assert data["last_hash"] == anchor.last_hash
    assert data["total_events"] == anchor.total_events


# --- 6. Concurrency Load Test (PRD Section 11 Acceptance Test) ---


def test_concurrent_writers_load_test(db_session: Session) -> None:
    """Load test: 50 simultaneous writers produce an unbroken hash chain with p95 < 300 ms."""
    num_writers = 50
    events_per_writer = 2  # Total 100 concurrent events serialized through advisory lock
    total_events = num_writers * events_per_writer

    start_verification = verify_event_chain(db_session)
    start_seq = (start_verification.last_sequence_num or 0) + 1

    # Pre-warm sessions for the 50 writers to simulate active pool
    sessions = [SyncSessionLocal() for _ in range(num_writers)]
    for s in sessions:
        s.execute(text("SELECT 1;"))

    latencies: list[float] = []

    def writer_task(writer_id: int) -> list[float]:
        thread_latencies: list[float] = []
        session = sessions[writer_id]
        try:
            for item in range(events_per_writer):
                t0 = time.perf_counter()
                sync_log_event(
                    session=session,
                    entity_type="load_test_entity",
                    entity_id=f"CONCURRENT-{writer_id}-{item}",
                    action="write",
                    user_id=f"USER-{writer_id}",
                    device_id=f"DEV-{writer_id}",
                    new_value={"writer": writer_id, "item": item},
                )
                session.commit()
                t1 = time.perf_counter()
                thread_latencies.append((t1 - t0) * 1000)  # Convert to ms
        finally:
            session.close()
        return thread_latencies

    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=num_writers) as executor:
        futures = [executor.submit(writer_task, i) for i in range(num_writers)]
        for f in as_completed(futures):
            latencies.extend(f.result())
    t_total = time.perf_counter() - t_start

    assert len(latencies) == total_events

    # Compute p95 latency
    latencies.sort()
    p95_idx = int(0.95 * len(latencies))
    p95_latency = latencies[p95_idx]
    avg_latency = sum(latencies) / len(latencies)

    print(f"\n[LOAD TEST] {num_writers} concurrent writers, {total_events} events:")
    print(f"Total time:    {t_total:.2f}s ({total_events / t_total:.1f} writes/sec)")
    print(f"Avg latency:   {avg_latency:.2f} ms")
    print(f"p95 latency:   {p95_latency:.2f} ms (Target: < 300 ms)")

    # Assert p95 latency < 300 ms (PRD Section 11 requirement)
    assert p95_latency < 300.0, f"p95 latency {p95_latency:.2f} ms exceeded 300 ms limit!"

    # CRITICAL: Verify that the 100 concurrent writes produced a 100% unbroken chain
    verification = verify_event_chain(db_session, start_sequence_num=start_seq)
    assert verification.is_valid is True, f"Chain broken: {verification.message}"
    assert verification.total_events_checked == total_events
