# AyurSutra PRD — AI Integration for Staff and Patient Portals
**Document Version:** 1.0 · **Date:** 30 Nov 2026 · **Target Stack:** `backend/`, `frontend/`, `patient-app/`, `ai_service/`  
**Applies to:** Milestone Phase 5 / PRD v2 Upgrade · **Executor:** Antigravity (Gemini Hydrogen High)

---

## 0. EXECUTIVE SUMMARY & ARCHITECTURAL MANDATES

### 0.1 Purpose
This document specifies the clinical, patient-facing, and operational wiring of AyurSutra's two trained offline AI models across both the **Staff Portal (`frontend/`)** and the **Patient Portal (`patient-app/`)**:
1. **Model 1 (Prakriti ANN MLP):** Trained locally on an NVIDIA RTX 3050 GPU using 880 NIMHANS dominant records (`v1.0.0-nimhans`, 21 questions) and 147 CSIR-IGIB physician-examined benchmark records (`v1.0.0-csir`, 132 clean traits).
2. **Model 2 (Clinical Assistant RAG + LLM):** Operating locally over PostgreSQL `pgvector` (1,024-dim, `qwen3-embedding:0.6b`) and `gemma4:e4b` across 6 official CCRAS manuals (404 chunks).

### 0.2 Core Safety & Regulatory Non-Negotiables
1. **Strict Corpus & Role Segregation (CDSCO 2026 MDSW & DPDP Act 2023):**
   - **Staff Portal:** Doctors have access to the clinical RAG assistant (CCRAS manuals) and the Doctor-First Prakriti validation interface (`AdvisoryBadge`, Accept/Edit/Reject).
   - **Patient Portal:** Patients **NEVER** receive autonomous clinical diagnosis, AI dosha classifications, or prescription/dosing recommendations. 
   - Model 1 in the Patient Portal acts strictly as a **Pre-Consultation Intake Form** (`q001`–`q021`). Raw answers are saved for the doctor; **zero AI predictions are shown to the patient**.
   - Model 2 in the Patient Portal acts strictly as a **Non-Clinical Hospital & Pre-Procedure FAQ Helper** operating over a dedicated `PATIENT_FAQ` document corpus (visiting hours, registration help, what to wear for Abhyanga, general fasting guidelines). It rejects medical triage, symptom diagnosis, and drug dosing.
2. **Zero-PII Enforcement:**
   - No patient identifiers (`name`, `uhid`, `phone`, `mobile`, `dob`, `address`) may ever enter embedding calls, LLM prompts, `/predict` payloads, or vector logs.
   - Any query or answer containing an Indian phone number (`^[6-9]\d{9}$`) or UHID pattern (`^AS-\d{7}-\d$`) is rejected pre-retrieval with HTTP 422.
3. **Doctor-First Governance:**
   - In the consultation room, the doctor records their independent clinical assessment *before* the AI's advisory suggestion is revealed, preserving unbiased clinical records and audit provenance (`DOCTOR_INDEPENDENT` vs. `ACCEPTED_AI_SUGGESTION`).
4. **Offline & Deterministic Execution:**
   - 100% local execution (Docker container `ayursutra-ai:8100`, PostgreSQL `pgvector:5432`, and local host Ollama `:11434`). Zero cloud AI API dependencies.

---

## 1. MODEL 1 (PRAKRITI ANN) — PORTAL INTEGRATION

### 1.1 Patient Portal (`patient-app/`) — Pre-Consultation Questionnaire Intake
* **User Goal:** Allow walk-in or pre-booked patients to answer the standardized 21-item NIMHANS questionnaire on their own mobile device while waiting in the OPD lobby, saving 5–10 minutes of clinical consultation time.
* **Form Schema:** Strictly `NIMHANS_BPI_V1` (21 questions: `q001`–`q021`). The 132-trait CSIR schema requires physician physical examination and is excluded from the Patient Portal.
* **Intake UX:**
  - One question per screen with large tap cards, 4-language support (English, Kannada, Hindi, Marathi), audio read-aloud button, and a `"Don't Know"` choice.
  - Mandatory intake metadata: `who_answered` (`PATIENT` or `ATTENDANT`) and `acute_illness` (`true`/`false`).
  - **Terminal Screen (CRITICAL):** Upon submission of `q021`, the screen displays a reassuring non-diagnostic confirmation:
    > *"Your responses have been recorded and sent directly to your consulting physician. Dr. [Doctor Name] will review these findings with you during your appointment."*
  - **Hard Gate:** The API payload returned to the patient application must **NEVER** contain dosha labels, percentages, or probability distributions.

### 1.2 Staff Portal (`frontend/`) — Doctor Consultation Prakriti Workflow
* **Location:** `DoctorConsultationScreen.tsx` → Step 4: *Prakriti Assessment*.
* **Workflow:**
  1. **Pre-Filled Intake Notification:** When opening a consultation, if the patient completed the pre-visit intake, an amber notification badge indicates: *"Patient-submitted NIMHANS questionnaire available (Completed by [Patient/Attendant] at [Time])."*
  2. **Doctor-First Entry:** The doctor performs their classical clinical examination (Darshana, Sparshana, Prashna) and selects their clinical dosha impression (`VATA`, `PITTA`, `KAPHA`, or dual-types).
  3. **Advisory Reveal:** The doctor clicks *"Review AI Advisory Assessment"*.
  4. **Inference Execution:**
     - The backend queries `ayursutra-ai:8100/predict` with the 21 clean answers.
     - If the model status is `SHADOW`: Output is suppressed from the UI; the system logs a silent `shadow_result` row comparing doctor vs. model predictions.
     - If the model status is `APPROVED`: The UI reveals the `AdvisoryBadge`, calibrated probabilities (e.g., `V: 72%, P: 18%, K: 10%`), dual-type indicator (if gap $\le 10\%$), top-3 contributing questions (e.g., `q014 Emotional arousability`, `q003 Body movement`), and low-confidence warnings if below threshold.
  5. **Verification & Provenance:**
     - Doctor selects **Accept Suggestion**, **Edit**, or **Reject** (with mandatory reason chip).
     - Recorded in `prakriti_assessment` with `label_source`: `DOCTOR_INDEPENDENT`, `EDITED_FROM_AI`, or `ACCEPTED_AI_SUGGESTION`.

---

## 2. MODEL 2 (RAG + LLM ASSISTANT) — PORTAL INTEGRATION

### 2.1 Dual Corpus Architecture
To prevent patients from receiving dense clinical guideline text or unauthorized treatment recommendations, PostgreSQL `ai_document` and `ai_chunk` are segregated into two distinct corpora:

```
                      ┌────────────────────────────────────────┐
                      │ PostgreSQL (pgvector 1024-dim chunks)  │
                      └───────────────────┬────────────────────┘
                                          │
                  ┌───────────────────────┴───────────────────────┐
                  ▼                                               ▼
     corpus_type = 'CLINICAL'                       corpus_type = 'PATIENT_FAQ'
   (6 Official CCRAS Manuals)                     (Hospital Handouts & SOPs)
  • Panchakarma Practical Handbook               • What to expect in Panchakarma
  • Evidence Based Ayurvedic Practice            • General dietary preparation
  • STG Dermatological & Metabolic               • OPD timings, billing, what to wear
  • Prakriti Assessment SOP Manual               • Rights, grievances, room escort rules
                  │                                               │
                  ▼                                               ▼
         Staff Portal Only                              Patient Portal Only
  (Doctors, Supervisors, Admins)                       (Verified Patient Session)
```

### 2.2 Patient Portal (`patient-app/`) — Hospital & Panchakarma FAQ Assistant
* **Placement:** Collapsible Floating Drawer / Bottom Navigation tab labeled *"AyurSutra Guide"*.
* **Scope & Capabilities:**
  - Informs patients about logistics, appointment procedures, hospital directions, and general preparatory guidance (e.g., *"How should I prepare for my Abhyanga appointment tomorrow?"* → *"Wear comfortable clothing, avoid heavy meals 2 hours prior, and arrive 15 minutes before your slot."*).
* **Negative Constraints & Hard Fallbacks:**
  - Queries containing personal health inquiries, specific drug doses (e.g., *"How much castor oil should I drink?"*), symptom complaints, or disease treatments are blocked.
  - If blocked or below similarity threshold, returns the exact fixed 4-language fallback:
    > *"This assistant only answers general hospital and preparation guidelines. For medical symptoms, diagnosis, or treatment advice, please consult your duty doctor."*
  - Strict pre-retrieval regex scrub: Any query containing a phone number or UHID returns HTTP 422 immediately.

### 2.3 Staff Portal (`frontend/`) — Clinical Decision Support Assistant
* **Placements:**
  1. **Doctor Consultation Screen:** Drawer at Step 9 for real-time lookups during patient encounters.
  2. **Supervisor Day Planner:** Read-only reference tab to verify SOPs, room prep, and pre-procedure fasting checks.
  3. **Admin Master Hub:** Model 2 corpus management, chunk previews, and evaluation benchmarks.
* **Capabilities:**
  - Answers complex clinical questions grounded strictly in the 6 active CCRAS manuals (e.g., *"What are the contraindications and Snehapana observation rules for Vamana Karma?"*).
  - Generates verifiable answers with active citation chips referencing manual titles, chapters, and sections.
  - Automatic graceful degradation: If host Ollama is unreachable or times out (>15s), the drawer immediately displays the retrieved cited manual excerpts rather than failing.

---

## 3. DATABASE & SCHEMA SPECIFICATIONS

### 3.1 Migration: `0031_ai_portal_integration.py`
Additive migration extending existing Phase 0–5 and v2 tables.

```sql
-- 1. Extend ai_document to support corpus segregation
CREATE TYPE ai_corpus_type AS ENUM ('CLINICAL', 'PATIENT_FAQ');
ALTER TABLE ai_document ADD COLUMN IF NOT EXISTS corpus_type ai_corpus_type NOT NULL DEFAULT 'CLINICAL';
CREATE INDEX IF NOT EXISTS ix_ai_document_corpus ON ai_document(corpus_type) WHERE voided_at IS NULL;

-- 2. Create Patient Pre-Consultation Prakriti Intake table
CREATE TABLE IF NOT EXISTS patient_prakriti_intake (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(64) NOT NULL,
    created_device VARCHAR(64),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by VARCHAR(64),
    version INTEGER NOT NULL DEFAULT 1,
    voided_at TIMESTAMPTZ,
    voided_by VARCHAR(64),
    void_reason_code VARCHAR(32),

    prereg_id UUID REFERENCES patient_preregistration(prereg_id),
    visit_id VARCHAR(32),
    uhid VARCHAR(32),
    form_version VARCHAR(32) NOT NULL DEFAULT 'NIMHANS_BPI_V1',
    answers JSONB NOT NULL,
    who_answered VARCHAR(16) NOT NULL CHECK (who_answered IN ('PATIENT', 'ATTENDANT')),
    acute_illness BOOLEAN NOT NULL DEFAULT FALSE,
    language VARCHAR(8) NOT NULL DEFAULT 'en',
    is_consumed BOOLEAN NOT NULL DEFAULT FALSE,
    consumed_at TIMESTAMPTZ,
    consumed_by VARCHAR(64)
);

CREATE INDEX IF NOT EXISTS ix_prakriti_intake_lookup ON patient_prakriti_intake(uhid, visit_id) WHERE voided_at IS NULL;

-- 3. Add permissions for patient AI operations
INSERT INTO permission (code, description) VALUES
    ('ai:patient_faq', 'Query the patient-facing hospital FAQ assistant'),
    ('prakriti:patient_submit', 'Submit pre-consultation Prakriti questionnaire')
ON CONFLICT (code) DO NOTHING;

-- Assign permissions
INSERT INTO role_permission (role_id, permission_id)
SELECT r.id, p.id FROM role r, permission p 
WHERE r.code = 'RECEPTION' AND p.code = 'prakriti:patient_submit'
ON CONFLICT DO NOTHING;
```

---

## 4. API SPECIFICATIONS & ROUTE CONTRACTS

### 4.1 Patient Portal Endpoints (`/api/v1/patient-app/...`)

#### `POST /api/v1/patient-app/prakriti/intake`
- **Permission:** Public / Patient Session (`patient_app:self`)
- **Headers:** `Idempotency-Key` (UUID)
- **Request Body:**
  ```json
  {
    "prereg_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "uhid": "AS-2026-000042-3",
    "visit_id": "V-261130-0012",
    "form_version": "NIMHANS_BPI_V1",
    "who_answered": "PATIENT",
    "acute_illness": false,
    "language": "kn",
    "answers": {
      "q001": "V", "q002": "K", "q003": "V", "q004": "P",
      "q005": "K", "q006": "V", "q007": "K", "q008": "V",
      "q009": "P", "q010": "V", "q011": "K", "q012": "V",
      "q013": "P", "q014": "K", "q015": "V", "q016": "P",
      "q017": "K", "q018": "V", "q019": "P", "q020": "K",
      "q021": "V"
    }
  }
  ```
- **Validation:**
  - Enforces `NIMHANS_BPI_V1` question keys (`q001`–`q021`). Rejects any unknown or PII keys with HTTP 422.
  - Rejects answers if `who_answered` is missing.
- **Response (HTTP 201):**
  ```json
  {
    "status": "RECORDED",
    "message": "Responses saved successfully. Your doctor will review them during consultation.",
    "intake_id": "a4c28f32-7215-4fa2-938b-d72b53c15f9e",
    "recorded_at": "2026-11-30T15:30:00+05:30"
  }
  ```
  *(Notice: No dosha classifications or probabilities are returned).*

#### `POST /api/v1/patient-app/assistant/faq`
- **Permission:** Public / Patient Session (`patient_app:self`)
- **Headers:** `X-Device-ID`, `Idempotency-Key`
- **Request Body:**
  ```json
  {
    "query": "What should I wear for my Panchakarma treatment tomorrow?",
    "language": "en"
  }
  ```
- **Execution Logic:**
  1. **Scrub Check:** Scans query for phone numbers (`^[6-9]\d{9}$`) or UHID formats. Returns HTTP 422 on match.
  2. **Medical Triage Filter:** Scans query against forbidden clinical intent keywords (`dose`, `medicine`, `take`, `mg`, `syrup`, `pain`, `blood`, `fever`, `vomiting`, `pregnant`, `abortion`). If triggered, returns the medical referral fallback.
  3. **Vector Query:** Searches `ai_chunk` filtered strictly by `ai_document.corpus_type = 'PATIENT_FAQ'` and `status = 'ACTIVE'`.
  4. **Post-Check:** Requires 100% citation against retrieved patient FAQ passages.
- **Response (HTTP 200):**
  ```json
  {
    "answer": "For external therapies like Abhyanga and Swedana, please wear loose, comfortable cotton clothing that can be easily washed, as residual herbal oils may stain fabrics. Bring an extra set of clothing if desired.",
    "citations": [
      {
        "document_title": "Patient Guide to Panchakarma Procedures",
        "section": "General Preparation & Attire"
      }
    ],
    "is_fallback": false
  }
  ```

---

### 4.2 Staff Portal Endpoints (`/api/v1/consultations/...`)

#### `GET /api/v1/consultations/{visit_id}/prakriti-intake`
- **Permission:** `clinical:view`
- **Response (HTTP 200):**
  ```json
  {
    "has_intake": true,
    "intake_id": "a4c28f32-7215-4fa2-938b-d72b53c15f9e",
    "form_version": "NIMHANS_BPI_V1",
    "who_answered": "PATIENT",
    "acute_illness": false,
    "submitted_at": "2026-11-30T14:45:00+05:30",
    "answers": {
      "q001": "V", "q002": "K", "q003": "V", "q004": "P",
      "q005": "K", "q006": "V", "q007": "K", "q008": "V",
      "q009": "P", "q010": "V", "q011": "K", "q012": "V",
      "q013": "P", "q014": "K", "q015": "V", "q016": "P",
      "q017": "K", "q018": "V", "q019": "P", "q020": "K",
      "q021": "V"
    }
  }
  ```

#### `POST /api/v1/consultations/{visit_id}/prakriti/evaluate`
- **Permission:** `ai:prakriti`
- **Request Body:**
  ```json
  {
    "doctor_preliminary_dosha": "VATA",
    "form_version": "NIMHANS_BPI_V1",
    "answers": { "q001": "V", ... }
  }
  ```
- **Backend Flow:**
  1. Stores `doctor_first_value = doctor_preliminary_dosha`.
  2. Calls container `http://ayursutra-ai:8100/predict`.
  3. If model in `model_registry` is `SHADOW`:
     - Inserts a row into `shadow_result` with concordance metrics.
     - Returns `{ "mode": "SHADOW", "advisory_available": false }`.
  4. If model in `model_registry` is `APPROVED`:
     - Returns leading dosha, probabilities, top-3 attributions, and dual-type margin status.

---

## 5. UI/UX IMPLEMENTATION DETAILS

### 5.1 Patient Portal Component: `PrakritiIntakeWizard.tsx`
* **Path:** `patient-app/src/features/prakriti/PrakritiIntakeWizard.tsx`
* **Styling Tokens:** Follows AyurSutra warm-sanctuary palette (`#0E1A17` Dark / `#F4F1EA` Light). Minimum 44 px touch targets for radio options.
* **Component States:**
  1. **Intro Card:** Explains that the 21 questions help understand constitutional tendencies. Clarifies that a doctor performs the actual assessment.
  2. **Metadata Step:** Selects who is answering today (*Self* vs. *Attendant*) and flags current acute fevers/infections.
  3. **Question Card (1 to 21):** Large cards showing translated question text and option chips (`Vata`, `Pitta`, `Kapha` trait descriptions translated into colloquial Kannada/Hindi/Marathi/English without technical jargon).
  4. **Completion View:** Checkmark animation + appointment card. No dosha scores.

### 5.2 Patient Portal Component: `PatientFaqDrawer.tsx`
* **Path:** `patient-app/src/features/assistant/PatientFaqDrawer.tsx`
* **Styling Tokens:** Slide-over modal with pre-defined quick chips:
  - *"What should I bring for my therapy?"*
  - *"How do I pre-book for my family?"*
  - *"Where is the Panchakarma wing located?"*
  - *"What are the fasting rules before Vamana?"*
* **Response Card:** Renders short markdown answers with clear source chips (*"Source: AyurSutra Patient Information SOP"*). Contains zero medical advice.

### 5.3 Staff Portal Component: `DoctorPrakritiReviewCard.tsx`
* **Path:** `frontend/src/components/consultation/DoctorPrakritiReviewCard.tsx`
* **Workflow:**
  - Displays side-by-side comparison of the patient's submitted 21 answers.
  - Radio toggle for doctor's independent assessment: `[VATA | PITTA | KAPHA | DUAL]`.
  - Action button: *"Compare with AI Suggestion"*.
  - When pressed, loads the model attribution cards (e.g. `Top Factors: Emotional reactivity (+1.07), Dry skin (+0.98)`).
  - Prompts doctor: *"Accept AI", "Keep Doctor Assessment", or "Edit"*.

---

## 6. OLLAMA HOST NETWORKING SPECIFICATION

To ensure the Dockerized backend (`ayursutra-backend:4100`) can communicate with the local host Ollama instance (`127.0.0.1:11434`) running `gemma4:e4b` and `qwen3-embedding:0.6b`:

1. **Windows Host Binding:**
   - Ollama must listen on all local adapters.
   - Run in Windows PowerShell:
     ```powershell
     [System.Environment]::SetEnvironmentVariable('OLLAMA_HOST', '0.0.0.0:11434', 'User')
     Stop-Process -Name "ollama" -ErrorAction SilentlyContinue
     Start-Process "ollama" -ArgumentList "serve"
     ```
2. **Docker Compose DNS Mapping:**
   - In `docker-compose.yml`, verify `extra_hosts` maps the host gateway:
     ```yaml
     services:
       ayursutra-backend:
         extra_hosts:
           - "host.docker.internal:host-gateway"
         environment:
           - OLLAMA_BASE_URL=http://host.docker.internal:11434
           - AI_SERVICE_URL=http://ayursutra-ai:8100
     ```

---

## 7. AUTOMATED QUALITY GATES & ACCEPTANCE TESTS

Implement the following automated tests in `backend/tests/test_ai_portal_integration.py` before completing the package:

### Gate 1 — Zero Clinical Leakage in Patient Portal
- [ ] Submitting `POST /api/v1/patient-app/prakriti/intake` stores answers in `patient_prakriti_intake` and returns HTTP 201 without `leading_dosha`, `probabilities`, or `confidence` in the response body.
- [ ] Attempting to pass `uhid`, `name`, or `dob` inside the `answers` dictionary is rejected with HTTP 422.

### Gate 2 — Patient Assistant Medical Triage Wall
- [ ] Sending `"What is the dosage of Triphala Churna for constipation?"` to `/api/v1/patient-app/assistant/faq` triggers the clinical refusal fallback.
- [ ] Sending `"What are hospital OPD timings?"` returns an answer cited from the `PATIENT_FAQ` corpus.
- [ ] Sending a prompt with phone number `"Call me at 9876543210"` is blocked with HTTP 422.

### Gate 3 — Corpus Isolation Verification
- [ ] A query from the Patient Portal FAQ assistant can **never** retrieve chunks where `corpus_type = 'CLINICAL'`.
- [ ] A query from the Doctor Consultation assistant can retrieve both `CLINICAL` and `PATIENT_FAQ` chunks.

### Gate 4 — Doctor-First Consultation Flow
- [ ] Submitting a consultation note without preliminary doctor dosha records `label_source = 'DOCTOR_INDEPENDENT'`.
- [ ] When the model is in `SHADOW` mode, calling the doctor evaluation endpoint writes to `shadow_result` and returns `advisory_available: false`.

---

## 8. WORK PACKAGES & EXECUTION SEQUENCE

Execute in strict order. Stop after each package for verification.

| Package | Content | Done When |
| :--- | :--- | :--- |
| **WP-AI-INT-1** | Database migration `0031_ai_portal_integration.py` adding `corpus_type` to `ai_document`, creating `patient_prakriti_intake`, and seeding permissions. | Migration up and down tests pass cleanly. |
| **WP-AI-INT-2** | Seed `PATIENT_FAQ` corpus documents in `datasets/patient_faq_docs/` and ingest via `ingest_ccras_pdfs.py` with `--corpus-type PATIENT_FAQ`. | Chunks indexed in `ai_chunk` with `corpus_type = 'PATIENT_FAQ'`. |
| **WP-AI-INT-3** | Backend services and routes: `POST /patient-app/prakriti/intake`, `POST /patient-app/assistant/faq`, and consultation intake consumption endpoints. | Pytest suite passes all 4 safety gates. |
| **WP-AI-INT-4** | Patient Portal (`patient-app/`) frontend: `PrakritiIntakeWizard.tsx` and `PatientFaqDrawer.tsx` with 4-language i18n support. | Typecheck passes; zero AI dosha output displayed in patient UI. |
| **WP-AI-INT-5** | Staff Portal (`frontend/`) consultation integration: `DoctorPrakritiReviewCard.tsx` pre-filling patient responses and displaying Doctor-First comparison. | Doctor can view intake, enter diagnosis, and view calibrated attributions. |