import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ai_service.app.core.config import get_ai_settings
from ai_service.app.runtime import runtime_manager
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint

settings = get_ai_settings()
IST = timezone(timedelta(hours=5, minutes=30))


def verify_and_load_from_env_or_db() -> None:
    """At startup, load configured artifact bundle if AI_ARTIFACT_DIR is set and verify SHA-256."""
    art_dir = os.environ.get("AI_ARTIFACT_DIR", "").strip()
    expected_sha = os.environ.get("AI_MODEL_SHA256", "").strip() or None
    model_name = os.environ.get("AI_MODEL_NAME", "prakriti_ann").strip()
    if art_dir:
        try:
            runtime_manager.load_bundle(Path(art_dir), expected_sha256=expected_sha, model_name=model_name)
        except Exception as exc:
            runtime_manager.disable_model(model_name, reason=str(exc))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    verify_and_load_from_env_or_db()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="AyurSutra Hospital System - Isolated AI Service Shell",
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


def get_current_ist_timestamp() -> str:
    return datetime.now(IST).isoformat()


@app.middleware("http")
async def ai_request_id_middleware(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    response: Response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


class AIHealthResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: str
    request_id: str
    environment: str


class ModelListResponse(BaseModel):
    models: list[dict[str, Any]]
    status: str
    message: str


class PredictRequest(BaseModel):
    model_name: str
    inputs: dict[str, Any]


@app.get("/health", response_model=AIHealthResponse, tags=["health"])
async def get_health(request: Request) -> AIHealthResponse:
    request_id = getattr(request.state, "request_id", "unknown")
    return AIHealthResponse(
        status="healthy",
        service="ayursutra-ai-service",
        version=settings.VERSION,
        timestamp=get_current_ist_timestamp(),
        request_id=request_id,
        environment=settings.ENVIRONMENT,
    )


@app.get("/models", response_model=ModelListResponse, tags=["models"])
async def list_models() -> ModelListResponse:
    if not runtime_manager.bundles:
        return ModelListResponse(
            models=[],
            status="no_models_enabled",
            message="no model enabled",
        )
    items = [
        {
            "name": name,
            "version": b.meta.get("model_version", "unknown"),
            "status": b.status,
            "sha256": b.sha256_hash,
        }
        for name, b in runtime_manager.bundles.items()
    ]
    return ModelListResponse(models=items, status="models_loaded", message=f"{len(items)} model(s) loaded")


@app.post("/predict", tags=["inference"])
async def predict_endpoint(payload: PredictRequest) -> JSONResponse:
    if payload.model_name in runtime_manager.disabled_reasons:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "MODEL_DISABLED",
                "error": runtime_manager.disabled_reasons[payload.model_name],
            },
        )

    bundle = runtime_manager.bundles.get(payload.model_name)
    if not bundle:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "MODEL_NOT_LOADED",
                "error": "No model loaded. Models arrive in Phases 4 and 5.",
            },
        )

    try:
        result = bundle.predict(payload.inputs)
        return JSONResponse(status_code=status.HTTP_200_OK, content=result)
    except ValueError as exc:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"status": "INVALID_INPUT", "error": str(exc)},
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("ai_service.app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
