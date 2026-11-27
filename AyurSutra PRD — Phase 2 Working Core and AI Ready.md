# AyurSutra PRD — Phase 2: Working Core and AI Ready

Phase 2 of 10 (Phases 0–9) · Version 1.0 · 22 Nov 2026 · Depends on: every Phase 0 and Phase 1 acceptance test ticked

## 1. Purpose and assumptions

Phase 2 is the first phase you can run end to end by hand: register a patient, see the doctor, write a plan, schedule the sessions, run the therapy on the floor and print the papers. It also builds both AI models completely, so the only thing missing is data.

**Assumptions**

- **Basic versions only.** Basic means the whole flow works and every safety-critical rule is in (overlap locks, allergy and fitness hard stops, audit log, faculty sign-off). It does not mean extras.
- **Demo mode.** Clinical content (procedure list, checklists, vital limits, diagnosis list, formulary, consent text, documents, questionnaire) belongs to KLE's doctors. So you can see everything work now, Phase 2 ships clearly labelled DEMO content. Demo content is invented placeholder text and numbers. It is never clinical guidance and can never reach production (section 3).
- Same five roles as Phase 0. Housekeeping actions are done on the supervisor tablet. Vitals are entered by the doctor because there is no triage role yet.
- OPD only. No admission, no pharmacy dispensing, no stock, no billing, no messaging.

**Phase 2 exit:** a person who has never used the system completes the manual walkthrough in section 14 in under 30 minutes, every test in section 15 passes, and both AI models run on demo data and are marked ready for real data.

## 2. Roadmap after this change

Phase 2 now carries the basic scheduler, basic floor operations and both AI models. Later phases deepen them.

| Phase | Name | Delivers |
| --- | --- | --- |
| 3 | Scheduler depth | Cascade insert for VIP or emergency, late and missed handling with re-proposal, therapist absence and room breakdown handling, washrooms as separate resources, next-day roster publish |
| 4 | Clinical depth | Ayurvedic examination fields, vega and Basti entries, shuddhi grade, adverse event review workflow, baseline outcome scores, rule version screens |
| 5 | AI on real data | Load KLE's dataset and documents, train, evaluate, shadow run, approval |
| 6 | Stock and patient-brought oils | Store ledger, batches, consumption per session, reservations, low-stock list |
| 7 | Outcomes and follow-up | Samsarjana tracker, follow-up scores, call list |
| 8 | Booking and messaging | Appointments, reminders, OTP, SMS and WhatsApp, public booking page |
| 9 | Hardening and expansion | Standby server, drills, shadow pilot, go-live, extra roles |

## 3. Demo mode and production guard

- Setting app\_mode is DEMO or PRODUCTION. In DEMO every screen shows a yellow DEMO banner.
- The seed command creates five demo logins (PINs shown only in DEMO), 2 counters, 3 therapy rooms, 4 therapists (mixed gender), a demo Procedure Master, demo fitness checklists, demo vital limits, a demo diagnosis list, a demo formulary, 15 demo questionnaire items, 3 demo documents and a demo Prakriti model. Every row carries is\_demo = true. A reset command wipes demo data.
- PRODUCTION refuses to start while any is\_demo row is active, any consent version is TEST ONLY, or any fail-closed setting is unset.
- **Fail closed.** If a safety rule needs a value KLE has not signed (vital limits for Vamana, Virechana or Basti; room type for a procedure; duration), the action is blocked and the screen names the missing setting. It never passes silently.

## 4. Scope

**Must work in Phase 2**

- Doctor queue, call next, vitals, allergy and pregnancy status
- Consultation: complaints, diagnosis, prescription, treatment plan, advice, follow-up date, sign, PG sign-off, addenda
- Procedure Master, fitness checklists, hard stops, overrides
- Basic scheduler with six constraints, database overlap locks, supervisor grid
- Floor: pre-procedure check, therapist tablet, session states, adverse event, live board, daily register PDF
- Printouts: prescription and advice sheet, schedule card
- Model 1 (Prakriti ANN) and Model 2 (RAG + LLM assistant), complete and waiting for data
- Demo mode and a manual walkthrough

**Not in Phase 2**

- Examination fields beyond free text, vega, Basti, shuddhi entries (Phase 4)
- Lab orders, pharmacy dispensing, stock, oils (Phases 6 and later)
- Outcome scores, diet tracker, follow-up calls (Phase 7)
- Booking, reminders and every message (Phase 8)
- Cascade insert, absence and breakdown handling (Phase 3)
- IPD, billing, triage, ward and extra roles

## 5. Permissions added

| Role | Permissions added |
| --- | --- |
| DOCTOR | queue:view, visit:call, clinical:view, vitals:record, allergy:record, consult:edit, consult:sign, rx:create, plan:create, plan:override, faculty:cosign (faculty only), ai:prakriti, ai:assistant, adverse:review, record:break\_glass |
| SUPERVISOR | schedule:view, schedule:edit, schedule:accept, session:set\_state, precheck:record, consent:record\_procedure, hold:set, cleaning:set, resource:set\_status, adverse:view, board:view, register:print, closeout:run, clinical:view\_limited (only what a session needs) |
| THERAPIST | session:tap (Start, End, Need Help, Adverse Event, Wrong Patient) |
| RECEPTION | doc:reprint, queue:view with the new statuses and a Needs scheduling flag. No clinical content |
| ADMIN | reference:manage for procedures, rooms, therapists, formulary, diagnosis list and documents; model:switch; model:train; rule:view |

An on\_duty flag on DOCTOR accounts decides who receives adverse event alerts.

## 6. Doctor workflow

### 6.1 Queue and call next

- The doctor queue lists checked-in visits sorted by visit type priority, then token, with minutes waiting. The common pool is open to all doctors; an assigned doctor field is honoured when set.
- Call Next or a pick sets IN\_CONSULTATION, stores the start time and shows other doctors Being seen by Dr (name). Not this patient reverses a wrong pick.
- New visit statuses (rows in status\_definition): IN\_CONSULTATION, CONSULT\_DONE, PENDING\_FACULTY\_SIGNOFF.

### 6.2 Vitals, allergy and pregnancy

- The doctor enters weight, height (BMI calculated for adults), blood pressure, pulse, temperature (a Fahrenheit entry is converted and stored as Celsius), SpO₂ and optional random blood sugar.
- Impossible values are rejected and block saving: weight below 1 or above 250 kg; height below 30 or above 220 cm; systolic below 50 or above 300; diastolic below 30 or above 200; systolic not above diastolic; pulse below 20 or above 250; temperature below 30 or above 45 °C; SpO₂ below 50 or above 100; sugar below 10 or above 1000 mg/dL.
- Alert values (adult BP 140/90 or above, or 90/60 or below; pulse below 50 or above 110; temperature 38.0 or above; SpO₂ below 94) are settings marked assumed. They save with an amber flag.
- Allergy status is mandatory before a prescription can be signed: No known allergies, Unknown, or a list. Allergy chips cover drugs, foods and massage substances such as sesame oil and coconut oil, plus free text. Allergens are stored as codes.
- Pregnancy status is asked for female patients in the age band set in settings (assumed 12 to 55). Unknown shows an amber flag.
- A red allergy banner shows on every clinical screen while an allergy exists.

### 6.3 Consultation

1. Summary panel: demographics, allergy banner, vitals, last visit, active course.
2. Complaints: chips plus duration (number and unit) plus free text in any language. The system may suggest a chip from a synonym list; the doctor confirms every mapping. Nothing maps silently.
3. Examination: one free-text field in this phase.
4. Prakriti: Start Prakriti Assessment (section 9).
5. Diagnosis: primary and up to three secondary from the diagnosis list, each provisional or confirmed. A mapped modern code is optional and editable.
6. Prescription: medicines from the formulary, with dose, timing, anupana and duration as chips. Safety checks run per line (section 7). The prescription is printed, not dispensed.
7. Treatment plan: procedure chips with number of sittings, preferred start window, oil or medicine as text, special instructions, a needs-ground-floor tick and, for the three fitness-checked procedures, the fitness checklist.
8. Advice chips and follow-up date.
9. Assistant panel (section 10).
10. Sign and Finish. The note locks and the end time is stored. Later changes are dated addenda by a doctor.

### 6.4 PG and intern notes

A note signed by a PG or intern becomes PENDING\_FACULTY\_SIGNOFF. Nothing reaches printing or the scheduler until the supervising faculty doctor opens it from a To Sign list, edits if needed and signs. The faculty name is stored. Signing several notes at once is a setting, default off.

### 6.5 What happens on sign

- A prescription and advice sheet prints in the patient's language, with a QR holding only the Prescription ID and checksum. Reception can reprint it.
- The plan appears on the supervisor's Needs Scheduling list within about 2 seconds.
- Visit status becomes CONSULT\_DONE. Reception sees the next step: Scheduling.

## 7. Procedure Master and safety rules

**Procedure Master** (KLE supplied; demo rows in DEMO): code, names in four languages, room type needed, allowed time window, standard duration, rest days between sittings, qualified therapist group, equipment, whether fitness-checked, active flag. A procedure missing room type, window or duration cannot be scheduled (fail closed).

**Rules are data.** Each rule belongs to a rule\_set with versions in DRAFT, APPROVED or RETIRED. Only users in the approval group can approve a version. Every decision stores the rule version that produced it.

| Type | Checked in Phase 2 | Effect |
| --- | --- | --- |
| Hard stop | Allergy to a prescribed substance; allergy status missing; missing fitness checklist for a fitness-checked procedure; missing procedure consent at the floor; out-of-range vitals before such a procedure; vital limits not configured | Cannot save or start. Override needs a doctor's reason chip. An absolute contraindication also needs a second named approver from the approval group |
| Soft warning | Duplicate medicine; procedure repeated too soon; unusually long duration | Yellow banner, Acknowledge to continue |

Every override is logged and listed for the supervisor.

## 8. Basic scheduler

### 8.1 Resources

resource rows of type ROOM, THERAPIST, EQUIPMENT and WASHROOM. Rooms have a room type and floor. Therapists have gender, qualification list and shift hours. WASHROOM and an is\_attached\_to\_room flag exist in the schema now, but Phase 2 uses a fixed buffer per room (washroom and cleaning minutes from settings) instead of separate washroom booking.

### 8.2 Six constraints, checked on every session

| # | Constraint | Override |
| --- | --- | --- |
| 1 | Room type matches the procedure | None |
| 2 | Session falls inside the procedure's allowed time window | Doctor only, with reason, set in the plan |
| 3 | Therapist is qualified | None |
| 4 | Gender match: a female patient gets a female therapist. Rule for male patients is a setting (assumed Any). Other or Prefer not to say is confirmed by the supervisor with the patient | Supervisor, with the patient's agreement and a chaperone name recorded |
| 5 | Equipment is free for the whole slot and not under repair | None |
| 6 | Full occupancy: therapy plus washroom, cleaning and buffer minutes block the room | None |

Also checked: the patient is not in two sessions at once, ground-floor need, and rest days between sittings.

### 8.3 Steps

1. The signed plan appears in Needs Scheduling.
2. Auto-proposal fills every sitting of the course, earliest feasible day and slot first, on a 15-minute grid (setting), status PROPOSED.
3. The supervisor grid shows one row per session: date, time, room, therapist, procedure, duration, six tick marks. A red cross says in plain words which constraint failed.
4. The supervisor can accept all, or edit one session from a list that shows only options passing all six checks. The system rechecks that session and later sessions that depend on spacing. Unaffected days stay unchanged.
5. The supervisor ticks Patient agreed (who agreed, when). The course becomes SCHEDULED.
6. The schedule card prints in the patient's language: dates, times, room names, procedure names and the instruction for the day from KLE's approved text.
7. If no feasible slot exists, the screen names the blocking constraint and the nearest alternatives.

### 8.4 Overlaps are impossible

Every session writes reservation rows for its room, therapist, equipment and patient, each with a time range. A PostgreSQL exclusion constraint (btree\_gist) forbids two overlapping ranges for one resource. Two supervisors saving the same slot together: one succeeds, the other sees This slot was just taken and the screen reloads. Each session has a version number so a stale screen cannot overwrite a newer change.

## 9. Floor operations (basic)

### 9.1 Session states

| State | Set by | How |
| --- | --- | --- |
| SCHEDULED | System | On accept |
| ARRIVED | Supervisor | Scans the slip QR or taps Arrived |
| HOLD | Supervisor or doctor | Hold plus reason chip. The slot is kept for the hold window (setting) |
| IN\_PROCEDURE | Therapist | Start, enabled only after the pre-procedure check is complete |
| WASHROOM | Supervisor | Washroom In and Out, optional |
| CLEANING | Supervisor | Cleaning Start and Cleaning Done |
| ROOM\_READY | Supervisor | Room Ready |
| COMPLETED | System | After End and post-procedure chips |
| MISSED, CANCELLED | Supervisor | With reason |

An adverse event is a flag on the session, not a state, and can be raised in any state except SCHEDULED. Each tap writes one append-only session\_event row: user, device, server time, device time if offline.

### 9.2 Pre-procedure check (supervisor tablet)

Identity confirmed by name; last meal time and type; procedure consent present; vitals entered. For fitness-checked procedures, out-of-range vitals, a recent meal outside the allowed window, a missing checklist or a missing consent puts the patient on HOLD and alerts the doctor. Procedure consents (text from KLE, demo text in DEMO) are recorded here by the supervisor with signer, relation and witness.

### 9.3 Therapist tablet

Big buttons, no typing. The screen shows first name, age, gender, token, procedure, oil or medicine text and allergy alerts in large type. The therapist confirms the person by scanning the slip or tapping the token. Wrong Patient cancels the start and logs an incident. Buttons: Start, End, Need Help (alerts supervisor), Adverse Event, Stop Procedure (reason stored).

**Adverse Event** opens one screen of chips (giddiness, nausea, vomiting, low BP, breathlessness, chest pain, fainting, skin reaction, other) and a severity (mild, moderate, severe). Saving alerts the on-duty doctors and the supervisor with banner and sound, stores the time and repeats after 2 minutes until acknowledged (setting). Severe shows an Emergency button with the casualty desk number from settings. The event cannot be closed without a doctor's review.

### 9.4 Board and offline

- Live board: read-only wall screen at /board, one tile per room with state, elapsed time and the next patient. Shows token and first name only (setting).
- Tablets use the Phase 0 offline queue. A tap made offline carries device time, labelled, and merges on reconnect. A Not synced counter shows.

### 9.5 Registers

- Daily Procedure Register PDF (A4 landscape): date, token, name, UHID, procedure, room, therapist, start, end, state, adverse event flag. Layout is generic now and is replaced by a copy of KLE's paper register when KLE provides one.
- Day closeout lists sessions without a final state, corrected times and unreviewed adverse events. After closeout, edits need the supervisor and a reason.

## 10. Model 1: Prakriti ANN (built, waiting for data)

**Flow.** The questionnaire opens one question per screen in the patient's language with large buttons, an audio button and Don't know. The screen records who answered (patient or attendant) and whether the patient was acutely ill. Answers are always saved. A suggestion is stored as AI\_SUGGESTED\_UNVERIFIED and shows the advisory badge. The doctor chooses Accept, Edit or Reject (reason chip). Only the doctor-verified result counts as the patient's Prakriti. With no model enabled, the doctor enters Prakriti by hand, and the system collects labelled data from day one.

**Model.** A small PyTorch multilayer perceptron with two hidden layers and dropout, softmax over Vata, Pitta and Kapha, temperature-scaled for calibrated confidence. The leading dosha and probabilities are shown. A dual type is shown when the second probability is within a margin set in settings (assumed 10 points, for KLE to confirm). The top three contributing questions are shown using attribution on the answers.

**Input rule.** The allow-list holds questionnaire answers only. No name, UHID, phone, address or date of birth ever reaches the AI service. Acute illness and who answered are stored with the assessment and used to filter training data, not as inputs.

**Training pipeline (command line, run by the project owner).** Validates the dataset schema, removes duplicates, reports class balance, splits by patient so one person never sits in both train and test, fixes the random seed, runs cross-validation, trains, calibrates and writes a report: accuracy, macro F1, per-class recall, confusion matrix, calibration error. The model is saved with its dataset hash and registered as SHADOW. It refuses to train below a minimum set in settings (assumed 300 labelled records and 50 per class) and says why. Approval needs the approval group and metric floors that KLE sets; with floors unset the model cannot be approved.

**Dataset format (what KLE or you provide):**

| Column | Content |
| --- | --- |
| record\_id | Random ID, never a UHID |
| form\_version | Questionnaire version |
| q001 to qNNN | Chosen option code, or blank for Don't know |
| label\_primary | Doctor-verified dosha code |
| label\_secondary | Optional |
| verified\_by\_role | Faculty or PG |
| acute\_illness | Yes or No |
| who\_answered | Patient or Attendant |
| language | Kannada, English, Hindi, Marathi |

**Collection and export.** Records from consenting patients (research consent Yes) with a doctor-verified label can be exported as an anonymised file by the project owner's command. Each export is logged. Retraining always creates a new SHADOW version.

**Demo model.** A generator creates a synthetic dataset from simple made-up rules, trains a DEMO model and registers it flagged DEMO\_ONLY. It shows a DEMO MODEL banner, cannot be approved and blocks PRODUCTION start.

## 11. Model 2: RAG + LLM assistant (built, waiting for documents)

**Purpose.** A collapsible assistant panel in the consultation answers doctors' questions strictly from KLE-approved documents. It never reads or writes the patient record, and it never inserts text into a note.

**Ingestion.** ADMIN uploads PDF, DOCX, TXT or Markdown files. Each document has: title, type (SOP, contraindication rules, fitness criteria, Pathya handout, classical text), language, version, approved\_by, approved\_on, status ACTIVE or RETIRED. Only ACTIVE documents are searched. Text is split by headings and paragraphs into chunks of about 500 tokens with overlap, embedded by a local multilingual embedding model and stored in pgvector, with a keyword index beside it. Retiring a document removes it from answers at once.

**Answering.**

1. The question is checked: queries containing a phone number or UHID pattern are rejected with a warning not to type patient details.
2. Retrieval returns the top chunks by vector and keyword score.
3. If the best similarity is below the threshold (setting), the answer is the fixed fallback in all four languages: Not covered in KLE's approved guidelines — consult the duty physician.
4. Otherwise a local open-weight model, run through Ollama on the hospital server, writes an answer using only the retrieved passages, in the user's screen language.
5. A post-check rejects any answer with a sentence that has no citation, or that cites a chunk not retrieved. A rejected answer becomes the fallback.
6. The answer shows citation chips (document title, version, section) that open the passage.

Embedding and language models are settings. The exact models are chosen by testing on KLE's server hardware, including Kannada, Hindi and Marathi questions. If the language model is unavailable or too slow (timeout setting), the panel degrades to showing the retrieved passages only.

**Logging.** Every query writes a model\_prediction row: user, question, retrieved chunk IDs and scores, answer, citations, outcome (answered, fallback, rejected), model versions. A thumbs rating with reason chip is stored. ADMIN's kill switch disables the assistant at once.

**Evaluation harness.** A command runs a test file of at least 30 questions with expected source documents and 10 out-of-scope questions. It reports retrieval hit rate, citation validity and fallback correctness. Out-of-scope questions must produce the fallback every time, or the model cannot be approved.

**Demo.** Three DEMO documents (invented text) let you see answers, citations and the fallback working.

## 12. Data model additions

| Group | Tables |
| --- | --- |
| Clinical | vitals, allergy\_entry, patient\_allergy\_status, pregnancy\_status, consultation, complaint\_entry, diagnosis\_entry, medicine, prescription\_line, plan, advice\_entry |
| Safety | procedure, fitness\_checklist\_item, checklist\_response, procedure\_consent, safety\_check\_result, override\_record |
| Scheduling | resource, therapist\_profile, course, session, reservation (with exclusion constraints), schedule\_agreement |
| Floor | session\_event, precheck, hold, adverse\_event, daily\_register\_log, closeout |
| AI | prakriti\_assessment, ai\_document, ai\_chunk, training\_run, dataset\_export\_log (model\_prediction and model\_registry already exist from Phase 0) |

All follow the Phase 0 rules: standard columns, versions, void not delete, event log in the same transaction.

## 13. Work packages

Build in three milestones. Stop and run the matching part of section 14 at the end of each.

| Package | Content |
| --- | --- |
| **Milestone 2A: Clinical** |  |
| WP2.1 | Demo mode, production guard, seed and reset commands |
| WP2.2 | Doctor queue, statuses, Call Next, Not this patient |
| WP2.3 | Vitals, allergy, pregnancy, flags |
| WP2.4 | Consultation, diagnosis, formulary, prescription, print |
| WP2.5 | Procedure Master, rule engine, fitness checklists, overrides |
| WP2.6 | Plan, sign, PG sign-off, addenda |
| **Milestone 2B: Schedule and floor** |  |
| WP2.7 | Resources, six constraints, auto-proposal, exclusion constraints |
| WP2.8 | Supervisor grid, edit, accept, schedule card |
| WP2.9 | Session states, pre-procedure check, procedure consent, hold |
| WP2.10 | Therapist tablet, adverse event, board, offline use |
| WP2.11 | Daily register PDF, closeout |
| **Milestone 2C: AI** |  |
| WP2.12 | Prakriti questionnaire UI, assessment storage, manual entry path |
| WP2.13 | Prakriti training pipeline, inference, demo model, export |
| WP2.14 | Document ingestion, chunking, embeddings, retrieval |
| WP2.15 | Local model answers, guardrails, panel, logging |
| WP2.16 | Evaluation harnesses, final walkthrough fixes |

## 14. Manual walkthrough (see it working)

Run in DEMO mode with the five demo logins.

1. Reception: register a new patient with a Kannada name, take consent, check in, print the slip.
2. Reception queue shows the patient within 2 seconds.
3. Doctor (second browser): Call Next. Enter a bad blood pressure (rejected), then an alert value (amber). Add a sesame oil allergy.
4. Prakriti: answer the 15 demo questions. See the DEMO suggestion, then Accept, Edit or Reject.
5. Assistant: ask a question the demo documents answer (see citations), then an unrelated one (see the fallback).
6. Prescribe a demo medicine tagged with the allergen: see the hard stop.
7. Plan a demo fitness-checked procedure for 3 sittings without the checklist: hard stop. Complete it, sign.
8. Supervisor: open Needs Scheduling, see the proposal and six ticks, edit one day, accept, print the card.
9. Two browsers: try to accept the same slot. One is refused.
10. Procedure day: mark Arrived, enter an out-of-range vital (HOLD and doctor alert), correct it, record consent, release.
11. Therapist tablet: confirm identity, Start, Need Help, End. On another session raise an Adverse Event and watch the doctor banner and sound; review it as doctor.
12. Cleaning Start and Done on the supervisor tablet. Board updates.
13. Sign a note as PG, then sign it as faculty.
14. Disconnect a tablet from Wi-Fi, tap, reconnect: taps sync with device time labelled.
15. Print the Daily Procedure Register and run closeout.
16. Admin: switch the assistant off and watch the panel disable. Open the audit viewer and run the chain check.

## 15. Acceptance tests (Phase 2 is done only when all pass)

**Clinical safety**

- [ ] A prescription cannot be signed while allergy status is missing.
- [ ] A medicine whose allergen tag matches a recorded allergy is a hard stop; an override needs a reason.
- [ ] A fitness-checked procedure cannot be approved without its checklist, and an absolute contraindication needs a second approver.
- [ ] With vital limits unset, a fitness-checked procedure is blocked and names the missing setting.
- [ ] Impossible vitals are rejected by the database as well as the screen.
- [ ] A PG note reaches printing and the scheduler only after faculty sign. A signed note cannot be edited, only addended.
- [ ] Each stored decision records its rule version.

**Scheduling**

- [ ] No two sessions overlap for the same room, therapist, equipment or patient (concurrency test with 20 parallel saves).
- [ ] Room type, window, qualification, gender and equipment violations are each refused with a plain-language reason.
- [ ] A female patient is never given a male therapist without the recorded agreement and chaperone name.
- [ ] A stale screen cannot overwrite a newer session version.
- [ ] A procedure missing duration or room type cannot be scheduled.

**Floor**

- [ ] Start stays disabled until the pre-procedure check is complete.
- [ ] Wrong Patient cancels the start and logs an incident.
- [ ] An adverse event alerts doctor and supervisor, repeats until acknowledged and cannot close without doctor review.
- [ ] Offline taps keep order, are labelled with device time and do not duplicate on retry.
- [ ] The register PDF lists every session of the day.

**AI**

- [ ] The AI service rejects any input field not on the allow-list.
- [ ] A DEMO model cannot be approved and blocks PRODUCTION start.
- [ ] Training refuses a dataset below the minimum and says why.
- [ ] Cross-validation splits by patient with no leakage.
- [ ] Every assistant answer carries valid citations or is the fallback; all 10 out-of-scope test questions give the fallback.
- [ ] A retired document cannot appear in an answer.
- [ ] The kill switch disables either model within one request.
- [ ] With the language model stopped, the panel shows passages only.

**Production guard and manual walkthrough**

- [ ] PRODUCTION mode refuses to start with demo rows, TEST ONLY consents or unset fail-closed settings.
- [ ] A new tester completes the walkthrough in under 30 minutes.

## 16. Rules for the AI coding agent (added to earlier rules)

- Never invent clinical content. Demo content carries is\_demo and a DEMO label. Production code paths never read it.
- Safety rules fail closed. If a value is unset, block and say which.
- Build the AI evaluation harness before tuning any prompt or model.
- The AI service never receives identifiers, and the assistant never touches the patient record.
- Do not train or approve anything on demo data for real use.
- Finish one milestone, run its walkthrough steps, then stop and wait.

## 17. What you must still provide

| Item | For |
| --- | --- |
| Approved Prakriti questionnaire with Kannada, Hindi and Marathi text and audio | Model 1 |
| Labelled dataset in the section 10 format, doctor-verified | Model 1 |
| Approved SOPs, contraindication rules, fitness criteria, Pathya handouts, allowed classical excerpts | Model 2 |
| Metric floors for approval and the dual-type margin | Both models |
| Server hardware details (GPU or not) | Model 2 speed and model choice |
| Procedure Master, fitness checklists, vital limits, diagnosis list, formulary | Safety and scheduler |
| Room, therapist and shift list | Scheduler |
| Blank copies of KLE's paper registers | Register layouts |
| Consent wording for procedures | Floor |

## 18. Handoff to Phase 3

Phase 3 receives a working end-to-end system in demo mode, a tested scheduler core and both models ready to learn. It deepens scheduling (cascade insert, late and missed handling, absence, washroom booking, roster publishing) without changing the Phase 2 tables.
