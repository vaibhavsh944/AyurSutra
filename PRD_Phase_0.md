# AyurSutra PRD — Phase 0: Foundation

Phase 0 of 10 (Phases 0–9) · Version 1.0 · 22 Nov 2026 · Built from the AyurSutra Workflow Specification and the scope review

## 1. Purpose and assumptions

Phase 0 builds nothing a patient or therapist will touch. It builds the ground every later phase stands on: the database rules, login, audit log, ID generators, languages, live updates, offline tablet queue, printing, an empty AI service and backups. A hospital system cannot add these later without rewriting what came before, so they are done first and done carefully.

**Assumptions in this document**

- Phases are numbered 0 to 9, which makes ten. This file is Phase 0. If you meant "Phase 1" as the first phase, tell me and I will renumber.
- Only five roles exist at the start. More roles are added in late phases without code changes (section 5).
- Scheduling and both AI models are built early (Phases 3 to 5), not at the end.
- LAN-first: the hospital server holds all data and opens outbound connections only.
- Anything marked \[KLE to decide\] in the specification becomes an editable setting with a default, never a hard-coded value.

**Phase 0 exit:** a secure, empty AyurSutra that five test users can log into on a desktop and a tablet, in four languages, with every action audited, every ID generator tested, a working backup and restore, and an AI service that answers "no model enabled".

## 2. The ten-phase roadmap

| Phase | Name | Delivers | Roles active |
| --- | --- | --- | --- |
| 0 | Foundation | This document | Admin + 4 test roles |
| 1 | Registration and visits | Patient search, UHID, duplicate check, consents, check-in, token, slip, reception queue | Reception, Admin |
| 2 | Clinical core | Doctor queue, vitals, allergies, consultation, Procedure Master, fitness checklists, hard stops, signed note, PG sign-off, treatment plan | Doctor |
| 3 | Smart Scheduler | Rooms, washrooms, therapists, six constraints, database overlap locks, auto-proposal, supervisor grid, patient schedule card | Supervisor |
| 4 | Model 1: Prakriti ANN | Questionnaire, data capture, training pipeline, inference, shadow mode, doctor Accept/Edit/Reject | Doctor |
| 5 | Model 2: RAG + LLM assistant | Local document index, cited answers, fallback text, logging, kill switch | Doctor |
| 6 | Floor operations | Live board, one-tap therapist tablet, session states, offline sync, adverse events, day closeout, printable registers | Therapist, Supervisor |
| 7 | Stock and patient-brought oils | Store ledger, batches, procedure consumption, reservations, low-stock list | Adds Store staff |
| 8 | Outcomes, follow-up and messaging | Baseline and follow-up scores, Samsarjana tracker, follow-up list, reminders, phone and walk-in booking, public booking page | Reception, Doctor |
| 9 | Hardening, pilot and role expansion | Standby server, drills, shadow pilot, pilot, go-live, then extra roles (housekeeping, triage nurse, ward nurse, HOD, billing, kitchen, lab) only as KLE needs them | As needed |

Until Phase 9 adds them: housekeeping taps are done on the supervisor tablet, and vitals are entered by the doctor or reception. Billing, ward MAR, kitchen and lab stay out until KLE asks.

## 3. Scope

**In scope for Phase 0**

- Repository, environments, build and test pipeline
- PostgreSQL foundation, migrations and database-enforced rules
- Login, device registration, roles and permissions
- Append-only event log with tamper-evident hashing
- Void-with-reason pattern, versioned rows, idempotent writes
- ID generators with check digits
- Languages, fonts, clinical code and translation tables
- Live-update channel and tablet offline queue framework
- Print framework and QR codec
- AI service shell with model registry and kill switch
- Admin console (minimal), settings table, rule and form versioning shells
- Backup, restore test, health checks, clock check

**Out of scope for Phase 0**

- Any patient screen, appointment, visit, triage or consultation (Phases 1 and 2)
- Any scheduling logic (Phase 3)
- Any trained model or document index (Phases 4 and 5)
- Messaging, SMS, WhatsApp, OTP (Phase 8)
- Standby server and downtime drills (Phase 9), except a nightly backup

## 4. Locked technical decisions

These are defaults. Change one only with a written reason added to this table.

| Area | Decision | Why |
| --- | --- | --- |
| Database | PostgreSQL 16 with btree\_gist, pgvector, pgcrypto, pg\_trgm, unaccent, fuzzystrmatch | Exclusion constraints for overlaps (Phase 3), vector search (Phase 5), fuzzy names (Phase 1) |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 | One language for API and AI |
| Frontend | React, TypeScript, Vite, Tailwind, TanStack Query, react-i18next | Fast screens, large-touch design |
| Tablets and desktops | Progressive web app with Workbox service worker and IndexedDB (Dexie) | Offline tap queue without app-store installs |
| Live updates | WebSocket fed by PostgreSQL LISTEN/NOTIFY; fallback poll every 10 s | Meets the 2-second target with no extra broker |
| Background jobs | Worker process using a Postgres job table | No Redis to maintain |
| AI service | Separate container, FastAPI, no internet access | Zero patient text leaves the building |
| Deployment | Docker Compose on the hospital server | One command to start, easy to restore |
| Transport | HTTPS on the LAN using a hospital-internal certificate authority; root certificate installed on every device | Service workers and camera QR scanning only work on secure origins |
| Passwords | PIN or password hashed with Argon2id | Spec requires PIN login |
| Fonts | Noto Sans, Noto Sans Kannada, Noto Sans Devanagari bundled locally | No CDN dependency on a LAN-first system |
| Time | Database timezone Asia/Kolkata, timestamptz columns, API returns ISO 8601 with +05:30 | Meets the IST rule with correct arithmetic |

## 5. Roles and access

### 5.1 The five starting roles

| Role | Phase 0 purpose | Notes |
| --- | --- | --- |
| ADMIN | Users, devices, settings, backups, model switches, audit viewer | Cannot see clinical content (none exists yet; the rule is built now) |
| RECEPTION | Test login only in Phase 0 | Full phone numbers visible |
| DOCTOR | Test login only | Attributes: is\_faculty, is\_pg\_or\_intern, supervising\_faculty\_id, account\_end\_date, in\_approval\_group |
| SUPERVISOR | Test login only | Panchakarma supervisor |
| THERAPIST | Test login only | Room tablet user; no typing screens |

### 5.2 Access rules to build now

- Permissions are codes in the form resource:action (for example patient:create). Roles are data, not code. A new role is added by inserting rows, with no deployment.
- Deny by default. Every API route declares the permission it needs. A route with no declaration fails the test suite.
- Enforcement is on the server. Hiding a button is never the control.
- Phone masking helper: any role without full-phone permission sees only the last 4 digits. Built now, used from Phase 1.
- Break-glass: a DOCTOR may open a record outside their list by choosing Emergency Access with a reason. The mechanism and its logging are built now.
- Later phases add their own permissions through migrations. A migration that adds a permission must also say which roles receive it.

## 6. Functional requirements

### 6.1 Repository and environments

- **P0-ENV-1** One repository with folders backend, frontend, ai\_service, db, deploy, docs. A README explains how to start everything with one command.
- **P0-ENV-2** Three environments: dev (laptop), staging (a spare PC on a test LAN), production (hospital server). Configuration comes from environment files. Secrets are never committed.
- **P0-ENV-3** Development uses synthetic data only. A seed script creates 200 fake patients later; no real patient data ever enters dev or staging.
- **P0-ENV-4** Continuous checks on every change: lint, type check, unit tests, database tests, migration up and down test.

### 6.2 Database foundation

- **P0-DB-1** All changes go through Alembic migrations. Nobody edits the database by hand.
- **P0-DB-2** Two database roles: an owner role that runs migrations, and an application role with no right to alter tables. On append-only tables the application role has INSERT and SELECT only.
- **P0-DB-3** Standard columns on every business table: id, created\_at, created\_by, created\_device, updated\_at, updated\_by, version (integer). Updates must send the version they read; a mismatch returns HTTP 409.
- **P0-DB-4** Nothing is deleted. Business tables carry voided\_at, voided\_by and void\_reason\_code. A void leaves the original visible to auditors, and the corrected row sits beside it.
- **P0-DB-5** Value rules are database CHECK constraints, not only screen rules. Ready for Phase 0: phone matches ^+91\[6-9\]\[0-9\]{9}$; age between 0 and 120; end time not before start time.
- **P0-DB-6** Foreign keys are always enforced.
- **P0-DB-7** Clinical values are stored as codes (section 6.7). Display text comes from the translation table.
- **P0-DB-8** Extensions are enabled in the first migration so Phases 1, 3 and 5 need no schema surgery.

### 6.3 Login, devices and sessions

- **P0-AUTH-1** Accounts are created only by ADMIN. Each person has one personal account. Fields: user ID, name, role, screen language, active flag, end date.
- **P0-AUTH-2** PIN or password rules: at least 6 characters, hashed with Argon2id. Five wrong tries lock the account for 10 minutes. The lock and the attempts are logged.
- **P0-AUTH-3** PIN reset is done by ADMIN or the unit supervisor in person, never by phone or message. Reset forces a new PIN at next login.
- **P0-AUTH-4** Every device is registered by ADMIN before use: name, type (desktop, tablet, wall screen, printer host), location, status. A device holds a device token. Every request carries the device ID, so every save can record user ID, device ID and server time.
- **P0-AUTH-5** Auto-logout after 2 minutes idle on shared tablets and 10 minutes idle on desktops. Idle times are settings.
- **P0-AUTH-6** The logged-in user's name and role show at the top of every screen.
- **P0-AUTH-7** A disabled device cannot log anyone in or sync a queue. A lost tablet is disabled in one click and the event is logged.
- **P0-AUTH-8** Account end dates are enforced automatically. A PG or intern account stops working on its end date.
- **P0-AUTH-9** Sessions use secure, HTTP-only cookies. A stolen cookie is useless without the registered device token.

### 6.4 Event log (audit)

- **P0-LOG-1** One append-only table records every create, change, void, login, logout, failed login, lock, override, permission change, setting change, model action and clinical-record view (view logging is built now and used from Phase 2).
- **P0-LOG-2** Fields: event ID, server time, user ID, device ID, entity type, entity ID, action, old value, new value, reason code, source (live, back-entered, offline-synced), request ID.
- **P0-LOG-3** The write to the event log happens in the same database transaction as the change it records. If the log write fails, the change fails.
- **P0-LOG-4** Tamper evidence: each row stores the hash of the previous row. The hash is computed in a database trigger that takes an advisory lock so the chain stays in order. At hospital volumes this is acceptable; a load test (section 11) must prove it.
- **P0-LOG-5** A nightly job writes a daily anchor hash to a separate table and to a file copied to the backup target. A verify command re-walks the chain and reports the first break.
- **P0-LOG-6** The application role cannot UPDATE or DELETE this table. A test proves it.
- **P0-LOG-7** Retention length is a setting. KLE's legal team sets it.

### 6.5 Identifiers

One ID service, used by every phase. Counters live in a table and are taken with a row lock so two requests never get the same number.

| ID | Format | Reset | Phase 0 deliverable |
| --- | --- | --- | --- |
| UHID | Configurable. Default AS- + 7 digits + 1 check digit | Never | Generator, validator, switch for KLE's own format, reserved downtime range |
| Booking reference | 6 characters from ACDEFGHJKMNPQRTUVWXY2346789 | Random | Generator using a secure random source, unique constraint, retry on clash |
| Visit ID | V-YYMMDD-NNNN | Daily | Generator |
| Token | 1 to 999 per counter | Daily | Generator |
| Course ID, Session ID | C-UHID-n, S-courseID-day-sitting | Per patient / course | Format helpers |
| Prescription ID | RX-YYMMDD-NNNN | Daily | Generator |
| Bill number | Per accounts format | Financial year (1 April) | Gap-free generator, built but unused until a billing phase |

- **P0-ID-1** Check digit algorithm: Verhoeff on the 7 digits. It catches every single-digit error and every swap of two neighbouring digits. A test proves this over all single-digit and adjacent-swap errors for 10,000 random UHIDs.
- **P0-ID-2** A UHID is never reused, never edited. Merging two patients keeps the old UHID as an alias.
- **P0-ID-3** The downtime UHID range per counter is a setting, kept apart from the live range, so paper-issued UHIDs can never clash with system-issued ones.
- **P0-ID-4** Gap-free series (bill numbers) never skip on a failed transaction. Other series may skip but never repeat.
- **P0-ID-5** QR codec: the payload is UHID, Visit ID and a short checksum only. Never a name, age, phone or diagnosis. The decoder rejects a payload that fails its checksum. Tests assert that no personal field can enter the encoder.

### 6.6 Shared validation

- **P0-VAL-1** One validation module with the same rules for the backend and the frontend: phone (+91 and a first digit of 6 to 9), age range, vitals impossible-value table (loaded from settings in Phase 2), time order.
- **P0-VAL-2** Required fields block the Save button. The button stays grey and a red line names the missing field, in the user's language.
- **P0-VAL-3** Time handling: stored as timestamptz, shown 24-hour to the second on staff screens, 12-hour with AM or PM in patient-facing output.

### 6.7 Languages and codes

- **P0-LANG-1** Four screen languages: English, Kannada, Hindi, Marathi. Staff choose at login and it is remembered.
- **P0-LANG-2** A missing translation shows English, never blank. A report lists untranslated keys.
- **P0-LANG-3** Tables code\_system, code and code\_translation hold clinical values (diagnosis, symptom, procedure, medicine, reasons). Each translation has a review\_status (machine, reviewed by native speaker) and a reviewer name. Seeded with a few synthetic test codes only.
- **P0-LANG-4** The reason lists used all over the specification (override reasons, void reasons, hold reasons) are rows in a reason\_code table, seeded with generic placeholders for KLE to edit.
- **P0-LANG-5** The system never invents clinical content. Clinical lists come from KLE's doctors and enter through approved import files.

### 6.7a Live updates and offline queue

- **P0-LIVE-1** A WebSocket channel pushes a change to every subscribed screen within about 2 seconds, built on LISTEN/NOTIFY. If the socket drops, the screen polls every 10 seconds and shows a small "reconnecting" bar.
- **P0-LIVE-2** Offline queue framework for tablets: every tap is stored in IndexedDB with an idempotency key, the user, the device and the device time labelled as device time. On reconnect the queue is sent in order. The server saves the server time, keeps the device time in a separate field, marks the source offline-synced, and ignores duplicates by idempotency key.
- **P0-LIVE-3** The screen shows a "Not synced" counter while the queue holds items. The supervisor and ADMIN can see counts per device.
- **P0-LIVE-4** A queued tap that conflicts with newer server data (version mismatch) is not applied silently. It goes to a conflict list for a person to resolve.
- **P0-LIVE-5** The server alerts ADMIN when a device has been offline for more than 5 minutes.

### 6.8 Interface foundation

- **P0-UI-1** Design system with three size classes: desk (standard), tablet (large), therapist (extra large: buttons at least 64 px, high contrast, no text entry).
- **P0-UI-2** Shared components: top bar with user name and role, language switch, reconnecting bar, red required-field message, confirmation dialog with reason chip list, toast, table with live row updates.
- **P0-UI-3** Home screen per role showing only what that role may open (empty tiles in Phase 0).
- **P0-UI-4** Works on current Chrome and Edge on Windows, and Chrome on Android tablets. No other browser is a Phase 0 target.
- **P0-UI-5** Accessibility: large text option, colour is never the only signal (symbol or text beside every colour).

### 6.9 Print framework

- **P0-PRINT-1** A print service renders a template into a thermal-slip layout (80 mm) and an A4 PDF, in any of the four languages, with the bundled fonts.
- **P0-PRINT-2** Every print is logged. A reprint is marked as a reprint.
- **P0-PRINT-3** A test page prints a Kannada, Hindi and Marathi line and a QR from the QR codec, so printer and font problems are found now.

### 6.10 Settings, rules and forms shells

- **P0-SET-1** A settings table holds every \[KLE to decide\] value: key, value, default, status (assumed or confirmed), confirmed\_by, confirmed\_on. ADMIN edits; every edit is logged.
- **P0-SET-2** Seed with the defaults from the specification: self-booking window 14 days, late-patient grace 15 minutes, hold window, roster publish 17:00, reminder 17:00, quiet hours 21:00 to 07:00, idle logout 2 and 10 minutes, offline alert 5 minutes, expiry alerts 90, 60, 30 days. All marked assumed.
- **P0-SET-3** rule\_set and rule\_version tables with statuses DRAFT, APPROVED, RETIRED. A version cannot become APPROVED except by a user in the approval group, and the approver and date are stored. Used from Phase 2.
- **P0-SET-4** form\_definition table, versioned, so every stored answer carries the form version.

### 6.11 AI service shell

- **P0-AI-1** Separate container on an internal network with no internet route.
- **P0-AI-2** Model registry table: model name, version, status (SHADOW, APPROVED, DISABLED), approved\_by, approved\_on. Only APPROVED output is shown to doctors. SHADOW runs silently and logs.
- **P0-AI-3** Kill switch: ADMIN sets a model DISABLED in one click, effective at once. A disabled model returns MODEL\_DISABLED and the caller falls back to rules only.
- **P0-AI-4** The backend, not the AI service, writes model\_prediction rows: model and version, input reference, output, confidence, shown to whom, action taken (Accept, Edit, Reject, reason). Every call records the model version.
- **P0-AI-5** Zero-identifier contract: each model declares an allow-list of input fields. Any field not on the list is rejected. Names, UHID, phone and address can never be on a list.
- **P0-AI-6** Endpoints now: /health, /models, and a stub /predict that returns MODEL\_NOT\_LOADED. Real models arrive in Phases 4 and 5.
- **P0-AI-7** Every AI output is labelled advisory in the interface component library (a reusable AdvisoryBadge).

### 6.12 Backup, health and clock

- **P0-OPS-1** Nightly encrypted full backup of the database, kept on a second machine in the hospital. Continuous WAL archiving is switched on now so a standby can be added in Phase 9.
- **P0-OPS-2** A restore script and a monthly restore test into a throwaway database. The result is recorded. A backup that was never restored does not count.
- **P0-OPS-3** Failed backup alerts ADMIN, repeating at 08:00 and 12:00.
- **P0-OPS-4** Health endpoint for API, database, worker, AI service, disk space and clock drift. A morning clock check screen compares server time with NTP, falling back to a local source when the internet is down.
- **P0-OPS-5** Structured logs with request IDs, rotated, never containing PINs, OTPs or patient content.
- **P0-OPS-6** Encrypted disk on the server. Database connections inside the server use a local socket or a private Docker network.

### 6.13 Admin console (minimal)

Users (create, disable, end date, reset), roles and permissions (view and edit), devices (register, disable, last seen), settings, model registry and kill switch, event log viewer with search, backup status, sync status per device, health page. Nothing else.

## 7. Phase 0 tables

| Table | Key fields | Rule |
| --- | --- | --- |
| app\_user | user\_id, name, role\_id, language, active, end\_date, doctor attributes, pin\_hash, failed\_count, locked\_until | One person, one account |
| role, permission, role\_permission | codes, descriptions | Roles are rows |
| approval\_group, approval\_member | group, user | Used for rule and model approval |
| device | id, name, type, location, status, token\_hash, last\_seen, queue\_count | Registered before use |
| login\_session | user, device, started, ended, reason | Logged |
| event\_log | see 6.4 | Append only, hash chained |
| event\_anchor | day, last\_hash | Daily |
| id\_counter | series, period\_key, last\_value | Row-locked |
| setting | key, value, default, status, confirmed\_by, confirmed\_on | Edits logged |
| code\_system, code, code\_translation | system, code, language, text, review\_status, reviewer | Versioned |
| reason\_code | list, code, translations | Used by overrides, voids, holds |
| rule\_set, rule\_version | set, version, status, approver, approved\_on | Approval gate |
| form\_definition | form, version, fields, effective\_from | Versioned |
| model\_registry, model\_prediction | see 6.11 | Kill switch |
| offline\_queue\_item | idempotency\_key, user, device, device\_time, payload, status | Dedup by key |
| print\_log | template, user, device, is\_reprint | Logged |
| job | type, payload, status, attempts | Worker queue |

Build decisions now so later phases need no rewrite:

- Phase 3 will model therapy rooms and washrooms as separate resource rows with an is\_attached\_to\_room flag, because KLE may share washrooms between rooms.
- A reservation table with an exclusion constraint on resource and time range is created in Phase 3 using the btree\_gist extension enabled here.
- Clinical views and edits go through one service layer so view logging cannot be skipped.

## 8. API conventions

- Base path /api/v1. JSON. Every response carries a request ID.
- Errors use one shape: code, message key (translated by the client), field, request ID. No stack traces to clients.
- Every write accepts an Idempotency-Key header. Every update sends the row version and returns 409 on mismatch.
- Lists use cursor paging. Every list route filters by the caller's permission.
- Times in ISO 8601 with +05:30.
- OpenAPI schema is generated and committed. Frontend types are generated from it.

## 9. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Speed | 95 percent of API calls under 300 ms on the LAN with 50 simultaneous users; live push within about 2 seconds |
| Availability | Hospital screens keep working with the internet down; nothing in Phase 0 needs the internet at runtime |
| Data loss | Backup plus WAL archive supports recovery to within 15 minutes of a failure (target for KLE to confirm) |
| Security | HTTPS everywhere; Argon2id; encryption at rest; least privilege; no secrets in code; dependency scan in the pipeline |
| Privacy | No patient identifiers in logs, QR codes, URLs or AI inputs |
| Maintainability | Every module has tests; every migration is reversible; every setting is documented |

## 10. Work packages (build in this order)

| Package | Content | Done when |
| --- | --- | --- |
| WP0.1 | Repository, Docker Compose, environments, pipeline | One command starts all containers; pipeline is green |
| WP0.2 | Database migrations, extensions, roles, standard columns, CHECK rules | Constraint tests pass; app role cannot alter tables |
| WP0.3 | Event log, hash chain, anchor, verify command | Tamper test detects an edited row |
| WP0.4 | Login, lockout, devices, idle logout, end dates | All AUTH tests pass |
| WP0.5 | Roles, permissions, deny-by-default, phone masking, break-glass | Route-without-permission test fails the build |
| WP0.6 | ID service, Verhoeff, QR codec | ID tests pass |
| WP0.7 | Languages, fonts, code tables, reason codes, settings | Four languages render on a real tablet |
| WP0.8 | Live channel, offline queue framework, Not synced counter | Offline test passes (section 11) |
| WP0.9 | Interface foundation and role home screens | Three size classes reviewed on real hardware |
| WP0.10 | Print service and test page | Kannada, Hindi, Marathi and QR print on the real thermal printer |
| WP0.11 | AI service shell, registry, kill switch, prediction table | Kill switch test passes |
| WP0.12 | Backup, restore test, health page, clock check | One restore completed and recorded |
| WP0.13 | Admin console | All admin tasks possible without database access |

## 11. Acceptance tests (Phase 0 is done only when all pass)

**Security and audit**

- [ ] Five wrong PINs lock the account for 10 minutes and the lock is in the event log.
- [ ] A disabled device cannot log in or sync.
- [ ] The application database role cannot UPDATE or DELETE event\_log, and cannot alter tables.
- [ ] Editing one event\_log row directly (as the owner) is caught by the verify command.
- [ ] Every route without a declared permission fails the pipeline.
- [ ] ADMIN cannot open any clinical record view (test with a stub clinical route).
- [ ] Event log write failure rolls back the business change.
- [ ] Load test: 50 simultaneous writers produce an unbroken hash chain with p95 latency under 300 ms.

**Data rules**

- [ ] Phone numbers not matching the pattern are rejected by the database, not only the screen.
- [ ] Two simultaneous requests for the same ID series never return the same number (1,000-request test).
- [ ] Verhoeff test passes for single-digit and adjacent-swap errors.
- [ ] The QR encoder refuses any field other than UHID, Visit ID and checksum.
- [ ] A stale version number on an update returns 409.
- [ ] A void keeps the original row visible to auditors.

**Live and offline**

- [ ] A change on one screen appears on another within 2 seconds.
- [ ] Dropping the socket shows the reconnecting bar and polling continues every 10 seconds.
- [ ] Ten taps made offline on a tablet sync in order after reconnect, with device time labelled, and none duplicate when the sync is retried.
- [ ] A conflicting queued tap lands in the conflict list and is not applied.

**Languages and print**

- [ ] A missing Kannada string shows English.
- [ ] Kannada, Hindi, Marathi and English test slips print correctly on the real printer.

**AI shell**

- [ ] A DISABLED model returns MODEL\_DISABLED within one request of the switch.
- [ ] A field not on the allow-list is rejected.

**Operations**

- [ ] A full backup is restored into a clean machine and the event-log chain verifies.
- [ ] A backup failure raises the ADMIN alert.
- [ ] The whole stack runs with the internet cable unplugged.

## 12. Rules for the AI coding agent (Antigravity)

- Work one package at a time. Each package ends with a migration, tests and a short note, and the tests must pass before the next package starts.
- Never invent clinical values, thresholds, procedure data, diagnosis lists, consent wording or translations. Where the specification says \[KLE to decide\], create a setting with the assumed default and mark it assumed.
- Never add a runtime dependency on a CDN, an external API or the internet.
- Never put a name, UHID, phone number or diagnosis into a log line, URL, QR code or AI input.
- Never delete rows or edit an old audit row. Void and add.
- Every route declares its permission; every write is idempotent and versioned; every write logs an event in the same transaction.
- If the specification and this document disagree, stop and ask the project owner; do not choose silently.
- Write tests first for rules that protect patients: allergies, hard stops, overlaps, consent, access.
- Keep synthetic data separate from anything real.

## 13. Risks and answers

| Risk | Effect | Answer |
| --- | --- | --- |
| Hash chain slows writes | Slow screens | Advisory-lock trigger is simple and fast at this volume; load test is a gate. If it fails, chain per day instead of globally |
| Certificates not trusted on a tablet | Service worker and camera fail | Install the root certificate during device registration; test on every tablet model |
| Kannada or Devanagari print fails | Unreadable slips | Test page in WP0.10 on the real printer |
| Offline queue clashes with newer data | Wrong state shown | Version check and conflict list; no silent overwrite |
| AI agent drifts from the specification | Rules go missing | Section 12 rules, one package at a time, tests as gates |
| Hospital hardware unknown | Rework | Hardware answers (section 14) before WP0.1 ends |

## 14. Decisions needed to close Phase 0

1. KLE's existing UHID format, if any (default AS- + 7 digits + check digit is used until told).
2. One server PC and its specification, including whether a GPU exists for the Phase 5 language model.
3. The list of reception, doctor, supervisor and therapist devices, and the thermal printer model.
4. Who at KLE is the named person for account requests and device registration.
5. Whether the hospital can install a root certificate on its devices.

Phase 0 can start with defaults for all five, but 1 and 2 must be answered before Phase 1 and Phase 5 respectively.

## 15. Handoff to Phase 1

Phase 1 starts when section 11 is fully ticked. It receives: a working login and permission system, the ID service, the QR codec and print service, the live channel, the offline framework, four languages, the audit log, the settings table, and an admin who can add users and devices without touching the database.
