import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ai_service.app.core.config import get_ai_settings
from ai_service.app.rag_runtime import rag_runtime_manager
from ai_service.app.runtime import runtime_manager, sha256_file
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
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
                if not child.is_dir() or not (child / "manifest.json").exists():
                    continue
                if "rag" in child.name.lower():
                    try:
                        rag_runtime_manager.load_dir(child)
                    except Exception as exc:
                        rag_runtime_manager.disable(reason=str(exc))
                    continue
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
    if rag_runtime_manager.bundle is not None:
        rb = rag_runtime_manager.bundle
        items.append(
            {
                "name": "ayur_rag_scratch",
                "version": rb.model_version,
                "form_version": "VECTOR_1024",
                "aliases": ["kle_rag_assistant", "kle_patient_faq_assistant", "ayur_rag_scratch"],
                "status": "ACTIVE",
                "zero_pretrained_weights": True,
                "sha256": rb.manifest["files"]["bi_encoder_pt"]["sha256"],
            }
        )
    if not items:
        return ModelListResponse(
            models=[],
            status="no_models_enabled",
            message="no model enabled",
        )
    return ModelListResponse(models=items, status="models_loaded", message=f"{len(items)} model(s) loaded")


class KillSwitchSyncRequest(BaseModel):
    model_name: str
    disabled: bool
    reason: str = "MODEL_DISABLED by administrator kill switch"


@app.post("/admin/kill-switch", tags=["governance"])
async def admin_kill_switch_sync(payload: KillSwitchSyncRequest) -> dict[str, Any]:
    """Synchronize Model 1 and Model 2 runtime kill-switch state within 1 request."""
    target = payload.model_name.strip()
    is_rag_target = any(k in target.lower() for k in ("rag", "assistant", "faq"))
    if is_rag_target:
        if payload.disabled:
            rag_runtime_manager.disable(reason=payload.reason)
            return {"status": "MODEL_DISABLED", "disabled_keys": [target, "ayur_rag_scratch"]}
        rag_runtime_manager.disabled_reason = None
        verify_and_load_from_env_or_db()
        return {"status": "RESTORED", "loaded_keys": ["ayur_rag_scratch"] if rag_runtime_manager.bundle else []}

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


class RagEmbedRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=64)


class RagIntentRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=600)


class RagRerankRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=600)
    candidate_docs: list[dict[str, Any]] = Field(default_factory=list)


class RagGenerateRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=600)
    language: str = "en"
    candidate_docs: list[dict[str, Any]] = Field(default_factory=list)
    patient_mode: bool = True
    use_generator: bool = True


def _require_rag_bundle():
    if rag_runtime_manager.disabled_reason:
        return None, JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "MODEL_DISABLED", "error": rag_runtime_manager.disabled_reason},
        )
    if rag_runtime_manager.bundle is None:
        return None, JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "MODEL_NOT_LOADED", "error": "From-scratch RAG artifact bundle is not loaded."},
        )
    return rag_runtime_manager.bundle, None


@app.post("/rag/embed", tags=["rag"])
async def rag_embed_endpoint(payload: RagEmbedRequest) -> JSONResponse:
    bundle, err = _require_rag_bundle()
    if err is not None:
        return err
    vecs = bundle.embed_texts(payload.texts)
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"embeddings": vecs, "dim": 1024, "model_version": bundle.model_version},
    )


@app.post("/rag/intent", tags=["rag"])
async def rag_intent_endpoint(payload: RagIntentRequest) -> JSONResponse:
    bundle, err = _require_rag_bundle()
    if err is not None:
        return err
    res = bundle.classify_intent(payload.query)
    res["model_version"] = bundle.model_version
    return JSONResponse(status_code=status.HTTP_200_OK, content=res)


@app.post("/rag/rerank", tags=["rag"])
async def rag_rerank_endpoint(payload: RagRerankRequest) -> JSONResponse:
    bundle, err = _require_rag_bundle()
    if err is not None:
        return err
    scores = bundle.rerank_chunks(query=payload.query, candidate_docs=payload.candidate_docs)
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"scores": scores, "model_version": bundle.model_version},
    )


@app.post("/rag/generate", tags=["rag"])
async def rag_generate_endpoint(payload: RagGenerateRequest) -> JSONResponse:
    bundle, err = _require_rag_bundle()
    if err is not None:
        return err
    res = bundle.rank_and_generate(
        query=payload.query,
        candidate_docs=payload.candidate_docs,
        patient_mode=payload.patient_mode,
        use_generator=payload.use_generator,
    )
    res["model_version"] = bundle.model_version
    return JSONResponse(status_code=status.HTTP_200_OK, content=res)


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
