# AyurSutra End-to-End Workflow Test Report

Date: 2026-12-03
Environment: Rebuilt Docker Compose stack (`backend` `:4100`, `frontend` `:5179`, `patient_app` `:5180`, `ai_service` `:8100`, PostgreSQL `db` `:5439`) at Alembic head `0034_phase5_hospital_ops`.

## 1. Frontend Build Verification

| Application | Command | Result | Output Summary |
| :--- | :--- | :--- | :--- |
| Staff Portal (`frontend`) | `npm run build` (`tsc && vite build`) | PASSED (exit 0) | 1611 modules transformed; built locally & rebuilt inside Docker image `ayursutra-frontend` |
| Patient Portal (`patient-app`) | `npm run build` (`tsc && vite build`) | PASSED (exit 0) | 1607 modules transformed; built locally & rebuilt inside Docker image `ayursutra-patient_app` |

## 2. Live Browser UI Verification (`http://localhost:5179` & `http://localhost:5180`)

Executed via live Chrome browser subagent (`49a3e6c5-9437-423d-9953-fc0104a0a974`, host-verified origins `http://localhost:5179`, `http://localhost:5180`, zero console errors and zero failed network requests after permission fix):

| Role / Screen | Live UI Checks Verified | Result |
| :--- | :--- | :--- |
| Doctor (`doctor_01`) | `Shuddhi & Suraksha` tab (Pending Shuddhi Grading, Completed Assessments, Ayush Suraksha Register), `IPD & Discharge` tab (6 available beds `BED-F201`..`BED-S302`, IPD Admissions), and Consultation `Follow-up` date picker | PASSED |
| Dietician (`dietician_01`) | `/auth/login` + `/auth/me -> 200`, `Clinical Nutrition & Samsarjana Krama` (`Candidates` & `Prescribed Diet Plans`), and `New Diet / Samsarjana Plan` 5-day Samsarjana modal (`Day 1 · Peya` .. `Day 5 · Krita Mamsarasa`) | PASSED |
| Nurse (`nurse_01`) | `/auth/login` + `/auth/me -> 200`, `IPD Nursing Station & Ward Board` rendering all 6 beds (`BED-F201`..`BED-S302`), and `Admitted Inpatients` tab | PASSED |
| Reception (`reception_01`) | `Follow-Up Tracker` tab (`GET /followups?status=ALL -> 200`, `GET /ipd/wards-beds -> 200`), IPD Bed Availability card (`Available: 6 · Occupied: 0 · Cleaning: 0`), and follow-up list | PASSED |
| Admin (`admin`) | `Hospital Settings` displaying `Ayush Suraksha Safety Governance (Counts Only · Zero Clinical PII)` and `Require IPD Billing Clearance Before Discharge` toggle | PASSED |
| Patient Portal (`:5180`) | HTTP 200 page load rendering mobile OTP authentication flow without console or network errors (logged-out landing check; authenticated portal paths tested via `test_phase5_hospital_ops.py`) | LOADED CLEANLY |

## 3. Live Docker HTTP End-to-End Verification (`e2e_stage_e.py`)

Executed against running containers (`http://localhost:4100/api/v1`, `:5179`, `:5180`) after final fixes:

| Workflow Step | Scenario Verified | Outcome |
| :--- | :--- | :--- |
| Health & Static UI Serving | `:4100/health`, `:5179`, `:5180` | PASSED — all returned HTTP 200 |
| 7-Role Auth & Server RBAC | Login for all 8 accounts (`doctor_01`, `doc_faculty`, `reception_01`, `supervisor_01`, `therapist_01`, `dietician_01`, `nurse_01`, `admin`), `/auth/me -> 200` for `dietician_01` & `nurse_01`, RBAC `403` denials, Admin zero-PII counts | PASSED |
| OPD Consultation -> Panchakarma & Follow-Up | Patient reg (`StageE E2E Devi`), `GENERAL_TREATMENT` & `DATA_NOTICE` consents, `/visits` check-in, Allergies, Pregnancy, Vitals (`36.8°C`), Vamana checklist + `follow_up_date` consultation signed (`C-261203-0051`) -> `FollowUpPlan` (`FUP-261203-5ADB12`) | PASSED |
| Panchakarma Scheduling & Ayush Suraksha Hold | Supervisor `/needs-scheduling` -> `/proposal` -> `/accept` -> `/floor/consents`; Therapist `ARRIVED` -> `MODERATE` adverse event -> `is_blocked: true` -> Doctor 1st review -> Same Doctor 2nd review rejected `400` (`DISTINCT_FACULTY_REQUIRED`) -> Senior Faculty 2nd review & `CONTINUE` clearance releasing `HOLD` -> `COMPLETED` | PASSED |
| Shuddhi -> Dietician Samsarjana Krama | Doctor assessed `PRAVARA` grade -> Dietician created `SAMSARJANA_KRAMA` diet plan (7-day 3-Annakala schedule) | PASSED |
| IPD Admission -> Nurse Care -> Discharge PDF -> Follow-Up Check-in | Admit (`IPD-261203-D9343A`) -> concurrent collision `409`; Nurse vitals + MAR `GIVEN`; `ipd.require_billing_clearance=true` blocked discharge `409` -> Reception `/billing-clear` -> Discharge Finalized -> A4 PDF downloaded (`2252 bytes`, `%PDF-`) -> Nurse marked bed `CLEANING -> AVAILABLE` -> Reception checked in `FUP-261203-5ADB12` (`Token #35`) | PASSED |

## 4. Backend Automated `pytest` Results (Run After Final Code Edits)

| Scope | Command / Suites | Result |
| :--- | :--- | :--- |
| **Phase 1–5 Integrated Suites** | `test_phase1_opd_stabilization.py` (4), `test_phase2_panchakarma_e2e.py` (2), `test_phase2_vitals_allergy_pregnancy.py` (4), `test_phase3_availability_and_washroom.py` (4), `test_phase3_absence_and_vip.py` (4), `test_phase4_milestone4a.py` (8), `test_phase4_milestone4b.py` (9), `test_phase5_hospital_ops.py` (4) | **39 passed, 0 failed in 18.66s** |
| **Core Auth, RBAC, Admin & V2 Suites** | `test_admin_console.py`, `test_auth.py`, `test_backend_health.py`, `test_permissions.py`, `test_v2_wp1_staff_and_guard.py`, `test_v2_wp2_clinical_safety.py`, `test_v2_wp3_patient_kiosk.py`, `test_v2_wp4_reception_and_tv.py` | **61 passed, 0 failed in 26.77s** |
