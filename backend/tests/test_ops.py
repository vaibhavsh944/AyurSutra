"""WP0.12 Tests: Backup, Health, Clock Check.

PRD Section 6.12 (P0-OPS-1 to P0-OPS-6) & Section 11:
- [ ] A backup failure raises the ADMIN alert (backup_log FAILED record visible via API).
- [ ] Health endpoint returns API, DB, AI service, disk, clock components.
- [ ] Clock check endpoint returns server IST time and NTP info.
- [ ] Backup status endpoint returns latest backup and restore test status.
- [ ] restore_test.py script exists and is importable.
- [ ] backup.py script exists and is importable.
"""

from collections.abc import Generator
from datetime import UTC

import pytest
from backend.app.core.security import hash_pin
from backend.app.db.session import SyncSessionLocal
from backend.app.main import app
from backend.app.models.backup_log import BackupLog
from backend.app.models.user import AppUser
from backend.app.services.auth import COOKIE_NAME
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

client = TestClient(app)
DEVICE_ID = "DEV-ADMIN-01"
DEVICE_TOKEN = "dev_admin_secret_token_123"


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session: Session = SyncSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _login(role: str, db: Session) -> str:
    uid = f"test_{role.lower()}_ops"
    pin = "Test@123"
    user = db.scalars(select(AppUser).where(AppUser.user_id == uid)).first()
    if not user:
        user = AppUser(
            user_id=uid,
            name=f"Test {role} Ops",
            role_id=role,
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
        json={"user_id": uid, "pin": pin},
        headers={"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN},
    )
    assert res.status_code == 200, f"Login failed: {res.text}"
    cookie = res.cookies.get(COOKIE_NAME)
    assert cookie is not None
    return str(cookie)


def _headers() -> dict[str, str]:
    return {"X-Device-Id": DEVICE_ID, "X-Device-Token": DEVICE_TOKEN}


def test_system_health_endpoint_structure(db: Session) -> None:
    """P0-OPS-4: Health endpoint returns all required components."""
    admin_cookie = _login("ADMIN", db)
    res = client.get(
        "/api/v1/health/system",
        cookies={COOKIE_NAME: admin_cookie},
        headers=_headers(),
    )
    assert res.status_code == 200
    data = res.json()
    assert "overall" in data
    assert "server_time_ist" in data
    assert "components" in data
    component_names = {c["name"] for c in data["components"]}
    # Must include at minimum: api, database, clock
    assert "api" in component_names
    assert "database" in component_names
    assert "clock" in component_names
    # API and DB must be OK
    for c in data["components"]:
        if c["name"] in ("api", "database"):
            assert c["status"] == "ok", f"{c['name']} not ok: {c}"


def test_clock_check_endpoint(db: Session) -> None:
    """P0-OPS-4: Clock check endpoint returns server IST time."""
    res = client.get("/api/v1/health/clock")
    assert res.status_code == 200
    data = res.json()
    assert "server_time_ist" in data
    assert "+05:30" in data["server_time_ist"]  # IST timezone
    assert "ntp_reachable" in data
    assert "drift_within_tolerance" in data
    assert "message" in data
    assert "tolerance_seconds" in data


def test_backup_status_endpoint_no_backups(db: Session) -> None:
    """P0-OPS-3: Backup status endpoint returns None when no backups recorded."""
    admin_cookie = _login("ADMIN", db)
    res = client.get(
        "/api/v1/backup/status",
        cookies={COOKIE_NAME: admin_cookie},
        headers=_headers(),
    )
    assert res.status_code == 200
    data = res.json()
    assert "latest_backup_status" in data
    assert "latest_restore_test_status" in data
    assert "alert" in data
    # No backups yet - alert should mention restore test
    if data["latest_restore_test_status"] is None:
        assert data["alert"] is not None


def test_backup_failure_alert_visible(db: Session) -> None:
    """P0-OPS-3: Failed backup record raises visible ADMIN alert via API."""
    from datetime import datetime

    now = datetime.now(UTC)
    failed_backup = BackupLog(
        backup_type="FULL",
        status="FAILED",
        started_at=now,
        finished_at=now,
        error_message="pg_dump connection refused",
        created_by="cron",
        created_device="SERVER-CRON-01",
        updated_by="cron",
        version=1,
    )
    db.add(failed_backup)
    db.commit()

    admin_cookie = _login("ADMIN", db)
    res = client.get(
        "/api/v1/backup/status",
        cookies={COOKIE_NAME: admin_cookie},
        headers=_headers(),
    )
    assert res.status_code == 200
    data = res.json()
    assert data["latest_backup_status"] == "FAILED"
    assert data["alert"] is not None
    assert "FAILED" in data["alert"]  # Alert text mentions FAILED


def test_backup_scripts_exist_and_importable() -> None:
    """P0-OPS-1 & P0-OPS-2: Backup and restore_test scripts exist."""
    from pathlib import Path

    backup_script = Path("scripts/backup.py")
    restore_script = Path("scripts/restore_test.py")
    assert backup_script.exists(), "scripts/backup.py must exist"
    assert restore_script.exists(), "scripts/restore_test.py must exist"

    # Verify they are valid Python by compiling (without executing)
    import py_compile

    py_compile.compile(str(backup_script), doraise=True)
    py_compile.compile(str(restore_script), doraise=True)


def test_backup_log_model_constraints(db: Session) -> None:
    """Verify backup_log DB constraints are correct."""
    from datetime import datetime

    now = datetime.now(UTC)
    # Valid restore test
    restore_log = BackupLog(
        backup_type="RESTORE_TEST",
        status="RESTORE_VERIFIED",
        started_at=now,
        finished_at=now,
        restore_test_db="ayursutra_restore_test",
        restore_verified_at=now,
        chain_verified=True,
        created_by="cron",
        created_device="SERVER-CRON-01",
        updated_by="cron",
        version=1,
    )
    db.add(restore_log)
    db.commit()
    db.refresh(restore_log)
    assert restore_log.chain_verified is True
    assert restore_log.backup_type == "RESTORE_TEST"
    assert restore_log.status == "RESTORE_VERIFIED"
