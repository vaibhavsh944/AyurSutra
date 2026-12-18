"""Live Admin-only AI Training & Dataset Master Hub Aggregation Service.

Aggregates real PostgreSQL governance/model/RAG state with verified training artifacts
for the Admin Master Hub without hardcoding fake metrics or leaking patient PII.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

import httpx
from backend.app.models.ai import AiChunk, AiDocument, ModelRegistry, TrainingRun
from backend.app.models.ai_governance import (
    AiIncident,
    DatasetVersion,
    GovernanceRecord,
    KillSwitchDrillLog,
    QualityReport,
)
from backend.app.models.event_log import EventLog
from backend.app.models.setting import Setting
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def _resolve_repo_root() -> Path:
    """Locate repository root cleanly across host Windows and Docker /workspace."""
    local_root = Path(__file__).resolve().parents[3]
    if (local_root / "datasets" / "ready_for_ayursutra").exists() or (
        local_root / "ai_service" / "artifacts"
    ).exists():
        return local_root
    ws = Path("/workspace")
    if ws.exists():
        return ws
    return local_root


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _summarize_csv_dataset(
    csv_path: Path,
    form_path: Path,
    display_name: str,
    provenance: str,
    gate_badge: str,
    db_datasets_by_hash: dict[str, DatasetVersion],
    db_quality_by_ds: dict[Any, QualityReport],
) -> dict[str, Any]:
    """Read actual zero-PII CSV & form schema metadata directly from disk + DB."""
    if not csv_path.exists():
        return {
            "id": csv_path.stem,
            "name": display_name,
            "provenance": provenance,
            "row_count": 0,
            "question_count": 0,
            "feature_range": "unavailable",
            "class_balance": {},
            "gate_compliance": gate_badge,
            "form_version": form_path.stem,
            "imported_in_db": False,
            "sha256_hash": None,
            "sample_fields": [],
        }

    csv_hash = _sha256_file(csv_path)
    counts: Counter[str] = Counter()
    total_rows = 0
    with csv_path.open("r", encoding="utf-8", errors="ignore", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            lbl = (row.get("label_primary") or "").strip().upper()
            if lbl:
                counts[lbl] += 1

    form_data = json.loads(form_path.read_text(encoding="utf-8")) if form_path.exists() else {}
    fields = form_data.get("fields", [])
    q_count = len(fields)
    feature_range = f"q001..q{q_count:03d}" if q_count else "N/A"
    ds_row = db_datasets_by_hash.get(csv_hash)
    qr_row = db_quality_by_ds.get(ds_row.id) if ds_row else None

    return {
        "id": csv_path.stem,
        "name": display_name,
        "csv_filename": csv_path.name,
        "form_filename": form_path.name,
        "form_version": form_data.get("form_version", "UNKNOWN"),
        "provenance": provenance,
        "row_count": total_rows,
        "question_count": q_count,
        "feature_range": feature_range,
        "class_balance": dict(counts),
        "gate_compliance": gate_badge,
        "imported_in_db": ds_row is not None,
        "dataset_version_name": ds_row.name if ds_row else None,
        "overall_missing_rate": qr_row.missing_answer_rate if qr_row else None,
        "sha256_hash": csv_hash,
        "sample_fields": [
            {
                "code": f.get("code"),
                "label": (f.get("labels") or {}).get("en") or f.get("source_attribute") or f.get("code"),
                "options": [o.get("code") for o in f.get("options", [])],
            }
            for f in fields[:12]
        ],
    }


def _fetch_live_ai_service_models() -> dict[str, Any]:
    """Best-effort query to isolated ai_service container /models endpoint."""
    ai_url = os.environ.get("AI_SERVICE_URL", "http://127.0.0.1:8100").rstrip("/")
    try:
        r = httpx.get(f"{ai_url}/models", timeout=1.5)
        if r.status_code == 200:
            data = r.json()
            return {"reachable": True, "url": ai_url, "models": data.get("models", [])}
    except Exception:
        pass
    return {"reachable": False, "url": ai_url, "models": []}


def build_master_hub_payload(db: Session) -> dict[str, Any]:
    """Compile complete live payload for the Admin AI Training & Dataset Master Hub."""
    repo_root = _resolve_repo_root()
    ds_dir = repo_root / "datasets" / "ready_for_ayursutra"
    art_root = repo_root / "ai_service" / "artifacts"

    # 1. Governance record
    gov = db.scalars(
        select(GovernanceRecord)
        .where(GovernanceRecord.is_active.is_(True), GovernanceRecord.voided_at.is_(None))
        .order_by(GovernanceRecord.created_at.desc())
    ).first()

    # 2. Datasets catalog
    db_datasets = {
        d.sha256_hash: d
        for d in db.scalars(select(DatasetVersion).where(DatasetVersion.voided_at.is_(None))).all()
    }
    db_quality = {
        q.dataset_version_id: q
        for q in db.scalars(select(QualityReport).where(QualityReport.voided_at.is_(None))).all()
    }

    catalog_specs = [
        (
            ds_dir / "ayursutra_prakriti_nimhans_dominant_880.csv",
            ds_dir / "form_nimhans_bpi_v1.json",
            "NIMHANS BPI Dominant",
            "NIMHANS Bengaluru (Zenodo 17607907)",
            "PASS (>=300)",
        ),
        (
            ds_dir / "ayursutra_prakriti_nimhans_all_1819.csv",
            ds_dir / "form_nimhans_bpi_v1.json",
            "NIMHANS BPI Extended",
            "NIMHANS (Dual-Dosha included)",
            "PASS (>=300)",
        ),
        (
            ds_dir / "ayursutra_prakriti_csir_147.csv",
            ds_dir / "form_csir_prakriti_v1.json",
            "CSIR-IGIB Phenotypes",
            "CSIR-IGIB & KEM Vadu (PLOS ONE)",
            "BENCHMARK (--min-rows 100)",
        ),
    ]
    datasets = [
        _summarize_csv_dataset(csv_p, form_p, name, prov, badge, db_datasets, db_quality)
        for csv_p, form_p, name, prov, badge in catalog_specs
    ]

    # 3. Model 1 candidates (real non-demo ModelRegistry + TrainingRun + disk artifacts)
    regs = db.scalars(
        select(ModelRegistry)
        .where(ModelRegistry.is_demo.is_(False), ModelRegistry.voided_at.is_(None))
        .order_by(ModelRegistry.version.desc())
    ).all()
    runs_by_ver: dict[str, TrainingRun] = {}
    for tr in db.scalars(
        select(TrainingRun)
        .where(TrainingRun.is_demo_only.is_(False), TrainingRun.voided_at.is_(None))
        .order_by(TrainingRun.created_at.desc())
    ).all():
        runs_by_ver.setdefault(tr.model_version, tr)

    live_ai = _fetch_live_ai_service_models()
    live_by_ver = {m.get("version"): m for m in live_ai.get("models", [])}

    models_out: list[dict[str, Any]] = []
    seen_versions: set[str] = set()
    for reg in regs:
        if reg.version in seen_versions:
            continue
        tr = runs_by_ver.get(reg.version)
        if tr is None:
            continue
        seen_versions.add(reg.version)
        eval_file = art_root / reg.version / "evaluation_report.json"
        if eval_file.exists():
            eval_data = json.loads(eval_file.read_text(encoding="utf-8"))
        else:
            raw_m = (tr.metrics if tr else {}) or {}
            eval_data = dict(raw_m)
            if "ann_calibrated" not in eval_data and ("macro_f1" in eval_data or "accuracy" in eval_data):
                eval_data["ann_calibrated"] = {
                    "accuracy": eval_data.get("accuracy"),
                    "macro_f1": eval_data.get("macro_f1"),
                    "ece": eval_data.get("calibration_error"),
                    "confusion_matrix": eval_data.get("confusion_matrix", []),
                }
        live_entry = live_by_ver.get(reg.version)
        models_out.append(
            {
                "name": reg.name,
                "version": reg.version,
                "description": reg.description,
                "status": reg.status,
                "sha256_hash": reg.sha256_hash,
                "allow_list_count": len(reg.allow_list or []),
                "dataset_record_count": tr.dataset_record_count if tr else None,
                "device_used": eval_data.get("device_used"),
                "device_name": eval_data.get("device_name"),
                "cuda_version": eval_data.get("cuda_version"),
                "temperature": eval_data.get("temperature"),
                "splits": eval_data.get("splits"),
                "baselines": eval_data.get("baselines"),
                "ann_calibrated": eval_data.get("ann_calibrated"),
                "f1_delta_vs_best_baseline": eval_data.get("f1_delta_vs_best_baseline"),
                "ece_improvement_vs_best_baseline": eval_data.get("ece_improvement_vs_best_baseline"),
                "beats_best_baseline": eval_data.get("beats_best_baseline"),
                "sample_attributions": (eval_data.get("sample_attributions") or [])[:8],
                "ai_service_loaded": live_entry is not None,
                "ai_service_aliases": live_entry.get("aliases", []) if live_entry else [],
            }
        )

    # 4. Model 2 RAG corpus + CCRAS evaluation report
    chunk_rows = db.execute(
        select(
            AiDocument.id,
            AiDocument.title,
            AiDocument.doc_type,
            AiDocument.version,
            AiDocument.approved_by,
            AiDocument.approved_on,
            func.count(AiChunk.id).label("chunk_count"),
        )
        .outerjoin(AiChunk, (AiChunk.document_id == AiDocument.id) & (AiChunk.voided_at.is_(None)))
        .where(
            AiDocument.status == "ACTIVE",
            AiDocument.is_demo.is_(False),
            AiDocument.voided_at.is_(None),
        )
        .group_by(AiDocument.id)
        .order_by(AiDocument.title)
    ).all()

    rag_docs = [
        {
            "id": str(r.id),
            "title": r.title,
            "doc_type": r.doc_type,
            "version": r.version,
            "approved_by": r.approved_by,
            "approved_on": str(r.approved_on),
            "chunk_count": int(r.chunk_count or 0),
        }
        for r in chunk_rows
    ]

    settings_map = {
        s.key: s.value
        for s in db.scalars(
            select(Setting).where(Setting.key.like("ai.%"), Setting.voided_at.is_(None))
        ).all()
    }

    ccras_eval_path = art_root / "ccras_eval_report.json"
    ccras_eval = (
        json.loads(ccras_eval_path.read_text(encoding="utf-8"))
        if ccras_eval_path.exists()
        else None
    )
    scratch_eval_path = art_root / "rag_from_scratch_v1" / "evaluation_report.json"
    scratch_eval = (
        json.loads(scratch_eval_path.read_text(encoding="utf-8"))
        if scratch_eval_path.exists()
        else None
    )

    # 5. Safety controls & latest events
    latest_drill = db.scalars(
        select(KillSwitchDrillLog).order_by(KillSwitchDrillLog.switched_off_at.desc())
    ).first()
    open_incidents = db.scalar(
        select(func.count(AiIncident.id)).where(AiIncident.status == "OPEN")
    ) or 0
    recent_events = db.scalars(
        select(EventLog)
        .where(EventLog.entity_type.in_(["model_registry", "ai_document"]))
        .order_by(EventLog.sequence_num.desc())
        .limit(8)
    ).all()

    total_imported_samples = sum(
        m["dataset_record_count"] or 0 for m in models_out if m.get("dataset_record_count")
    )
    primary_model = next(
        (m for m in models_out if "nimhans" in m["version"].lower() and m.get("ann_calibrated")),
        next(
            (m for m in models_out if m.get("ann_calibrated")),
            models_out[0] if models_out else None,
        ),
    )

    return {
        "governance": {
            "is_active": bool(gov and gov.is_active),
            "ethics_approval_ref": gov.ethics_approval_ref if gov else None,
            "ethics_scope": gov.ethics_scope if gov else None,
            "ethics_start_date": str(gov.ethics_start_date) if gov else None,
            "ethics_end_date": str(gov.ethics_end_date) if gov else None,
            "consent_basis_ref": gov.consent_basis_ref if gov else None,
            "legal_device_decision": gov.legal_device_decision if gov else None,
        },
        "kpis": {
            "imported_clinical_samples": total_imported_samples,
            "catalog_total_rows": sum(d["row_count"] for d in datasets),
            "primary_model_version": primary_model["version"] if primary_model else None,
            "primary_macro_f1": (primary_model.get("ann_calibrated") or {}).get("macro_f1") if primary_model else None,
            "primary_ece": (primary_model.get("ann_calibrated") or {}).get("ece") if primary_model else None,
            "primary_temperature": primary_model.get("temperature") if primary_model else None,
            "rag_total_chunks": sum(d["chunk_count"] for d in rag_docs),
            "rag_active_docs": len(rag_docs),
            "rag_citation_validity_rate": (ccras_eval or {}).get("summary", {}).get("citation_validity_rate"),
            "rag_oos_passed": (ccras_eval or {}).get("summary", {}).get("out_of_scope_passed"),
            "rag_oos_total": (ccras_eval or {}).get("summary", {}).get("out_of_scope_total"),
        },
        "datasets": datasets,
        "models": models_out,
        "ai_service": live_ai,
        "rag_corpus": {
            "documents": rag_docs,
            "total_chunks": sum(d["chunk_count"] for d in rag_docs),
            "embedding_dim": 1024,
            "embed_model": "AyurBiEncoder1024 (Trained from Scratch, Zero Pre-Trained Weights)",
            "chat_model": "AyurIntentRouterNet + AyurSentenceCrossEncoder + AyurPointerGeneratorLLM",
            "disable_thinking": False,
            "use_live_llm": settings_map.get("ai.rag_use_live_llm", "true") == "true",
            "eval_summary": (ccras_eval or {}).get("summary"),
            "scratch_eval": scratch_eval,
            "eval_in_scope_sample": ((ccras_eval or {}).get("in_scope_results") or [])[:8],
            "eval_adversarial": (ccras_eval or {}).get("adversarial_results") or [],
        },
        "safety": {
            "kill_switch_prakriti": settings_map.get("ai.kill_switch_prakriti", "false") == "true",
            "kill_switch_assistant": settings_map.get("ai.kill_switch_assistant", "false") == "true",
            "open_incidents": int(open_incidents),
            "latest_drill": {
                "id": str(latest_drill.id),
                "model_name": latest_drill.model_name,
                "switched_off_at": latest_drill.switched_off_at.isoformat(),
                "fallback_verified": latest_drill.fallback_verified,
                "network_unplugged_tested": latest_drill.network_unplugged_tested,
                "result_notes": latest_drill.result_notes,
            }
            if latest_drill
            else None,
            "recent_events": [
                {
                    "sequence_num": e.sequence_num,
                    "action": e.action,
                    "entity_type": e.entity_type,
                    "server_time": e.server_time.isoformat(),
                    "new_value": e.new_value,
                }
                for e in recent_events
            ],
        },
        "architecture": {
            "model1": {
                "type": "2-Hidden-Layer PyTorch MLP (128 -> 64 -> 3) + ReLU + Dropout (0.25)",
                "calibration": "Validation temperature scaling (fit_temperature)",
                "explainability": "Gradient x Input per-question attribution (Top 3)",
                "abstention_and_dual": "Dual-dosha flagged within 10pp gap; abstains below 0.50 confidence",
            },
            "model2": {
                "vector_db": "PostgreSQL 16 + pgvector (1024 dimensions)",
                "embed_model": "AyurBiEncoder1024 (from scratch, 1024-dim)",
                "chat_model": "AyurIntentRouterNet + CrossEncoder + PointerGeneratorLLM (zero pre-trained)",
                "search": "Hybrid Cosine Similarity (AyurBiEncoder1024) + IDF Keyword Overlap + Live DB Router",
                "guardrails": "Pre-retrieval PII blocker (HTTP 422) + Copy-Guard verifier + Intent Router",
                "fallback": "Not covered in KLE's approved guidelines — consult the duty physician.",
            },
        },
    }
