"""AyurSutra Phase 0 WP0.4 Authentication and Device Management Tests.

Verifies PRD Section 6.3 (P0-AUTH-1 to P0-AUTH-9) & Section 11 Acceptance Tests:
1. Five wrong PINs lock the account for 10 minutes and the lock is in the event log (P0-AUTH-2).
2. A disabled device cannot log in or sync; 1-click disablement (P0-AUTH-7).
3. Account end dates are enforced automatically (P0-AUTH-8).
4. Stolen cookies are useless without the registered device token (P0-AUTH-9).
5. Idle logout timers (2 min tablet, 10 min desktop) (P0-AUTH-5).
6. PIN reset forces a new PIN at next login (P0-AUTH-3).
7. Minimum 6 character PIN rule (P0-AUTH-2).
8. Current user and role info returned for UI display (P0-AUTH-6).
"""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from backend.app.core.security import hash_pin, hash_token
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.device import Device
from backend.app.models.event_log import EventLog
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)
IST = timezone(timedelta(hours=5, minutes=30))

ADMIN_DEVICE_ID = "DEV-ADMIN-01"
ADMIN_DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Database session fixture."""
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def registered_tablet(db_session: Session) -> tuple[str, str]:
    """Fixture providing an active tablet device."""
    dev_id = "DEV-TAB-TEST-01"
    dev_token = "tablet_secret_token_999"
    device = db_session.get(Device, dev_id)
    if device is None:
        device = Device(
            id=dev_id,
            name="Clinical Test Tablet",
            type="tablet",
            location="Room 101",
            status="active",
            token_hash=hash_token(dev_token),
        )
        db_session.add(device)
        db_session.commit()
    else:
        device.status = "active"
        db_session.commit()
    return dev_id, dev_token


# --- 1. Successful Login & Cookie Binding (P0-AUTH-1, P0-AUTH-9) ---


def test_login_success_sets_httponly_cookie() -> None:
    """Verify valid login sets HttpOnly cookie and returns user profile."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={
            "X-Device-Id": ADMIN_DEVICE_ID,
            "X-Device-Token": ADMIN_DEVICE_TOKEN,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["user_id"] == "admin"
    assert data["user"]["role_id"] == "ADMIN"
    assert data["device_id"] == ADMIN_DEVICE_ID
    assert data["idle_timeout_seconds"] == 600  # 10 minutes for desktop

    # Verify HttpOnly session cookie
    assert COOKIE_NAME in resp.cookies
    cookie_val = resp.cookies[COOKIE_NAME]
    assert len(cookie_val) > 20


# --- 2. Five Wrong PINs Lock Account for 10 Minutes & Event Log (P0-AUTH-2) ---


def test_five_wrong_pins_lock_account_for_10_minutes(db_session: Session) -> None:
    """Verify 5 wrong PINs lock the account for 10 minutes and record 'lock' in event_log."""
    test_uid = "usr_lockout_test"

    # Create fresh test user
    user = db_session.scalars(select(AppUser).where(AppUser.user_id == test_uid)).first()
    if user is None:
        user = AppUser(
            user_id=test_uid,
            name="Lockout Test User",
            role_id="DOCTOR",
            pin_hash=hash_pin("CorrectPass@123"),
            active=True,
        )
        db_session.add(user)
    else:
        user.failed_count = 0
        user.locked_until = None
    db_session.commit()

    headers = {
        "X-Device-Id": ADMIN_DEVICE_ID,
        "X-Device-Token": ADMIN_DEVICE_TOKEN,
    }

    # Attempts 1 to 4: expect 401 INVALID_CREDENTIALS
    for attempt in range(1, 5):
        resp = client.post(
            "/api/v1/auth/login",
            json={"user_id": test_uid, "pin": "WrongPass@999"},
            headers=headers,
        )
        assert resp.status_code == 401
        assert resp.json()["detail"]["code"] == "INVALID_CREDENTIALS"
        assert resp.json()["detail"]["remaining_attempts"] == 5 - attempt

    # Attempt 5: expect 403 ACCOUNT_LOCKED
    resp5 = client.post(
        "/api/v1/auth/login",
        json={"user_id": test_uid, "pin": "WrongPass@999"},
        headers=headers,
    )
    assert resp5.status_code == 403
    assert resp5.json()["detail"]["code"] == "ACCOUNT_LOCKED"
    assert resp5.json()["detail"]["remaining_minutes"] == 10

    # Verify event_log recorded the lock event
    stmt = (
        select(EventLog)
        .where(
            EventLog.entity_type == "user",
            EventLog.entity_id == test_uid,
            EventLog.action == "lock",
        )
        .order_by(EventLog.sequence_num.desc())
    )
    lock_event = db_session.scalars(stmt).first()
    assert lock_event is not None
    assert lock_event.action == "lock"
    assert lock_event.user_id == test_uid
    assert lock_event.device_id == ADMIN_DEVICE_ID

    # Subsequence 6th attempt with correct password during lockout still rejected
    resp6 = client.post(
        "/api/v1/auth/login",
        json={"user_id": test_uid, "pin": "CorrectPass@123"},
        headers=headers,
    )
    assert resp6.status_code == 403
    assert resp6.json()["detail"]["code"] == "ACCOUNT_LOCKED"


# --- 3. Disabled Device Rejection (P0-AUTH-7) ---


def test_disabled_device_cannot_login(db_session: Session) -> None:
    """Verify disabled device cannot log in (P0-AUTH-7)."""
    dis_id = "DEV-DISABLED-01"
    dis_token = "disabled_token_123"

    dev = db_session.get(Device, dis_id)
    if dev is None:
        dev = Device(
            id=dis_id,
            name="Lost Tablet",
            type="tablet",
            location="Ward B",
            status="disabled",
            token_hash=hash_token(dis_token),
        )
        db_session.add(dev)
    else:
        dev.status = "disabled"
    db_session.commit()

    resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": dis_id, "X-Device-Token": dis_token},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "DEVICE_DISABLED"


# --- 4. 1-Click Device Disablement Revokes Sessions & Logs Event (P0-AUTH-7) ---


def test_disable_device_logs_event_and_revokes_sessions(
    db_session: Session, registered_tablet: tuple[str, str]
) -> None:
    """Verify disabling a device revokes all active sessions on it and logs disable_device event."""
    tab_id, tab_token = registered_tablet

    # 1. Login on tablet
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": tab_id, "X-Device-Token": tab_token},
    )
    assert login_resp.status_code == 200
    tab_cookie = login_resp.cookies[COOKIE_NAME]

    # Verify session works
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"X-Device-Id": tab_id, "X-Device-Token": tab_token},
        cookies={COOKIE_NAME: tab_cookie},
    )
    assert me_resp.status_code == 200

    # 2. Admin logs in on Admin Workstation and disables the tablet in 1 click
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    admin_cookie = admin_login.cookies[COOKIE_NAME]

    dis_resp = client.post(
        f"/api/v1/admin/devices/{tab_id}/disable",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert dis_resp.status_code == 200

    # Verify device status in DB
    db_session.expire_all()
    dev = db_session.get(Device, tab_id)
    assert dev is not None
    assert dev.status == "disabled"

    # Verify audit event in event_log
    stmt = select(EventLog).where(
        EventLog.entity_type == "device",
        EventLog.entity_id == tab_id,
        EventLog.action == "disable_device",
    )
    evt = db_session.scalars(stmt).first()
    assert evt is not None
    assert evt.user_id == "admin"

    # 3. Subsequent request from tablet must be rejected with 403 DEVICE_DISABLED
    req_after = client.get(
        "/api/v1/auth/me",
        headers={"X-Device-Id": tab_id, "X-Device-Token": tab_token},
        cookies={COOKIE_NAME: tab_cookie},
    )
    assert req_after.status_code == 403
    assert req_after.json()["detail"]["code"] == "DEVICE_DISABLED"


# --- 5. Automatic Account End Date Enforcement (P0-AUTH-8) ---


def test_account_end_date_enforcement(db_session: Session) -> None:
    """Verify expired intern account stops working on its end date (P0-AUTH-8)."""
    intern_uid = "intern_expired"
    yesterday = (datetime.now(IST) - timedelta(days=1)).date()

    user = db_session.scalars(select(AppUser).where(AppUser.user_id == intern_uid)).first()
    if user is None:
        user = AppUser(
            user_id=intern_uid,
            name="PG Intern Doctor",
            role_id="DOCTOR",
            pin_hash=hash_pin("Intern@123"),
            active=True,
            end_date=yesterday,
        )
        db_session.add(user)
    else:
        user.active = True
        user.end_date = yesterday
    db_session.commit()

    resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": intern_uid, "pin": "Intern@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "ACCOUNT_EXPIRED"


# --- 6. Stolen Cookie Protection via Device Token Binding (P0-AUTH-9) ---


def test_stolen_cookie_without_registered_device_token_rejected() -> None:
    """Verify session cookie presented from a different device is rejected (P0-AUTH-9)."""
    # 1. Valid login on Admin Workstation
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    cookie_val = login_resp.cookies[COOKIE_NAME]

    # 2. Attacker steals cookie and presents it with fake/other device headers
    stolen_resp = client.get(
        "/api/v1/auth/me",
        headers={"X-Device-Id": "DEV-ROGUE-99", "X-Device-Token": "rogue_token"},
        cookies={COOKIE_NAME: cookie_val},
    )
    # Fails device authentication
    assert stolen_resp.status_code == 401
    assert stolen_resp.json()["detail"]["code"] == "UNREGISTERED_DEVICE"


# --- 7. Idle Logout Timers: Tablet (2 min) vs Desktop (10 min) (P0-AUTH-5) ---


def test_idle_timeout_enforcement(db_session: Session, registered_tablet: tuple[str, str]) -> None:
    """Verify tablet session times out after 120s idle (P0-AUTH-5)."""
    tab_id, tab_token = registered_tablet

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": tab_id, "X-Device-Token": tab_token},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["idle_timeout_seconds"] == 120  # Tablet 2 minutes
    session_id = login_resp.json()["session_id"]
    cookie_val = login_resp.cookies[COOKIE_NAME]

    # Simulate 121 seconds of idle time
    db_session.expire_all()
    sess = db_session.get(LoginSession, session_id)
    assert sess is not None
    sess.last_activity = datetime.now(IST) - timedelta(seconds=121)
    db_session.commit()

    # Next request triggers idle auto-logout
    idle_resp = client.get(
        "/api/v1/auth/me",
        headers={"X-Device-Id": tab_id, "X-Device-Token": tab_token},
        cookies={COOKIE_NAME: cookie_val},
    )
    assert idle_resp.status_code == 401
    assert idle_resp.json()["detail"]["code"] == "SESSION_EXPIRED_IDLE"

    # Verify session marked ended with reason idle_timeout in DB
    db_session.refresh(sess)
    assert sess.ended is not None
    assert sess.reason == "idle_timeout"


# --- 8. In-Person PIN Reset Forces New PIN at Next Login (P0-AUTH-3) ---


def test_pin_reset_forces_change_at_next_login(db_session: Session) -> None:
    """Verify PIN reset by admin sets must_change_pin flag (P0-AUTH-3)."""
    reset_uid = "usr_reset_test"
    user = db_session.scalars(select(AppUser).where(AppUser.user_id == reset_uid)).first()
    if user is None:
        user = AppUser(
            user_id=reset_uid,
            name="Reset Test User",
            role_id="THERAPIST",
            pin_hash=hash_pin("InitialPass@123"),
            active=True,
        )
        db_session.add(user)
        db_session.commit()

    # 1. Admin resets user PIN in person
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "Admin@123"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    admin_cookie = admin_login.cookies[COOKIE_NAME]

    reset_resp = client.post(
        f"/api/v1/admin/users/{reset_uid}/reset-pin",
        json={"temporary_pin": "TempPass@999"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: admin_cookie},
    )
    assert reset_resp.status_code == 200

    # 2. User logs in with temporary PIN: must_change_pin is True
    user_login = client.post(
        "/api/v1/auth/login",
        json={"user_id": reset_uid, "pin": "TempPass@999"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    assert user_login.status_code == 200
    assert user_login.json()["user"]["must_change_pin"] is True
    user_cookie = user_login.cookies[COOKIE_NAME]

    # 3. User updates PIN
    change_resp = client.post(
        "/api/v1/auth/change-pin",
        json={"new_pin": "NewSecurePIN@777"},
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: user_cookie},
    )
    assert change_resp.status_code == 200

    # 4. Verify must_change_pin is now False
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
        cookies={COOKIE_NAME: user_cookie},
    )
    assert me_resp.json()["user"]["must_change_pin"] is False


# --- 9. Minimum 6 Character Rule (P0-AUTH-2) ---


def test_pin_minimum_length_enforcement() -> None:
    """Verify PINs shorter than 6 characters are rejected (P0-AUTH-2)."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"user_id": "admin", "pin": "12345"},  # 5 chars
        headers={"X-Device-Id": ADMIN_DEVICE_ID, "X-Device-Token": ADMIN_DEVICE_TOKEN},
    )
    # Rejected by validation schema (422)
    assert resp.status_code == 422
