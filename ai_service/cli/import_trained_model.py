"""Local AyurSutra Artifact Importer CLI (Stage B).

Imports an immutable GPU-trained Model 1 bundle (artifacts/<model_version>/) into PostgreSQL:
1. Verifies an active GovernanceRecord exists (refuses if missing).
2. Imports matching form_*.json into form_definition if not present.
3. Verifies SHA-256 hashes in manifest.json against model.pt & encoder.json (fail closed).
4. Records DatasetVersion, QualityReport, TrainingRun, SealedTestAccessLog, ModelCard,
   and registers ModelRegistry strictly as SHADOW (never auto-APPROVED), plus EventLog
   in the same transaction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.session import SyncSessionLocal
from backend.app.models.ai import ModelRegistry, TrainingRun
from backend.app.models.ai_governance import (
    DatasetVersion,
    ModelCard,
    QualityReport,
    SealedTestAccessLog,
)
from backend.app.models.rules_forms import FormDefinition
from backend.app.services.ai_governance_service import assert_governance_valid
from backend.app.services.audit import sync_log_event


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def import_artifact_bundle(
    db: Session,
    artifact_dir: Path,
    form_json_path: Path | None = None,
    user_id: str = "admin",
    device_id: str = "DEV-ADMIN-01",
) -> dict[str, Any]:
    # 1. Governance Gate
    assert_governance_valid(db, "model1:import")

    manifest_path = artifact_dir / "manifest.json"
    model_pt_path = artifact_dir / "model.pt"
    encoder_path = artifact_dir / "encoder.json"
    quality_path = artifact_dir / "quality_report.json"
    eval_path = artifact_dir / "evaluation_report.json"
    card_path = artifact_dir / "model_card.json"

    for p in [manifest_path, model_pt_path, encoder_path, quality_path, eval_path, card_path]:
        if not p.exists():
            raise FileNotFoundError(f"Missing required artifact file: {p}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files_meta = manifest["files"]

    # 2. Verify SHA-256 hashes (fail closed)
    actual_model_hash = sha256_file(model_pt_path)
    if actual_model_hash != files_meta["model_pt"]["sha256"]:
        raise ValueError("SHA-256 mismatch on model.pt against manifest.json — import aborted.")

    actual_encoder_hash = sha256_file(encoder_path)
    if actual_encoder_hash != files_meta["encoder_json"]["sha256"]:
        raise ValueError("SHA-256 mismatch on encoder.json against manifest.json — import aborted.")

    encoder = json.loads(encoder_path.read_text(encoding="utf-8"))
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    eval_rep = json.loads(eval_path.read_text(encoding="utf-8"))
    card_data = json.loads(card_path.read_text(encoding="utf-8"))

    model_name = manifest["model_name"]
    model_version = manifest["model_version"]
    csv_hash = files_meta["input_csv"]["sha256"]

    # 3. Import form_*.json if provided & missing
    if form_json_path and form_json_path.exists():
        form_data = json.loads(form_json_path.read_text(encoding="utf-8"))
        form_code = str(form_data.get("form_version") or form_data.get("form_code", "PRAKRITI_ASSESSMENT"))[:64]
        existing_form = db.scalars(
            select(FormDefinition).where(
                FormDefinition.code == form_code,
                FormDefinition.version_number == 1,
            )
        ).first()
        if not existing_form:
            db.add(
                FormDefinition(
                    code=form_code,
                    version_number=1,
                    title=f"Prakriti Questionnaire ({form_data['form_version']})",
                    schema=json.dumps(form_data),
                    status="APPROVED",
                    kind="examination",
                    created_by=user_id,
                    created_device=device_id,
                    updated_by=user_id,
                )
            )

    # 4. DatasetVersion + QualityReport
    ds = db.scalars(select(DatasetVersion).where(DatasetVersion.sha256_hash == csv_hash)).first()
    if not ds:
        ds = DatasetVersion(
            name=f"{model_name}_{encoder['form_version']}",
            version_number=1,
            sha256_hash=csv_hash,
            row_count=int(quality["clean_row_count"]),
            consent_breakdown={"VERIFIED_NON_DEMO": int(quality["clean_row_count"])},
            excluded_no_consent_count=int(quality["raw_row_count"] - quality["clean_row_count"]),
            manifest=manifest,
            is_immutable=True,
            is_demo=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(ds)
        db.flush()

    db.add(
        QualityReport(
            dataset_version_id=ds.id,
            missing_answer_rate=float(quality["overall_missing_rate"]),
            records_with_high_missing=int(quality["rows_with_gt20pct_missing"]),
            straight_line_count=int(quality["straight_line_count"]),
            duplicate_count=int(quality["duplicate_record_ids_removed"]),
            label_distribution=quality["class_balance"],
            subgroup_distribution=eval_rep.get("subgroup_metrics", {}),
            questionnaire_versions=quality["form_versions"],
            signed_by_owner=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
    )

    # 5. TrainingRun + SealedTestAccessLog + ModelCard
    db.add(
        TrainingRun(
            model_name=model_name,
            model_version=model_version,
            dataset_hash=csv_hash,
            dataset_record_count=int(quality["clean_row_count"]),
            metrics=eval_rep,
            status="COMPLETED",
            is_demo_only=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
    )

    existing_sealed = db.scalars(
        select(SealedTestAccessLog).where(
            SealedTestAccessLog.candidate_model_name == model_name,
            SealedTestAccessLog.candidate_model_version == model_version,
            SealedTestAccessLog.dataset_version_id == ds.id,
        )
    ).first()
    if not existing_sealed:
        db.add(
            SealedTestAccessLog(
                candidate_model_name=model_name,
                candidate_model_version=model_version,
                dataset_version_id=ds.id,
                accessed_by=user_id,
                accessed_at=datetime.now(timezone.utc),
                reason="Imported sealed test evaluation from GPU bundle",
                metrics=eval_rep["ann_calibrated"],
                created_by=user_id,
                created_device=device_id,
                updated_by=user_id,
            )
        )

    db.add(
        ModelCard(
            model_name=model_name,
            model_version=model_version,
            card_content=card_data,
            signed_by_owner=False,
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
    )

    # 6. Register in ModelRegistry strictly as SHADOW (never auto-APPROVED)
    reg = db.scalars(
        select(ModelRegistry).where(ModelRegistry.name == model_name, ModelRegistry.version == model_version)
    ).first()
    if not reg:
        reg = ModelRegistry(
            name=model_name,
            version=model_version,
            description=f"Calibrated Prakriti ANN ({encoder['form_version']})",
            status="SHADOW",
            allow_list=encoder["allow_list"],
            is_demo=False,
            sha256_hash=actual_model_hash,
            artifact_path=str(artifact_dir.resolve()),
            created_by=user_id,
            created_device=device_id,
            updated_by=user_id,
        )
        db.add(reg)
        db.flush()
    else:
        reg.status = "SHADOW"
        reg.allow_list = encoder["allow_list"]
        reg.is_demo = False
        reg.sha256_hash = actual_model_hash
        reg.artifact_path = str(artifact_dir.resolve())
        reg.updated_by = user_id

    sync_log_event(
        session=db,
        entity_type="model_registry",
        entity_id=str(reg.id),
        action="AI_MODEL_IMPORTED_SHADOW",
        user_id=user_id,
        device_id=device_id,
        new_value={"name": model_name, "version": model_version, "status": "SHADOW", "sha256": actual_model_hash},
        source="live",
    )
    db.commit()

    return {"model_name": model_name, "model_version": model_version, "status": "SHADOW", "sha256": actual_model_hash}


def main() -> int:
    parser = argparse.ArgumentParser(description="Import verified GPU-trained Model 1 artifact bundle into AyurSutra")
    parser.add_argument("--artifact-dir", required=True, type=Path)
    parser.add_argument("--form-json", type=Path, default=None)
    parser.add_argument("--user-id", default="admin")
    parser.add_argument("--device-id", default="DEV-ADMIN-01")
    args = parser.parse_args()

    with SyncSessionLocal() as db:
        try:
            res = import_artifact_bundle(db, args.artifact_dir, args.form_json, args.user_id, args.device_id)
            print(f"Imported model {res['model_name']}:{res['model_version']} as {res['status']} (sha256={res['sha256']})")
            return 0
        except Exception as exc:
            db.rollback()
            print(f"IMPORT FAILED: {exc}", file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
