# AyurSutra Remaining Gaps & Operational Notes

Date: 2026-12-03

## 1. Test Execution Limitations & Environment Notes

1. **Patient Portal Authenticated UI Walkthrough:**
   - [CareSummaryScreen.tsx](file:///d:/DL/patient-app/src/screens/CareSummaryScreen.tsx) compiled cleanly (`tsc && vite build`), its backend endpoints (`/patient-app/care-summary` & `/patient-app/discharge/{id}/pdf`) passed in [test_phase5_hospital_ops.py](file:///d:/DL/backend/tests/test_phase5_hospital_ops.py), and `:5180` served the OTP login landing page cleanly without console/network errors in Chrome (`49a3e6c5-9437-423d-9953-fc0104a0a974`). Interactive post-OTP navigation inside Chrome was not executed because no fake OTP bypass was invoked.

2. **Full-Directory `pytest` Isolation Behavior:**
   - In a combined run of all legacy tests (`task-17165`: 295 passed, 42 failed), failures were driven by two non-isolated behaviors when running all files together against one shared database:
     - Destructive migration tests (`test_wp_ai_int_1_migration.py` asserting revision `0031_ai_portal_integration` vs current `0034_phase5_hospital_ops`, and [test_migration_cycle.py](file:///d:/DL/backend/tests/test_migration_cycle.py) running `alembic downgrade base`) reset tables/seed rows needed by Phase 1 and Phase 2 tests.
     - Authentication lockout/PIN-mutation tests (`test_auth.py`) and qualification-mutation tests (`test_phase3`) mutate shared user/therapist records in PostgreSQL if not reset afterward.
     - `test_ai_real_data_pipeline.py` tests (`test_7`, `test_8`) require pre-configured governance model owner records (`prakriti_ann`).

## 2. Out-of-Scope / Future Hospital Modules

1. **Full Billing Ledger, Invoicing & Pharmacy Inventory:**
   - Discharge billing clearance is implemented via configurable `ipd.require_billing_clearance` and Reception/Billing clearance marking (`POST /ipd/admissions/{admission_ref}/billing-clear`), rather than a full itemized hospital billing ledger, TPA claims workflow, or automated pharmacy stock deduction module.
2. **Cross-Origin Discharge PDF Link Auth:**
   - Doctor Portal downloads `/ipd/admissions/{id}/discharge/pdf` using session cookies (`credentials: "include"` when opened on same-site LAN); if deployed across different origins where cookies are `SameSite=Lax`, direct `<a target="_blank">` links should match API origin or fetch as Blob similar to `patientApi.downloadDischargePdf` in [api.ts](file:///d:/DL/patient-app/src/services/api.ts).
