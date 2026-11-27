# Package V2-WP0 — Audit and Gap Report

**AyurSutra PRD v2: Production Upgrade (Sync Release)**  
**Date:** 23 November 2026  
**Auditor:** Antigravity (Gemini Flash)  
**Governing Document:** `PRD (1).md` (Version 2.0 · 23 Nov 2026)  
**Status:** Complete — Pending Project Owner Approval  

---

## 1. Executive Summary

In accordance with **Operating Rule 1** of `PRD (1).md` Section 0, this comprehensive audit report documents the current implementation status of the AyurSutra hospital codebase across all 24 required checks. 

### Key Findings:
- **Baseline Test Suite:** **335 automated tests are passing** (50 Frontend Vitest tests across 7 test files, and 285 Backend Pytest tests across the entire suite).
- **Zero-Mock & Scaffolding:** Developer-facing strings, WP codes, and test tags were successfully purged in the Doctor-Ready release. Presenter mode is OFF by default.
- **Data Model:** Core tables (142 relations) exist. PostgreSQL exclusion constraints for zero-overlap reservations (`ex_reservation_patient`, `ex_reservation_resource`) and physiological vitals CHECK constraints are already active.
- **Primary Gaps Identified:**
  1. **Production Boot Guard:** `verify_production_readiness()` exists but is not wired to FastAPI startup lifespan in `backend/app/main.py`.
  2. **First-Run Setup & User Management:** No first-run wizard exists; seed credentials (`Test@123`, `Admin@123`) reside in database migrations and `demo_service.py`.
  3. **Clinical Hardening on Consultation Screen:** In `DoctorConsultationScreen.tsx`, "Sign & Seal" does not invoke the backend API; allergy and pregnancy are non-enforced checkboxes; examination lacks Trividha/Dashavidha panels; and diagnosis selection is unlinked from master data.
  4. **Protocol Templates:** Multi-day course expansion templates (`protocol_template`, `protocol_step`) do not exist.
  5. **Workspace Layout:** No root monorepo workspace configuration exists for shared validation and i18n packages.

---

## 2. Comprehensive 24-Point Audit Matrix

| Item | Spec | Where in repo | Current state | Gap | Fix package |
|---|---|---|---|---|---|
| **1** | Hardcoded logins, passwords, PINs or seed credentials (Phase 0 P0-AUTH-1/2) | `backend/alembic/versions/0005_auth_users_roles_devices.py`<br>`backend/app/services/demo_service.py`<br>`frontend/src/App.tsx`<br>`frontend/src/screens/SignInScreen.tsx` | Migration 0005 seeds `admin` with `Admin@123`. `demo_service.py` seeds 9 accounts with `Test@123`. `App.tsx` contains `SAMPLE_USERS` mapping for Presenter Mode. | In PRODUCTION mode, zero seed accounts or known password hashes may exist. First-run setup wizard needed when zero ADMIN accounts exist. | **V2-WP1** |
| **2** | `staff_id`-like unique handle on `app_user` & column schema (Phase 0 §7) | `backend/app/models/user.py`<br>`backend/app/schemas/user.py` | `AppUser.user_id` (String(64), unique, indexed) serves as the unique handle. Current columns: `id`, `user_id`, `name`, `role_id`, `language`, `active`, `end_date`, `doctor_attributes` (JSONB), `pin_hash`, `failed_count`, `locked_until`, `must_change_pin`, `on_duty`. | Expose `user_id` as `staff_id` in API. Add typed `cadre` enum (`HOD`, `FACULTY`, `MEDICAL_OFFICER`, `PG_SCHOLAR`, `INTERN`), `qualifications`, `council_reg_number`, `reg_valid_until`, `department_id`, `consultation_room_id`, `therapist_gender`, `max_sessions_per_shift`, `attendance_status`, `signature_attachment_id`, `is_bootstrap_default`, `biometric_emp_code`. Add DB CHECK: PG/intern requires `supervising_faculty_id` and `end_date`. | **V2-WP1** |
| **3** | App mode setting & startup guard in PRODUCTION (Phase 2 §3) | `backend/app/models/setting.py`<br>`backend/app/services/demo_service.py`<br>`backend/app/main.py` | Setting `app_mode` exists (`DEMO` or `PRODUCTION`). `verify_production_readiness(session)` validates demo data and fail-closed settings. | `backend/app/main.py` does not call the guard on boot. In PRODUCTION, server must abort or mount only `/health` and Administrator remediation screen. Guard must also check for seed password hashes and active legal consents. | **V2-WP1** |
| **4** | UHID generation, Verhoeff validator, and DB CHECK (Phase 0 P0-ID-1) | `backend/app/services/id_service.py`<br>`backend/app/core/verhoeff.py`<br>`backend/app/models/patient.py` | `generate_uhid` uses row-locked counter and appends Verhoeff check digit (`AS-` + 7 digits + 1 check digit = 8 digits). `validate_uhid()` exists in Python. | `patient` table lacks a database CHECK constraint on format (`CHECK (uhid ~ '^AS-[0-9]{8}$')`). Legacy non-conforming IDs (e.g. `AS-D01-0000640-0`, `AS-2026-0042`) must be converted to `patient_alias` entries without voiding clinical history. | **V2-WP2** |
| **5** | Vitals numeric columns & Fahrenheit to Celsius conversion (Phase 2 §6.2) | `backend/app/models/clinical.py`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | Database `vitals` table already has separate numeric columns (`systolic_bp`, `diastolic_bp`, `pulse_bpm`, `weight_kg`, `height_cm`, `bmi`, `temperature_c`, `spo2_percent`, `random_blood_sugar_mg_dl`) and CHECK constraints. | In `DoctorConsultationScreen.tsx`, vitals are currently mock state (`useState`) without input fields, °F to °C auto-conversion, or automated BMI calculation. | **V2-WP2** |
| **6** | Tri-state allergy & pregnancy status, consultation sign blocking (Phase 2 §6.2) | `backend/app/models/clinical.py`<br>`backend/app/services/clinical_service.py`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | Tables `patient_allergy_status` and `pregnancy_status` exist. In backend, `check_prescription_safety` checks allergy, but only if prescriptions exist. `sign_consultation` never checks pregnancy status! | Enforce tri-state allergy (`NO_KNOWN_ALLERGIES`, `UNKNOWN`, `RECORDED_LIST`) and pregnancy (`NOT_PREGNANT`, `PREGNANT`, `LACTATING`, `UNKNOWN`) as mandatory to sign. Block sign in backend and frontend if either is unset. Add red allergy banner across Consultation, Pharmacy, Ward, and Tablet. | **V2-WP2** |
| **7** | Coded & versioned examination panels vs free text (Phase 4 §4) | `backend/app/models/rules_forms.py`<br>`backend/app/services/form_engine.py`<br>`frontend/src/ui/components/AyurvedicExamPanel.tsx`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | Form engine supports versioned schemas (`FormDefinition`) and answers (`FormAnswer`, `ExamRecord`). `AyurvedicExamPanel.tsx` has Ashtavidha fields as local fallback. | Missing panels for Trividha, Dashavidha, Agni, Koshtha, and Ama. No side-by-side display of previous visit findings. Exam answers are not saved to `record_examination` upon consultation sign. | **V2-WP2** |
| **8** | Coded diagnosis (primary + 3 secondary, provisional/confirmed) & dual mapping (Phase 2 §6.3) | `backend/app/models/clinical.py`<br>`backend/app/services/clinical_service.py`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | `Diagnosis` table has `icd11_code` and `namaste_code`. `DiagnosisEntry` has `is_primary`, `diagnosis_type`, `modern_code`. | `sign_consultation` does not block if primary diagnosis is missing. `DoctorConsultationScreen.tsx` has hardcoded static diagnosis cards without search or autocomplete against master catalogue. | **V2-WP2** |
| **9** | Structured prescription: CAPITAL names, dose/unit/route/anupana, Schedule E(1) guard, print with reg number and QR (Phase 2 §6.3, §7) | `backend/app/models/clinical.py`<br>`backend/app/services/print_service.py`<br>`backend/app/services/clinical_service.py`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | `PrescriptionLine` has `medicine_code`, `dose`, `timing`, `anupana`, `duration_days`. `print_service.py` renders A4 prescription sheet with zero-PII QR. | `Medicine` lacks `is_schedule_e1`, `dosage_form`, `statutory_shelf_life_months`. `PrescriptionLine` lacks explicit `unit`, `route`, and coded `sevana_kala_code`. `sign_consultation` does not enforce Schedule E(1) numeric duration. Prescription sheet does not print doctor qualification, registration number, or EN/HI Schedule E(1) caution text. | **V2-WP2** |
| **10** | PG and intern co-sign lock (`PENDING_FACULTY_SIGNOFF`) & Not-this-patient reversal (Phase 2 §6.1, §6.4) | `backend/app/services/clinical_service.py`<br>`backend/app/models/clinical.py`<br>`frontend/src/screens/DoctorHomeScreen.tsx`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | Backend has `reverse_call_patient()` (`NOT_THIS_PATIENT`) and `faculty_cosign_consultation()`. | In frontend `DoctorConsultationScreen.tsx`, there is no "Not this patient" reversal button. In `DoctorHomeScreen.tsx`, there is no "To Sign" co-sign list for faculty to approve pending PG notes. | **V2-WP2** |
| **11** | Live fan-out on sign (Needs Scheduling & Pharmacy Queue) (Phase 2 §6.5) | `backend/app/services/clinical_service.py`<br>`backend/app/services/live_channel.py`<br>`frontend/src/screens/DoctorConsultationScreen.tsx` | Faculty sign sets `pl.status = 'APPROVED'` and `visit.status = 'CONSULT_DONE'`, emitting a generic audit log event. | `DoctorConsultationScreen.tsx` does not call `POST /consultations/{id}/sign`. No WebSocket notification is broadcast to `opd_queue` or `pharmacy_queue` topics. | **V2-WP2** & **V2-WP7** |
| **12** | Resource types, constraints, and washroom resources (Phase 2 §8, Phase 3 §4) | `backend/app/models/scheduling.py`<br>`backend/app/services/depth_scheduler_service.py` | `Resource` types (ROOM, THERAPIST, EQUIPMENT, WASHROOM). Exclusion constraints `ex_reservation_patient` and `ex_reservation_resource` prevent double-booking. `washroom_type` (NONE, ATTACHED, SHARED_POOL) exists. | Auto-booking of the 4 segments (THERAPY, WASHROOM, CLEANING, BUFFER) needs to be integrated with protocol template expansion. | **V2-WP5** |
| **13** | Protocol templates (multi-day courses): data vs hardcoded (Phase 3 §5.6) | `backend/app/models/depth_scheduling.py`<br>`backend/app/services/depth_scheduler_service.py` | Phase 3 depth scheduler handles change sets and disruptions, but multi-day sequences are created ad-hoc. | Tables `protocol_template` and `protocol_step` do not exist. Template-based proposal engine (`POST /scheduler/protocols/propose`) and rule-approval requirement for templates are missing. | **V2-WP5** |
| **14** | Session states, therapist tablet, offline queue, conflict list (Phase 2 §9, Phase 0 §6.7a) | `backend/app/models/floor.py`<br>`backend/app/models/sync.py`<br>`backend/app/services/floor_service.py`<br>`frontend/src/offline/queue.ts`<br>`frontend/src/screens/TherapistHomeScreen.tsx` | Session state transitions, precheck verification, and offline queue manager exist. Tablet screens have enlarged touch targets. | Enforce minimum 72px button height across all therapist tablet controls. Ensure offline sync conflicts surface to supervisor with clean resolution workflow. | **V2-WP5** |
| **15** | Vega, Basti, shuddhi, adverse event review, clearance hard stop (Phase 4 §5–6) | `backend/app/models/clinical_depth.py`<br>`backend/app/services/adverse_service.py`<br>`backend/app/services/procedure_records.py`<br>`frontend/src/ui/components/VegaBastiModal.tsx`<br>`frontend/src/ui/components/ShuddhiAssessmentView.tsx` | Vega counting, Basti timing/retention, Shuddhi grading, and Adverse event clearance workflows are fully implemented and passing tests. | One-click pre-filled pharmacovigilance ADR report PDF generator is missing. | **V2-WP6** |
| **16** | Form engine and rule approval pipeline (Phase 4 §4, Phase 0 P0-SET-3/4) | `backend/app/models/rules_forms.py`<br>`backend/app/services/form_engine.py`<br>`backend/app/services/rule_service.py` | Versioned form definitions and rule sets exist with DRAFT -> APPROVED -> RETIRED pipeline, JSON schema validation, test bench runner, and override logs. | Need to wire form engine to protocol templates (V2-WP5) and coded clinical examination panels (V2-WP2). | **V2-WP2** & **V2-WP5** |
| **17** | Duplicate scoring, merge, downtime ranges, token, slip, queue (Phase 1) | `backend/app/services/duplicate_service.py`<br>`backend/app/services/merge_service.py`<br>`backend/app/services/id_service.py`<br>`backend/app/services/visit_service.py`<br>`backend/app/services/print_service.py`<br>`frontend/src/screens/ReceptionHomeScreen.tsx` | Phonetic/trigram duplicate scoring, patient merge with alias preservation, downtime counters, 80mm slip printing, and OPD queue exist. | Reception screen lacks the Online Arrivals queue tab for reviewing pre-registrations with verbal verification checkbox. | **V2-WP4** |
| **18** | Live channel topics & Waiting-Room TV display route (Phase 0 P0-LIVE-1, Phase 1 §6) | `backend/app/services/live_channel.py`<br>`backend/app/api/v1/sync_live.py`<br>`frontend/src/offline/liveChannel.ts`<br>`frontend/src/screens/WallBoardScreen.tsx` | WebSocket manager broadcasts generic event updates. `WallBoardScreen.tsx` provides an internal queue monitor. | `live_channel.py` lacks topic filtering (`reception_prereg_updates`, `opd_queue:{dept}`, `tv_display:{dept}`, `doctor_queue:{dept}`, `pharmacy_queue`, `ipd_beds`). Dedicated TV route `/display/opd-queue` bound to wall-screen device is missing. | **V2-WP4** |
| **19** | Roles and permission declarations (Phase 0 §5.2) | `backend/app/models/role.py`<br>`backend/app/models/permission.py`<br>`backend/app/services/permission.py` | 134 permissions defined. 7 roles in DB (including legacy `ACCOUNTANT` and `RESEARCHER`). | Purge/deactivate legacy roles in DB. Add new permissions: `user:manage`, `pharmacy:dispense`, `oil:manage`, `ipd:admit`, `ipd:round`, `lab:order`, `lab:result`, `patient_app:self`, `prereg:view`, `prereg:verify`, `dpdp:manage`, `report:quality`. | **V2-WP1** |
| **20** | Developer text on screens, white gaps, dead buttons, role switcher, connection state (Doctor-Ready §3, §10) | `frontend/src/App.tsx`<br>`frontend/src/screens/*.tsx`<br>`frontend/tests/doctor_ready_quality_gates.test.tsx` | Scaffolding purged. Presenter mode OFF by default. Connection status indicator has 4 states (`connected`, `reconnecting`, `polling`, `offline`). 14 quality gate tests pass. | In `DoctorConsultationScreen.tsx`, "Sign & Seal" button only shows a toast; "Not this patient" button is missing; allergy/pregnancy controls are incomplete. | **V2-WP1** & **V2-WP2** |
| **21** | Four-language completeness and clipping (Doctor-Ready §10) | `frontend/src/i18n/translations.ts`<br>`backend/app/services/translation_service.py` | Multilingual catalog supports `en`, `kn`, `hi`, `mr` for core UI screens. | i18n catalog is isolated inside `frontend/` instead of a shared monorepo package `packages/shared-i18n/`. Sevana kala meal timings, DPDP consent, and patient instructions need 4-language coverage. | **V2-WP3** |
| **22** | Health, backup, restore, clock check (Phase 0 §6.12) | `backend/app/api/v1/health.py`<br>`backend/app/api/v1/ops.py`<br>`backend/app/models/backup_log.py` | `/health`, `/api/v1/health`, `/api/v1/ops/system-health`, `/clock-check`, and `/backup/status` are all implemented and verified. | Expose backup status and clock drift directly on Administrator System Status screen. | **V2-WP1** |
| **23** | Test suite baseline & pass rate (Phase 0 §11) | `frontend/tests/`<br>`backend/tests/` | **335 tests passing** (50 Frontend Vitest + 285 Backend Pytest). Zero failures, zero skipped. | Ensure all 335 existing tests remain green across all V2 packages. | **Baseline (Recorded)** |
| **24** | Folder layout & package manager setup (monorepo workspace) (Phase 0 P0-ENV-1) | Project root `d:\DL` | `frontend/` has its own `package.json`. No root workspace file exists. | Create root workspace configuration (`package.json` workspaces or `pnpm-workspace.yaml`) linking `frontend/`, `patient-app/`, `packages/shared-validation/`, and `packages/shared-i18n/`. | **V2-WP3** |

---

## 3. Reuse List (Existing Tables, Routes & Components to Extend)

### 3.1 Database Tables to Extend
- `app_user`: Add `must_change_password`, `job_title`, `cadre`, `qualifications`, `council_reg_number`, `reg_valid_until`, `department_id`, `consultation_room_id`, `therapist_gender`, `max_sessions_per_shift`, `attendance_status`, `signature_attachment_id`, `is_bootstrap_default`, `biometric_emp_code`. Add CHECK constraint for PG/intern.
- `patient`: Add format check constraint for Verhoeff UHID.
- `patient_alias`: Retain and link old non-conforming IDs (`AS-2026-0042`, `AS-D01-0000640-0`).
- `vitals`: Extend with automated BMI trigger and °F to °C conversion logic.
- `patient_allergy_status`: Enforce tri-state enum (`NO_KNOWN_ALLERGIES`, `UNKNOWN`, `RECORDED_LIST`).
- `pregnancy_status`: Enforce tri-state enum (`NOT_PREGNANT`, `PREGNANT`, `LACTATING`, `UNKNOWN`).
- `diagnosis`: Extend with dual-mapping columns (`namaste_code`, `icd11_tm2_code`, `icd10_code`).
- `diagnosis_entry`: Enforce primary diagnosis validation upon consultation sign.
- `medicine`: Add `generic_name_caps`, `dosage_form`, `statutory_shelf_life_months`, `is_schedule_e1`, `default_anupana_code`, `default_sevana_kala_code`.
- `prescription_line`: Add `dose_unit`, `route`, `sevana_kala_code`.
- `procedure`: Add `oil_consumption_ml` (nullable).
- `consent_form_version` & `consent_record`: Add DPDP consent categories and minor guardian fields.
- `reservation`: Retain existing `btree_gist` exclusion constraints.
- `setting`: Add module switches (`patient_app`, `messaging`, `pharmacy`, `ipd`, `lab`, `quality`).

### 3.2 Backend Services & Endpoints to Extend
- `demo_service.py` -> `verify_production_readiness`: Extend with seed password hash scan, active consent check, and presenter mode check.
- `main.py`: Add lifespan startup check calling `verify_production_readiness()`.
- `clinical_service.py` -> `sign_consultation`: Enforce allergy, pregnancy, primary diagnosis, and Schedule E(1) duration before signing.
- `live_channel.py`: Add topic-based subscription and broadcast support.
- `print_service.py`: Add doctor registration number, qualifications, and Schedule E(1) caution text to prescription sheet.

### 3.3 Frontend Components to Extend
- `DoctorConsultationScreen.tsx`: Connect to live sign API, add tri-state allergy/pregnancy selectors, add coded diagnosis search, and add "Not this patient" button.
- `DoctorHomeScreen.tsx`: Add "To Sign" co-sign list for faculty.
- `ReceptionHomeScreen.tsx`: Add "Online Arrivals" tab for pre-registration intake.
- `AdminHomeScreen.tsx`: Add named user creation, temporary credential generation, in-person PIN reset, and module feature toggles.
- `TherapistHomeScreen.tsx`: Ensure all touch action targets are >= 72px.

---

## 4. New List (Components, Tables & Services to Create)

### 4.1 New Directories
- `docs/v2/`: V2 reports and audit logs.
- `packages/shared-validation/`: Shared phone validation, Verhoeff validator, vitals physiological limits, time rules.
- `packages/shared-i18n/`: Shared translation dictionaries for `frontend/` and `patient-app/`.
- `patient-app/`: Mobile-first PWA for patient self-registration and live queue pass.
- `relay-service/`: Outbound-only relay staging service for remote pre-registrations.
- `deploy/docker-compose.relay.yml`: Relay deployment stack.

### 4.2 New Database Tables
- `department`: Code, names_i18n, opd_room_prefix, has_ipd_ward, active.
- `patient_preregistration`: Staging table for kiosk and remote patient registrations.
- `patient_family_account` & `patient_family_member`: Grouping for family profiles.
- `dpdp_rights_request`: Tracking for DPDP access, correction, erasure, and grievance tickets.
- `protocol_template` & `protocol_step`: Versioned multi-day Panchakarma protocols.
- `stock_batch` & `stock_ledger`: Pharmacy FEFO inventory management (M2).
- `pharmacy_dispense`: Dispense logs with Schedule E(1) caution stamps (M2).
- `patient_oil_custody`: Patient-brought oil locker tracking and consumption ledger (M2).
- `ward`, `ward_bed`, `ipd_admission`: Inpatient bed management and admissions (M3).
- `lab_order`, `lab_result`: Laboratory orders and critical abnormal result tracking (M3).

### 4.3 New API Routes
- `POST /api/v1/bootstrap/initialize`: First-run setup wizard (single-use setup token).
- `POST /api/v1/admin/users/bulk-import`: CSV staff bulk import with dry-run preview.
- `POST /api/v1/auth/change-password`: First sign-in mandatory password change.
- `POST /api/v1/patient-app/*`: Kiosk/mobile patient authentication, pre-registration, and dashboard.
- `GET/POST /api/v1/reception/preregistrations/*`: Arrival verification, duplicate screening, and atomic check-in.
- `POST /api/v1/scheduler/protocols/propose`: Template-based 4-segment proposal engine.
- `POST /api/v1/pharmacy/*`: FEFO dispensing and oil custody tracking (M2).
- `POST /api/v1/ipd/*`: Ward bed allocation and verified discharge summary PDF (M3).
- `GET /display/opd-queue`: Dedicated Waiting-Room TV queue screen.

---

## 5. Risk List & Additive Mitigation Strategy

| Risk | Impact | Additive Mitigation |
|---|---|---|
| **Non-Verhoeff UHIDs in existing DB** | Adding strict CHECK `chk_patient_uhid_format` will fail on existing rows (`AS-2026-0042`, `AS-D01-0000640-0`). | **Do NOT delete or rewrite historical rows.** Create `patient_alias` records mapping existing UHIDs to newly minted Verhoeff UHIDs. Apply the DB CHECK constraint using `NOT VALID` initially or ensure constraint applies only to newly inserted rows. |
| **Purging ACCOUNTANT & RESEARCHER Roles** | Foreign key constraints from test runs or user records might cause migration failures. | **Additive deactivation:** Set `active = false` on legacy role rows and revoke permissions rather than executing a hard SQL `DELETE CASCADE`. |
| **Vitals Table Migration** | Risk of losing data if attempting to alter existing column types. | Existing `vitals` table already has the target numeric columns. Add missing columns (`rbs_mgdl`, `diastolic_mmhg` alias) as additive nullable columns with backfill. |
| **FastAPI Startup Failure on Guard** | In strict PRODUCTION mode, if any check fails, backend might crash in a reboot loop. | Implement fail-safe startup: if guard fails, FastAPI does **not** crash; instead, it enters `REMEDIATION_MODE`, mounting only `/health` and `/api/v1/admin/remediation` with clear, human-readable blocker descriptions. |

---

## 6. Test Baseline

Before any V2 package changes were introduced, the full test suite was executed against the live system.

### 6.1 Frontend Test Suite
- **Command:** `npm --prefix "frontend" test -- --run`
- **Runner:** Vitest v2.1.9 (JSDOM environment)
- **Result:** **50 / 50 passed** (7 test files, 100% pass rate)
  - `tests/sync.test.ts` (4 passed)
  - `tests/phase3_screens.test.tsx` (4 passed)
  - `tests/phase4_clinical_depth.test.tsx` (9 passed)
  - `tests/interface.test.tsx` (11 passed)
  - `tests/App.test.tsx` (4 passed)
  - `tests/doctor_ready_quality_gates.test.tsx` (14 passed)
  - `tests/phase5_ai_governance.test.tsx` (4 passed)
- **Duration:** 5.83s

### 6.2 Backend Test Suite
- **Command:** `.\.venv\Scripts\python.exe -m pytest backend/tests/ -q`
- **Runner:** Pytest 8.x (PostgreSQL 16 active database connection)
- **Result:** **285 passed, 185 deprecation warnings in 121.11s** (0 failed, 0 skipped)
  - Tests covering Phase 0 foundation, Phase 1 reception/merge, Phase 2 clinical safety, Phase 3 scheduling depth, Phase 4 clinical depth/adverse events, Phase 5 AI governance.

### 6.3 Combined Baseline Total
- **Total Automated Tests:** **335 tests passed**, 0 failed, 0 skipped.
- **Rule 10 Compliance:** This baseline will be re-verified before and after every subsequent work package.

---

## 7. Package Sequence & Execution Order

Per **Operating Rule 5** and Section 15 of `PRD (1).md`, work packages must be executed strictly in order, stopping after each package for owner sign-off:

1. **V2-WP0:** Audit and gap report (`docs/v2/GAP_REPORT.md`) — **COMPLETED** (Pending Approval).
2. **V2-WP1:** Production guard additions, first-run wizard, Administrator staff management, credential profile fields, forced password change, in-person reset, bulk CSV, end-date expiry job, shared-tablet Switch user, permission matrix.
3. **V2-WP2:** Clinical safety hardening: Verhoeff UHID DB check & alias migration, vitals interactive entry & °F/°C conversion, tri-state allergy & pregnancy sign blocking, coded & versioned exam panels, master diagnosis selection, structured prescription with CAPITAL names, Schedule E(1) guard, PG co-sign lock & faculty queue, "Not this patient" reversal, live fan-out on sign.
4. **V2-WP3:** `patient-app/`, shared monorepo packages (`shared-validation`, `shared-i18n`), 4 languages & audio mode, family profiles, DPDP consent & minor flow, booking ref & zero-PII QR, LAN kiosk intake.
5. **V2-WP4:** `relay-service/`, `relay_sync_worker`, SMS adapter with offline fallback, Reception Online Arrivals queue, verbal confirmation check-in, Waiting-Room TV route (`/display/opd-queue`).
6. **V2-WP5:** Protocol templates (`protocol_template`, `protocol_step`), template rule approval, 4-segment proposal engine, attached vs shared washroom allocation, therapist tablet 72px buttons, offline queue conflict workflow.
7. **V2-WP6:** Clinical depth verification, void-with-reason, adverse event sitting lock, pharmacovigilance ADR report PDF export.
8. **V2-WP7:** Module M2 — In-house pharmacy FEFO dispensing queue, dual oil custody (hospital store + patient-brought locker), auto-deduct on End Session, Schedule E(1) caution printing in EN/HI.
9. **V2-WP8:** Module M3 — IPD admission, ward & bed live board, nurse vitals chart, lab orders & critical abnormal results, verified discharge summary PDF.
10. **V2-WP9:** Module M4 — Quality dashboard, statutory registers (daily census, Panchakarma register, adverse events, cleaning log), ABDM entry point, full-loop verification across all 7 Quality Gates (G1–G7).

---

*Report authored and committed to `docs/v2/GAP_REPORT.md` on 23 Nov 2026.*
