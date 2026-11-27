"""Automated Test Suite for WP0.13 Admin Console.

PRD Section 6.13 & Section 10:
- Done when: All admin tasks possible without database access.
- Users: create, disable, end date, reset PIN, list, update.
- Roles and permissions: view and edit role assignments.
- Devices: register, disable, list, last seen.
- Settings: list and edit with audit logging.
- Event log viewer: search and pagination across audit log.
- Sync status per device: last seen, queue count, conflict counts.
"""

from collections.abc import Generator

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login_admin(db: Session) -> str:
    user_id = "test_admin_console"
    pin = "Admin@123"
    user = db.scalars(select(AppUser).where(AppUser.user_id == user_id)).first()
    if not user:
        user = AppUser(
            user_id=user_id,
            name="Admin Console Tester",
            role_id="ADMIN",
            language="en",
            pin_hash=hash_pin(pin),
            active=True,
            created_by="system",
            created_device="setup",
            updated_by="system",
            version=1,
        )
        db.add(user)
        db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json={"user_id": user_id, "pin": pin},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Login failed: {res.text}"
    return str(res.cookies[COOKIE_NAME])


def _headers() -> dict[str, str]:
    return {"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN}


# ─── 1. User Management Tests ───────────────────────────────────────────────


def test_admin_user_lifecycle(db: Session) -> None:
    """Admin creates, lists, updates, resets PIN, and disables a user without DB access."""
    admin_cookie = _login_admin(db)
    cookies = {COOKIE_NAME: admin_cookie}
    headers = _headers()

    import uuid as _uuid

    target_uid = f"staff_{_uuid.uuid4().hex[:8]}"

    # 1. Create User
    create_res = client.post(
        "/api/v1/admin/users",
        json={
            "user_id": target_uid,
            "name": "Dr. Ananya Sharma",
            "role_id": "DOCTOR",
            "pin": "Doctor@123",
            "language": "kn",
            "end_date": "2027-12-31",
            "doctor_attributes": {"specialty": "Panchakarma", "registration": "KA-AYUR-1234"},
        },
        cookies=cookies,
        headers=headers,
    )
    assert create_res.status_code == 200
    created = create_res.json()
    assert created["user_id"] == target_uid
    assert created["role_id"] == "DOCTOR"
    assert created["language"] == "kn"

    # 2. List Users
    list_res = client.get("/api/v1/admin/users", cookies=cookies, headers=headers)
    assert list_res.status_code == 200
    users = list_res.json()
    user_ids = [u["user_id"] for u in users]
    assert target_uid in user_ids

    # 3. Update User (end date and name)
    update_res = client.put(
        f"/api/v1/admin/users/{target_uid}",
        json={"name": "Dr. Ananya S. Rao", "end_date": "2028-06-30"},
        cookies=cookies,
        headers=headers,
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["name"] == "Dr. Ananya S. Rao"
    assert updated["end_date"] == "2028-06-30"

    # 4. Reset User PIN
    reset_res = client.post(
        f"/api/v1/admin/users/{target_uid}/reset-pin",
        json={"temporary_pin": "TempPass@999"},
        cookies=cookies,
        headers=headers,
    )
    assert reset_res.status_code == 200
    assert "reset successfully" in reset_res.json()["message"]

    # 5. Disable User
    disable_res = client.post(
        f"/api/v1/admin/users/{target_uid}/disable",
        cookies=cookies,
        headers=headers,
    )
    assert disable_res.status_code == 200
    assert "disabled" in disable_res.json()["message"]


# ─── 2. Roles & Permissions Management Tests ────────────────────────────────


def test_admin_roles_and_permissions(db: Session) -> None:
    """Admin views roles and permissions, assigns and revokes permissions without DB access."""
    admin_cookie = _login_admin(db)
    cookies = {COOKIE_NAME: admin_cookie}
    headers = _headers()

    # 1. List permissions
    p_res = client.get("/api/v1/admin/permissions", cookies=cookies, headers=headers)
    assert p_res.status_code == 200
    perms = p_res.json()
    assert len(perms) > 0
    perm_codes = [p["code"] for p in perms]
    assert "patient:search" in perm_codes

    # 2. List roles
    r_res = client.get("/api/v1/admin/roles", cookies=cookies, headers=headers)
    assert r_res.status_code == 200
    roles = r_res.json()
    role_ids = [r["role_id"] for r in roles]
    assert "DOCTOR" in role_ids
    assert "ADMIN" in role_ids

    # 3. Assign a permission to a role
    assign_res = client.post(
        "/api/v1/admin/roles/ACCOUNTANT/permissions",
        json={"permission_code": "reference:view"},
        cookies=cookies,
        headers=headers,
    )
    assert assign_res.status_code == 200
    assert "assigned" in assign_res.json()["message"]

    # 4. Revoke a permission from a role
    revoke_res = client.delete(
        "/api/v1/admin/roles/ACCOUNTANT/permissions/reference:view",
        cookies=cookies,
        headers=headers,
    )
    assert revoke_res.status_code == 200
    assert "revoked" in revoke_res.json()["message"]


# ─── 3. Devices Management Tests ───────────────────────────────────────────


def test_admin_device_management(db: Session) -> None:
    """Admin registers a device, lists devices, and disables a device without DB access."""
    admin_cookie = _login_admin(db)
    cookies = {COOKIE_NAME: admin_cookie}
    headers = _headers()

    import uuid as _uuid

    test_dev_id = f"DEV-TAB-{_uuid.uuid4().hex[:6].upper()}"

    # 1. Register Device
    reg_res = client.post(
        "/api/v1/admin/devices",
        json={
            "device_id": test_dev_id,
            "name": "Consultation Room 3 Tablet",
            "type": "tablet",
            "location": "Room 203",
        },
        cookies=cookies,
        headers=headers,
    )
    assert reg_res.status_code == 200
    reg_data = reg_res.json()
    assert reg_data["device_id"] == test_dev_id
    assert "device_token" in reg_data

    # 2. List Devices
    list_res = client.get("/api/v1/admin/devices", cookies=cookies, headers=headers)
    assert list_res.status_code == 200
    devices = list_res.json()
    dev_ids = [d["id"] for d in devices]
    assert test_dev_id in dev_ids

    # 3. Disable Device
    dis_res = client.post(
        f"/api/v1/admin/devices/{test_dev_id}/disable",
        cookies=cookies,
        headers=headers,
    )
    assert dis_res.status_code == 200
    assert "disabled successfully" in dis_res.json()["message"]


# ─── 4. Settings Management Tests ──────────────────────────────────────────


def test_admin_settings_management(db: Session) -> None:
    """Admin lists hospital settings and edits a setting value without DB access."""
    admin_cookie = _login_admin(db)
    cookies = {COOKIE_NAME: admin_cookie}
    headers = _headers()

    # 1. List Settings
    s_res = client.get("/api/v1/admin/settings", cookies=cookies, headers=headers)
    assert s_res.status_code == 200
    settings = s_res.json()
    assert len(settings) >= 11  # At least the 11 assumed defaults from WP0.7
    setting_keys = [s["key"] for s in settings]
    assert "appointment.late_patient_grace_minutes" in setting_keys

    # 2. Update a Setting (mark confirmed)
    up_res = client.put(
        "/api/v1/admin/settings/appointment.late_patient_grace_minutes",
        json={"value": "20", "status": "confirmed"},
        cookies=cookies,
        headers=headers,
    )
    assert up_res.status_code == 200
    updated = up_res.json()
    assert updated["key"] == "appointment.late_patient_grace_minutes"
    assert updated["value"] == "20"
    assert updated["status"] == "confirmed"
    assert updated["confirmed_by"] == "test_admin_console"


# ─── 5. Event Log Viewer Tests ─────────────────────────────────────────────


def test_admin_event_log_viewer(db: Session) -> None:
    """Admin queries and filters the tamper-evident audit log without DB access."""
    admin_cookie = _login_admin(db)
    cookies = {COOKIE_NAME: admin_cookie}
    headers = _headers()

    # Query event log
    ev_res = client.get(
        "/api/v1/admin/events?limit=25&offset=0",
        cookies=cookies,
        headers=headers,
    )
    assert ev_res.status_code == 200
    data = ev_res.json()
    assert "events" in data
    assert "total_count" in data
    assert data["total_count"] > 0
    assert len(data["events"]) > 0

    # Query by entity_type filter
    filter_res = client.get(
        "/api/v1/admin/events?entity_type=setting",
        cookies=cookies,
        headers=headers,
    )
    assert filter_res.status_code == 200
    filtered = filter_res.json()
    for ev in filtered["events"]:
        assert ev["entity_type"] == "setting"


# ─── 6. Sync Status per Device Tests ───────────────────────────────────────


def test_admin_sync_status(db: Session) -> None:
    """Admin checks sync status, queue counts, and conflict counts across devices."""
    admin_cookie = _login_admin(db)
    cookies = {COOKIE_NAME: admin_cookie}
    headers = _headers()

    status_res = client.get("/api/v1/admin/sync-status", cookies=cookies, headers=headers)
    assert status_res.status_code == 200
    items = status_res.json()
    assert len(items) > 0
    item = items[0]
    assert "device_id" in item
    assert "device_name" in item
    assert "status" in item
    assert "queue_count" in item
    assert "pending_conflicts" in item
