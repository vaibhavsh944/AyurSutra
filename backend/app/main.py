from contextlib import asynccontextmanager
import asyncio
import os
import secrets
import uuid

from backend.app.api.v1.admin import router as admin_v1_router
from backend.app.api.v1.ai import router as ai_v1_router
from backend.app.api.v1.ai_governance import router as ai_governance_v1_router
from backend.app.api.v1.auth import router as auth_v1_router
from backend.app.api.v1.backentry import router as backentry_v1_router
from backend.app.api.v1.clinical import consultations_router as consultations_v1_router
from backend.app.api.v1.clinical import router as clinical_v1_router
from backend.app.api.v1.clinical_depth import router as clinical_depth_v1_router
from backend.app.api.v1.depth_scheduling import router as depth_scheduling_v1_router
from backend.app.api.v1.diet import router as diet_v1_router
from backend.app.api.v1.floor import router as floor_v1_router
from backend.app.api.v1.followup import router as followup_v1_router
from backend.app.api.v1.health import get_health
from backend.app.api.v1.health import router as health_v1_router
from backend.app.api.v1.identifiers import router as id_v1_router
from backend.app.api.v1.ipd import router as ipd_v1_router
from backend.app.api.v1.ops import backup_router as backup_v1_router
from backend.app.api.v1.ops import router as ops_v1_router
from backend.app.api.v1.patient_admin import router as patient_admin_v1_router
from backend.app.api.v1.patient_app import router as patient_app_v1_router
from backend.app.api.v1.reception import display_router as display_v1_router
from backend.app.api.v1.reception import router as reception_v1_router
from backend.app.api.v1.print import router as print_v1_router
from backend.app.api.v1.reference_data import router as reference_v1_router
from backend.app.api.v1.registration import router as registration_v1_router
from backend.app.api.v1.reports import router as reports_v1_router
from backend.app.api.v1.scheduling import router as scheduling_v1_router
from backend.app.api.v1.sync_live import live_router as live_v1_router
from backend.app.api.v1.sync_live import router as sync_v1_router
from backend.app.core.config import get_settings
from backend.app.db.session import SyncSessionLocal
from backend.app.models.user import AppUser
from backend.app.services.demo_service import ProductionReadinessGuard, get_app_mode
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from starlette.middleware.base import RequestResponseEndpoint

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup & shutdown events including Production Guard (PRD Section 4 & 5)."""
    session = SyncSessionLocal()
    try:
        # Check active ADMIN accounts for bootstrap setup
        admin_count = session.scalars(
            select(func.count(AppUser.id)).where(AppUser.role_id == "ADMIN", AppUser.active.is_(True))
        ).one()
        if admin_count == 0:
            setup_token = secrets.token_urlsafe(32)
            app.state.bootstrap_setup_token = setup_token
            print(f"[BOOTSTRAP WIZARD REQUIRED] Zero active ADMIN accounts found.")
            print(f"[BOOTSTRAP WIZARD TOKEN] Single-use setup token: {setup_token}")
        else:
            app.state.bootstrap_setup_token = None

        # Check App Mode & Production Boot Guard (PRD Section 4)
        app_mode = os.environ.get("APP_MODE") or get_app_mode(session)
        if app_mode.upper() == "PRODUCTION":
            guard_result = ProductionReadinessGuard.verify_or_abort(session)
            if not guard_result["is_ready"]:
                app.state.remediation_mode = True
                app.state.remediation_blockers = guard_result["blockers"]
                print(f"[PRODUCTION GUARD BLOCKED] {len(guard_result['blockers'])} blocker(s). Entering remediation mode.")
            else:
                app.state.remediation_mode = False
                app.state.remediation_blockers = []
        else:
            app.state.remediation_mode = False
            app.state.remediation_blockers = []
    finally:
        session.close()

    stop_event = asyncio.Event()
    sweep_task: asyncio.Task | None = None

    async def _floor_lifecycle_worker():
        from backend.app.services.floor_service import evaluate_floor_lifecycle_notifications

        while not stop_event.is_set():
            try:
                await asyncio.sleep(30)
                if stop_event.is_set():
                    break
                with SyncSessionLocal() as sw_db:
                    evaluate_floor_lifecycle_notifications(sw_db)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                print(f"[FLOOR SWEEP WARN] {exc}")

    if not os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("VERCEL"):
        sweep_task = asyncio.create_task(_floor_lifecycle_worker())
        from backend.app.services.assistant_service import prewarm_ai_rag_models

        asyncio.create_task(asyncio.to_thread(prewarm_ai_rag_models))

    try:
        yield
    finally:
        stop_event.set()
        if sweep_task is not None:
            sweep_task.cancel()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="AyurSutra Hospital System - Production Upgrade v2",
    openapi_url="/api/v1/openapi.json",
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_and_audit_middleware(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id

    # Production remediation guard check (PRD Section 4.2)
    if getattr(request.app.state, "remediation_mode", False):
        path = request.url.path
        allowed_prefixes = (
            "/health",
            "/api/v1/health",
            "/api/v1/admin/remediation",
            "/api/v1/admin/demo",
            "/api/v1/admin/system",
            "/api/v1/admin/settings",
            "/api/v1/admin/users",
            "/api/v1/admin/bootstrap",
            "/api/v1/auth",
            "/api/v1/docs",
            "/api/v1/openapi.json",
        )
        if not any(path.startswith(prefix) for prefix in allowed_prefixes):
            return JSONResponse(
                status_code=503,
                content={
                    "code": "PRODUCTION_READINESS_BLOCKED",
                    "message": "AyurSutra Production Guard has blocked clinical operations due to active configuration blockers. Resolve them in Administrator Remediation Console.",
                    "blockers": getattr(request.app.state, "remediation_blockers", []),
                },
                headers={"X-Request-ID": request_id},
            )

    try:
        response: Response = await call_next(request)
    except HTTPException as e:
        raise e
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_SERVER_ERROR",
                "message_key": "error.internal_server_error",
                "field": None,
                "request_id": request_id,
            },
            headers={"X-Request-ID": request_id},
        )

    response.headers["X-Request-ID"] = request_id
    return response


# Direct /health for container health checks
app.add_api_route("/health", get_health, methods=["GET"], tags=["health"])

# Versioned API: /api/v1
app.include_router(health_v1_router, prefix="/api/v1")
app.include_router(auth_v1_router, prefix="/api/v1")
app.include_router(admin_v1_router, prefix="/api/v1")
app.include_router(clinical_v1_router, prefix="/api/v1")
app.include_router(consultations_v1_router, prefix="/api/v1")
app.include_router(clinical_depth_v1_router, prefix="/api/v1")
app.include_router(scheduling_v1_router, prefix="/api/v1")
app.include_router(depth_scheduling_v1_router, prefix="/api/v1")
app.include_router(floor_v1_router, prefix="/api/v1")
app.include_router(id_v1_router, prefix="/api/v1")
app.include_router(reference_v1_router, prefix="/api/v1")
app.include_router(registration_v1_router, prefix="/api/v1")
app.include_router(patient_admin_v1_router, prefix="/api/v1")
app.include_router(backentry_v1_router, prefix="/api/v1")
app.include_router(reports_v1_router, prefix="/api/v1")
app.include_router(patient_app_v1_router, prefix="/api/v1")
app.include_router(reception_v1_router, prefix="/api/v1")
app.include_router(display_v1_router, prefix="/api/v1")
app.include_router(sync_v1_router, prefix="/api/v1")
app.include_router(live_v1_router, prefix="/api/v1")
app.include_router(print_v1_router, prefix="/api/v1")
app.include_router(ai_v1_router, prefix="/api/v1")
app.include_router(ai_governance_v1_router, prefix="/api/v1")
app.include_router(ops_v1_router, prefix="/api/v1")
app.include_router(backup_v1_router, prefix="/api/v1")
app.include_router(diet_v1_router, prefix="/api/v1")
app.include_router(ipd_v1_router, prefix="/api/v1")
app.include_router(followup_v1_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
