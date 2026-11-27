from datetime import datetime, timedelta, timezone

from backend.app.core.config import get_settings
from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(tags=["health"])

IST = timezone(timedelta(hours=5, minutes=30))


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: str
    request_id: str
    environment: str


def get_current_ist_timestamp() -> str:
    return datetime.now(IST).isoformat()


@router.get("/health", response_model=HealthResponse)
async def get_health(request: Request) -> HealthResponse:
    settings = get_settings()
    request_id = getattr(request.state, "request_id", "unknown")
    return HealthResponse(
        status="healthy",
        service="ayursutra-backend",
        version=settings.VERSION,
        timestamp=get_current_ist_timestamp(),
        request_id=request_id,
        environment=settings.ENVIRONMENT,
    )
