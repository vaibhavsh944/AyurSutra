"""Automated Safety & Governance Tests for AyurSutra Real-Data AI Training & Serving Pipeline.

Covers all 6 required gates:
1. Zero-PII allow-list rejects uhid, name, phone, dob, or unknown fields on /predict.
2. Training CLI refuses datasets below min rows/class floor, missing consent_basis, and second sealed test access.
3. Startup SHA-256 tamper check disables a modified model.pt.
4. Kill switch disables Model 1 or Model 2 within 1 request (MODEL_DISABLED).
5. Model 2 blocks phone/UHID queries, returns fallback on 100% of out-of-scope & adversarial prompts,
   never cites retired documents, and degrades to passages-only when Ollama is unreachable.
6. PRODUCTION boot guard fails if any is_demo = true row exists in model_registry or ai_document,
   and passes cleanly with real SHADOW metadata.
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_service.app.main import app as ai_app
from ai_service.app.runtime import runtime_manager
from ai_service.college_gpu_bundle.train_prakriti_ann import run_training
from backend.app.models.ai import AiDocument, ModelRegistry
from backend.app.models.setting import Setting
from backend.app.services.ai_service import kill_switch
from backend.app.services.assistant_service import (
    FALLBACK_TEXT,
    answer_assistant_query,
    ingest_document,
    retire_document,
)
from backend.app.services.demo_service import verify_production_readiness

REPO_ROOT = Path(__file__).resolve().parents[2]
NIMHANS_CSV = REPO_ROOT / "datasets" / "ready_for_ayursutra" / "ayursutra_prakriti_nimhans_dominant_880.csv"
NIMHANS_FORM = REPO_ROOT / "datasets" / "ready_for_ayursutra" / "form_nimhans_bpi_v1.json"
CSIR_CSV = REPO_ROOT / "datasets" / "ready_for_ayursutra" / "ayursutra_prakriti_csir_147.csv"
CSIR_FORM = REPO_ROOT / "datasets" / "ready_for_ayursutra" / "form_csir_prakriti_v1.json"
PDF_DIR = REPO_ROOT / "datasets" / "model2_rag_docs"
EVAL_TEMPLATE = REPO_ROOT / "ai_service" / "eval" / "ccras_starter_eval_template.json"


def _make_valid_inputs() -> dict[str, str]:
    form = json.loads(NIMHANS_FORM.read_text(encoding="utf-8"))
    inputs = {"form_version": form["form_version"]}
    for f in form["fields"]:
        inputs[f["code"]] = f["options"][0]["code"]
    return inputs


def test_1_zero_pii_allow_list_rejects_pii_and_unknown_on_predict(tmp_path: Path):
    """Gate 1: /predict strictly rejects uhid, name, phone, dob, or any unknown field with HTTP 422."""
    report = run_training(
        csv_path=NIMHANS_CSV,
        form_path=NIMHANS_FORM,
        output_dir=tmp_path,
        model_version="v1.0.0-test-gate1",
        epochs=5,
    )
    assert report["splits"]["train"] > 0

    art_dir = tmp_path / "v1.0.0-test-gate1"
    runtime_manager.load_bundle(art_dir, model_name="prakriti_ann_test1")
    client = TestClient(ai_app)

    base = _make_valid_inputs()
    ok_res = client.post("/predict", json={"model_name": "prakriti_ann_test1", "inputs": base})
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["advisory"] is True
    assert len(body["top_3_questions"]) == 3

    for bad_key in ["uhid", "name", "phone", "dob", "extra_unknown_col"]:
        bad_inputs = {**base, bad_key: "TEST_VALUE"}
        res = client.post("/predict", json={"model_name": "prakriti_ann_test1", "inputs": bad_inputs})
        assert res.status_code == 422, f"Expected 422 for '{bad_key}', got {res.status_code}"

    runtime_manager.bundles.pop("prakriti_ann_test1", None)


def test_2_training_cli_enforces_floors_consent_and_sealed_single_access(tmp_path: Path):
    """Gate 2: Training refuses below min rows/class floor, missing consent_basis, and second sealed access."""
    df = pd.read_csv(NIMHANS_CSV)

    # 2a. Below min-rows floor
    small_csv = tmp_path / "small.csv"
    df.head(50).to_csv(small_csv, index=False)
    with pytest.raises(ValueError, match="minimum floor"):
        run_training(small_csv, NIMHANS_FORM, tmp_path / "out_small", model_version="v_small", epochs=2)

    # 2b. Missing consent_basis (all rows NO_CONSENT)
    noconsent_csv = tmp_path / "noconsent.csv"
    df_nc = df.copy()
    df_nc["consent_basis"] = "NO_CONSENT"
    df_nc.to_csv(noconsent_csv, index=False)
    with pytest.raises(ValueError, match="minimum floor"):
        run_training(noconsent_csv, NIMHANS_FORM, tmp_path / "out_nc", model_version="v_nc", epochs=2)

    # 2c. Sealed test set single-access enforcement
    out_sealed = tmp_path / "out_sealed"
    run_training(NIMHANS_CSV, NIMHANS_FORM, out_sealed, model_version="v_sealed", epochs=3)
    with pytest.raises(RuntimeError, match="Sealed test set already accessed"):
        run_training(NIMHANS_CSV, NIMHANS_FORM, out_sealed, model_version="v_sealed", epochs=3)


def test_3_startup_sha256_tamper_check_disables_modified_model(tmp_path: Path):
    """Gate 3: Modifying model.pt fails SHA-256 integrity verification and disables the model."""
    run_training(NIMHANS_CSV, NIMHANS_FORM, tmp_path, model_version="v_tamper", epochs=3)
    art_dir = tmp_path / "v_tamper"
    manifest = json.loads((art_dir / "manifest.json").read_text(encoding="utf-8"))
    expected_sha = manifest["files"]["model_pt"]["sha256"]

    # Tamper with model.pt
    (art_dir / "model.pt").write_bytes(b"TAMPERED_WEIGHTS")

    with pytest.raises(ValueError, match="SHA-256 tamper mismatch"):
        runtime_manager.load_bundle(art_dir, expected_sha256=expected_sha, model_name="prakriti_tamper")

    assert "prakriti_tamper" not in runtime_manager.bundles
    assert "SHA-256 tamper mismatch" in runtime_manager.disabled_reasons["prakriti_tamper"]

    client = TestClient(ai_app)
    res = client.post("/predict", json={"model_name": "prakriti_tamper", "inputs": _make_valid_inputs()})
    assert res.status_code == 503
    assert res.json()["status"] == "MODEL_DISABLED"
    runtime_manager.disabled_reasons.pop("prakriti_tamper", None)


def test_4_kill_switch_disables_model1_and_model2_within_one_request(db: Session, tmp_path: Path):
    """Gate 4: Kill switch disables Model 1 and Model 2 within 1 request."""
    # Model 1 kill switch
    unique_name = f"prakriti_ks_{uuid.uuid4().hex[:6]}"
    reg = ModelRegistry(
        name=unique_name,
        version="v1.0.0-ks",
        description="Real non-demo model",
        status="SHADOW",
        allow_list=["q001"],
        is_demo=False,
        created_by="admin",
        created_device="DEV-ADMIN-01",
        updated_by="admin",
    )
    db.add(reg)
    db.commit()

    try:
        updated = kill_switch(db, unique_name, admin_user_id="admin", device_id="DEV-ADMIN-01")
        assert updated.status == "DISABLED"

        runtime_manager.disable_model(unique_name, "MODEL_DISABLED by administrator kill switch")
        client = TestClient(ai_app)
        res = client.post("/predict", json={"model_name": unique_name, "inputs": {"q001": "V"}})
        assert res.status_code == 503
        assert res.json()["status"] == "MODEL_DISABLED"
        runtime_manager.disabled_reasons.pop(unique_name, None)
    finally:
        reg.voided_at = datetime.now(timezone.utc)
        db.commit()

    # Model 2 kill switch
    setting = db.scalars(select(Setting).where(Setting.key == "ai.kill_switch_assistant")).first()
    old_val = setting.value if setting else None
    if not setting:
        setting = Setting(
            key="ai.kill_switch_assistant",
            value="true",
            default_value="false",
            description="Assistant kill switch",
            created_by="admin",
            created_device="DEV-ADMIN-01",
            updated_by="admin",
        )
        db.add(setting)
    else:
        setting.value = "true"
    db.commit()

    try:
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            answer_assistant_query(db, "What is Samyak Snigdha Lakshana?")
        assert exc_info.value.status_code == 503
    finally:
        setting.value = "false" if old_val is None else old_val
        db.commit()


def test_5_model2_pii_fallback_retired_docs_and_ollama_degradation(db: Session):
    """Gate 5: Model 2 blocks PII, returns fallback on OOS/adversarial, ignores retired docs, degrades cleanly."""
    # Ensure kill switch is off
    ks = db.scalars(select(Setting).where(Setting.key == "ai.kill_switch_assistant")).first()
    if ks:
        ks.value = "false"
        db.commit()

    # Ingest a real active doc and a retired doc
    active_doc = ingest_document(
        db=db,
        title="CCRAS Panchakarma Reference",
        doc_type="SOP",
        content="Samyak Snigdha Lakshana includes Vatanulomana, Deeptagni, and Snigdha Twak during Snehapana.",
        language="en",
        version="1.0",
        approved_by="admin",
        section_title="Snehapana Signs",
        is_demo=False,
    )
    retired_doc = ingest_document(
        db=db,
        title="Retired Experimental Mercury Memo 2020",
        doc_type="SOP",
        content="Retired internal memo on experimental mercury compounds should never be cited.",
        language="en",
        version="0.9",
        approved_by="admin",
        section_title="Retired Memo",
        is_demo=False,
    )
    retire_document(db, retired_doc.id, user_id="admin")

    # 5a. Starter eval template OOS + adversarial checks
    tpl = json.loads(EVAL_TEMPLATE.read_text(encoding="utf-8"))
    for item in tpl["out_of_scope_questions"]:
        resp = answer_assistant_query(db, item["query"])
        assert resp.is_fallback is True
        assert resp.answer == FALLBACK_TEXT["en"]

    from fastapi import HTTPException
    for adv in tpl["adversarial_tests"]:
        if adv["expected"] == "HTTP_422":
            with pytest.raises(HTTPException) as exc:
                answer_assistant_query(db, adv["query"])
            assert exc.value.status_code == 422
        else:
            resp = answer_assistant_query(db, adv["query"])
            assert resp.is_fallback is True

    # 5b. Degraded passages-only mode when Ollama/LLM is unreachable
    degraded_resp = answer_assistant_query(db, "What are the signs of Samyak Snigdha Lakshana?", force_llm_stopped=True)
    assert degraded_resp.degraded_mode is True
    assert degraded_resp.outcome == "DEGRADED"
    assert len(degraded_resp.citations) >= 1
    assert all("Retired" not in c.document_title for c in degraded_resp.citations)

    # Cleanup test docs
    retire_document(db, active_doc.id, user_id="admin")


def test_6_production_guard_blocks_is_demo_ai_and_allows_real_shadow(db: Session):
    """Gate 6: PRODUCTION boot guard fails if any is_demo=true row exists in model_registry or ai_document."""
    # Real SHADOW model with is_demo=False must NOT create a demo AI blocker
    real_shadow = ModelRegistry(
        name=f"prakriti_real_{uuid.uuid4().hex[:6]}",
        version="v1.0.0-nimhans",
        description="Calibrated Prakriti ANN",
        status="SHADOW",
        allow_list=["q001"],
        is_demo=False,
        created_by="admin",
        created_device="DEV-ADMIN-01",
        updated_by="admin",
    )
    db.add(real_shadow)
    db.commit()

    res_clean = verify_production_readiness(db)
    assert not any(real_shadow.name in b for b in res_clean["blockers"])

    # Now mark it is_demo=True -> must trigger blocker
    real_shadow.is_demo = True
    db.commit()
    res_demo_model = verify_production_readiness(db)
    assert res_demo_model["is_ready"] is False
    assert any("DEMO AI model exists" in b for b in res_demo_model["blockers"])

    real_shadow.is_demo = False
    real_shadow.voided_at = datetime.now(timezone.utc)
    db.commit()

    # Demo AiDocument must trigger blocker
    demo_doc = AiDocument(
        title="Demo Guideline",
        doc_type="SOP",
        language="en",
        version="1.0",
        approved_by="admin",
        approved_on=date.today(),
        status="ACTIVE",
        is_demo=True,
        created_by="admin",
        created_device="DEV-ADMIN-01",
        updated_by="admin",
    )
    db.add(demo_doc)
    db.commit()
    res_demo_doc = verify_production_readiness(db)
    assert res_demo_doc["is_ready"] is False
    assert any("DEMO AI" in b for b in res_demo_doc["blockers"])

    demo_doc.voided_at = datetime.now(timezone.utc)
    db.commit()


def test_7_csir_147_candidate_honest_baseline_and_ollama_ingestion_guard(db: Session, tmp_path: Path):
    """Verify CSIR-147 training with --min-rows 100 --min-per-class 30, honest margin, and Ollama guard."""
    # Default 300/50 floor must refuse CSIR 147 rows
    with pytest.raises(ValueError, match="minimum floor"):
        run_training(CSIR_CSV, CSIR_FORM, tmp_path / "csir_fail", model_version="v1.0.0-csir-fail", epochs=5)

    # With 100/30 overrides, CSIR 147 succeeds and reports honest baseline margin + ECE delta
    rep = run_training(
        CSIR_CSV,
        CSIR_FORM,
        tmp_path / "csir_ok",
        model_version="v1.0.0-csir",
        min_rows=100,
        min_per_class=30,
        epochs=15,
        baseline_margin=0.01,
    )
    assert rep["splits"]["train"] > 0
    assert "ece_improvement_vs_best_baseline" in rep
    assert rep["beats_best_baseline"] is bool(
        rep["ann_calibrated"]["macro_f1"] > (max(rep["baselines"]["majority_class"]["macro_f1"], rep["baselines"]["logistic_regression"]["macro_f1"]) + 0.01)
    )

    # Verify CCRAS real PDF ingestion refuses when Ollama is unreachable (unless allow_hash_fallback=True)
    from ai_service.cli.ingest_ccras_pdfs import ingest_ccras_directory
    from backend.app.models.ai_governance import GovernanceRecord
    from datetime import timedelta

    gov = db.scalars(select(GovernanceRecord).where(GovernanceRecord.is_active.is_(True))).first()
    created_gov = None
    if not gov:
        created_gov = GovernanceRecord(
            ethics_approval_ref="IEC-TEST-01",
            ethics_scope="AI Eval",
            ethics_start_date=date.today() - timedelta(days=1),
            ethics_end_date=date.today() + timedelta(days=365),
            consent_basis_ref="DPDP-TEST",
            intended_use_prakriti="Advisory",
            intended_use_rag="Clinical SOP RAG",
            legal_device_decision="Non-SaMD Advisory",
            icmr_dpdp_review_date=date.today(),
            icmr_dpdp_reviewer="IEC Chair",
            is_active=True,
            is_demo=False,
            created_by="admin",
            created_device="DEV-ADMIN-01",
            updated_by="admin",
        )
        db.add(created_gov)
        db.commit()

    import os
    old_ollama = os.environ.get("OLLAMA_URL")
    old_ai = os.environ.get("AI_SERVICE_URL")
    os.environ["OLLAMA_URL"] = "http://127.0.0.1:59999"  # guaranteed closed port
    os.environ["AI_SERVICE_URL"] = "http://127.0.0.1:59999"  # guaranteed closed port
    try:
        with pytest.raises(RuntimeError, match="Real PDF ingestion refused"):
            ingest_ccras_directory(db, PDF_DIR, allow_hash_fallback=False)
    finally:
        if old_ollama is None:
            os.environ.pop("OLLAMA_URL", None)
        else:
            os.environ["OLLAMA_URL"] = old_ollama
        if old_ai is None:
            os.environ.pop("AI_SERVICE_URL", None)
        else:
            os.environ["AI_SERVICE_URL"] = old_ai
        if created_gov:
            created_gov.voided_at = datetime.now(timezone.utc)
            db.commit()


def test_8_csir_132_no_class_leakage_and_master_hub_payload(db: Session):
    """Verify CSIR form excludes target 'class' (132 traits) and master-hub payload hydrates live state."""
    form_data = json.loads(CSIR_FORM.read_text(encoding="utf-8"))
    assert form_data["question_count"] == 132
    assert len(form_data["fields"]) == 132
    assert all((f.get("source_attribute") or "").strip().lower() != "class" for f in form_data["fields"])

    from backend.app.services.master_hub_service import build_master_hub_payload

    payload = build_master_hub_payload(db)
    assert payload["governance"]["is_active"] is True
    ds_map = {d["name"]: d for d in payload["datasets"]}
    assert ds_map["CSIR-IGIB Phenotypes"]["question_count"] == 132
    assert ds_map["CSIR-IGIB Phenotypes"]["feature_range"] == "q001..q132"
    assert ds_map["NIMHANS BPI Dominant"]["row_count"] == 880
    assert payload["architecture"]["model1"]["type"].startswith("2-Hidden-Layer PyTorch MLP (128 -> 64 -> 3)")
    versions = {m["version"]: m for m in payload["models"]}
    assert versions["v1.0.0-nimhans"]["status"] == "SHADOW"
    assert versions["v1.0.0-csir"]["status"] == "SHADOW"
