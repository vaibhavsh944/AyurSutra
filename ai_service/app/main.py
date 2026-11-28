import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ai_service.app.core.config import get_ai_settings
from ai_service.app.runtime import runtime_manager, sha256_file
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.base import RequestResponseEndpoint

settings = get_ai_settings()
IST = timezone(timedelta(hours=5, minutes=30))


def _load_manifest_dir(sub_dir: Path) -> None:
    """Verify manifest.json SHA-256 hashes (model.pt + encoder.json) and register aliases."""
    manifest_path = sub_dir / "manifest.json"
    if not manifest_path.exists():
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        model_name = manifest.get("model_name", "prakriti_ann")
        model_version = manifest.get("model_version", sub_dir.name)
        expected_pt = manifest["files"]["model_pt"]["sha256"]
        expected_enc = manifest["files"]["encoder_json"]["sha256"]
        enc_path = sub_dir / "encoder.json"
        if not enc_path.exists():
            raise FileNotFoundError(f"Missing encoder.json in {sub_dir}")
        actual_enc = sha256_file(enc_path)
        if actual_enc.lower() != expected_enc.lower():
            raise ValueError(f"SHA-256 tamper mismatch on encoder.json for {model_version}")
        encoder = json.loads(enc_path.read_text(encoding="utf-8"))
        form_version = str(encoder.get("form_version", "")).strip()

        bundle = runtime_manager.load_bundle(
            sub_dir,
            expected_sha256=expected_pt,
            model_name=model_version,
        )
        aliases = [model_version, f"{model_name}:{model_version}"]
        if form_version:
            aliases.append(form_version)
        if model_name not in runtime_manager.bundles or "nimhans" in model_version.lower():
            aliases.append(model_name)
        for alias in aliases:
            runtime_manager.bundles[alias] = bundle
            runtime_manager.disabled_reasons.pop(alias, None)
    except Exception as exc:
        reason = str(exc)
        for key in {sub_dir.name, f"prakriti_ann:{sub_dir.name}"}:
            runtime_manager.disable_model(key, reason=reason)


def verify_and_load_from_env_or_db() -> None:
    """At startup, load configured artifact bundle(s) and verify SHA-256 integrity."""
    art_root = os.environ.get("AI_ARTIFACTS_ROOT", "").strip()
    if art_root:
        root_path = Path(art_root)
        if root_path.exists() and root_path.is_dir():
            for child in sorted(root_path.iterdir()):
                if child.is_dir() and (child / "manifest.json").exists():
                    _load_manifest_dir(child)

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
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for alias, b in runtime_manager.bundles.items():
        key = (str(b.meta.get("model_name", "prakriti_ann")), str(b.meta.get("model_version", "unknown")))
        if key not in grouped:
            grouped[key] = {
                "name": key[0],
                "version": key[1],
                "form_version": b.encoder.get("form_version"),
                "aliases": [alias],
                "status": b.status,
                "sha256": b.sha256_hash,
            }
        elif alias not in grouped[key]["aliases"]:
            grouped[key]["aliases"].append(alias)
    items = list(grouped.values())
    return ModelListResponse(models=items, status="models_loaded", message=f"{len(items)} model(s) loaded")


class KillSwitchSyncRequest(BaseModel):
    model_name: str
    disabled: bool
    reason: str = "MODEL_DISABLED by administrator kill switch"


@app.post("/admin/kill-switch", tags=["governance"])
async def admin_kill_switch_sync(payload: KillSwitchSyncRequest) -> dict[str, Any]:
    """Synchronize Model 1 runtime kill-switch state within 1 request."""
    target = payload.model_name.strip()
    if payload.disabled:
        matching_bundle = runtime_manager.bundles.get(target)
        aliases_to_disable = {target}
        if matching_bundle is not None:
            for k, b in list(runtime_manager.bundles.items()):
                if b is matching_bundle:
                    aliases_to_disable.add(k)
        for k in aliases_to_disable:
            runtime_manager.disable_model(k, reason=payload.reason)
        return {"status": "MODEL_DISABLED", "disabled_keys": sorted(aliases_to_disable)}

    runtime_manager.disabled_reasons.clear()
    verify_and_load_from_env_or_db()
    return {"status": "RESTORED", "loaded_keys": sorted(runtime_manager.bundles.keys())}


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
