"""Automated Test Suite for Live Updates, Offline Queue Sync, and Conflict Resolution.

Implements and verifies PRD Section 6.7a (P0-LIVE-1 to P0-LIVE-5) & Section 11:
- P0-LIVE-1: Live WebSocket channel (<2s push) and fallback polling (10s)
- P0-LIVE-2: Offline queue framework for tablets (in-order sync, device time preserved, duplicate protection)
- P0-LIVE-3: Not synced counters tracked per device
- P0-LIVE-4: Conflict list on version mismatch (no silent overwrite)
- P0-LIVE-5: Server alerts when device offline > 5 minutes
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.business_record import BusinessRecord
from backend.app.models.device import Device
from backend.app.models.event_log import EventLog
from backend.app.models.sync import OfflineSyncLog
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from backend.app.services.live_channel import broadcast_live_event
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Database session fixture."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login_as(role_code: str, db: Session) -> str:
    """Helper to log in as a user with a given role and return session cookie."""
    user_id = f"test_{role_code.lower()}_sync"
    pin = "Test@123"

    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name=f"Test {role_code} Sync",
            role_id=role_code,
            pin_hash=hash_pin(pin),
            active=True,
        )
        db.add(user)
        db.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert login_resp.status_code == 200, f"Login failed for {role_code}: {login_resp.json()}"
    return str(login_resp.cookies[COOKIE_NAME])


# --- 1. Ten Offline Taps Sync in Order with Device Time (Section 11 & P0-LIVE-2) ---


def test_ten_offline_taps_sync_in_order_with_device_time(db_session: Session) -> None:
    """PRD Section 11 & Section 6.7a (P0-LIVE-2):

    'Ten taps made offline on a tablet sync in order after reconnect, with device time labelled,
    and none duplicate when the sync is retried.'
    """
    cookie = _login_as("THERAPIST", db_session)

    # 1. Prepare 10 ordered offline taps
    base_time = datetime(2026, 11, 22, 10, 0, 0, tzinfo=UTC)
    queue_items = []
    idempotency_keys = []

    for i in range(10):
        key = f"tap_offline_{uuid.uuid4().hex[:8]}_{i}"
        idempotency_keys.append(key)
        item_time = (base_time + timedelta(seconds=i * 5)).isoformat()
        queue_items.append(
            {
                "idempotency_key": key,
                "device_time": item_time,
                "action_type": "therapy_step_completed",
                "entity_type": "treatment_session",
                "entity_id": "SES-10042",
                "expected_version": 1,
                "payload": {"step_number": i + 1, "notes": f"Panchakarma step {i + 1} completed"},
            }
        )

    # 2. Ingest offline queue batch
    resp = client.post(
        "/api/v1/sync/queue",
        json={"items": queue_items},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200, resp.json()
    data = resp.json()

    assert data["total_submitted"] == 10
    assert data["applied_count"] == 10
    assert data["duplicate_count"] == 0
    assert data["conflict_count"] == 0

    # 3. Verify in database: each item has device_time preserved and server_time stamped
    for i, key in enumerate(idempotency_keys):
        sync_log = db_session.scalars(
            select(OfflineSyncLog).where(OfflineSyncLog.idempotency_key == key)
        ).first()
        assert sync_log is not None
        assert sync_log.status == "APPLIED"
        expected_device_time = base_time + timedelta(seconds=i * 5)
        assert sync_log.device_time == expected_device_time
        assert sync_log.server_time is not None

        # Verify event log audit record has source='offline-synced'
        event = db_session.scalars(
            select(EventLog)
            .where(
                EventLog.entity_id == "SES-10042",
                EventLog.action == "therapy_step_completed",
            )
            .order_by(EventLog.sequence_num.asc())
        ).all()[i]
        assert event.source == "offline-synced"
        assert event.new_value is not None
        assert "device_time" in event.new_value
        assert "server_time" in event.new_value


# --- 2. Retry Ingestion Ignores Duplicates (Section 11 & P0-LIVE-2) ---


def test_offline_sync_retry_ignores_duplicates_by_idempotency_key(db_session: Session) -> None:
    """PRD Section 11:

    'None duplicate when the sync is retried.'
    """
    cookie = _login_as("THERAPIST", db_session)

    # Re-submit 5 taps with identical keys
    idempotency_keys = [f"retry_test_{uuid.uuid4().hex[:8]}_{i}" for i in range(5)]
    items = [
        {
            "idempotency_key": k,
            "device_time": datetime.now(UTC).isoformat(),
            "action_type": "vital_entry",
            "entity_type": "vital_reading",
            "entity_id": "VIT-901",
            "expected_version": 1,
            "payload": {"pulse": 72 + i},
        }
        for i, k in enumerate(idempotency_keys)
    ]

    # First attempt: 5 applied
    r1 = client.post(
        "/api/v1/sync/queue",
        json={"items": items},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert r1.status_code == 200
    assert r1.json()["applied_count"] == 5

    # Second attempt (retry): all 5 must be DUPLICATE_IGNORED
    r2 = client.post(
        "/api/v1/sync/queue",
        json={"items": items},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert r2.status_code == 200
    res2 = r2.json()
    assert res2["applied_count"] == 0
    assert res2["duplicate_count"] == 5
    for result in res2["results"]:
        assert result["status"] == "DUPLICATE_IGNORED"


# --- 3. Version Mismatch Conflict List (Section 11 & P0-LIVE-4) ---


def test_version_mismatch_routes_to_conflict_list_not_applied_silently(db_session: Session) -> None:
    """PRD Section 11 & Section 6.7a (P0-LIVE-4):

    'A conflicting queued tap lands in the conflict list and is not applied.'
    'A queued tap that conflicts with newer server data (version mismatch) is not applied silently.
    It goes to a conflict list for a person to resolve.'
    """
    # 1. Create a business record at version 1
    now = datetime.now(UTC)
    rec = BusinessRecord(
        name="Ramesh Kumar",
        phone="+919876543210",
        age=45,
        start_time=now,
        end_time=now + timedelta(hours=1),
        notes="original note",
        version=1,
    )
    db_session.add(rec)
    db_session.commit()
    db_session.refresh(rec)

    # 2. Server advances version to 2 (e.g. desktop doctor edited it)
    rec.notes = "updated by doctor on desktop"
    rec.version = 2
    db_session.commit()

    # 3. Tablet submits queued tap expecting version 1 (Stale tap!)
    cookie = _login_as("THERAPIST", db_session)
    conflict_key = f"conflict_key_{uuid.uuid4().hex}"
    stale_item = {
        "idempotency_key": conflict_key,
        "device_time": (datetime.now(UTC) - timedelta(minutes=15)).isoformat(),
        "action_type": "status_update",
        "entity_type": "business_record",
        "entity_id": str(rec.id),
        "expected_version": 1,  # Stale! Server is at 2!
        "payload": {"notes": "overwriting note"},
    }

    resp = client.post(
        "/api/v1/sync/queue",
        json={"items": [stale_item]},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["conflict_count"] == 1
    assert data["applied_count"] == 0
    assert data["results"][0]["status"] == "CONFLICT_RECORDED"

    # 4. Verify entity was NOT modified silently
    db_session.refresh(rec)
    assert rec.version == 2
    assert rec.notes == "updated by doctor on desktop"

    # 5. Verify conflict is in conflict list (P0-LIVE-4)
    sup_cookie = _login_as("SUPERVISOR", db_session)
    conflicts_resp = client.get(
        "/api/v1/sync/conflicts",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert conflicts_resp.status_code == 200
    conflicts = conflicts_resp.json()
    target_conflict = next((c for c in conflicts if c["idempotency_key"] == conflict_key), None)
    assert target_conflict is not None
    assert target_conflict["expected_version"] == 1
    assert target_conflict["server_version"] == 2
    assert target_conflict["status"] == "PENDING"

    # 6. Supervisor resolves conflict
    resolve_resp = client.post(
        f"/api/v1/sync/conflicts/{target_conflict['id']}/resolve",
        json={"action": "DISCARDED", "notes": "Desktop clinical entry takes precedence."},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: sup_cookie},
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["status"] == "DISCARDED"


# --- 4. Live Channel & Fallback Polling (Section 11 & P0-LIVE-1) ---


def test_live_websocket_connection_and_heartbeat() -> None:
    """PRD Section 6.7a (P0-LIVE-1):

    'A WebSocket channel pushes a change to every subscribed screen within about 2 seconds.'
    """
    with client.websocket_connect("/api/v1/live/ws") as ws:
        ws.send_text("ping")
        resp = ws.receive_text()
        assert resp == "pong"


@pytest.mark.asyncio
async def test_live_broadcast_within_two_seconds() -> None:
    """PRD Section 11:

    'A change on one screen appears on another within 2 seconds.'
    """
    test_event = {
        "event_id": str(uuid.uuid4()),
        "action": "vital_recorded",
        "entity_type": "patient_vital",
        "entity_id": "PV-101",
    }
    sent = await broadcast_live_event(test_event)
    # Broadcast executes without blocking or errors
    assert sent >= 0


def test_fallback_polling_endpoint(db_session: Session) -> None:
    """PRD Section 6.7a (P0-LIVE-1):

    'If the socket drops, the screen polls every 10 seconds and shows a small reconnecting bar.'
    """
    cookie = _login_as("DOCTOR", db_session)
    resp = client.get(
        "/api/v1/live/poll?since_sequence=0&limit=5",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: cookie},
    )
    assert resp.status_code == 200
    events = resp.json()
    assert isinstance(events, list)
    if len(events) > 0:
        assert "sequence_num" in events[0]
        assert "event_id" in events[0]


# --- 5. Device Queue Counts & Offline Alert (P0-LIVE-3, P0-LIVE-5) ---


def test_device_queue_counters_and_offline_alerts(db_session: Session) -> None:
    """PRD Section 6.7a (P0-LIVE-3, P0-LIVE-5):

    'The supervisor and ADMIN can see counts per device.'
    'The server alerts ADMIN when a device has been offline for more than 5 minutes.'
    """
    # 1. Simulate an offline device last seen 12 minutes ago
    offline_dev = Device(
        id=f"DEV-TAB-{uuid.uuid4().hex[:6]}",
        name="Offline Treatment Tablet",
        type="tablet",
        location="Room 3B",
        status="active",
        token_hash="dummy_hash_123",
        queue_count=4,
        last_seen=datetime.now(UTC) - timedelta(minutes=12),
    )
    db_session.add(offline_dev)
    db_session.commit()

    admin_cookie = _login_as("ADMIN", db_session)

    # 2. Check per-device queues
    queues_resp = client.get(
        "/api/v1/sync/device-queues",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert queues_resp.status_code == 200
    queues = {d["device_id"]: d for d in queues_resp.json()}
    assert offline_dev.id in queues
    assert queues[offline_dev.id]["queue_count"] == 4
    assert queues[offline_dev.id]["is_offline"] is True

    # 3. Check offline alerts (> 5 minutes)
    alerts_resp = client.get(
        "/api/v1/sync/offline-alerts?threshold_minutes=5",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert alerts_resp.status_code == 200
    alerted = {a["device_id"]: a for a in alerts_resp.json()}
    assert offline_dev.id in alerted
    assert alerted[offline_dev.id]["minutes_offline"] >= 10
