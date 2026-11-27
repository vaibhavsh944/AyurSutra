# AyurSutra PRD — Phase 1: Registration and Visits

Phase 1 of 10 (Phases 0–9) · Version 1.0 · 22 Nov 2026 · Depends on: every Phase 0 acceptance test ticked

## 1. Purpose and assumptions

Phase 1 builds the front door of the hospital: find or create the right patient without making duplicates, record valid consent, check the patient in, issue a visit, a token and a slip, and show the live queue. It is the first screen real patients touch, so it is built for speed, for spelling variation across Kannada, Hindi, Marathi and English names, and for a paper fallback when the system is down.

**Assumptions in this document**

- Walk-in registration only. Appointments, phone and online booking, OTP and every patient message arrive in Phase 8. The visit table carries an empty appointment link now so Phase 8 needs no rewrite.
- No triage role. After check-in the patient waits for a doctor. Vitals, allergies and medicines are recorded in Phase 2.
- No IPD admission, no billing, no payment collection. Payment category is a label only.
- Roles active: RECEPTION (all counter work), SUPERVISOR (VIP flag only), ADMIN (reference data and merges). No new roles.
- Consent wording, the service list and the village lists come from KLE as data. The system ships with TEST ONLY placeholders and refuses to start in production mode while any placeholder is active.
- All values marked \[KLE to decide\] are settings with an assumed default, as in Phase 0.

**Phase 1 exit:** two counters register 200 synthetic patients, including deliberate spelling variants, with no undetected duplicate. The returning-patient flow takes under 30 seconds and the new-patient flow under 3 minutes in staged tests (targets to be confirmed in the shadow pilot). Paper downtime and back-entry work. Every test in section 12 passes.

## 2. Scope

**In scope**

- Patient search (QR, UHID, name, phone, village) with phonetic and spelling tolerance
- New patient registration with duplicate prevention
- Contacts, attendants, locations, language and instruction format
- Four consents with version control, withdrawal and audio playback
- Visit creation, visit types, priority and VIP rules, emergency registration
- Token, colour and symbol, thermal slip, reprint log
- Live reception queue and the left-without-seen action
- Administrator merge and unmerge of duplicate records
- Paper downtime back-entry with reserved UHID ranges
- Reception daily report and a registration audit report

**Out of scope (later phases)**

- Appointments, reminders, OTP, SMS and WhatsApp (Phase 8)
- Vitals, triage, doctor queue actions and consultation (Phase 2)
- IPD admission, wristbands, beds (Phase 9 and after)
- ABHA and ABDM integration (switch exists, default off)
- Billing and scheme card numbers

## 3. Permissions in this phase

Permissions are added by migration and assigned to roles as follows. Anything not listed is denied.

| Role | Permissions added |
| --- | --- |
| RECEPTION | patient:search, patient:create, patient:update\_demographics, patient:view\_full\_phone, consent:record, consent:withdraw, visit:create, visit:update, visit:mark\_left, visit:reprint\_slip, queue:view, backentry:create, report:reception\_daily |
| SUPERVISOR | visit:set\_vip, queue:view, backentry:reconcile |
| ADMIN | patient:merge, patient:unmerge, duplicate:review, reference:manage (services, counters, locations, consent versions, priority reasons), report:registration\_audit, backentry:reconcile |

Rules:

- Only RECEPTION sees full phone numbers. ADMIN's merge screen shows name, age, village, UHID and last visit date only, with the phone masked to its last 4 digits.
- No role in this phase can see clinical data, because none exists yet.
- Only SUPERVISOR can set VIP. Reception cannot.

## 4. Registration workflow

### 4.1 Returning patient

1. Reception opens Check In and finds the patient by QR scan (USB scanner or tablet camera), UHID, or name, phone or village.
2. Results show up to 10 rows: name, age, gender, village, last visit date, UHID. The system never auto-selects a row.
3. Reception asks aloud for the patient's name and village (or age) and ticks Identity confirmed verbally. Check In stays disabled until it is ticked.
4. The screen shows the saved mobile number: Is this still your number? A changed number is added as a new contact. The old number is kept in history, never overwritten.
5. Reception sets service and visit type (4.4).
6. The system compares the patient's latest signed consent versions with the current versions. If any required consent is missing or older, the consent screen opens (4.5).
7. Reception presses Check In. The server creates the Visit ID and token, adds the patient to the queue and prints the slip.

### 4.2 New patient

1. Search first, even if the person says they have never visited.
2. If nothing matches, press New Patient and fill the form (4.3). Required fields keep Save grey with a red line naming the missing field.
3. Before saving, the duplicate check runs (section 5). A strong match opens a blocking window: This is the same person (the existing record opens) or This is a different person (a reason is required: twins, father and son with the same name, same name in another village, other).
4. The UHID is issued and shown in large type. Flow continues at step 5 of 4.1.

### 4.3 New patient fields

| Field | Required | Rule |
| --- | --- | --- |
| Full name | Yes | Any script. Stored as typed plus an automatic English transliteration for search. At least 2 characters. The transliteration is editable and marked auto until a person confirms it |
| Father or husband name | Asked, not required | Helps separate patients who share a name |
| Gender | Yes | Male, Female, Other, Prefer not to say |
| Date of birth or age | One of two | An age typed in is stored as estimated. Years, plus months if under 2. Range 0 to 120 |
| Mobile | Yes, unless No phone is ticked | +91 and 10 digits, first digit 6, 7, 8 or 9. Shown back in large grouped digits |
| Whose phone | Yes when mobile is given | Self, Spouse, Child, Relative, Neighbour, Other |
| Alternate contact | Required if No phone | Number and relation. A reason is chosen when No phone is ticked |
| Village or town, taluka, district, state | Yes | Searchable lists. A typed Other goes to an Admin approval list (5.7) |
| Preferred language | Yes | Kannada, English, Hindi, Marathi, Other |
| Instruction format | Yes | Printed text, or pictures with audio. Asked as: Would you like pictures and spoken instructions? |
| Attendant name, relation, phone | Required for patients under 18, over 65, or unable to answer | An IPD requirement is added in a later phase |
| Who is answering today | Yes | Patient or Attendant, stored with the visit |
| Referral source | No | Self, Doctor, ASHA or health worker, Camp, Other hospital, Family or friend |
| ABHA | No | Hidden unless the ABDM setting is on. Default off |
| Blood group | No | List |

The system never has columns for Aadhaar, caste or religion. A test asserts this (section 12).

### 4.4 Visit details at every check-in

- **Service:** from the service master (for example OPD Panchakarma, OPD General). KLE supplies the list. The service decides the place printed as Next place to go.
- **Visit type:** OPD, Priority, VIP, Emergency. IPD exists in the list but is disabled by a setting until its phase.
- **Priority** needs a reason from a list (senior citizen, disabled, pregnant, travelled more than 100 km, doctor's request) \[KLE to decide the list\]. The reason is stored and visible to the supervisor.
- **VIP:** SUPERVISOR login only.
- **Payment category:** self-pay, hospital scheme, government scheme, staff, charity \[KLE to decide\]. Label only.
- **Assigned doctor:** optional field, filled in Phase 2.

### 4.5 Consent

| Consent | Required for care | Recorded |
| --- | --- | --- |
| General consent to treatment and examination | Yes | Form version, language, who consented (patient or attendant name and relation), witness (the logged-in staff ID), time, and a signature on screen or a scanned thumb-impression form |
| Notice and permission to hold and use health data | Yes | Same fields |
| Permission to send messages on this number | No | Yes or No |
| Research and AI-training use of anonymised data | No | Yes or No. A No changes nothing in care and sets an exclusion flag for all research exports |

- Consent text is shown in the patient's language with a Play audio button. Audio is a file per language and version. If audio is missing, the screen says so and staff read the text aloud.
- Under 18: the guardian signs and the relation is recorded. An adult who cannot decide: the legal representative signs and the reason is recorded.
- Consent versions are rows with status DRAFT, ACTIVE, RETIRED. Wording is supplied by KLE's legal team. The system never writes consent text.
- Withdrawal is a new row and takes effect from that moment. The earlier row stays. The current status of each consent type is the latest row.
- Production guard: the app refuses to run in production mode if any active consent version is marked TEST ONLY.

### 4.6 What Check In produces

- A Visit ID (V-YYMMDD-NNNN), one per arrival.
- A token, 1 to 999, restarting daily per counter.
- Visit status CHECKED\_IN, and a row on the live queue within about 2 seconds.
- A printed slip (section 6).
- Registration timing: start and end time of the flow, stored for pilot measurement.

### 4.7 Emergency registration

Reception enters only a temporary name such as Unknown male about 45 years, and the patient goes straight to the queue as Emergency. The temporary record is flagged TEMPORARY. Reception completes it the same day. A list on the ADMIN screen shows temporary records older than 24 hours. Merging into the real record uses 5.5.

### 4.8 Editing and voiding

- Reception can correct demographics. Each edit stores old and new values and a reason code. The UHID is never editable.
- A wrong visit is voided with a reason, never deleted. The token is not reused.
- A phone number change adds a contact row with a valid-from time and closes the old one.

## 5. Search and duplicate prevention

### 5.1 Name normalisation and phonetic key

Every name is stored three ways: as typed, as an automatic Latin transliteration (an offline library, no internet), and as a phonetic key. The key is built by these steps, in this order:

1. Lowercase, remove honorifics (shri, smt, kumari, mr, mrs, dr) and punctuation.
2. Transliterate to simple Latin.
3. Collapse doubled letters. Treat long and short vowels as the same. Map v and w to v.
4. Drop h after a consonant (bh, dh, kh, gh, th, ph become b, d, k, g, t, p). Map sh and s to s.
5. Drop a trailing a. Remove spaces. Sort name parts so word order does not matter.

Examples that must match each other: Basavaraj, Basavaraja, Basavraj. Lakshmi and Laxmi. Vijaykumar and Vijay Kumar. Shivaji and Shivajee.

Search combines exact key match, trigram similarity (pg\_trgm) on the transliteration, and Levenshtein distance for short names. A test corpus of at least 300 true name pairs is built with KLE staff and held as a test fixture. Target: at least 95 percent of true pairs appear within the top 10 results. The false-alarm rate is measured and reported, not guessed.

### 5.2 Search rules

- Searches by name need at least 2 characters. Phone search needs at least 4 digits. A search never lists the whole register.
- Search results carry no clinical data, none existing yet.
- Search is rate-limited per user. Every search is logged with user, device, time and the number of results, but not the raw search text.
- Opening a patient from search is logged as a record view. A weekly report lists users with unusual patterns (many opens, repeated lookups of one person) for the ADMIN to review.

### 5.3 Duplicate score at New Patient

Scores are added up. All weights are settings with assumed defaults, tuned in the shadow pilot.

| Signal | Default points |
| --- | --- |
| Phonetic key equal, or trigram similarity at least 0.6 | 40 |
| Date of birth equal, or age within 2 years | 20 |
| Same village | 20 |
| Same gender | 10 (a different gender gives minus 10) |
| Same phone number | 10 |
| Father or husband name similar | 10 |

A total of 80 or more is strong and blocks saving until the receptionist decides. A total of 60 to 79 shows a yellow, non-blocking list. Every decision is stored: score, matched patient, choice and reason.

### 5.4 Two counters at once

Two receptionists may register the same new person at the same moment. The save takes a database advisory lock on the phonetic key, so the second save sees the first. As a second net, a background job scans for pairs scoring 80 or more after commit and lists them on the ADMIN duplicate review screen.

### 5.5 Merge and unmerge (ADMIN)

- Merging keeps one surviving UHID. The other UHID is kept as an alias and its record is marked MERGED, with a pointer to the survivor.
- In one transaction, visits, contacts, attendants and consents are re-pointed to the survivor. The event log records every moved row ID, so an unmerge can reverse it exactly.
- A merge needs a reason. Unmerge is allowed for 30 days \[KLE to decide\], and is also logged.
- Searching an alias UHID opens the survivor.

### 5.6 Shared phones

One phone number can belong to many patients. A phone search lists every match. The system never shows names linked to a number anywhere a patient could see them.

### 5.7 Reference data

Locations are loaded from an import file prepared by the project owner from an official source such as the Local Government Directory. The system does not invent village lists. A village typed as Other is saved against the patient as free text and added to an ADMIN approval list, where it is matched to the official list or added.

## 6. Token, slip and queue

### 6.1 Token, colour and symbol

- Tokens restart daily per counter, 1 to 999. A counter is a row tied to a registered device. At least two counters exist.
- Each token maps to a colour (6 colours) and a symbol picture (8 symbols) by a fixed rule, so the number, colour and symbol repeat in the same pattern every day. The number is always the main identifier.
- Thermal printers print black only. The slip therefore prints the symbol and the colour name in text. A coloured band is used only on the token display screen, or on pre-coloured paper if KLE chooses that \[KLE to decide\].

### 6.2 The slip

Thermal, 80 mm, in the patient's language. It carries: hospital name, UHID, Visit ID, token in very large type, name, age and gender, date and time, service, Next place to go, the symbol with the colour name, and a QR. The QR holds only UHID, Visit ID and checksum, from the Phase 0 codec. A second small tear-off carries only the token, symbol and colour name. A reprint is allowed and logged as a reprint.

### 6.3 Live queue

The reception queue shows today's visits: token, name, age, gender, visit type, priority flag, service, minutes waiting, status. It sorts by visit type priority, then token. The waiting timer turns amber after 10 minutes and red after 20 \[KLE to decide\]. It updates within about 2 seconds and falls back to 10-second polling.

Statuses in this phase: CHECKED\_IN, LEFT\_WITHOUT\_SEEN, VOIDED. Phase 2 adds the doctor statuses. The status list is a reference table, so later phases only add rows.

LEFT\_WITHOUT\_SEEN is set by reception with the time. It never blocks a new visit.

## 7. Downtime and back-entry

- Registration needs the server. If it is unreachable the counter shows a red banner and paper registration starts. Counters do not register offline.
- Each counter holds a sealed pack of pre-numbered paper forms. Their UHIDs come from a reserved downtime range per counter (Phase 0 setting), separate from live UHIDs.
- Back-entry screen: paper UHID, original paper time, counter, paper form number, entering user. The UHID must be inside that counter's reserved range and not already used. The record is saved with source back-entered and keeps the paper time.
- Back-entry is done by the same counter within the next working day \[KLE to decide\].
- After back-entry, SUPERVISOR or ADMIN runs Reconcile: paper forms counted against records created. Differences are listed and need a reason.
- A monthly report shows the share of back-entered records per counter.

## 8. Data model for Phase 1

| Table | Key fields | Rule |
| --- | --- | --- |
| patient | uhid, name\_original, name\_latin, name\_latin\_status, phonetic\_key, father\_husband\_name, gender, dob, dob\_estimated, language, instruction\_format, status (ACTIVE, TEMPORARY, MERGED), merged\_into | UHID unique, never reused |
| patient\_alias | alias\_uhid, patient | Created at merge |
| patient\_contact | patient, phone, whose\_phone, is\_primary, valid\_from, valid\_to | Not unique. History kept |
| attendant | patient, name, relation, phone | Many per patient |
| location\_village, location\_taluka, location\_district, location\_state | codes, names, translations | Imported, not invented |
| patient\_address | patient, village, taluka, district, state, free\_text\_village |  |
| consent\_form\_version | consent type, version, language, text, audio\_attachment, status, is\_test\_only | Written by KLE legal |
| consent\_record | patient, consent type, version, language, given\_by\_name, relation, witness\_user, signed\_at, status, signature\_attachment | Append only; withdrawal adds a row |
| attachment | id, type, path, sha256, created\_by | Files stored on the server disk, encrypted |
| service | code, names, next\_place, active | KLE supplied |
| counter | code, name, device, token\_series, downtime\_uhid\_from, downtime\_uhid\_to |  |
| visit | visit\_id, uhid, appointment\_id (empty), service, visit\_type, priority\_reason, payment\_category, counter, token, status, who\_answered, source (live, back-entered), check\_in\_time, original\_paper\_time | One per arrival |
| duplicate\_decision | patient, matched\_patient, score, choice, reason, user |  |
| registration\_timing | visit, flow\_started, check\_in\_pressed, patient\_kind | For pilot measurement |
| status\_definition | status, label, phase\_added | Reference table |

## 9. Main API routes

| Route | Purpose | Permission |
| --- | --- | --- |
| GET /patients/search | Search | patient:search |
| POST /patients | Create, with duplicate check | patient:create |
| PATCH /patients/{uhid} | Edit demographics (versioned) | patient:update\_demographics |
| POST /patients/{uhid}/contacts | Add or change number | patient:update\_demographics |
| GET /consents/current | Required versions and status | consent:record |
| POST /patients/{uhid}/consents | Record consent | consent:record |
| POST /patients/{uhid}/consents/{type}/withdraw | Withdraw | consent:withdraw |
| POST /visits | Check In | visit:create |
| POST /visits/{id}/left | Mark left without seen | visit:mark\_left |
| POST /visits/{id}/reprint | Reprint slip | visit:reprint\_slip |
| GET /queue | Live queue | queue:view |
| POST /admin/merges and /admin/merges/{id}/undo | Merge, unmerge | patient:merge |
| POST /backentry/visits | Back-entry | backentry:create |

All routes follow the Phase 0 conventions: idempotency key, row version, one error shape.

## 10. Non-functional requirements

- Search answers in under 500 ms at the 95th percentile with 100,000 synthetic patients.
- Check In answers in under 300 ms at the 95th percentile.
- Two counters, plus 5 other screens open, with live updates inside 2 seconds.
- Performance and duplicate tests use a generator that creates 100,000 synthetic patients with Kannada, Hindi, Marathi and English names and deliberate spelling variants. No real data.
- Phone numbers, names and UHIDs never appear in logs or URLs.
- Signature and consent files are encrypted on disk and listed in the backup.

## 11. Work packages (build in this order)

| Package | Content | Done when |
| --- | --- | --- |
| WP1.1 | Reference data: services, counters, locations, priority reasons, status definitions, import tools | Imports run; ADMIN screens work |
| WP1.2 | Patient, contact, attendant, address tables; validation; no-banned-fields test | Constraint tests pass |
| WP1.3 | Name pipeline: transliteration, phonetic key, search | Test corpus reaches the 95 percent target |
| WP1.4 | Duplicate scoring, advisory lock, blocking window, decisions stored | Race test passes |
| WP1.5 | Consent versions, consent screen, audio, signature capture, withdrawal, production guard | Consent tests pass |
| WP1.6 | Visit creation, priority and VIP rules, emergency, token, status table | Visit tests pass |
| WP1.7 | Slip template and print, reprint log, QR | Real slip prints in all four languages |
| WP1.8 | Reception screens: Check In, New Patient, live queue | Time targets met in staged tests |
| WP1.9 | Merge, unmerge, duplicate review, temporary records list | Merge reversal test passes |
| WP1.10 | Back-entry, reconcile, downtime ranges | Back-entry tests pass |
| WP1.11 | Reports and search-pattern report | Reports match test data |
| WP1.12 | Synthetic data generator and load tests | Section 10 numbers met |

## 12. Acceptance tests (Phase 1 is done only when all pass)

**Safety and privacy**

- [ ] A search never auto-selects a row, and Check In stays disabled until the verbal identity tick is set.
- [ ] No database column exists for Aadhaar, caste or religion.
- [ ] A non-RECEPTION role sees only the last 4 digits of a phone number.
- [ ] RECEPTION cannot set VIP. SUPERVISOR can.
- [ ] Search text is absent from logs. The result count is present.
- [ ] Starting in production mode with a TEST ONLY consent version fails with a clear message.
- [ ] The QR payload contains only UHID, Visit ID and checksum.

**Registration rules**

- [ ] A bad phone number, age outside 0 to 120, or empty required field is rejected by the database.
- [ ] Basavaraj, Basavaraja and Basavraj find each other. Lakshmi finds Laxmi. The 300-pair corpus meets 95 percent in the top 10.
- [ ] A score of 80 or more blocks Save until a decision with a reason is recorded.
- [ ] Two counters saving the same new person at the same moment produce one record, or one record plus one flagged pair.
- [ ] A changed phone number keeps the old number in history.
- [ ] A patient with no phone can register with an alternate contact and a reason.
- [ ] An under-18 patient cannot save without an attendant.

**Consent**

- [ ] A missing or older consent version opens the consent screen at check-in.
- [ ] A withdrawal adds a row, keeps the old row, and the status shows withdrawn.
- [ ] A research No excludes the patient from the research flag view and does not affect Check In.

**Visit, token and queue**

- [ ] Tokens restart each day per counter and never repeat within a day.
- [ ] Visit IDs restart daily and never repeat.
- [ ] A voided visit stays visible to auditors and its token is not reused.
- [ ] A new check-in appears on another screen within 2 seconds.
- [ ] Marking LEFT\_WITHOUT\_SEEN stores the time and does not block a new visit.
- [ ] A reprint is labelled as a reprint in the log.

**Merge and downtime**

- [ ] A merge re-points all records, keeps the alias, and an unmerge restores the exact earlier state.
- [ ] A back-entered UHID outside the counter's range, or already used, is rejected.
- [ ] Reconcile lists the difference between paper forms and records.

**Performance**

- [ ] Search under 500 ms and Check In under 300 ms at the 95th percentile with 100,000 synthetic patients.
- [ ] Staged test with two trained staff: returning patient under 30 seconds, new patient under 3 minutes (results recorded).

## 13. Rules for the AI coding agent (added to Phase 0 rules)

- Do not write consent text, service names, village lists or priority lists. Create the tables, import tools and TEST ONLY placeholders.
- Do not tune name matching by guessing. Build the test corpus first, then the matcher.
- Never auto-select a patient anywhere in the interface.
- Do not log names, phones, UHIDs or search text.
- Keep every registration action reversible by void, merge reversal or addendum. Nothing is deleted.
- If a rule here conflicts with the specification, stop and ask the project owner.

## 14. Risks and answers

| Risk | Effect | Answer |
| --- | --- | --- |
| Transliteration of Kannada or Marathi names is wrong | Missed matches | Corpus test, editable transliteration, search also matches the original script |
| Duplicate weights too strict or too loose | Slow counters or duplicate patients | Weights are settings; tune in the shadow pilot using real error counts |
| Reception skips the verbal check | Wrong patient opened | The tick is mandatory and logged; weekly report of search patterns |
| Thermal slip cannot show colour | Non-readers lose the colour cue | Symbol and colour name printed; optional coloured paper; colour on the token display |
| Consent wording arrives late | Phase cannot go live | Placeholders let building continue; production guard stops go-live |
| Village list incomplete | Free-text clutter | Approval list and periodic clean-up by ADMIN |

## 15. Decisions needed from KLE

1. Approved consent wording for the four consents, with Kannada, Hindi and Marathi versions and audio.
2. The service list and the place printed for each (Next place to go).
3. The priority reason list and payment category list.
4. Number of registration counters and the thermal printer model.
5. Whether coloured paper rolls will be used.
6. The source of the village and taluka lists.
7. Final waiting-time thresholds and the unmerge period.
8. Back-entry deadline, and who counts and signs the paper reconciliation.
9. Confirmation of KLE's existing UHID format, if any (needed before this phase goes live).

## 16. Handoff to Phase 2

Phase 2 receives: searchable patients, valid consents, visits with tokens, a live queue with extensible statuses, merge tools and an audit trail. Phase 2 adds triage entries, the doctor queue and the consultation on top without changing these tables.
