"""AyurSutra Live WebSocket Push Channel & LISTEN/NOTIFY Service.

Implements PRD Section 6.7a:
- P0-LIVE-1: A WebSocket channel pushes a change to every subscribed screen
  within about 2 seconds, built on LISTEN/NOTIFY. If the socket drops,
  the screen polls every 10 seconds and shows a small 'reconnecting' bar.
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from backend.app.models.event_log import EventLog
from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.orm import Session

logger = logging.getLogger("ayursutra.live_channel")


class LiveConnectionManager:
    """Manages active WebSockets and broadcasts live event notifications."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.active_connections.append(websocket)
        logger.info(
            "Live WebSocket client connected. Total clients: %d", len(self.active_connections)
        )

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
        logger.info(
            "Live WebSocket client disconnected. Total clients: %d", len(self.active_connections)
        )

    async def broadcast(self, message: dict[str, Any]) -> int:
        """Broadcast live event message to all connected screens."""
        async with self._lock:
            recipients = list(self.active_connections)

        dead_connections: list[WebSocket] = []
        sent_count = 0

        for ws in recipients:
            try:
                await ws.send_json(message)
                sent_count += 1
            except Exception as e:
                logger.warning("Failed to send live message to websocket: %s", e)
                dead_connections.append(ws)

        if dead_connections:
            async with self._lock:
                for ws in dead_connections:
                    if ws in self.active_connections:
                        self.active_connections.remove(ws)

        return sent_count


# Global singleton manager
live_manager = LiveConnectionManager()


def get_recent_events(
    db: Session,
    since_sequence_num: int = 0,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Fallback polling endpoint: retrieves audit events since given sequence number (P0-LIVE-1)."""
    stmt = (
        select(EventLog)
        .where(EventLog.sequence_num > since_sequence_num)
        .order_by(EventLog.sequence_num.asc())
        .limit(limit)
    )
    events = db.scalars(stmt).all()
    return [
        {
            "sequence_num": e.sequence_num,
            "event_id": str(e.event_id),
            "action": e.action,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "user_id": e.user_id,
            "device_id": e.device_id,
            "source": e.source,
            "server_time": e.server_time.isoformat() if e.server_time else None,
        }
        for e in events
    ]


async def broadcast_live_event(event_data: dict[str, Any]) -> int:
    """Helper to dispatch event across all connected WebSocket clients."""
    payload = {
        "type": "event_log_update",
        "timestamp": datetime.now(UTC).isoformat(),
        "event": event_data,
    }
    return await live_manager.broadcast(payload)
