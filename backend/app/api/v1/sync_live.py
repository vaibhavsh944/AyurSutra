"""AyurSutra Live Push Channel and Tablet Offline Queue Sync Endpoints.

Implements PRD Section 6.7a:
- P0-LIVE-1: Live WebSocket channel & fallback polling (every 10s)
- P0-LIVE-2: Tablet offline queue processing (idempotency, device time vs server time)
- P0-LIVE-3: Not synced counter & per-device queues
- P0-LIVE-4: Conflict list on version mismatch
- P0-LIVE-5: Offline device alerts (>5 minutes)
"""

import uuid
from typing import Any

from backend.app.api.deps import get_sync_db, require_permission
from backend.app.models.device import Device
from backend.app.models.login_session import LoginSession
from backend.app.models.user import AppUser
from backend.app.services.live_channel import get_recent_events, live_manager
from backend.app.services.sync_service import (
    get_device_queues,
    get_offline_devices_alert,
    get_pending_conflicts,
    process_offline_queue,
    resolve_conflict,
)
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/sync", tags=["Live Updates & Offline Sync"])
live_router = APIRouter(prefix="/live", tags=["Live Updates & Offline Sync"])


# --- Schemas ---


class QueueItem(BaseModel):
    idempotency_key: str = Field(
        ..., description="Unique UUID idempotency key generated on tablet tap"
    )
    device_time: str = Field(..., description="ISO 8601 timestamp captured on tablet hardware")
    action_type: str = Field(
        "tap_action", description="Action performed: status_update, therapy_tap, etc."
    )
    entity_type: str = Field("business_record", description="Target entity type")
    entity_id: str = Field(..., description="Target entity identifier")
    expected_version: int = Field(1, description="Expected entity version on tablet before tap")
    payload: dict[str, Any] = Field(default_factory=dict, description="Action payload")


class QueueSyncRequest(BaseModel):
    items: list[QueueItem] = Field(..., description="Ordered list of taps made while offline")


class ConflictResolutionRequest(BaseModel):
    action: str = Field(..., description="Resolution: RESOLVED or DISCARDED")
    notes: str | None = Field(None, description="Resolution rationale")


# --- Offline Queue Ingestion (P0-LIVE-2, P0-LIVE-4) ---


@router.post("/queue", summary="Process offline queued taps from tablet")
def ingest_offline_queue(
    body: QueueSyncRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("sync:queue")),
) -> dict[str, Any]:
    """Ingest ordered offline queue taps from a tablet.

    Guarantees:
    - Saves server time, keeps device time (P0-LIVE-2)
    - Ignores duplicates by idempotency key (P0-LIVE-2)
    - Records source as offline-synced (P0-LIVE-2)
    - Version mismatch routes to conflict list (P0-LIVE-4)
    """
    user, device, _ = auth
    raw_items = [item.model_dump() for item in body.items]
    try:
        return process_offline_queue(
            db=db,
            device_id=device.id,
            user_id=user.user_id,
            items=raw_items,
        )
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err


# --- Conflict Management (P0-LIVE-4) ---


@router.get("/conflicts", summary="List pending sync conflicts")
def list_conflicts(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("sync:view_conflicts")),
) -> list[dict[str, Any]]:
    """Inspect unresolved version mismatch conflicts (SUPERVISOR, ADMIN)."""
    return get_pending_conflicts(db)


@router.post("/conflicts/{conflict_id}/resolve", summary="Resolve a sync conflict")
def handle_resolve_conflict(
    conflict_id: uuid.UUID,
    body: ConflictResolutionRequest,
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(
        require_permission("sync:resolve_conflict")
    ),
) -> dict[str, Any]:
    """Mark a conflict as RESOLVED or DISCARDED with notes."""
    user, _, _ = auth
    try:
        return resolve_conflict(
            db=db,
            conflict_id=conflict_id,
            user_id=user.user_id,
            action=body.action,
            notes=body.notes,
        )
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(err),
        ) from err


# --- Device Sync Tracking & Alerts (P0-LIVE-3, P0-LIVE-5) ---


@router.get("/device-queues", summary="Get queue counts per device")
def list_device_queues(
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("sync:view_conflicts")),
) -> list[dict[str, Any]]:
    """Report offline queue counters across all devices (P0-LIVE-3)."""
    return get_device_queues(db)


@router.get("/offline-alerts", summary="List devices offline > 5 minutes")
def list_offline_alerts(
    threshold_minutes: int = Query(5, description="Minutes threshold for offline alert"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("sync:view_conflicts")),
) -> list[dict[str, Any]]:
    """Alert supervisor/admin when any device has been offline > 5 minutes (P0-LIVE-5)."""
    return get_offline_devices_alert(db, threshold_minutes=threshold_minutes)


# --- Live Fallback Polling (P0-LIVE-1) ---


@live_router.get("/poll", summary="Fallback poll for live events")
def poll_live_events(
    since_sequence: int = Query(0, description="Last sequence number received by screen"),
    limit: int = Query(50, description="Maximum events to return"),
    db: Session = Depends(get_sync_db),
    auth: tuple[AppUser, Device, LoginSession] = Depends(require_permission("live:subscribe")),
) -> list[dict[str, Any]]:
    """Poll for recent events when WebSocket is disconnected (every 10s fallback, P0-LIVE-1)."""
    return get_recent_events(db, since_sequence_num=since_sequence, limit=limit)


# --- Live WebSocket Push Channel (P0-LIVE-1) ---


@live_router.websocket("/ws")
async def websocket_live_channel(websocket: WebSocket) -> None:
    """Live WebSocket channel for real-time change notifications (< 2s push)."""
    await live_manager.connect(websocket)
    try:
        while True:
            # Receive heartbeat ping from client or wait
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        await live_manager.disconnect(websocket)
    except Exception:
        await live_manager.disconnect(websocket)
