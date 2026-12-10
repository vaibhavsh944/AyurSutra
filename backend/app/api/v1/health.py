from datetime import datetime, timedelta, timezone

from backend.app.api.deps import get_sync_db
from backend.app.core.config import get_settings
from backend.app.services.demo_service import get_app_mode
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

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


@router.get("/health/mode")
def get_system_mode(db: Session = Depends(get_sync_db)) -> dict[str, object]:
    """Return server operational mode without exposing user credentials."""
    settings = get_settings()
    mode = get_app_mode(db)
    is_demo_env = mode.upper() == "DEMO" and settings.ENVIRONMENT != "production"
    return {
        "app_mode": mode,
        "environment": settings.ENVIRONMENT,
        "quick_login_allowed": is_demo_env,
    }
