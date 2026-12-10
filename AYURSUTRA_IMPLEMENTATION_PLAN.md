# AYURSUTRA — MASTER IMPLEMENTATION PLAN

**Date:** 2026-12-02  
**Baseline Backup:** `d:\DL\backups\ayursutra_backup_20261202_153251.sql` (~19.6 MB full PostgreSQL dump prior to any code/schema modifications).  
**Alembic Head at Baseline:** `0031_ai_portal_integration` (147 tables).

---

## Verified Discrepancies Found Between Initial Audit and Actual Code

1. **`RoleHomeScreenRouter` Prop Omission (Root Cause of 401/Disconnected Portals):**
   - `RoleHomeScreenRouter.tsx` passed `apiBase` & `deviceHeaders` ONLY to `DoctorHomeScreen` and `ReceptionHomeScreen`. It omitted them from `SupervisorHomeScreen`, `TherapistHomeScreen`, and `AdminHomeScreen`.
   - Sub-screens (`DayPlannerTimelineScreen`, `WallBoardScreen`, `FloorTherapistScreen`, `TherapistRosterScreen`, `PatientsToInformScreen`) also omitted `credentials: "include"` and/or `deviceHeaders`, causing `401 Unauthorized` which UI catch/else blocks swallowed into fake `"Published successfully"` banners or `"Sunita"`/`"Deepa Hegde"` mock arrays.
2. **`AdminHomeScreen` Staff List Response Mismatch:**
   - `GET /api/v1/admin/users` returns a JSON array (`list[AdminUserItem]`), whereas `AdminHomeScreen.tsx` checked `data.users`, keeping the table stuck on 6 hardcoded mock rows.
3. **Consultation `Plan` -> Scheduling `Course` Disconnect:**
   - `clinical_service.py` (`sign_consultation`, `faculty_cosign_consultation`) sets `Plan.status = "APPROVED"`, but never creates a `Course(status="PROPOSED")` row—leaving `/scheduling/needs-scheduling` empty even when plans exist.
   - `DoctorHomeScreen.tsx` also never submits `plans` in its `POST /clinical/visits/{visit_id}/consultation` payload and instead keeps two hardcoded sample rows in React state.
4. **Phase 2/3/4 Backend Bugs Discovered:**
   - `depth_scheduling.py`: missing imports for `Consultation` (`mark_missed`) and `TherapistProfile` (`get_therapist_roster`); `insert-vip/confirm` moves displaced sessions but never inserts the VIP patient's own `Course`/`Session`/`Reservation`; `inform-tasks` permission (`inform:view`) omitted `SUPERVISOR`.
   - `clinical_depth.py`: 19 duplicate route definitions (lines 601–1172); unseeded permission codes (`procedure:view`, `clinical:sign`); `THERAPIST` lacks `procedure:record_vega`, `procedure:record_basti`, `procedure:record_postvitals`; `ADMIN` lacks `adverse:view`; `procedure_records.py` uses `json.loads` without importing `json` and calls `session.flush()` without `session.commit()`.
   - `Patient` model already defines `@property full_name` and `@property primary_language`, whereas `PatientInformTask` creation passed `pat.phone` (which does NOT exist as a column/property on `Patient`).
   - `scheduling` seed data lives only in `demo_service.py` (where `therapist_01` / Ramesh Naik had `user_id=None` on `THER-01`!).

---

## Stage Execution Checklist

### Stage A — Initial Inspection & Backup (DONE)
- [x] Inspect repository layout, Docker services, 147 DB tables, Alembic migrations, routers, services, and frontend/patient portals.
- [x] Full PostgreSQL backup to `d:\DL\backups\ayursutra_backup_20261202_153251.sql`.
- [x] Verify all mock/demo data vs operational queries.
- [x] Create `AYURSUTRA_IMPLEMENTATION_PLAN.md` and `AYURSUTRA_IMPLEMENTATION_PROGRESS.md`.

### Stage B — Phase 1: Stabilize & Correct Existing OPD
- [ ] **1.1 Vitals Persistence & Unit Conversion:** Add respiratory rate column (`0032` migration), persist `POST /clinical/visits/{visit_id}/vitals` on save/sign, add `GET /clinical/patients/{uhid}/vitals` & visit vitals lookup, fix °C/°F toggle to convert displayed value cleanly without corrupting Celsius storage, preserve historical vitals with abnormal flag indicators.
- [ ] **1.2 Allergy Assessment (Zero Default Sample):** Remove `"Sesame (Tila)"` default; support `"NOT_ASSESSED"` / `"NO_KNOWN_ALLERGIES"` / `"ALLERGIC"` (`RECORDED_LIST`) / `"UNABLE_TO_CONFIRM"` with substance/medication, reaction, severity, notes, recorder & timestamp; load existing patient allergies from `GET /clinical/patients/{uhid}/allergies`; allow confirm/update with audit history; block signing unless explicitly assessed/confirmed.
- [ ] **1.3 Real Previous Visits / Clinical History:** Build `GET /clinical/patients/{uhid}/history` returning real past visits, UHID, Visit ID, physician, complaints, clinical exam notes, vitals, Prakriti assessments, diagnoses, prescriptions, Panchakarma courses/sessions, follow-up dates, and adverse events. Replace hardcoded `"14 days ago · Katisula..."` box and wire clickable visit details in Doctor Queue + Find Patient Directory; show `"No previous clinical visits available."` for new patients.
- [ ] **1.4 Consultation Queue Lifecycle (`Call Next`, `Examine`, `Not This Patient`, Browser Reopen):** Wire `Call Next` & `Examine` to `POST /clinical/visits/call` with server locking (prevent 2 doctors claiming same visit, handle already-under-consultation error, auto-load saved consultation draft & vitals on browser reload/reopen); fix `Not this patient` to call `POST /clinical/visits/{visit_id}/reverse-call` safely and await result; support PG→Faculty handover & addenda.
- [ ] **1.5 Returning Patient Duplicate Check-In & Walk-In Screening:** Detect active same-day/unclosed visits in `POST /visits` and Reception `Check In Patient` modal (returning HTTP 409/warning with existing token, department, doctor, and option to open existing visit OR create legitimate second encounter with mandatory audit reason). Add real debounced API duplicate check in `Register New Patient` walk-in tab.
- [ ] **1.6 Physician & Department Assignment:** Persist `department_code` and `assigned_doctor_id` on `Visit`; load real active doctors from `GET /reference/doctors` (filtered by department or hospital-wide) in Reception Check-In & Online Arrival Verify modals; filter Doctor queue accurately + allow authorized doctor reassignment with audit logging.
- [ ] **1.7 Real Printing & Audit Logging:** Replace fake print toasts on Doctor Consultation (`Print Slip`, `Print Prescription`, `Print Visit Summary`) and Reception (`Slip`) with real server-rendered A4 PDF / 80mm thermal slip endpoints (`/print/render`, `/clinical/visits/{visit_id}/slip`, `/clinical/consultations/{id}/print` & `/reprint`, `/visits/{visit_id}/reprint`), real browser PDF preview/print modal, reprint markings, and `print_log` + `event_log` entries.
- [ ] **1.8 Security, Fast Switch & Admin Staff List Fix:** Hide TopBar/App Quick Switch & Fast Switch User controls unless Presenter Mode / non-production dev flag is explicitly enabled AND enforce backend role/session permissions on every route; fix `AdminHomeScreen` staff list parsing & remove any fake fallback display on active operational screens.
- [ ] **Phase 1 Gate Test:** Run backend pytests + browser/API verification of Tests 1 & 2 before Phase 2.

### Stage C — Phase 2: Complete Panchakarma Management System
- [ ] **2.1 Database Migration (`0032`):** Expand `procedure`, `plan`, `course`, `session`, `resource` (rooms, equipment, washrooms, operating hours, maintenance blocks), `therapist_profile`, `patient_availability` table, `reschedule_request` table, and clean Phase 2/5 tables/permissions (roles `DIETICIAN`, `NURSE`, plus `schedule`, `procedure:record_*`, `adverse:*`, `shuddhi:*`, `ipd:*`, `discharge:*`, `followup:*`). Seed operational master rooms/procedures/equipment/therapists cleanly via migration (preserving existing data).
- [ ] **2.2 Doctor Section 5 Real Treatment Orders:** Load approved procedure master (`GET /clinical/reference/procedures`, not just 5 items if expanded: Abhyanga, Shirodhara, Vamana, Virechana, Basti, Kati Basti, Nasya, Patra Pinda Sveda), remove hardcoded initial 2 sample rows, capture clinical indication, sessions, duration, frequency, intended date range, contraindications/precautions, prep/post instructions, fitness checklist, priority (`NORMAL`/`PRIORITY`/`VIP`), save as `Plan` + create `Course(status="PROPOSED")` atomically on consultation sign / Faculty co-sign!
- [ ] **2.3 Doctor Panchakarma Progress Dashboard:** Wire `GET /clinical/patients/{uhid}/progress-summary` & `GET /clinical/doctor/therapy-progress` inside active `DoctorHomeScreen` showing prescribed/scheduled/completed/missed/on-hold/remaining sittings, therapist Vega/Basti/observations, post-vitals, adverse events, Doctor Alerts (`COURSE_ORDER_AFFECTED`), and plan change preview/confirm with audit history.
- [ ] **2.4 Supervisor Needs Scheduling, Room Calendar, Patient Availability & Conflict Engine:**
  - Connect `SupervisorHomeScreen` **Needs Scheduling** tab to real `GET /scheduling/needs-scheduling`, proposal generator, manual room/therapist/date editor, **Patient Availability** editor/viewer, Draft Schedule Save (`PUT`/`POST /scheduling/courses/{id}/draft`), **Publish / Accept Schedule** (`POST /scheduling/courses/{id}/accept`), clarification/return/cancel order endpoints (`POST /scheduling/courses/{id}/return`, `/cancel`).
  - Upgrade **Scheduling Engine** (`scheduler_service.py`, `depth_scheduler_service.py`): integrate `ResourceAvailability`, `is_resource_available_for_window`, **Patient Availability** (`patient_availability`), room maintenance/capabilities/washrooms/equipment/15m+15m cleaning buffers, therapist shift/qualification/leave/workload/gender rules, partial multi-sitting honesty (show e.g. 5 scheduled + 2 unscheduled with exact conflict reasons), concurrent PostgreSQL GIST exclusion locking (`409` reload), working VIP/Emergency insertion creating real VIP course/session, and working daily/weekly Room Calendar.
- [ ] **2.5 Reliable Roster Publish & Notifications:** Fix `DayPlannerTimelineScreen` (`credentials: "include"`, `deviceHeaders`, accurate error surfacing—never show fake success when HTTP fails), create `PatientInformTask` + patient notification state cleanly.
- [ ] **2.6 Patient Portal Panchakarma & Follow-Up:** Extend `patient-app` Dashboard & `/patient-app/me/dashboard` to show real published treatment courses, upcoming/completed sittings, date/time, room location, prep/post instructions, Patient Availability preferences, **Acknowledge Schedule**, and **Request Reschedule / Report Unavailability** routed directly to Supervisor's queue.
- [ ] **2.7 Real Therapist Dashboard & Session State Machine:** Remove ALL `Sunita / SES-261122-0014` and `Deepa Hegde` mocks! Link `therapist_01` (Ramesh Naik) and therapists to real `TherapistProfile` + `Resource`; build real `GET /floor/therapist/sessions` scoped to logged-in therapist; implement full session state machine (`DRAFT -> SCHEDULED -> ARRIVED -> PRECHECK_PENDING -> READY -> IN_PROGRESS -> COMPLETED`, plus `MISSED`, `CANCELLED`, `RESCHEDULED`, `HOLD`, `NEEDS_REVIEW`); connect **My Duty Roster**, **Touch Terminal**, and **Detailed Workflow** (`Vega`, `Basti`, `Post-Vitals`, `Adverse Events`) to real session UUIDs.

### Stage D — Phase 5: Shuddhi, Diet/Samsarjana, Ayush Suraksha, Nursing, IPD, Discharge & Follow-Up
- [ ] **5.1 Shuddhi Assessment:** Fix `procedure_records.py` (`json` import + `commit()`), wire `ShuddhiAssessmentView` into active `DoctorHomeScreen` for completed Shodhana/therapy courses (`PRAVARA` 7d / `MADHYAMA` 5d / `AVARA` 3d configurable reference, physician approval mandatory).
- [ ] **5.2 Dietician Role & Samsarjana Krama:** Add `DIETICIAN` role, permissions, `DietPlan` & `DietMealLog` tables, `diet.py` router, `DieticianHomeScreen.tsx`; connect approved Shuddhi grade -> Dietician pending queue -> Samsarjana Krama progression schedule -> Doctor review/approval where required -> Patient Portal Diet Schedule view + daily compliance tracking.
- [ ] **5.3 Ayush Suraksha (Adverse Events):** Fix `clinical_depth.py` duplicate routes & permissions, connect Therapist/Doctor/Nurse adverse reporting -> automatic `HOLD` on moderate/severe -> Doctor review -> Senior Faculty second review -> Authorized clinical clearance before resuming -> Admin counts-only view; wire `AdverseRegisterView` into `DoctorHomeScreen`.
- [ ] **5.4 Nursing Role & IPD Admissions / Wards / Beds:** Add `NURSE` role & permissions, `Ward`, `Bed`, `IpdAdmission`, `BedTransfer`, `NursingNote`, `MarEntry` tables, `ipd.py` router, `NurseHomeScreen.tsx` + Doctor IPD/Admission request tab + Admin Ward/Bed configuration; prevent double-occupancy of beds, enforce Nurse vs Doctor permissions (nurses cannot alter/sign Doctor diagnoses/Rx).
- [ ] **5.5 Formal Discharge Summary & Follow-Up:** Add `DischargeSummary` & `FollowUp` tables (`0032`), Discharge initiation/checklist/pending-task check/configurable billing-clearance placeholder (without inventing fake payment completion)/Physician sign-off/Bed status `CLEANING` -> `AVAILABLE`, Patient Portal approved Discharge Summary & Follow-up view, Reception pending follow-up tracker & attendance linking.

### Stage E — Integration, Regression Testing & Final Reports
- [ ] Execute Tests 1–9 against running Docker services (`backend`, `db`, `frontend`, `patient-app`, `ai_service`).
- [ ] Verify existing OPD, Patient Portal FAQ AI, Prakriti 21-Q & Model 1 AI, and Admin AI Master Hub still work cleanly.
- [ ] Complete `AYURSUTRA_IMPLEMENTATION_PROGRESS.md`, `AYURSUTRA_WORKFLOW_TEST_REPORT.md`, and `AYURSUTRA_REMAINING_GAPS.md`.
