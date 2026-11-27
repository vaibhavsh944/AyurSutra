# AyurSutra PRD — v2: Production Upgrade (Sync Release)

Version 2.0 · 23 Nov 2026 · Executor: Antigravity (Gemini Flash) · Extends: Phase 0, 1, 2, 3, 4, 5 and the Doctor-Ready Release (all already in the repository)

**This document does not replace the earlier PRDs. It extends the build that already exists.** Where this file says "extend", change what is in the repo. Where it says "new", create it. Never rebuild something that already works.

---

## 0. Agent operating rules (read before writing any code)

These rules matter more than any feature below. A fast model that skips them will break the working build.

1. **Audit first.** Before any feature work, complete Package V2-WP0 (section 2): read the repo and write `docs/v2/GAP_REPORT.md`. Do not start V2-WP1 until the project owner approves the report.
2. **Extend, never duplicate.** Before creating any table, column, route, permission, component, setting or translation key, search the repo for an existing one with the same meaning. If it exists, extend it. Record the decision in the gap report.
3. **Additive migrations only.** Use expand-then-contract: add new columns, backfill, switch code over, and leave old columns in place (marked deprecated) until the owner approves removal. Every migration must have a working down-migration and must pass on a copy of a database that already holds data.
4. **Keep existing names.** Keep the existing folder names (default: `backend/`, `frontend/`, `ai_service/`, `db/`, `deploy/`, `docs/`). Add only the new folders in section 12.1. Do not rename `frontend/` unless the owner says so.
5. **One package at a time.** Finish one package, pass its tests and gates, attach screenshots, write the short report (section 16.3), then **stop and wait** for owner sign-off.
6. **Tests first** for anything that protects a patient: Verhoeff UHID, allergy and pregnancy hard stops, Schedule E(1) duration, overlap exclusion, FEFO expiry block, PG co-sign lock, deny-by-default access.
7. **Never invent clinical, legal or regulatory content.** Doses, thresholds, durations, protocol steps, diagnosis codes, consent wording, shelf-life limits, gazette lists, translations: all live in versioned database tables loaded by import tools. Seed values exist only in DEMO mode, marked `is_demo = true`. Where a value is needed and missing, create a setting with an assumed default (status `assumed`) or fail closed.
8. **If anything in this file contradicts the earlier PRDs and section 1 does not settle it, stop and ask the project owner.** Do not choose silently.
9. **No developer text in the hospital interface.** Work-package IDs, defect IDs, phase names, ports, hash names, font names, token and device IDs appear only on Administrator → System status.
10. **Do not touch what works.** If a Phase 0–5 acceptance test passes today, it must still pass after your change. Run the full existing suite before and after every package.

---

## 1. Precedence and conflict resolution

Earlier documents still apply. This table settles every place where this document differs from them.

| Topic | Earlier documents | This document | Resolution |
| --- | --- | --- | --- |
| App mode | Phase 2: setting `app_mode` = DEMO or PRODUCTION | Production Boot Guard | Keep `app_mode` (DEMO, PRODUCTION). Environment variable `APP_MODE` sets the same value. DEMO keeps seeded sample data. PRODUCTION runs the guard in section 4. |
| Sample data | Doctor-Ready §7: Sample tag, SAMPLE slip text, Presenter mode | Zero-mock production | Unchanged in DEMO. In PRODUCTION none of it may exist and Presenter mode is forced off. The yellow DEMO banner and quick logins stay removed in both modes. |
| Roles | Doctor-Ready: exactly five roles | Pharmacy, lab and ward work | Five core roles stay. Three roles are added **as data rows only**, when their module is switched on: PHARMACIST (V2-WP7), LAB_TECHNICIAN and WARD_NURSE (V2-WP8). ACCOUNTANT and RESEARCHER stay purged. Owner confirms in section 17. |
| Doctor attributes | Phase 0: `is_faculty`, `is_pg_or_intern`, `in_approval_group`, `supervising_faculty_id`, `account_end_date` | `cadre` enum | Add `cadre`; backfill from the old flags; keep old columns as deprecated; both must agree until the owner approves removal. |
| Login handle | Phase 0: `user_id`; UI says Staff ID | `staff_id` | If `app_user` already has a unique login handle, that **is** `staff_id`; expose it under that name. Add a new column only if no unique handle exists. |
| Password rules | Phase 0: at least 6 characters | Stronger rules | Master Administrator: 10+ with mixed case, digit and symbol. Desktop staff temporary credential: 8+. Room tablet PIN: 6+. All Argon2id. |
| Messaging, OTP, booking | Phase 2 and 8: later phase | Patient app, DLT SMS | Built now as optional modules `patient_app` and `messaging`, **off by default**. |
| Stock and oils | Phase 6 (planned) | Module M2 | Built here as M2 in V2-WP7. Same intent. |
| IPD bed linkage | Phase 3: out of scope | Module M3 | Built here in V2-WP8. |
| Internet use | Phase 0: no runtime dependency on the internet | Relay, SMS, ABDM | The core system still runs fully offline. Three optional, feature-flagged outbound-only links are allowed: relay sync, SMS gateway, ABDM. None may block a core flow. Each shows a truthful status. |
| Therapist button size | Phase 0: 64 px | Doctor-Ready: 72 px | 72 px or more wins. |
| Vitals limits | Phase 2: impossible-value limits listed; alert values are settings | Master spec repeats them | Impossible limits are physiological facts and are database CHECK constraints. Amber alert bands are settings marked `assumed`. |
| Package IDs | WP0.x to WP5.x, R1–R8 | New | New packages are named V2-WP0 to V2-WP9. |
| Confidential-by-default | Phase 0 §12 | Same | Unchanged. |

---

## 2. Package V2-WP0 — Audit and gap report (mandatory first step)

**Deliverable:** `docs/v2/GAP_REPORT.md`. No feature code in this package.

For every row below, open the real code and record: **file path(s) · current state · gap · which package fixes it.** Use the table format `Item | Spec | Where in repo | Current state | Gap | Fix package`.

| # | Check | Spec reference |
| --- | --- | --- |
| 1 | List every hardcoded login, password, PIN or seed credential and where it is created | Phase 0 P0-AUTH-1/2 |
| 2 | Is there a `staff_id`-like unique handle on `app_user`? Which columns exist today? | Phase 0 §7 |
| 3 | Does the app mode setting exist? What does the startup do in PRODUCTION? | Phase 2 §3 |
| 4 | How is the UHID generated? Is there a Verhoeff validator? Is there a DB CHECK on the format? | Phase 0 P0-ID-1 |
| 5 | Are blood pressure, temperature, height, BMI, SpO₂, sugar separate numeric columns? Is Fahrenheit converted to Celsius? | Phase 2 §6.2 |
| 6 | Are allergy and pregnancy tri-state? Can a consultation be signed with them unset? | Phase 2 §6.2 |
| 7 | Is the examination panel coded and versioned, or free text? | Phase 4 §4 |
| 8 | Is the diagnosis coded (primary plus up to 3 secondary, provisional or confirmed)? Is there NAMASTE / ICD-11 TM2 / ICD-10 mapping? | Phase 2 §6.3 |
| 9 | Prescription: CAPITAL names, dose, unit, route, anupana, duration, sevana kala, Schedule E(1) guard, print with registration number, QR | Phase 2 §6.3, §7 |
| 10 | PG and intern co-sign lock (`PENDING_FACULTY_SIGNOFF`)? Not-this-patient reversal? | Phase 2 §6.1, §6.4 |
| 11 | On sign, does the plan reach Needs Scheduling and does the prescription reach a pharmacy queue (live, not polled)? | Phase 2 §6.5 |
| 12 | Which resource types, constraints and exclusion constraints exist? Is the washroom a separate resource? | Phase 2 §8, Phase 3 §4 |
| 13 | Are protocol templates (multi-day courses) data, or hardcoded? | Phase 3 §5.6 |
| 14 | Session states, therapist tablet, offline queue, conflict list | Phase 2 §9, Phase 0 §6.7a |
| 15 | Vega, Basti, shuddhi, adverse event review, clearance hard stop | Phase 4 §5–6 |
| 16 | Form engine and rule approval pipeline | Phase 4 §4, Phase 0 P0-SET-3/4 |
| 17 | Duplicate scoring, merge, downtime ranges, token, slip, queue | Phase 1 |
| 18 | Live channel: which topics exist? Does the TV display route exist? | Phase 0 P0-LIVE-1, Phase 1 §6 |
| 19 | Which roles and permission codes exist? List every route that lacks a permission declaration | Phase 0 §5.2 |
| 20 | Developer text on screens, white gaps, dead buttons, role switcher, fixed "Connected" text | Doctor-Ready §3, §10 |
| 21 | Four-language completeness and clipping | Doctor-Ready §10 |
| 22 | Health, backup, restore, clock check | Phase 0 §6.12 |
| 23 | Test suite: list what exists, what passes, what is skipped | Phase 0 §11 |
| 24 | Folder layout and package manager setup (is a monorepo workspace configured?) | Phase 0 P0-ENV-1 |

At the end of the report add:
- **Reuse list:** existing tables, routes and components this document will extend.
- **New list:** things that truly do not exist.
- **Risk list:** anything that would need a destructive change. Propose an additive alternative.
- **Test baseline:** exact commands to run the existing suite and its current result.

**Done when:** the report covers all 24 checks with file paths, and the project owner approves it.

---

## 3. Baseline defects (all are release blockers)

The live Doctor Consultation screen shows the build has drifted from the earlier PRDs. Each defect is fixed in the stated package. The "Proof" column becomes an automated test.

| ID | What is wrong now | Required result | Package | Proof |
| --- | --- | --- | --- | --- |
| AUD-01 | Five fixed logins with fixed passwords | No fixed credentials in PRODUCTION. First-run Administrator wizard. Unlimited named staff created by Administrator. Forced password change at first sign-in. | V2-WP1 | Production boot test; scan for seed password hashes |
| AUD-02 | A SAMPLE patient appears as if live | PRODUCTION refuses to start while any sample row exists. Queues and calendars show only real rows. | V2-WP1 | Boot test with one sample row |
| AUD-03 | UHID looks like `AS-2026-0042` (no check digit) | `AS-` + 7 digits + 1 Verhoeff check digit, from a row-locked counter. Bad formats rejected by the database. | V2-WP2 | 10,000-UHID error-detection test; DB CHECK test |
| AUD-04 | Blood pressure is one text value; temperature stored in °F; no height, BMI, SpO₂, sugar | Separate numeric columns, °C storage, automatic BMI, database CHECK limits | V2-WP2 | Insert tests; no row contains "126/82" text |
| AUD-05 | Allergy and pregnancy are single unticked boxes | Required tri-state controls; Sign blocked until set | V2-WP2 | Sign-with-null test returns a hard stop |
| AUD-06 | Examination is three free-text boxes | Versioned coded panels (Trividha, Ashtavidha, Dashavidha, Agni, Koshtha, Ama) plus an optional note | V2-WP2 | Form-version stored on every answer |
| AUD-07 | Diagnosis is plain text | Coded primary plus up to 3 secondary, dual-mapped | V2-WP2 | Signed note without a valid code is rejected |
| AUD-08 | Only Print Slip and Sign Consultation | Not-this-patient, PG co-sign lock, structured prescription, Schedule E(1) guard, Print Prescription, live fan-out | V2-WP2 | End-to-end sign test |

---

## 4. Production boot guard and modes

### 4.1 Modes
`app_mode` has two values: **DEMO** (sample data allowed, Sample tags, optional Presenter mode) and **PRODUCTION** (zero sample data). Never show the mode name to normal users.

### 4.2 Guard on every start in PRODUCTION
At boot, `ProductionReadinessGuard.verify_or_abort()` runs. If any check fails, the server mounts **only** `/health` and the Administrator remediation screen, and names each failing item in plain words.

| Check | Fails when |
| --- | --- |
| No sample data | Any `is_demo = true` row is active in patient, app_user, procedure, medicine, course, session, ai_document, model_registry (and any other table that has the flag) |
| No default credentials | Any active user has a password hash that matches a known seed password, or `is_bootstrap_default = true` after setup is complete |
| Legal consent present | No ACTIVE consent version with `is_test_only = false` in the hospital's primary language for both General Treatment Consent and Health Data Processing Notice |
| Fail-closed clinical settings | A procedure lacks room type, allowed window or standard duration; vital limits for Vamana, Virechana, Niruha Basti are not `CONFIRMED` |
| Presenter mode | `presenter_mode_enabled` is true (force it to false and log) |
| Protocol templates | None required to boot; scheduling from a template stays blocked until it is APPROVED |

Reuse the existing production guard. Add the new checks to it. Do not write a second guard.

---

## 5. First-run hospital setup wizard (V2-WP1)

Shown only when the database has **zero** active ADMIN accounts. Reachable only from localhost or an allow-listed IP, using a single-use setup token written to the server log at start. After step 1 the token is dead and the wizard route disables itself permanently.

| Step | Screen | Saves |
| --- | --- | --- |
| 1 | Administrator account: Staff ID, full name, mobile, password (10+ chars, mixed case, digit, symbol), language | `app_user` (ADMIN), Argon2id hash, invalidates setup token |
| 2 | Hospital identity: name, logo upload, legal address, establishment registration no., accreditation no., UHID format (default Verhoeff; or hospital's own pattern) | `setting` rows `hospital_name`, `hospital_logo`, etc.; extend existing settings, do not create a parallel table |
| 3 | Departments and OPD counters: activate departments, map consultation rooms and reception counters, reserved paper-downtime UHID range per counter | `department`, `counter` (extend Phase 1 table) |
| 4 | Staff: add named accounts one by one or by CSV; print temporary credential slips | `app_user` rows with `must_change_password = true` |
| 5 | Panchakarma infrastructure and wards: therapy rooms (floor, type, attached washroom or shared washroom pool), equipment, shift calendars, IPD wards and beds | `resource`, availability calendars; `ward`, `ward_bed` only if M3 is on |
| 6 | Masters: import location (LGD) tables, services, procedures, diagnosis codes, formulary, consent text and audio | Existing import tools; show import errors in plain words |
| 7 | Workstations and printers: register devices; print the four-language test slip with a zero-PII QR | `device`, `print_log` |

Every step can be saved and resumed. No step needs a database tool.

---

## 6. Staff identity and access (V2-WP1)

### 6.1 Administrator console: Users
Extend the existing Users screen. For each staff member the Administrator sets: staff ID, full name, job title (shown on screens and prints), primary role plus optional secondary roles, department(s), mobile, language (en, kn, hi, mr), start date, optional account end date.

- **Credential:** Administrator types a temporary password or PIN, or clicks **Generate one-time credential**. Show it once, with a **Print handover slip** button. Hash immediately with Argon2id. Set `must_change_password = true`.
- **First sign-in:** user must set a private password or PIN (`POST /auth/change-password`) before anything else opens.
- **Lockout:** five wrong tries lock the account for 10 minutes. Message: "Too many wrong tries. Try again in 10 minutes, or ask the administrator."
- **Reset:** only by Administrator (or Unit Supervisor for floor staff), in person, with a reason code (FORGOTTEN_PIN, LOCKOUT_RECOVERY, SUSPECTED_COMPROMISE). Revoke all open sessions. Force change at next sign-in.
- **Disable:** reason code (RESIGNED, TRANSFERRED, SUSPENDED, END_OF_ROTATION). All browser and tablet tokens stop working within one request.
- **End dates:** nightly job at 00:00 IST disables expired accounts and keeps authorship. Administrator home shows a 14-day expiry warning.
- **Bulk CSV import:** dry-run preview of 50+ rows, blocks duplicate staff IDs, prints individual credential slips.
- **Permission changes** clear server-side session caches at once and write old and new values to the event log.

### 6.2 Credential profile by staff type

| Staff | Extra fields | Enforced behaviour |
| --- | --- | --- |
| Doctor | cadre (HOD, FACULTY, MEDICAL_OFFICER, PG_SCHOLAR, INTERN), qualifications, council registration number, registration valid-until, supervising faculty, in approval group, on duty, department, consultation room, signature image | Prescription prints name, qualification and registration number. PG and intern notes lock until faculty co-signs. Expired registration shows on Administrator home. On-duty flag routes adverse-event alarms. |
| Therapist | gender (required), qualified procedure codes, shift template, max sessions per shift, training verified by and on | Scheduler enforces gender match and qualification. Removing a qualification flags future sittings and moves nothing silently. |
| Pharmacist (when M2 on) | pharmacist registration number, store location, may dispense Schedule E(1) | Stamps every dispensed batch |
| All | optional biometric employee code, today's attendance (PRESENT, ON_LEAVE, ABSENT) | Marking a doctor or therapist ON_LEAVE or ABSENT starts re-proposal for their unstarted sessions |

Database rule: a PG scholar or intern must have a supervising faculty and an account end date.

### 6.3 Access control
- Keep deny-by-default and data-driven `resource:action` permissions. Add new codes by migration, and state which roles receive them (Phase 0 rule).
- ADMIN gets HTTP 403 on every clinical route. Phone numbers are masked to the last 4 digits for ADMIN.
- DOCTOR opens an unassigned record only through logged Emergency Access with a reason.
- THERAPIST screens show first name, age, gender, token, procedure, oil source, and red allergy or prior-event alerts only. No phone, no history.
- New permission codes this document adds (assign as written in each package): `user:manage`, `schedule:edit` (already exists in Phase 3 form; reuse), `pharmacy:dispense`, `oil:manage`, `ipd:admit`, `ipd:round`, `lab:order`, `lab:result`, `patient_app:self`, `prereg:view`, `prereg:verify`, `dpdp:manage`, `report:quality`. Reuse existing codes where the meaning is the same.

### 6.4 Shared tablets and devices
- Every desktop, tablet, kiosk, wall screen and printer host is a registered device with a revocable device token. Every write records user, device and server time.
- **Switch user** on a shared tablet wipes the session in memory and shows a large PIN pad. Target: under 5 seconds. Queued offline taps keep the user who made each tap.
- Idle logout: 2 minutes on shared tablets, 10 on desktops (settings), with a 15-second warning bar.

---

## 7. Clinical safety hardening (V2-WP2)

All Phase 2 and Phase 4 rules already apply. This section lists what must be corrected or added.

### 7.1 UHID
Row-locked `id_counter`, 7 digits plus 1 Verhoeff check digit, never reused, never edited. A database CHECK rejects a malformed UHID. Migrate old IDs like `AS-2026-0042` by keeping them as **aliases** (`patient_alias`) and issuing a valid new UHID. Do not edit or void old values.

### 7.2 Vitals
Separate columns: `systolic_mmhg`, `diastolic_mmhg`, `pulse_bpm`, `weight_kg`, `height_cm`, `bmi` (computed for adults), `temp_c`, `spo2_pct`, `rbs_mgdl` (optional).
- Fahrenheit input is converted and stored as Celsius. The screen shows the unit the doctor typed.
- Database CHECK limits (Phase 2 §6.2): weight 1–250 kg; height 30–220 cm; systolic 50–300; diastolic 30–200; systolic greater than diastolic; pulse 20–250; temperature 30–45 °C; SpO₂ 50–100; sugar 10–1000 mg/dL.
- Amber alert bands are settings marked `assumed` (Phase 2).
- Migrate old combined values by splitting them in the migration. If a row cannot be parsed, keep the original in a legacy column and flag it. Do not guess.

### 7.3 Allergy and pregnancy (tri-state, required to sign)
- **Allergy status:** NO_KNOWN_ALLERGIES, UNKNOWN, RECORDED_LIST (coded drugs, foods, and topical Panchakarma substances such as oils, pastes, latex).
- **Pregnancy status** for female patients in the age band setting (assumed 12–55): NOT_PREGNANT, PREGNANT, LACTATING, UNKNOWN.
- Sign is blocked until both are explicitly set. UNKNOWN is allowed but shows an amber flag.
- A red allergy banner shows on Consultation, Pharmacy, Ward Nursing, Pre-Procedure Check and the Therapist tablet.
- A prescription line that matches a recorded allergen is a hard stop. Override needs a doctor reason; an ABSOLUTE contraindication also needs a second approval-group doctor (Phase 2 §7).
- Pregnancy or lactation blocks contraindicated Shodhana (Vamana, Virechana, Niruha Basti) and restricted formulations. Which ones come from the approved rule set, not code.

### 7.4 Examination (coded, versioned)
Replace the three free-text boxes with approved panels from the existing form engine (Phase 4 §4): Trividha, Ashtavidha, Dashavidha, plus Agni, Koshtha, Ama. Keep an optional free-text note beside each panel. Every answer stores `form_version`. A return visit shows the previous findings side by side and **never** copies them forward.
The form content (fields and choices) is supplied by the hospital's doctors through the form import tool. Seed it only in DEMO. If no approved examination form exists in PRODUCTION, show the Phase 4 fallback notice.

### 7.5 Diagnosis
Primary diagnosis required to sign, plus up to 3 secondary, each PROVISIONAL or CONFIRMED. Codes come from `diagnosis_code_master` (NAMASTE code, WHO ICD-11 TM2 code, optional ICD-10 code). Extend the existing diagnosis table. Import tool only; never typed into code.

### 7.6 Prescription
- Medicine name prints in CAPITAL LETTERS. Columns: dose, unit, route, anupana, duration, sevana kala (time of taking relative to food).
- Sevana kala values are a hospital-editable code list (`code_system`), imported from the hospital's doctors, and each value maps to a plain-language meal instruction in four languages.
- Print: doctor name, qualification, registration number, date and time, signature block, and a QR carrying only the Prescription ID and checksum. The Reception **Print Slip** and the Doctor **Print Prescription** are two separate actions.
- **Schedule E(1) guard:** the formulary has an admin-editable `is_schedule_e1` flag (synced by import, never hardcoded). Signing is blocked until a numeric duration is entered for such a line. Show a pregnancy, lactation and paediatric alert. Print the caution text in English and Hindi on both the prescription and the pharmacy label. The caution wording is a versioned text row supplied by the hospital.
- Do not mark non-scheduled substances as Schedule E(1) by name matching. The flag is per formulary row, set by the importer from the official list the hospital supplies.

### 7.7 PG and intern co-sign
A note signed by a PG scholar or intern becomes `PENDING_FACULTY_SIGNOFF`. Nothing prints and nothing reaches the scheduler or pharmacy until the supervising faculty signs from the To Sign list.

### 7.8 What happens on sign (live)
1. Prescription becomes available to Print Prescription.
2. The plan appears in Panchakarma **Needs scheduling** within 2 seconds.
3. If M2 is on, the prescription appears in the Pharmacy queue with token, UHID, allergy banner and Schedule E(1) badge.
4. Visit status becomes CONSULT_DONE.

### 7.9 Adverse events and ADR report
Keep Phase 4 adverse event flow. Add: one-click pre-filled **pharmacovigilance ADR report** (patient initials, chronic conditions, medicines in last 30 days with batch and maker, suspected drug, anupana, outcome, probability score, severity grade) as a printable PDF the Quality Officer can send to the hospital's pharmacovigilance centre. The scale labels come from a hospital-approved scale definition (Phase 4 scale engine).

---

## 8. Patient application and real-time Reception sync (V2-WP3, V2-WP4)

Both modules are behind switches `patient_app` and `messaging`, **off by default**, and turn on only when their checklist is green.

### 8.1 Architecture
- **New folder `patient-app/`**: a separate mobile-first PWA, four languages (en, kn, hi, mr), bundled fonts, no CDN. It imports the shared validation and translation packages (section 12.1).
- **Two modes, one app:**
  - **On-campus:** the patient joins an isolated Guest Wi-Fi (or uses a lobby tablet). The app talks to a LAN-local proxy. Pre-registration is written straight to `patient_preregistration`. Reception sees it in under 2 seconds with the internet unplugged.
  - **Remote:** the app talks to `relay-service/` in a DMZ or cloud host. The relay never connects into the hospital. The hospital's `relay_sync_worker` opens an outbound TLS connection (mutual certificates) every 3–5 seconds, pulls pending pre-registrations, sends an acknowledgment, and the relay then deletes the data (default 24 hours after sync).
- **No inbound port into the hospital LAN, ever.** The guest Wi-Fi network must reach only the proxy.
- **Relay data rule (design decision):** the relay stores pre-registration payloads encrypted to a hospital public key (it holds ciphertext only), plus minimal routing fields (booking reference, status, expiry). A phone number is needed only to send an OTP: keep an HMAC of it for lookups and hold the plain number in memory only while sending.

### 8.2 Patient-app features

| Feature | What the patient can do | Rules |
| --- | --- | --- |
| Language and audio mode | Pick one of four languages. "Use pictures and spoken instructions" toggle. | Sentences under 15 words. Every consent screen has Play audio. |
| Sign-in and family | Mobile number (`^[6-9][0-9]{9}$`) plus 6-digit OTP, or a signed lobby QR session on hospital Wi-Fi. One phone manages several family members. | Other patients on a shared phone are not shown until OTP is verified. No clinical data in browser storage. |
| Self-registration | Name (any script, transliterated on the server), father or husband name (optional), gender, date of birth or estimated age 0–120, village, taluka, district, state (official location tables), language, attendant (required if under 18 or over 65), optional blood group and referral source. | **No Aadhaar, caste or religion field anywhere** (Phase 1 banned-field test applies). Use the same shared validation as Phase 0 and 1. |
| Returning patient | Enter the Verhoeff-valid UHID, or tap a linked family member to pre-book in two taps. | Reception still confirms identity. |
| Consent (DPDP) | Show an itemised privacy notice first. Four separate, un-ticked choices: (1) general treatment notice, (2) health data processing notice, (3) optional SMS or WhatsApp reminders, (4) optional anonymised research and AI use ("Saying No does not affect your care"). For under 18: guardian name, relation and guardian confirmation. | Store consent version, language, time and signer. Block submit if a mandatory notice is declined. Optional items never block care. Whether a legal exemption applies to minors is a decision for the hospital's legal officer; build the guardian flow regardless. |
| Visit pre-booking and pass | Pick department or service, date or window (within the advance-booking setting, default 14 days), optional symptom category. Get a 6-character booking reference (alphabet `ACDEFGHJKMNPQRTUVWXY2346789`) and a QR. | QR holds only `{prereg_id, booking_ref, checksum}`. No name, phone, age or clinical data. |
| Live token | After Reception checks in: token number, colour and symbol (same as slip and TV), now serving, patients ahead, next place. | Read from the live database. Show "Updating…" when disconnected. Never show fixed counts. |
| Panchakarma schedule | Course dates, 12-hour times, room, therapy name, therapist gender, day-before instructions. Marks CHANGED sittings. | Instructions come from approved text rows only. |
| Pathya and Samsarjana guide | Diet guide from the doctor's signed grade and diet preference. | No AI-generated text. |
| Health vault | Read-only downloads: signed prescriptions, schedule cards, lab reports, discharge summaries. | Unlocked only after Reception links the UHID and the session is authenticated. Every download is logged. |
| Rights and grievance | Access summary, correction request, withdraw optional consent, nominate a representative, submit a grievance. | Ticket tracking with an internal acknowledgment time (setting, assumed 72 hours) and a statutory resolution ceiling (setting, assumed 90 days). Legally required clinical records are kept, with a plain explanation. |

### 8.3 Verification pipeline at Reception
A pre-registration never creates a permanent UHID by itself. Steps:
1. Staging row in `patient_preregistration` (status SUBMITTED or ARRIVED_LOBBY) and `pg_notify('reception_prereg_updates', …)`.
2. Reception's **Online arrivals** tab updates within 2 seconds (LAN) or 5 seconds (relay), shows an unread count and softly highlights new rows for 2 seconds.
3. Reception scans the patient's QR (USB scanner or camera) or picks the row.
4. The existing Phase 1 duplicate scorer runs (phonetic key, trigram, edit distance). Score 80 or more opens the blocking window; 60–79 shows a yellow advice bar. Reception links to the existing UHID, or records a reason to create a separate one.
5. Reception reads name and village or age aloud and ticks **Identity confirmed verbally**. **Approve and check in** stays disabled until ticked. Reception completes any signature, confirms payment category and submits.
6. **One database transaction:** mint the UHID (or link), write contact, address, attendant, consent records, Visit ID, token, set status VERIFIED_CHECKED_IN, write the event log, print the slip, then broadcast to the Reception queue, the TV, the Doctor queue and the patient app.
7. Pre-registrations that never arrive expire after a setting (default 30 days).

Reuse the Phase 1 check-in code path. Do not write a second check-in.

### 8.4 SMS gateway and ABDM (both optional)
- **SMS:** a pluggable adapter. Admin settings hold the sender entity ID, chain declaration, sender headers (transactional and service only; promotional disabled), approved templates with typed variables, and approved link and callback lists. Status page tracks template idle time and annual re-certification dates. Quiet hours 21:00–07:00 for non-OTP messages. When messaging is off or offline, schedule changes appear on Reception's **Patients to inform** list (already built in Phase 3) and walk-ins use the lobby kiosk. The regulatory field names and limits are settings (see Appendix B); do not hardcode them.
- **ABDM scan-and-share:** feature flag, default OFF. Build only the entry point that routes demographics into the verification queue (M1). The data-sharing part (M2) stays out of this release unless the owner adds it.

---

## 9. Queue and Waiting-Room TV (V2-WP4)

- At check-in, Reception routes the visit to a department or service and a named doctor or the department pool.
- Queue order: EMERGENCY, then VIP (supervisor-only), then PRIORITY (with a coded reason), then COURSE_REVIEW, then OPD, then token. Reuse the Phase 1 rules and Phase 4 `COURSE_REVIEW`.
- **TV route `/display/opd-queue`:** read-only, bound to a registered wall-screen device. Shows department name, **now serving** token in large type with its colour and symbol (same as the slip), room number, doctor name, and the next 5 tokens. No full names or clinical data. Optional offline voice announcement per language on each Call Next.
- Wait timers come from the server clock minus check-in time. Turn amber at 10 minutes and red at 20 minutes (settings).
- The Phase 0 live channel carries these topics: `reception_prereg_updates`, `opd_queue:{dept}`, `tv_display:{dept}`, `doctor_queue:{dept}`.

---

## 10. Protocol-aware Panchakarma scheduler (V2-WP5)

Phase 2 and Phase 3 scheduler rules stay. Add **protocol templates** so a doctor's plan expands into the right multi-day sequence.

### 10.1 Protocol templates are data
- Tables `protocol_template` and `protocol_step`. A template has kind (SHODHANA, BASTI_YOGA, BASTI_KALA, BASTI_KARMA, CUSTOM) and ordered steps: procedure code, minimum and maximum gap days, allowed window code, empty-stomach flag.
- Templates use the existing rule approval pipeline: DRAFT, APPROVED, RETIRED. **Scheduling from a template is blocked until it is APPROVED by the approval group.** This is how the system stays free of invented clinical constants.
- The hospital's clinicians supply template content (for example the Snehapana day counts, rest days before Vamana and Virechana, Samsarjana lengths, and the sitting grids for Yoga, Kala and Karma Basti). Seed examples in DEMO only, marked `is_demo`.

### 10.2 Planner
- `POST /scheduler/protocols/propose` takes a signed plan plus an approved template and produces every dependent sitting with its four segments: THERAPY, WASHROOM, CLEANING, BUFFER. The same input always gives the same output, with a plain-language reason per placement.
- Six hard constraints, as in Phase 2 §8.2: room type, time window, therapist qualification, gender, equipment, full occupancy. Also: patient not in two places, ground-floor need, protocol gap rules.
- Attached washroom: lock it with the room. Shared washroom: book it as a separate resource.
- All durations, windows and buffers are settings or master data.

### 10.3 No double-booking
Every segment writes `reservation` rows (resource types ROOM, THERAPIST, EQUIPMENT, WASHROOM, PATIENT) guarded by a `btree_gist` exclusion constraint on resource and time range where `voided_at IS NULL`. Lock resources in ascending ID order. A collision returns HTTP 409 "This slot was just taken" and refreshes the planner. Reuse the Phase 2 constraint; extend it, do not add a second one.

### 10.4 Live disruptions
Use the Phase 3 change-set engine for: therapist absence, room or equipment breakdown, late or missed patients, VIP or emergency insertion (cost ranking with settings for weights and the shift cap), overruns, and next-day roster publish with CHANGED markers. Frozen sessions are never moved. One-click revert stays until a moved sitting starts. If these already exist and pass the Phase 3 tests, leave them alone and only wire in the new templates.

### 10.5 Therapist tablet
Extra-large buttons (72 px or more), contrast 7 to 1 or better, no typing. Start stays disabled until the Pre-Procedure Check is complete and any open Moderate or Severe adverse event is cleared. Wrong Patient aborts the start and logs a safety incident. Adverse Event sounds and shows an alarm to all on-duty doctors and the supervisor, repeating every 2 minutes until acknowledged. Offline taps queue with idempotency keys and device time and sync in order.

---

## 11. Optional modules (each behind its own switch)

### 11.1 M2 — In-house pharmacy and oil custody (V2-WP7)
- **Dispensing queue:** signed prescriptions appear instantly with token, UHID, allergy banner and Schedule E(1) badge. Dispensing uses **FEFO** (first expiry, first out). The database blocks any expired or quarantined batch.
- **Stock:** extend/create `stock_batch` and `stock_ledger`. CHECK `expiry_date > mfg_date` and `qty_available >= 0`. At goods receipt, compare shelf life against a `dosage_form_shelf_life` master table (settings-style, status `assumed` until the pharmacist confirms). Low-stock and 90 / 60 / 30-day expiry alerts use the Phase 0 settings. Expired stock moves to `QUARANTINE_EXPIRED` and needs a destruction record.
- **Dual oil custody:** hospital store stock is separate from **patient-brought oils** kept in labelled lockers (`patient_oil_custody`: oil name, expiry check, received ml, remaining ml, locker code, received by; prints a locker label).
- **Auto-deduct:** when a therapist taps End Session, deduct the Procedure Master's consumption quantity from the patient's custody or the room sub-store. Add `oil_consumption_ml` (nullable) to the procedure master; the hospital sets it. If it is empty, do not deduct and show the supervisor a "quantity not set" flag. Low balance alerts go to Reception (and patient app if on) before the next sitting.
- **Rasashala log (fresh preparations):** batch log with raw-ingredient traceability and a freshness clock per preparation type (hours are a setting, assumed from the hospital's own protocol).
- Adds role **PHARMACIST** (data row) with `pharmacy:dispense`, `oil:manage`. Schedule E(1) dispensing needs `can_dispense_schedule_e1`.
- Update the Phase 2 note "prescription is printed, not dispensed": when M2 is off nothing changes; when on, the queue appears.

### 11.2 M3 — IPD admission, ward, lab (V2-WP8)
- **Advise IPD admission** from the consultation: department, ward class, indication, payment or TPA mode. The admission desk allocates a clean vacant bed on a live **Ward and Bed board** (statuses VACANT_CLEAN, OCCUPIED, DISCHARGE_INITIATED, HOUSEKEEPING_CLEANING, MAINTENANCE).
- A **partial unique index** on `ipd_admission(bed_id)` where `discharged_at IS NULL AND voided_at IS NULL` forbids double allocation.
- Print the face sheet and a zero-PII QR wristband. Carry allergies, consents and plans forward.
- Daily doctor rounds, nursing vitals chart, and a Medication Administration Record tied to the sevana kala timings. The Panchakarma planner shows ward and bed so staff can escort inpatients 15 minutes before a slot.
- **Lab:** doctors order tests from a hospital test master; the Lab Technician logs specimen receipt and results (numbers or PDF). Critical abnormal results appear in the Panchakarma fitness check.
- **Discharge summary PDF** assembled only from verified records: UHID, dates, reason, findings, coded diagnosis, procedures and shuddhi outcome, condition at discharge, CAPITAL-letter medicines, diet plan, follow-up date, emergency return advice, doctor signatures with registration numbers.
- Adds roles **LAB_TECHNICIAN** and **WARD_NURSE** (data rows).

### 11.3 M4 — Quality dashboard and statutory registers (V2-WP9)
All numbers come from live tables, never typed text.

| Register or indicator | Source | Used by |
| --- | --- | --- |
| Daily OPD and IPD census | `visit`, `ipd_admission`, `ward_bed` | Administration, inspectors |
| Daily Panchakarma procedure register (A4 PDF) | `session`, `session_event`, `vega_entry`, `basti_entry`, `shuddhi_assessment` | Panchakarma HOD |
| Waiting time and time to first assessment | check-in time to consultation start | Medical Superintendent |
| Room and therapist utilisation | reservation versus actual session times | Supervisor |
| Consent and allergy compliance audit | `consent_record`, `patient_allergy_status`, `override_record` | Quality Officer |
| Adverse event register | `adverse_event`, `adverse_review` | Clinical governance |
| Schedule E(1) and expired stock log | `pharmacy_dispense`, `stock_batch` | Chief Pharmacist |
| Cleaning log | `session_event` (CLEANING) | Infection control |
| Discharge turnaround and record completeness sample | discharge times, sample checklist | Quality Officer |
| Downtime back-entry reconciliation | `visit` with source back-entered | Supervisor, Admin |

Permission `report:quality`. Targets such as bed occupancy thresholds are settings, not code.

---

## 12. Technical delta

### 12.1 Repository
Keep the Phase 0 folders. Add only:

| New folder | Purpose |
| --- | --- |
| `patient-app/` | Standalone patient PWA |
| `relay-service/` | Minimal DMZ relay (PostgreSQL-free or its own small store; short-lived encrypted staging) |
| `packages/shared-validation/` | Phone rule, Verhoeff validator, vitals impossible-value table, time rules. **Move** the existing validation module here and re-export it from the old location so nothing breaks. |
| `packages/shared-i18n/` | en, kn, hi, mr catalogs used by `frontend/` and `patient-app/` |
| `deploy/docker-compose.relay.yml` | Optional relay stack |

Set up a workspace so the three web apps import the shared packages. Do not copy-paste validation into the patient app.

### 12.2 Existing tables to extend (do not recreate)

| Table | Add or change |
| --- | --- |
| `app_user` | `must_change_password`, `job_title`, `cadre` (backfilled), `qualifications`, `council_reg_number`, `reg_valid_until`, `department_id`, `consultation_room_id`, `therapist_gender`, `max_sessions_per_shift`, `attendance_status`, `signature_attachment_id`, `is_bootstrap_default`, `biometric_emp_code`. CHECK: PG or intern needs `supervising_faculty_id` and `account_end_date`. |
| `patient` / id_counter | Verhoeff CHECK on UHID; old IDs become aliases |
| `vitals` | Split and normalise columns (section 7.2) |
| `patient_allergy_status`, `pregnancy_status` | Tri-state enums as in section 7.3; non-null required to sign |
| `diagnosis_entry` | Reference `diagnosis_code_master`; status PROVISIONAL or CONFIRMED |
| `medicine` | `generic_name_caps`, `dosage_form`, `statutory_shelf_life_months`, `is_schedule_e1`, `allergen_codes[]`, `default_anupana_code`, `default_sevana_kala_code`; tax fields only if billing is added later |
| `prescription_line` | dose, unit, route, anupana, duration (numeric), sevana kala code |
| `procedure` | `oil_consumption_ml` (nullable) |
| `consent_form_version`, `consent_record` | Add the four patient-app consent types and minor guardian fields |
| `reservation` | Add resource types WASHROOM and PATIENT if missing |

### 12.3 New tables

| Table | Key columns | Constraints |
| --- | --- | --- |
| `department` | code (unique), names_i18n, active, opd_room_prefix, has_ipd_ward | — |
| `patient_preregistration` | prereg_id, booking_ref (unique, 6 chars), source_channel (LAN_KIOSK, RELAY_WEB, ABDM_SCAN), mobile_phone, family_group_id, payload_jsonb, consent_snapshot_jsonb, requested_department_id, requested_date, status (SUBMITTED, ARRIVED_LOBBY, VERIFIED_CHECKED_IN, EXPIRED, VOIDED), linked_uhid, verified_by, verified_at, expires_at | No Aadhaar, caste or religion keys allowed in the JSON (validated) |
| `patient_family_account`, `patient_family_member` | primary_phone, otp_verified_at, language, active; member to prereg or UHID | — |
| `dpdp_rights_request` | ticket_no, uhid, request_type (ACCESS, CORRECTION, ERASURE, NOMINATION, GRIEVANCE, CONSENT_WITHDRAWAL), status, due_at, resolved_by, resolution_note | — |
| `diagnosis_code_master` | namaste_code, icd11_tm2_code, icd10_code, term_i18n, category (DISORDER, PATTERN), active | Imported only |
| `protocol_template`, `protocol_step` | see section 10.1 | Status uses rule approval |
| `stock_batch`, `stock_ledger` | medicine, location, batch no, maker, mfg and expiry dates, qty, status (ACTIVE, QUARANTINE_EXPIRED, DESTROYED), fresh-preparation flag and expiry | CHECK expiry after mfg; qty not negative |
| `pharmacy_dispense` | prescription line, batch, qty, dispensed_by, schedule_e1_label_printed | Append only |
| `patient_oil_custody` | uhid, course, oil_name, expiry, received_ml, remaining_ml, locker_code, received_by | remaining not negative |
| `ward`, `ward_bed`, `ipd_admission` | see section 11.2 | Partial unique index on bed |
| `lab_order`, `lab_result` | uhid, test_code, ordered_by, specimen_received_at, result_value_jsonb, report_attachment_id, is_critical_abnormal, verified_by | — |

All tables follow Phase 0: standard columns, version, void-not-delete, event log in the same transaction, application role without DELETE or DDL.

---

## 13. API and live channel delta (`/api/v1`)

Every write takes an `Idempotency-Key`, checks the row version (409 on mismatch), declares a permission, uses the single error shape, and returns ISO 8601 times with `+05:30`.

| Route | Method | Permission | Behaviour |
| --- | --- | --- | --- |
| `/bootstrap/initialize` | POST | one-time setup token | First-run setup; disables itself once an ADMIN exists |
| `/admin/users`, `/admin/users/{id}/reset-pin`, `/admin/users/bulk-import` | POST / PATCH | `user:manage` | Named staff, forced change, in-person reset, CSV dry run |
| `/auth/change-password` | POST | signed-in user | Enforces rules; clears the forced-change flag |
| `/patient-app/auth/otp-request`, `/otp-verify` | POST | public, rate-limited | OTP or signed lobby QR; returns a scoped family session |
| `/patient-app/preregistrations` | POST | `patient_app:self` | Stages pre-registration and consent; returns booking ref and zero-PII QR; notifies Reception |
| `/reception/preregistrations`, `/{id}/verify-checkin` | GET / POST | `prereg:view`, `prereg:verify` | Lists arrivals; duplicate scoring; atomic UHID, visit, token, slip |
| `/patient-app/me/dashboard` | GET | `patient_app:self` | Live token, schedule, vault |
| `/patient-app/me/dpdp-requests` | POST / GET | `patient_app:self` | Rights tickets |
| `/consultations/{id}/sign` | POST | `consult:sign` | Server enforces allergy, pregnancy, vitals, primary diagnosis, Schedule E(1) duration; PG lock; live fan-out |
| `/scheduler/protocols/propose` | POST | `schedule:edit` | Template-based proposal with four segments and explanations |
| `/pharmacy/dispense`, `/pharmacy/oil-custody` | POST | `pharmacy:dispense`, `oil:manage` | FEFO, hard stops, labels |
| `/ipd/admissions`, `/ipd/admissions/{id}/discharge-summary` | POST / GET | `ipd:admit`, `consult:sign` | Atomic bed allocation; discharge PDF |

**WebSocket `/ws/live`** (existing): add topics `reception_prereg_updates`, `opd_queue:{dept}`, `tv_display:{dept}`, `doctor_queue:{dept}`, `pharmacy_queue`, `ipd_beds` alongside existing `scheduler_floor` and `adverse_alarm`. Keep the 10-second polling fallback and the truthful "Reconnecting…" bar.

---

## 14. Automated quality gates

Keep every Doctor-Ready §10 gate (developer-text scan, dead-button crawler, no-white-gap screenshots at 1366×768, 1920×1080 and 1280×800 in both themes, four-language clipping check, contrast check, truthful status, real-data-only, speed). Add these seven:

| Gate | What it proves |
| --- | --- |
| G1 Zero-mock boot | PRODUCTION refuses to start with (a) a sample patient, (b) a TEST ONLY consent, (c) a seed-password hash, (d) unset vital limits. Starts after each is fixed. |
| G2 Staff and forced change | A fresh Administrator creates named staff for each role; forced password change works; end-date expiry works; disabling revokes sessions at once; ADMIN gets 403 on every clinical route. |
| G3 Full loop | Patient-app registers an adult (Kannada name) and a child under one mobile number; Reception sees both within 2 seconds (LAN) and 5 seconds (relay mock); a duplicate such as Basavaraja versus Basavraj is caught; a valid UHID is minted; the TV updates; consultation hard stops fire on missing allergy, pregnancy and Schedule E(1) duration; an 8-day Yoga Basti plus a Vamana protocol is scheduled; therapist Start and End deduct patient oil; shuddhi is graded; pharmacy dispenses by FEFO. |
| G4 Regression elimination | Zero UHIDs fail Verhoeff; zero vitals rows with combined text or °F; zero signed consultations with null allergy or pregnancy; every signed diagnosis has a valid code. |
| G5 Concurrency and stress | 50 parallel bookings for one room, therapist and shared washroom: exactly 1 succeeds, 49 get 409. The Phase 3 randomised 1,000-day simulation shows 0 overlaps and 0 hard-constraint violations. |
| G6 Zero-inbound and privacy | No patient identifier in any QR, log, URL or AI payload; relay purges after sync; the hospital server opens outbound connections only. |
| G7 Speed and load | With 100,000 synthetic patients and 50 simultaneous writers: p95 patient search under 500 ms, check-in under 300 ms, event-log chain unbroken, post-sign-in load under 2 s, live push under 2 s. |

Capacity targets: a 5-bed clinic up to a university hospital of about 300 beds, 800 outpatients a day and 30 therapy rooms. Size indexes and tests for the upper figure.

---

## 15. Work packages (execute strictly in order, stop after each)

| Package | Content | Done when |
| --- | --- | --- |
| **V2-WP0** | Audit and gap report (section 2) | Owner approves `GAP_REPORT.md` |
| **V2-WP1** | Production guard additions, first-run wizard, Administrator staff management, credential profile fields, forced change, in-person reset, bulk CSV, end-date job, shared-tablet Switch user, permission matrix | G1 and G2 pass; Administrator creates, resets and disables staff with no database tool |
| **V2-WP2** | Defects AUD-03 to AUD-08: Verhoeff UHID, split vitals, tri-state allergy and pregnancy, coded examination, coded diagnosis, structured prescription, Schedule E(1) guard, PG lock, Print Prescription, live fan-out | G4 passes; signing blocked on missing allergy, pregnancy, diagnosis or Schedule E(1) duration; PG note locked until faculty signs |
| **V2-WP3** | `patient-app/`, shared packages, four languages and audio mode, family profiles, location selector, DPDP consent and minor flow, booking ref and QR, rights and grievance tab, LAN kiosk intake | Self and child register on a phone-size screen in all four languages; no banned field; no personal data in the QR; clipping gate passes |
| **V2-WP4** | `relay-service/`, `relay_sync_worker`, SMS adapter with offline fallback, Reception Online arrivals queue, duplicate screening, verbal-confirm tick, atomic check-in, TV display | Arrival reaches Reception in under 2 s (LAN) and 5 s (relay); duplicate caught; check-in updates TV and patient app; relay purges after sync; G6 passes |
| **V2-WP5** | Protocol templates and approval, four-segment planning, attached versus shared washrooms, supervisor planner wiring, disruption flows (only where missing), roster publish, therapist tablet | G5 passes; offline taps sync in order with device time; floor board updates in under 2 s |
| **V2-WP6** | Verify Phase 4 vega, basti, shuddhi and adverse-event flows against their tests; fix gaps; add ADR report | Void-with-reason works; Moderate or Severe event blocks the next sitting until cleared; ADR report prints |
| **V2-WP7** | M2 pharmacy and oil custody | Expired batch blocked; oil auto-deducts on End Session and alerts at low balance; Schedule E(1) caution prints in English and Hindi |
| **V2-WP8** | M3 IPD, ward board, lab, discharge summary | Concurrent double allocation of one bed rejected; discharge summary contains every listed field |
| **V2-WP9** | M4 quality dashboard and registers, back-entry reconciliation, ABDM entry flag, full-loop verification | G1–G7 and all Doctor-Ready gates green; G3 full loop passes with no sample data and no developer text |

Every package ends with: migrations (up and down), unit and integration tests, all gates run, existing Phase 0–5 suite still green, and screenshots of every affected screen for each role in Dark and Light at the three sizes.

---

## 16. Standing directives

### 16.1 Always
- Zero mocks, stubs, hardcoded counts or fixed status text in the interface. Everything reads the database or the live channel.
- Never put work-package IDs, defect IDs, phase names, ports, hash names, font names, token or device IDs on any screen outside System status.
- Every user-facing string is a translation key with four languages. Short sentences, saying what to do next.
- Never delete clinical, operational, financial or audit rows. Void with a reason code and write to the event log in the same transaction.
- No patient name, UHID, phone or diagnosis in any log line, URL, QR or AI input.
- Colours and sizes from design tokens only.
- Do not add screens, roles or modules not described in these documents. If something looks missing, ask.

### 16.2 Switches
Every optional module (`patient_app`, `messaging`, `pharmacy`, `ipd`, `lab`, `quality`, `abdm_entry`) has an on or off switch per environment on System status, with the plain list of what blocks it. Off means no menu item, no route and no tile.

### 16.3 Report after every package (short)
1. What changed (files and migrations).
2. Which existing things were extended and which were created.
3. Test results (new and existing).
4. Gate results.
5. Screenshots list.
6. Anything you were unsure about, as questions.

---

## 17. Decisions needed from the project owner

| # | Question | Assumed until answered |
| --- | --- | --- |
| 1 | Hospital official name and logo | AyurSutra |
| 2 | Is the hospital's own UHID pattern different from AS- + 7 digits + check digit? | Default pattern |
| 3 | May PHARMACIST, LAB_TECHNICIAN and WARD_NURSE be added as data-row roles when their modules turn on? | Yes |
| 4 | Is `frontend/` renamed to `staff-frontend/`? | No, keep `frontend/` |
| 5 | Who supplies protocol template content, form content, formulary with Schedule E(1) flags, diagnosis codes, shelf-life table and consent wording? Name one person per item. | Not seeded in PRODUCTION |
| 6 | Will the patient app be used remotely (needs a relay host) or only on campus? | On-campus only; relay later |
| 7 | Which SMS provider and registered sender details? | Messaging off |
| 8 | Thermal printer model and wall-screen hardware | Test slip must be proven on the real printer |
| 9 | Which of M2, M3 and M4 does the hospital want first? | Order in section 15 |

---

## Appendix A — Prompts to paste into Antigravity

**Kickoff (use once):**
> Read `PRD.md` and the Phase 0–5 and Doctor-Ready PRDs in this repo. Do only Package V2-WP0. Do not change any code. Produce `docs/v2/GAP_REPORT.md` exactly as section 2 describes, with real file paths. Run the existing test suite and record the result. Then stop and wait.

**Per package (replace X):**
> Do only Package V2-WPX from `PRD.md`. First list which existing tables, routes and components you will extend and which you will create. Follow the rules in section 0. Write the patient-safety tests first. Use additive migrations with working down-migrations. Run the full existing test suite and all quality gates. Give me the section 16.3 report with screenshots, then stop.

**If something broke:**
> The previous package broke `<describe it>`. Do not rewrite the feature. Find the smallest change that fixes it, add a test that would have caught it, and run the full suite again. Then stop.

---

## Appendix B — Regulatory and standards references (verify before relying on them)

These are the references the design leans on. **Treat every figure, date, list and limit as editable master data or a setting, never as code.** The hospital's quality officer or legal adviser must confirm the current text before go-live.

- Accreditation standards for AYUSH hospitals (NABH) and the national teaching-hospital minimum standards (NCISM).
- Digital Personal Data Protection Act 2023 and its Rules (consent, minors, rights, grievance timelines, security safeguards, breach handling).
- Drugs and Cosmetics Rules, 1945: the Schedule E(1) substance list and caution requirement; dosage-form shelf-life limits. The official lists change by gazette notification, so the formulary flag and shelf-life table are import-driven.
- National pharmacovigilance reporting form for Ayurveda, Siddha and Unani medicines.
- Telecom commercial-message rules for OTP and service messages (registered sender, approved templates, quiet hours).
- National digital health mission scan-and-share workflow.
- WHO ICD-11 Traditional Medicine Module and the national Ayurveda morbidity code list.
- Insurance regulator rules for cashless discharge turnaround.

Nothing in this appendix is legal advice. If the hospital has a different rule, the hospital's rule goes into the settings.
