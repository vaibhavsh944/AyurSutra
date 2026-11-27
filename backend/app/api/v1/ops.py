"""Extended System Health API Endpoint.

Implements PRD Section 6.12 (P0-OPS-4):
- GET /api/v1/health/system: API, database, AI service, disk space, and clock drift.
- GET /api/v1/health/clock: Server time vs NTP (falls back to local when internet down).
- GET /api/v1/backup/status: Latest backup status and restore test record.
"""

import os
import shutil
import socket
from datetime import UTC, datetime, timedelta, timezone

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.backup_log import BackupLog
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/health", tags=["Health & Operations"])
backup_router = APIRouter(prefix="/backup", tags=["Health & Operations"])

IST = timezone(timedelta(hours=5, minutes=30))
UTC = UTC


class ComponentStatus(BaseModel):
    name: str
    status: str  # "ok", "degraded", "down"
    detail: str | None = None


class SystemHealthResponse(BaseModel):
    overall: str
    server_time_ist: str
    components: list[ComponentStatus]


class ClockCheckResponse(BaseModel):
    server_time_ist: str
    ntp_reachable: bool
    clock_drift_seconds: float | None
    drift_within_tolerance: bool
    tolerance_seconds: int = 30
    message: str


class BackupStatusResponse(BaseModel):
    latest_backup_status: str | None
    latest_backup_at: str | None
    latest_restore_test_status: str | None
    latest_restore_tested_at: str | None
    alert: str | None


def _check_database(db: Session) -> ComponentStatus:
    try:
        db.execute(text("SELECT 1"))
        return ComponentStatus(name="database", status="ok", detail="PostgreSQL responding")
    except Exception as e:
        return ComponentStatus(name="database", status="down", detail=str(e))


def _check_ai_service() -> ComponentStatus:
    ai_url = os.getenv("AI_SERVICE_URL", "http://127.0.0.1:8100")
    try:
        import httpx

        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{ai_url}/health")
            if r.status_code == 200:
                return ComponentStatus(name="ai_service", status="ok", detail=f"healthy @ {ai_url}")
            return ComponentStatus(
                name="ai_service", status="degraded", detail=f"HTTP {r.status_code}"
            )
    except Exception as e:
        return ComponentStatus(name="ai_service", status="degraded", detail=f"unreachable: {e}")


def _check_disk() -> ComponentStatus:
    try:
        usage = shutil.disk_usage("/")
        pct_used = usage.used / usage.total * 100
        free_gb = usage.free / (1024**3)
        status = "ok" if pct_used < 85 else ("degraded" if pct_used < 95 else "down")
        return ComponentStatus(
            name="disk",
            status=status,
            detail=f"{pct_used:.1f}% used, {free_gb:.1f} GB free",
        )
    except Exception as e:
        return ComponentStatus(name="disk", status="degraded", detail=str(e))


def _check_clock_drift() -> tuple[float | None, bool]:
    """Try to reach an NTP server and compute drift. Falls back gracefully."""
    try:
        # Use a simple SNTP query (port 123)
        NTP_SERVER = os.getenv("NTP_SERVER", "pool.ntp.org")
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.settimeout(2.0)
        # SNTP request packet (48 bytes, LI=0, VN=3, Mode=3)
        data = b"\x1b" + 47 * b"\x00"
        client.sendto(data, (NTP_SERVER, 123))
        data, _ = client.recvfrom(1024)
        client.close()
        # Extract transmit timestamp (bytes 40-47)
        import struct

        t = struct.unpack("!12I", data)[10]
        ntp_time = t - 2208988800  # NTP epoch offset from UNIX epoch
        server_time = datetime.now(UTC).timestamp()
        drift = abs(server_time - ntp_time)
        return drift, drift < 30.0  # 30 second tolerance
    except Exception:
        return None, True  # Can't reach NTP — not an error in LAN-first system


@router.get("/system", response_model=SystemHealthResponse)
def system_health(
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("ops:view_health")),
    db: Session = Depends(get_sync_db),
) -> SystemHealthResponse:
    """Full system health check: API, DB, AI service, disk, clock (P0-OPS-4)."""
    components = [
        ComponentStatus(name="api", status="ok", detail="FastAPI responding"),
        _check_database(db),
        _check_ai_service(),
        _check_disk(),
    ]

    drift, within_tol = _check_clock_drift()
    clock_status = "ok" if within_tol else "degraded"
    components.append(
        ComponentStatus(
            name="clock",
            status=clock_status,
            detail=f"drift={drift:.1f}s"
            if drift is not None
            else "NTP unreachable (LAN fallback OK)",
        )
    )

    all_ok = all(c.status == "ok" for c in components)
    any_down = any(c.status == "down" for c in components)
    overall = "healthy" if all_ok else ("degraded" if not any_down else "unhealthy")

    return SystemHealthResponse(
        overall=overall,
        server_time_ist=datetime.now(IST).isoformat(),
        components=components,
    )


@router.get("/clock", response_model=ClockCheckResponse)
def clock_check() -> ClockCheckResponse:
    """Morning clock check: server time vs NTP. Falls back gracefully when internet down (P0-OPS-4)."""
    drift, within_tol = _check_clock_drift()
    ntp_reachable = drift is not None

    if not ntp_reachable:
        message = "NTP unreachable. Using local system clock. Acceptable in LAN-only mode."
    elif within_tol:
        message = f"Clock in sync. Drift: {drift:.2f}s"
    else:
        message = (
            f"WARNING: Clock drift {drift:.2f}s exceeds 30s tolerance. Check NTP configuration."
        )

    return ClockCheckResponse(
        server_time_ist=datetime.now(IST).isoformat(),
        ntp_reachable=ntp_reachable,
        clock_drift_seconds=drift,
        drift_within_tolerance=within_tol,
        tolerance_seconds=30,
        message=message,
    )


@backup_router.get("/status", response_model=BackupStatusResponse)
def backup_status(
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("ops:view_backup_status")
    ),
    db: Session = Depends(get_sync_db),
) -> BackupStatusResponse:
    """Latest backup and restore test status (P0-OPS-3)."""
    latest_backup = db.scalars(
        select(BackupLog)
        .where(BackupLog.backup_type == "FULL")
        .order_by(BackupLog.started_at.desc())
    ).first()

    latest_restore = db.scalars(
        select(BackupLog)
        .where(BackupLog.backup_type == "RESTORE_TEST")
        .order_by(BackupLog.started_at.desc())
    ).first()

    alert = None
    if latest_backup and latest_backup.status == "FAILED":
        alert = "ALERT: Latest backup FAILED. Check backup_log for details. ADMIN notified."
    elif latest_restore and latest_restore.status == "RESTORE_FAILED":
        alert = "ALERT: Latest restore test FAILED. Backup integrity unverified."
    elif latest_restore is None:
        alert = "INFO: No restore test has been performed yet. Run scripts/restore_test.py."

    return BackupStatusResponse(
        latest_backup_status=latest_backup.status if latest_backup else None,
        latest_backup_at=latest_backup.started_at.isoformat() if latest_backup else None,
        latest_restore_test_status=latest_restore.status if latest_restore else None,
        latest_restore_tested_at=latest_restore.started_at.isoformat() if latest_restore else None,
        alert=alert,
    )
