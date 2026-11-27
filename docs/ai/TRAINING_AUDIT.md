# AyurSutra Real-Data AI Training & Offline Serving Audit

**Date:** 2026-11-27  
**Baseline Test Run:** `pytest backend/tests/test_phase5_milestone5a.py backend/tests/test_phase5_milestone5b.py ai_service/tests/test_ai_health.py -v` → **22/22 PASSED** (1.31s).

---

## 1. Existing AI Architecture (What Exists & Will Be Extended)

### `ai_service/`
- `ai_service/app/main.py`: FastAPI isolated AI container shell (`/health`, `/models`, stub `/predict` returning `503 MODEL_NOT_LOADED`).
- `ai_service/app/core/config.py`: `AISettings` configuration (`HOST`, `PORT=8100`, `ENVIRONMENT`, `VERSION`).
- `ai_service/requirements.txt`: Minimal FastAPI/uvicorn/httpx runtime.
- `ai_service/tests/test_ai_health.py`: 3 health/stub tests (must stay green when no artifact is loaded).

### `backend/`
- **Models:**
  - `backend/app/models/ai.py`: `ApprovalGroup`, `ApprovalMember`, `ModelRegistry`, `ModelPrediction`, `PrakritiAssessment`, `AiDocument`, `AiChunk` (currently `Vector(384)`), `TrainingRun`, `DatasetExportLog`.
  - `backend/app/models/ai_governance.py`: `GovernanceRecord`, `DatasetVersion`, `DatasetRowProvenance`, `QualityReport`, `LabelAudit`, `SealedTestAccessLog`, `ShadowResult`, `ModelCard`, `ApprovalChecklist`, `ApprovalDecision`, `MonitoringMetric`, `DriftMetric`, `DocumentRegister`, `ChunkPreview`, `EvalSet`, `EvalItem`, `EvalRun`, `EvalGrade`, `PromptVersion`, `KnowledgeGap`, `AiRegister`, `AiIncident`, `KillSwitchDrillLog`.
- **Services:**
  - `backend/app/services/ai_service.py`: Zero-PII allow-list (`validate_ai_input_payload`), `kill_switch`, `approve_model`, `predict` audit logging.
  - `backend/app/services/ai_governance_service.py`: `assert_governance_valid`.
  - `backend/app/services/model1_train_service.py`: Phase 5 Model 1 training protocol, sealed test single-access enforcement, approval checklist.
  - `backend/app/services/model2_rag_service.py`: Phase 5 Model 2 document register, transliteration map, PII regex guard, eval harness.
  - `backend/app/services/assistant_service.py`: RAG chunking (`384`-dim hash embedding currently), keyword extraction, 4-language fallback (`FALLBACK_TEXT`), similarity threshold, citation checks.
  - `backend/app/services/demo_service.py`: `verify_production_readiness` / `ProductionReadinessGuard`.
- **Migrations:**
  - Latest revision: `0029_v2_wp3_patient_kiosk` (preceded by `0026_phase5_ai_on_real_data`).

### `datasets/`
- **Model 1 Ready Datasets (`D:\DL\datasets\ready_for_ayursutra\`):**
  - `ayursutra_prakriti_nimhans_dominant_880.csv` (880 rows, 21 questions `q001`–`q021`, `NIMHANS_BPI_V1`, `KAPHA: 339`, `VATA: 327`, `PITTA: 214`).
  - `ayursutra_prakriti_nimhans_all_1819.csv` (1,819 rows, `NIMHANS_BPI_V1`, includes `label_secondary`).
  - `ayursutra_prakriti_csir_147.csv` (147 rows, 133 traits `q001`–`q133`, `CSIR_PRAKRITI_V1`).
  - Form schemas: `form_nimhans_bpi_v1.json`, `form_csir_prakriti_v1.json`.
- **Model 2 Official CCRAS PDFs (`D:\DL\datasets\model2_rag_docs\`):**
  - `CCRAS_Panchakarma_Reference.pdf`, `CCRAS_Prakriti_SOP_Manual.pdf`, `CCRAS_STG_Dermatological_2026.pdf`, `CCRAS_STG_Metabolic_Disorders.pdf`.

---

## 2. Gaps Identified & Planned Extensions

1. **College Linux GPU Bundle (`ai_service/college_gpu_bundle/` — New):**
   - Portable, zero-DB bundle (`setup_linux_gpu.sh`, `requirements_gpu.txt`, `train_prakriti_ann.py`, `train_prakriti_ann.ipynb`, `benchmark_rag_gpu.py`) supporting CUDA + CPU fallback, patient-level stratified split, sealed test single-access lock, Majority + Logistic Regression baselines, 2-hidden-layer PyTorch MLP + Dropout, temperature scaling, gradient × input top-3 question attribution, ECE, and SHA-256 `manifest.json` export.
2. **Database Schema Gaps (Additive Migration `0030_ai_chunk_1024_and_model_integrity.py`):**
   - `ai_chunk.embedding` is `Vector(384)`; upgrade to `Vector(1024)` (compatible with `qwen3-embedding:0.6b` & `bge-m3`) + add `content_tsv` (`tsvector` + GIN index) for hybrid keyword/vector retrieval.
   - `model_registry` lacks `sha256_hash`, `artifact_path`, and explicit `is_demo` boolean column; add them additively with working `downgrade()`.
3. **Local Artifact Importer & Startup Integrity (`ai_service/` + `backend/`):**
   - `ai_service/cli/import_trained_model.py`: verifies `governance_record`, imports `form_*.json`, verifies `manifest.json` SHA-256 hashes, inserts `dataset_version`, `quality_report`, `training_run`, `sealed_test_access_log`, `model_card`, and `model_registry` (`SHADOW` only) + `event_log` in one transaction.
   - `ai_service/app/main.py` + `ai_service/app/runtime.py`: loads verified `model.pt` on startup if registered & hash matches; disables model + logs alert on SHA-256 mismatch; serves `/predict` with strict allow-list, calibrated probabilities, dual-type margin, low-confidence abstention, and top-3 question attributions (while preserving `503 MODEL_NOT_LOADED` when no model is loaded).
4. **Model 2 1024-dim CCRAS Ingestion, Ollama/Fallback & Eval Template:**
   - Update `assistant_service.py` to 1024-dim embeddings (using local Ollama `/api/embeddings` when reachable, deterministic 1024-dim hash embedding fallback offline), strict sentence-level citation post-check, prompt-injection defense, and graceful passages-only fallback when Ollama is down.
   - Add `ai_service/cli/ingest_ccras_pdfs.py` and `ai_service/eval/ccras_starter_eval_template.json`.
5. **Production Guard (`backend/app/services/demo_service.py`):**
   - Enforce `ModelRegistry.is_demo == True` and `AiDocument.is_demo == True` blockers in `verify_production_readiness`.
