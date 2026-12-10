# AYURSUTRA — COMPLETE HOSPITAL WORKFLOW, FUNCTIONALITY, AND USE-CASE AUDIT

**Document Purpose:** Independent operational and functional audit of the AyurSutra Ayurvedic Hospital Management System as currently built and running. Every workflow, screen, role, rule, connection, exception, and status rating below is based strictly on direct inspection and live walkthroughs across the Patient Portal, Staff Portal, and Waiting-Room Display.

**Classification Key:**
- **WORKING:** The full operation was tested and works end-to-end with real saved hospital data.
- **PARTIALLY WORKING:** Some steps work, but the complete hospital workflow does not finish or connect properly.
- **UI ONLY:** The screen, tab, or button is visible, but clicking it triggers no real hospital operation.
- **SIMULATED:** The screen produces a result using sample, pre-filled, or hardcoded behaviour rather than a real hospital process.
- **BROKEN:** The feature exists and attempts to run, but fails during use.
- **NOT IMPLEMENTED:** The required hospital role, workflow, or module does not exist in the system.
- **NOT VERIFIED:** Sufficient live evidence could not be gathered during safe non-destructive testing.

---

## 1. Project Overview in Simple Language

AyurSutra is an Ayurvedic and Panchakarma hospital management platform designed for campus-wide local hospital operations (with an optional remote relay for home pre-registration) built around Indian health-privacy principles (Digital Personal Data Protection Act, 2023).

The platform provides three user-facing applications:
1. **Patient Portal & Lobby Kiosk:** A mobile-friendly self-service portal where patients (or accompanying family members) log in with a mobile number and 6-digit verification code, register family members, sign digital privacy consents, pre-book an outpatient (OPD) visit to receive a booking reference and QR Check-In Pass, answer a 21-question Ayurvedic wellness questionnaire before meeting the doctor, chat with an AI Hospital Guide for logistics FAQs, file privacy/grievance requests, and track their live OPD token once checked in.
2. **Staff Portal:** A role-based hospital workstation for Receptionists, Ayurvedic Doctors (Senior/Faculty and PG Scholars/Interns), Panchakarma Supervisors, Panchakarma Therapists, and Hospital Administrators.
3. **Waiting-Room TV Display:** A public wall-mounted screen displaying only queue tokens, colour/symbol badges, assigned room, consulting doctor name, wait-time colour alerts, and multilingual voice announcements—strictly hiding patient names and personal details.

**Executive Operational Finding:** Today, the **OPD Front-Desk & Clinical Consultation Core** (Patient Pre-Registration, 21-Question Wellness Intake, Patient Guide AI, Reception Online/Walk-In Check-In, Waiting-Room TV, Prakriti AI Advisory, Allergy/Pregnancy Safety Guards, Diagnosis, and Herbal Prescription Sign-Off) works and retains information across page reloads. However, **everything downstream of Doctor Consultation Sign-Off—Panchakarma Room Scheduling, Therapist Treatment Execution, Pharmacy Dispensing, Billing/GST/Payments/TPA, Diet/Samsarjana Krama, Oil/Medicine Inventory, Nursing/Inpatient Care, and Formal Discharge—is either broken/simulated in the staff screens or not built at all.**

---

## 2. What the Hospital System Is Intended to Accomplish

Reviewing the project's hospital design specifications and existing business rules shows the intended end-state of AyurSutra:
1. **Privacy-Safe Patient Intake:** Enable paperless self-registration from home or lobby kiosks without collecting Aadhaar, caste, or religion details; assign check-digit-validated Unique Hospital IDs (UHIDs); prevent duplicate patient records; and keep public waiting screens free of personal identifiers.
2. **Safety-Checked Ayurvedic Consultations:** Prevent doctors from signing incomplete or unsafe prescriptions by enforcing numeric blood-pressure validation, mandatory allergy and female reproductive-age pregnancy confirmation, master-coded Ayurvedic diagnoses, and statutory duration limits and warnings on Schedule E(1) formulations, while enforcing Faculty oversight over PG Scholar / Intern notes.
3. **Doctor-First Constitutional (Prakriti) Assessment:** Collect a standardized 21-question wellness profile from the patient beforehand without revealing scores to the patient, require the physician to record their own clinical judgment first, and offer calibrated Vata/Pitta/Kapha AI predictions only as an approved advisory tool.
4. **Constraint-Aware Panchakarma Operations:** Route doctor-ordered therapy courses to a Panchakarma Supervisor who schedules multi-sitting courses respecting room capabilities, therapist gender matching, qualification checks, attached vs. shared washroom pools, room cleaning gaps, unexpected absences, and urgent VIP insertions, then guide therapists step-by-step on treatment-room tablets while enforcing safety pre-checks and adverse-event holds.
5. **Hospital Governance & Offline Continuity:** Maintain tamper-evident activity logs, enable paper-to-digital catch-up entry after power/network outages, and run all AI features locally on hospital hardware with instant administrative kill-switches.

---

## 3. All Identified User Roles and Responsibilities

Inspection of the system's active staff roles, permission lists, and login screens identified **6 staff roles defined in permissions**, **1 external Patient/Family role**, and **multiple missing hospital department roles**.

| Role | Permission Role Defined? | Active Login Available? | Dedicated Screen? | Overall Status |
|---|---|---|---|---|
| **Patient / Family Account** | Yes (Self-service) | Yes | Yes | **Working** |
| **Receptionist** | Yes | Yes | Yes | **Working (with minor gaps)** |
| **Doctor — Senior / Faculty** | Yes | Yes | Yes | **Partially Working** |
| **Doctor — PG Scholar / Intern** | Yes | Yes | Yes (shared Doctor view) | **Partially Working** |
| **Panchakarma Supervisor** | Yes | Yes | Yes | **Broken / Simulated** |
| **Panchakarma Therapist** | Yes | Yes | Yes | **Simulated / Broken** |
| **Hospital Administrator** | Yes | Yes | Yes (mixed live/static tabs) | **Partially Working** |
| **Accountant** | Yes (minimal read/print only) | No active account | **No ("Access Restricted")** | **Not Implemented** |
| **Nurse** | **No** | No | No | **Not Implemented** |
| **Pharmacy Staff** | **No** | No | No | **Not Implemented** |
| **Billing / Accounts Clerk** | **No** | No | No | **Not Implemented** |
| **Inventory / Store Manager** | **No** | No | No | **Not Implemented** |
| **Dietician** | **No** | No | No | **Not Implemented** |
| **Lab Technician / Researcher** | **No** | No | No | **Not Implemented** |

---

### Role 1: Patient (and Family Account Holder)
1. **How they log in:** Enters a 10-digit Indian mobile number on the Patient Portal login screen and receives/enters a 6-digit verification code (on Campus LAN, an instant local code is generated and shown; external SMS verification is optional). Kiosk mode also offers a one-tap Lobby Quick Start.
2. **What their dashboard displays:** The **Family Hub** showing registered family members, current booking badges (`Booked · Ref ...` or `Checked In`), UHID (after check-in), buttons to view their Check-In Pass or Live Queue, buttons to fill/update the 21-question wellness form, and tiles for **Live Queue**, **Privacy & Rights**, and **Hospital Guide AI**.
3. **Information they can access:** Their family members' details, booking references and QR passes, today's live OPD queue token and wait count, DPDP privacy request tickets, and hospital logistics FAQs. They **cannot** view doctor notes, diagnoses, prescriptions, or AI Prakriti scores.
4. **Tasks they perform:** Register family profiles, sign DPDP consents, book an OPD visit (department + date + reason), fill the 21-question wellness questionnaire, ask hospital logistics questions, and raise DPDP rights/grievance tickets.
5. **Actions they can take:** Add person, sign consent, generate pass, fill/update 21-question form, view live token, file DPDP request, switch language (English, Kannada, Hindi, Marathi), toggle voice read-aloud, sign out.
6. **Actions they cannot take:** Cannot view doctors, cannot choose a doctor or time slot, cannot cancel or reschedule bookings, cannot view past prescriptions/visit summaries, cannot view diet plans, and cannot pay bills.
7. **What happens after each action:** Booking immediately enters Reception's **Online Arrivals** and stays saved on reload; 21-question submission saves answers privately for the consulting doctor; DPDP requests create tracked tickets.
8. **Who receives the result:** Reception receives the pre-booking; the Doctor receives the 21-question responses after check-in; Administrators review DPDP rights/grievance tickets.
9. **What happens on mistake or failure:** Invalid phone numbers, missing demographics, or unaccepted mandatory consents block progress cleanly. Once booked, however, the patient cannot edit or cancel a mistaken date/department in the portal.
10. **How they know what to do next:** Audio guidance prompts at the top of every screen and action badges on each family card direct the next step.

---

### Role 2: Receptionist
1. **How they log in:** Signs into the Staff Portal using Staff ID and PIN/password (`reception_01` or Reception quick-login button).
2. **What their dashboard displays:** Today's date, **Waiting** and **Seen today** counters, **New Patient** and **Check In Patient** buttons, a **Scan Pass / Booking Ref** bar, and four tabs: **Today's Queue**, **Online Arrivals** (with pulsing unread count), **Register New Patient**, and **Find Patient Records**.
3. **Information they can access:** Full unmasked patient phone numbers (unique to Reception), registered patient profiles, UHIDs, today's queue, pending online pre-registrations, and token slip previews. Clinical notes, allergies, diagnoses, and Prakriti results are hidden.
4. **Tasks they perform:** Verify online pre-bookings, scan/look up 6-character booking references, confirm identity verbally, handle duplicate alerts, register walk-ins, check in returning patients, search directory, and preview token slips.
5. **Actions they can take:** Verify & approve online arrivals into the OPD queue, register walk-in patients, issue tokens for returning patients, filter the queue by patient name/UHID, and open slip previews.
6. **Actions they cannot take:** Cannot mark VIP (Supervisor only), cannot edit clinical records, cannot mark "Left Without Seen" from their active screen, cannot collect payments or generate itemized bills, and cannot reach the unlinked **Patient Merge**, **Hospital Reports**, or **Downtime Back-Entry** screens.
7. **What happens after each action:** Check-in mints or links a UHID, saves consents, creates a visit ID (`V-YYMMDD-NNNN`), assigns a daily counter token (`T-01`, `T-02`, colour + symbol), displays the check-in receipt, and publishes the patient to the Doctor's waiting queue and Waiting-Room TV.
8. **Who receives the result:** Doctor sees the patient in **Waiting for Consultation**; Waiting-Room TV shows the token; Patient Portal's **Live Queue** displays today's token.
9. **What happens on mistake or failure:** Unticked verbal confirmation keeps **Approve & Check In** disabled; duplicate scores of 80+ block check-in until linked or overridden with a reason; unknown UHIDs in **Check In Patient** are rejected cleanly. However, once checked in, Reception has no visible "Void Visit" button to undo a mistaken token.
10. **How they know what to do next:** The pulsing badge on **Online Arrivals** highlights new arrivals, and **Today's Queue** lists `Waiting` vs. `Completed` patients.

---

### Role 3: Doctor / Ayurvedic Physician (Senior/Faculty & PG Scholar/Intern)
1. **How they log in:** Signs in with Staff ID and PIN/password (`doctor_01` for Senior Faculty; `doctor_02` / `doc_pg` for PG Scholar) or Quick Role Login. *(Note: On a clean demo seed, the quick-login button's preset PIN for `doctor_01` differs from the seeded PIN, though in the active hospital system `doctor_01` signs in cleanly via Fast Switch.)*
2. **What their dashboard displays:** Tabs **My Patients & Consultation**, **Signed & To Sign**, and **Find Patient Directory**. Inside **My Patients & Consultation**: **Next in Queue**, **Waiting for Consultation**, and the **Active Consultation** workspace (Sections 0–6).
3. **Information they can access:** Patient identity/UHID, 21-question Prakriti intake, AI Prakriti classification (when Approved by Admin), allergies, pregnancy status, examination notes, diagnosis master, medication formulary, and PG consultations awaiting Faculty co-sign. Phone numbers appear masked.
4. **Tasks they perform:** Call next/examine patient, review/classify Prakriti, confirm allergy & pregnancy guards, enter exam notes, assign coded diagnoses, enter herbal prescriptions, sign notes, and (for Faculty) co-sign trainee notes.
5. **Actions they can take (Cadre Difference):**
   - **Faculty / Senior:** Finalizes consultations (`SIGNED`) immediately and co-signs PG notes.
   - **PG Scholar / Intern:** Must have a supervising Faculty doctor assigned; signing routes the note to `PENDING_FACULTY_SIGNOFF` until Faculty approves it.
6. **Actions they cannot take (Current Gaps):** Cannot persist Section 1 Vitals to the hospital record; cannot transmit Section 5 Panchakarma therapy orders to the Supervisor; cannot trigger real printed slips/prescriptions from the banner Print buttons; cannot open the Clinical Knowledge AI Assistant from the active screen (orphaned on an unused screen); and cannot open Shuddhi grading, Adverse Event review, or Progress Summary tabs from the active screen.
7. **What happens after each action:** **Classify Prakriti** logs Doctor-First assessment and displays Patient Type + probabilities (if Approved); **Sign Consultation** persists allergies, pregnancy, exam text, diagnoses, and prescriptions, locks the note, and removes the patient from the waiting queue. *(Defect: Clicking `Not this patient` after `Examine` fails with a server validation error because `Examine` never marks the visit as active on the server.)*
8. **Who receives the result:** Faculty receives PG notes under **Signed & To Sign**. Reception's queue reflects consultation completion. Supervisor/Therapist, Pharmacy, Billing, and Dietician receive nothing.
9. **What happens on mistake or failure:** Safety stops prevent signing when BP is invalid, allergy is `UNKNOWN`, pregnancy is `UNKNOWN` (female 12–55), primary diagnosis is missing, or a Schedule E(1) medicine lacks a positive duration. Signed notes cannot be edited through the active screen.
10. **How they know what to do next:** **Next in Queue** highlights the next waiting patient; **Signed & To Sign (count)** alerts Faculty to pending trainee notes.

---

### Role 4: Panchakarma Supervisor / Coordinator
1. **How they log in:** Signs in as `supervisor_01` (Dr. Sandeep Joshi).
2. **What their dashboard displays:** Tabs **Today's Schedule & Timeline** (room grid, Needs Decision box, Patients to Inform box, Emergency/VIP Insert, Mark Absence, Publish Roster), **Needs Scheduling**, and **Live Floor Board**.
3. **Information they can access:** Intended to access unscheduled doctor therapy orders, room timelines, therapist absences, and patient call-back alerts. **Actual State:** Because doctor orders are not sent and live timeline/publish server calls fail authorization in the current session, **Needs Scheduling** and **Live Floor Board** appear permanently empty, and timeline actions are local-only.
4. **Tasks & Actions:** Previewing VIP insertion options calls the scheduling preview engine; however, **Accept Proposed Schedule**, **Confirm VIP Insertion**, **Approve Delay**, **Mark Absence**, **Mark Missed**, and **Revert** perform local on-screen updates only, and **Publish Roster** optimistically reports success even when rejected by the server as unauthorized.
5. **Actions they cannot take:** Cannot receive real doctor therapy orders, cannot view unmasked patient phone numbers (Reception-only), cannot navigate to the orphaned **Patients to Inform** screen, and cannot manage therapy equipment.
6. **Who receives the result:** Intended to feed Therapist Duty Roster, Floor Board, and Reception call-backs; currently disconnected.
7. **How they know what to do next:** Badges on **Needs Scheduling**, **Needs Decision**, and **Patients to Inform** are designed as work queues, but currently stay at `0`.

---

### Role 5: Panchakarma Therapist
1. **How they log in:** Signs in as `therapist_01` (Ramesh Naik).
2. **What their dashboard displays:** Tabs **Touch Terminal**, **Detailed Workflow**, and **Duty Roster**.
3. **Information they can access & actual state:**
   - **Touch Terminal:** Displays an empty state (*"No active therapy session assigned to this room right now"*).
   - **Detailed Workflow:** Displays a **hardcoded sample patient** (`Sunita`, Token `T-07`, session `SES-261122-0014`) whose server safety pre-check fails because the session does not exist; **Vega & Basti Record**, **Post-Procedure Quick Vitals**, and **Adverse Event Quick-Chips** fall back to temporary on-screen updates.
   - **Duty Roster:** Server roster lookup fails authorization (and triggers an internal server error), causing the screen to display **hardcoded sample shifts for "Deepa Hegde"**.
4. **Actions they cannot take:** Cannot pull real assigned sessions for their own account, cannot deduct oils/supplies, and cannot update a real Live Floor Board.

---

### Role 6: Hospital Administrator
1. **How they log in:** Signs in as `admin` / `admin_01`.
2. **What their dashboard displays:** Six tabs: **Staff Accounts**, **Terminals & Tablets**, **Hospital Settings**, **Activity Log**, **System Status & Diagnostics**, and **AI Model & Dataset Hub**.
3. **Information they can access:** Expiring staff account warnings, staff creation/import tools, and live AI dataset/model/RAG governance controls. **Strictly barred from clinical patient notes, unmasked phone numbers, and individual adverse-event details** (count-only privacy boundary).
4. **What works vs. what is simulated:**
   - **Working:** Expiring staff alerts, **Add Staff Account**, **Bulk CSV Import** (dry-run & commit), and **AI Model & Dataset Hub** (dataset schema inspection, NIMHANS model Approve/Shadow toggle, live Clinical RAG test query, kill-switch audit drill).
   - **Broken / Simulated:** **Staff Accounts** table fails to load real server records due to a formatting mismatch and stays frozen on 6 mock staff rows (`Prakash Hegde`, `Kavita Patil`, etc.); **Terminals & Tablets**, **Hospital Settings**, **Activity Log**, **Reset Showing Data**, and the older **Phase 5** card inside **System Status** display static/local-only data; and the **Patient Merge / Unmerge** tool is unreachable.

---

### Role 7: Accountant & Missing Hospital Roles
- **Accountant:** Exists in role permissions (basic view/print only) with no active user account and no screen—signing in displays **"Access Restricted"**.
- **Missing Roles (`NOT IMPLEMENTED`):** **Nurse**, **Pharmacy Staff**, **Billing / Accounts Clerk**, **Inventory / Store Manager**, **Dietician**, and **Lab Technician**.

---

## 4. Patient Journey from Registration to Follow-Up

1. **Login & Registration:** Patient enters a 10-digit mobile number, verifies via the 6-digit Campus LAN OTP, registers themselves or family members (Name, Gender, Age, optional Location & Guardian; Aadhaar/caste/religion strictly prohibited), and signs DPDP 2023 privacy consents.
2. **OPD Pre-Booking & 21-Question Intake:** Patient picks Department, Preferred Date, and Symptom Category (no doctor or slot choice) to receive a 6-character Booking Reference and Zero-PII QR Pass, then fills the 21-question NIMHANS BPI wellness form (without seeing any dosha result).
3. **Arrival & Reception Verification:** Reception locates the booking in **Online Arrivals** or via **Scan Pass / Booking Ref**, reviews automated duplicate screening, confirms identity aloud, ticks verbal confirmation, and issues a UHID, Visit ID, and numbered/coloured/symbol token.
4. **Waiting & Public TV Display:** Patient waits while their token (`T-01`, `T-02`) appears on the Zero-PII Waiting-Room TV and updates on their own **Live OPD Queue** screen.
5. **Doctor Consultation & Prakriti Classification:** Doctor opens the waiting patient, views the 21-question answers in **Section 0**, enters Doctor-First primary/secondary dosha, triggers NIMHANS AI classification (`Patient Type` + probability bars with `Advisory · AI` badge), confirms Allergy & Pregnancy guards, records exam text, Diagnosis, and herbal Prescriptions, and signs the consultation (with Faculty co-signing if entered by a PG Scholar).
6. **Where the Journey Currently Stops:** Beyond Outpatient Consultation Sign-Off, **the patient cannot proceed through Panchakarma scheduling, therapy sessions, pharmacy dispensing, diet assignment, itemized billing/payment, or formal discharge within AyurSutra** because those downstream links are either broken/simulated or not implemented.

---

## 5. Reception and Appointment Workflows

- **Online Arrivals Queue:** Auto-refreshes every 3 seconds; new pre-registrations pulse with a `New` badge. Duplicate screening runs automatically (yellow caution at score 60–79; hard block at 80+ requiring existing UHID link or written override).
- **QR / Booking Ref Lookup:** Entering a 6-character reference or scanning a QR payload opens the **Verify Online Arrival** modal even if already checked in; however, entering a UHID or checked-in patient's name in that box returns *"No booking found"*.
- **Walk-In Registration (`Register New Patient`):** Creates patient, records consents, and issues today's token in one step. Does not display a live inline duplicate warning when typing an existing phone number.
- **Returning Patient Check-In (`Check In Patient` / `Find Patient Records`):** Searches by name, phone, or UHID cleanly and rejects unknown UHIDs cleanly, but ignores the chosen Consulting Physician dropdown and automatically skips the verbal confirmation checkbox. Repeating check-in for the same patient on the same day issues a second token (`T-02`, `T-03`) without a same-day duplicate check.
- **Appointments (Cancel / Reschedule / Slot Availability / Late / No-Show):** Patients have **no** cancel, reschedule, doctor selection, or time-slot selection features. Unclaimed pre-bookings expire automatically after 30 days. Reception's active screen has **no** "Left Without Seen" or "Void Visit" button (those controls sit on an unlinked legacy queue screen).
- **Token Slips & Waiting-Room TV:** Clicking **Slip** opens a clean on-screen preview without calling the hospital's official slip-print audit log. The public TV screen displays only today's active tokens, symbols, wait-time warnings (amber at 10m, red at 20m), and 4-language voice announcements.

---

## 6. Doctor and Consultation Workflows

- **Queue Handling:** Doctors see `Next in Queue` and `Waiting for Consultation`. Clicking **Call Next Patient** or **Examine** opens the consultation form locally without marking the visit active on the server; consequently, clicking **Not this patient** fails with a validation error from the server.
- **Previous Medical History:** When a returning patient is opened, **Prior Visit Findings** in Section 3 displays static hardcoded placeholder text (*"14 days ago · Katisula · Kati Basti (7 sittings completed)"*) rather than real past visits. Clicking a patient in **Find Patient Directory** does not open historical visits.
- **Clinical Safety Guards (Active & Working on Sign):**
  - Blood pressure check blocks Systolic <= Diastolic.
  - Mandatory explicit Allergy status (rejects `UNKNOWN` or empty details when `Recorded`). *(Default quirk: starts pre-filled with `"Sesame (Tila)"`.)*
  - Mandatory Pregnancy status for female patients aged 12–55.
  - Mandatory Primary Diagnosis from the 5-item master catalog (plus up to 3 secondary diagnoses).
  - Schedule E(1) formulations (such as `VATSANABHA YOGA`) show bilingual English/Hindi statutory warnings and enforce positive duration in days.
- **Broken / Unconnected Consultation Controls:**
  - **Vitals (Section 1):** Saved nowhere when clicking **Sign Consultation**; toggling temperature to `°F` does not convert the `36.8` value.
  - **Panchakarma Therapy Orders (Section 5):** **Add Course** appends a hardcoded `Patra Pinda Sveda` row, and therapy orders are never submitted to the server or Supervisor when signing.
  - **Banner Print Buttons (`Print Slip`, `Print Prescription`):** Produce no real print preview or print audit log.
  - **Clinical AI Assistant, Shuddhi Grading, Adverse Event Register, and Outcome Progress:** Exist as separate unlinked components not accessible from the active Doctor screen.
- **AI vs. Physician Decision:** In **Section 0**, the physician must select their own preliminary Primary/Secondary Dosha **before** AI classification runs, and the resulting AI output carries an `Advisory · AI` badge.

---

## 7. Prakriti Assessment Workflow

1. **21-Question Questionnaire (Patient Portal):** Uses the standardized 21-item NIMHANS BPI v1 schema (`q001` Skin Type through `q021` Taste Preference) localized in English, Kannada, Hindi, and Marathi, with `Patient`/`Attendant` attribution, acute-illness flag, and `Not Sure / Skip` support.
2. **Privacy & Zero-Clinical-Leakage:** Patients can submit and update answers anytime before consultation; the confirmation screen never exposes dosha labels or probabilities.
3. **Doctor Review & Classification (Staff Portal Section 0):** When opening the patient's visit, the doctor sees `✓ Patient submitted 21-point NIMHANS BPI wellness questionnaire (21 responses)` and can expand every question/answer via **View 21-Q Responses**, enter Doctor-First dosha, and click **Classify Prakriti / Patient Type**.
4. **Governance States:**
   - **APPROVED:** Displays **Patient Type** (single dosha like `Vata-Predominant (Eka-Doshaja)` or Dual-type if top two probabilities are within 10 percentage points), Vata/Pitta/Kapha percentage bars, confidence score, and abstention alert if uncertain.
   - **SHADOW:** Silently records agreement metrics between the doctor and AI while hiding predictions from the clinical screen.
   - **DISABLED:** Disables AI inference via Administrator kill-switch; saves the doctor's independent assessment cleanly.
5. **Reassessment & Legacy Screen:** Patients can update unconsumed answers, and doctors can re-evaluate on new visits. *(A separate legacy 15-question Prakriti form also exists in the project as an unlinked older screen.)*

---

## 8. Panchakarma Treatment Planning

- **Rules Built Into Hospital Logic (Not Connected to UI):** Multi-sitting course creation, procedure master lookup (`ABHYANGA`, `SHIRODHARA`, `VAMANA`, `VIRECHANA`, `BASTI`, `KATI_BASTI`, `NASYA`), procedure fitness checklist items, warning/blocking safety rule checks requiring doctor override reasons, and course shortening (cancelling unstarted future sittings).
- **Actual Doctor Screen Behaviour:** Section 5 pre-loads two sample rows (`Kati Basti` and `Sarvanga Abhyanga & Nadi Sveda`), lets the doctor click **Add Course** (which appends a hardcoded `Patra Pinda Sveda` row), has no package/date/contraindication-rule/procedure-consent inputs, and **discards the therapy plan when the doctor clicks `Sign Consultation`**.
- **Missing Clinical Decision Rules Requiring Physician Approval:** Automated contraindication matrices (e.g., blocking Vamana/Virechana/Swedana in uncontrolled hypertension, pregnancy, acute fever, cardiac fragility, or severe anemia; oil-allergen cross-checking between Sesame allergies and Taila therapy ingredients) are not automated in the active Doctor workflow and rely entirely on the physician's manual judgment.

---

## 9. Therapy Room and Therapist Scheduling

### Step-by-Step Operational Reality (16 Lifecycle Steps)
1. **Doctor order reaches Coordinator:** **BROKEN** (Doctor does not send orders; Supervisor **Needs Scheduling** never fetches orders and shows `0`).
2. **Coordinator views pending requests:** **UI ONLY / EMPTY** (always `0` items).
3–6. **Room allocation, Therapist assignment, Dates/Times, Multi-sitting scheduling:** Underlying hospital rules contain a 6-constraint solver (room type, therapist gender matching, qualification, attached vs. shared washroom pools, 15m/25m cleaning buffers) and overlap prevention, **but the active Supervisor timeline is rejected as unauthorized by the server, and Accept Proposed Schedule / Confirm VIP are local-only**.
7. **Room & therapist availability check:** Partially present in underlying scheduling preview rules; equipment availability does not exist.
8. **Patient informed of schedule:** **Patients to Inform** screen exists in project files with Reception unmasked phone access and 60-minute red alerts, **but is unreachable** from Supervisor or Reception menus.
9. **Therapist sees daily schedule:** **BROKEN / SIMULATED** (Duty Roster fails authorization / hits internal server error and shows hardcoded sample shifts for `"Deepa Hegde"`).
10–16. **Arrival, Start, Completion, Vega/Basti/Observations, Next sitting, Progress tracking, Course completion:** **Touch Terminal** is static empty; **Detailed Workflow** runs locally on a hardcoded sample patient (`Sunita` / `SES-261122-0014`) whose server precheck fails; no live progress tracker connects back to the Doctor's active screen.

### Special Scheduling Conditions
- **Room occupied / Overlapping sessions:** Prevented by hospital records constraints for real scheduled sessions; unexercised because live UI scheduling is broken.
- **Therapist absent / Room unavailable / Missed sessions:** UI buttons (**Mark Absence**, **Mark Missed**, **Approve Delay**) in the Supervisor Day Planner update only temporary screen memory/toasts.
- **Required equipment unavailable / Patient arrives late / Doctor edits plan in UI:** **NOT IMPLEMENTED**.

---

## 10. Pharmacy and Prescription Workflows

- **What Works:** Inside **Doctor Consultation (Section 6)**, doctors pick medicines from a seeded formulary, specify dose, unit, route, Sevana Kala, Anupana, and duration; Schedule E(1) formulations display statutory cautions and require positive duration; prescriptions save cleanly onto the signed consultation record.
- **What Is Not Implemented:** There is **no Pharmacy user role**, **no Pharmacy queue**, **no way for Pharmacy staff to view doctor prescriptions**, **no medicine availability check**, **no out-of-stock handling**, **no dispensing or partial dispensing**, **no prescription modification at Pharmacy**, **no medicine billing**, and **no medicine return workflow**.

---

## 11. Billing, GST, Payment and TPA Workflows

- **Minimal Fragments Found:** Reception records a `payment_category_code` label (such as `SELF_PAY`) at check-in, an unused `ACCOUNTANT` role exists in permissions without a screen, and a dormant bill-number helper (`FY-YYYY-NNNN`) exists internally.
- **What Is Not Implemented (`NOT IMPLEMENTED`):** There are **zero** consultation charges, Panchakarma package rates, therapy charges, pharmacy charges, GST calculations, discounts, advance payments, partial payments, pending dues, refunds, cancelled-service adjustments, final itemized bills, payment receipts, or TPA/insurance claim workflows (policy capture, pre-auth, claim submission, pending/rejected status, or insurer-vs-patient split).

---

## 12. Diet and Samsarjana Krama Workflows

- **What Exists:** Static `Pathya` advice lines in prescription printing templates, *Samsarjana Krama* reference guidelines inside the Clinical RAG knowledge base, and an underlying **Shuddhi Assessment** rule + unlinked `Shuddhi Purification Grading` component allowing doctors to grade purification (`PRAVARA` = 7 days, `MADHYAMA` = 5 days, `AVARA` = 3 days).
- **What Is Broken / Not Implemented:** The Doctor's Shuddhi grading view is **unreachable** in the live Doctor dashboard; and there is **no Dietician role**, **no hospital diet-plan assignment workflow**, **no patient-facing diet screen**, **no daily Samsarjana Krama meal progression tracker**, and **no diet modification workflow**.

---

## 13. Ayush Suraksha and Adverse Reaction Reporting

- **Underlying Capabilities:** Supports 6 standardized quick-chip symptom alerts (`Dizziness/Bhrama`, `Burn/Scald`, `Allergic Rash/Kandu`, `Syncope/Fainting`, `Nausea/Vomiting`, `Sudden Hypotension`) with severity (`MILD`, `MODERATE`, `SEVERE`), automatic session/course `HOLD` on moderate/severe events, two-tier doctor + senior-faculty review & clearance before resuming therapy, and strict counts-only privacy for Administrators.
- **Actual Live Status (`BROKEN / DISCONNECTED`):** In the Therapist's **Detailed Workflow**, the form is tied to a nonexistent sample session (`SES-261122-0014`) whose precheck fails and whose submissions fall back locally; in the Doctor's portal, the **Adverse Event Register** screen (`Adverse Event Register`) is unlinked and unreachable.

---

## 14. Inventory and Hospital Operations

- **Operational Administration Present:** Administrators have working **Add Staff Account**, **Bulk CSV Import**, and **Expiring Account Alerts** (underlying hospital rules also cover device management, hospital settings, tamper-evident audit verification, and backup/restore triggers, though several Admin tabs currently display static/local data). Downtime catch-up entry (**Downtime Back-Entry**) and **Hospital Operational Reports** exist as unlinked screens.
- **Inventory & Supply Store (`NOT IMPLEMENTED`):** There is **no** medicine stock ledger, **no** Panchakarma oil custody or per-session consumption tracking, **no** batch/expiry register, **no** stock receiving or adjustments, **no** low-stock alerts, **no** out-of-stock blocks, and **no** vendor/reordering workflow.

---

## 15. Discharge and Follow-Up

- **What Exists:** Outpatient consultations lock upon Doctor sign-off (with an optional `follow_up_date` input), and Reception/Doctor can search returning patients by UHID or phone at future visits.
- **What Is Not Implemented:** There is **no IPD admission/discharge workflow**, **no discharge approval checklist**, **no pending-dues clearance check**, **no formal Discharge Summary generator**, **no automated follow-up appointment booking or reminder**, and **the Doctor's "Prior Visit Findings" panel currently shows hardcoded placeholder text instead of pulling real past visits**.

---

## 16. AI Features and Their Actual Role

All AI runs locally on hospital hardware without sending patient identifiers off-campus, and **no AI feature can override or replace physician judgment** (all clinical AI displays `Advisory · AI`).

1. **Model 1 — Prakriti Classifier (`WORKING`):**
   - **Access:** Patients submit the 21-Q NIMHANS intake (never seeing predictions); Doctors run classification in **Section 0** after choosing their own preliminary dosha; Admins approve/revert (`SHADOW` <-> `APPROVED`) or trigger kill-switch in **AI Model & Dataset Hub**.
   - **Outputs & Safeguards:** Shows Patient Type (`Eka-Doshaja` or `Dual-Dosha`), Vata/Pitta/Kapha probabilities, confidence, and low-confidence abstention warnings; strips all personal identifiers (`q001`–`q021` only); falls back safely to deterministic rule scoring if the AI model service is offline.
2. **Hospital Guide AI Chatbot (`WORKING`):**
   - **Access:** Patients via the **Hospital Guide AI** drawer.
   - **Outputs & Safeguards:** Searches strictly the 4 `PATIENT_FAQ` guides, shows clickable citation chips that expand inline to display full source excerpts, blocks medical/dosage/symptom questions via triage guard (referring the patient to their doctor), and falls back to passage retrieval if the local language model is offline.
3. **Clinical Knowledge AI Assistant (`WORKING` in Admin Hub / `UI DISCONNECTED` in Doctor Screen):**
   - **Access:** Works in Admin's **AI Model & Dataset Hub** (`Model 2 RAG Corpus & Verification` tab, querying 10 approved CCRAS/SOP manuals with inline citations and out-of-scope refusals), **but is missing from the Doctor's active consultation screen** (left attached only to an unused legacy consultation file).
4. **Admin AI Governance (`WORKING` in AI Master Hub / `SIMULATED` in System Status Phase 5):**
   - **AI Model & Dataset Hub** displays live counts, schema inspections, live model approval, and kill-switch audit drills; the older **Phase 5** card inside **System Status** displays static mock metrics.

---

## 17. Dashboard-by-Dashboard Functionality

### Patient Portal
- **Login Screen:** Mobile input, Campus LAN instant OTP (`123456`), optional external SMS link, Verify button — **Working**.
- **Header:** Voice toggle, 4-language selector (dynamically translates portal), Sign Out — **Working**.
- **Family Hub:** Member cards with booking/check-in state badges (never re-prompts already-booked members to book again), `Fill/Update 21-Q Form`, `Live Queue`, `Privacy & Rights`, `Hospital Guide AI` — **Working**.
- **Registration / Consent / Pre-Booking / Digital Pass / 21-Q Form / FAQ Drawer / DPDP Rights:** All forms, cascading location dropdowns, clickable FAQ citations, medical triage guard, and DPDP tickets — **Working**. (Doctor picker, slot picker, cancel, reschedule, bills — **Not Implemented**.)

### Waiting-Room TV Display
- Department switcher, live clock, Zero-PII `Now Serving` and `Next in Line` with colour/symbol/wait alerts and 4-language voice buttons — **Working**.

### Staff Portal — Active Role Screens
- **Reception (`Reception Desk & Patient Arrivals`):** `Online Arrivals`, `Scan Pass / Booking Ref` (for 6-char refs), `Verify & Check In` (duplicate screen + verbal tick + atomic check-in), `Today's Queue`, `Register New Patient`, `Find Patient Records` — **Working**; `Check In Patient` modal ignores selected doctor & skips verbal tick (**Partially Working**); `Slip` button is preview-only without print audit (**Partially Working**); `Scan Pass` rejects UHIDs, and Queue filter ignores token number (`T-02`).
- **Doctor (`Doctor Consultation & Prescriptions`):** `Section 0` Prakriti, `Section 2` Allergy/Pregnancy, `Section 4` Diagnosis, `Section 6` Prescriptions (Schedule E(1)), `Sign Consultation`, and `Signed & To Sign` Faculty Co-Sign — **Working**; `Call Next`/`Examine` are local-only causing `Not this patient` to fail (**Broken**); `Section 1` Vitals not saved & `°F` toggle wrong (**Broken**); `Section 5` Panchakarma orders not saved (**Broken**); `Prior Visit Findings` & default texts are **Simulated**; `Print Slip`/`Print Rx` are **UI Only**; `Clinical Assistant` drawer missing.
- **Supervisor (`Panchakarma Scheduling & Unit Operations`):** `Emergency/VIP Insert` preview works partially; `Today's Schedule & Timeline` and `Publish Roster` failed authorization with false success toast (**Broken**); `Needs Scheduling` and `Live Floor Board` permanently empty (**Broken / UI Only**); `Mark Absence`, `Mark Missed`, `Approve Delay`, `Confirm VIP`, `Revert` are local-only (**Simulated**).
- **Therapist (`Treatment Room Terminal`):** `Touch Terminal` static empty (**UI Only**); `Detailed Workflow` hardcoded `Sunita / SES-261122-0014` failing precheck (**Simulated / Broken**); `Duty Roster` fails server load and falls back to hardcoded `Deepa Hegde` (**Broken / Simulated**).
- **Administrator (`Hospital Administration & Settings`):** `AI Model & Dataset Hub`, expiring alerts, `Add Staff`, `Bulk CSV Import` — **Working**; `Staff Accounts` table frozen on 6 mock rows (**Broken**); `Terminals`, `Settings`, `Activity Log`, `Reset Showing Data`, and `Phase 5` Status card — **Simulated / UI Only**.

### Unreachable / Orphaned Screens Found in Project
- Unlinked or legacy staff tools: Duplicate Patient Merge, Downtime Back-Entry, Hospital Operational Reports, Rescheduled Patients-to-Inform list, Live OPD Queue display board, legacy Walk-In Registration, Check-In, and Consultation screens (including Clinical AI Assistant, Ayurvedic Examination form, Baseline Outcome Score form, and Printable Forms window), legacy 15-question Prakriti form, Scheduling Supervisor tool, Adverse Event Register, Doctor Therapy Progress Summary, Clinical Rule Library, and Shuddhi Purification Grading.

---

## 18. Cross-Department Connections

- **Working Connections:**
  - Patient Pre-Booking → Reception **Online Arrivals**
  - Patient 21-Q Intake → Doctor Consultation **Section 0**
  - Reception Check-In → Doctor **Waiting for Consultation** + **Waiting-Room TV** + Patient **Live OPD Queue**
  - Admin Model Approval → Doctor **Section 0** AI Patient Type classification
  - PG Scholar Sign → Faculty **Signed & To Sign** Co-Sign
  - Doctor Sign → Patient removed from Doctor & Reception Waiting Queue
- **Broken Connections:**
  - Doctor **Section 5** Panchakarma Orders ✕ Supervisor **Needs Scheduling** (never sent/fetched)
  - Supervisor Scheduling ✕ Therapist **Touch Terminal / Detailed Workflow / Roster** & **Live Floor Board**
  - Supervisor Re-scheduling ✕ Reception **Patients to Inform** (screen orphaned)
  - Therapist Session / Adverse Event ✕ Doctor Progress / Adverse Review / Shuddhi (screens orphaned / fake IDs)
- **Non-Existent Connections:** Doctor Rx ✕ Pharmacy; Pharmacy/Therapist ✕ Inventory; Consultations/Therapies/Meds ✕ Billing/GST/TPA; Shuddhi ✕ Dietician; Course Completion ✕ Discharge Summary.

---

## 19. Normal Use Cases and Alternative Use Cases

### Use Case: Patient Registers, Signs Consent, and Pre-Books an OPD Visit

**Actor:** Patient (or Family Account Holder)

**Starting condition:** Patient opens the Patient Portal while logged out.

**Trigger:** Patient enters a 10-digit mobile number and selects **Send OTP**.

**Normal workflow:**
1. Patient receives the 6-digit Hospital LAN OTP (`123456`) and selects **Verify & Continue**.
2. Patient lands on **Family Hub** and selects **Register New Member**.
3. Patient enters Relationship, Full Name, Gender, Age, and optional Home Location/Guardian, then selects **Next**.
4. Patient reviews DPDP 2023 notices, accepts both mandatory consents, and selects **Confirm Consent & Book Visit**.
5. Patient selects Department, Preferred Date, and Symptom Category, then selects **Generate Check-In Pass**.
6. System displays the **Hospital Check-In Pass** with a 6-character Booking Reference and Zero-PII QR code.

**What happens next:** The pre-booking appears in Reception's **Online Arrivals** within seconds and remains visible in Family Hub after reloading the browser.

**Alternative conditions:**
- Invalid phone, short name, or unchecked mandatory consent: blocked with inline error.
- Patient already has an active booking: clicking the member card opens the existing pass or live queue instead of re-booking.
- Patient wants to pick a doctor, pick a time slot, reschedule, or cancel: **Not Implemented**.

**Expected result:** Valid pre-booking pass generated and queued at Reception.

**Actual project status:** **Partially Working** (Registration, Consent, Pre-Booking, Persistence, and QR Pass are **Working**; doctor/slot selection, reschedule, and cancel are **Not Implemented**).

**Evidence:** Patient Portal login -> Family Hub -> Registration -> Privacy Notice & Consent -> Pre-Booking -> Digital Check-In Pass (`Booked · Ref EVT96G` verified live and retained across page reload).

---

### Use Case: Patient Submits 21-Question Prakriti Wellness Form

**Actor:** Patient (or Attendant)

**Starting condition:** Patient is signed in on Family Hub or viewing their Check-In Pass.

**Trigger:** Patient selects **Fill 21-Q Form** (or **Update 21-Q Form**).

**Normal workflow:**
1. Patient selects respondent type (`Patient` or `Family / Attendant`) and notes whether an acute illness is present.
2. Patient steps through all 21 localized NIMHANS questions (`q001`–`q021`), selecting observations or `Not Sure / Skip`.
3. Patient selects **Submit Wellness Profile**.
4. System confirms **Wellness Profile Shared** without revealing dosha scores.

**What happens next:** The 21 responses populate automatically in **Section 0** of the Doctor's Consultation screen once checked in.

**Alternative conditions:**
- Patient is unsure about a trait: chooses `Not Sure / Skip` and continues.
- Patient updates answers prior to consultation: updated answers overwrite the prior unconsumed intake.

**Expected result:** Private 21-point wellness profile saved for physician review with zero patient-side leakage.

**Actual project status:** **Working**.

**Evidence:** Patient Portal `Pre-Visit Ayurvedic Wellness Questionnaire` (`21 / 21 answered`, `Submit Wellness Profile` -> `Wellness Profile Shared`, zero scores displayed; later verified loaded in Doctor `Section 0`).

---

### Use Case: Patient Uses Hospital Guide AI Chatbot (with Safety Guard)

**Actor:** Patient

**Starting condition:** Patient is logged in on the Patient Portal.

**Trigger:** Patient clicks the floating **Hospital Guide AI** button (or Family Hub tile).

**Normal workflow:**
1. Patient clicks a suggested FAQ or types a logistics question (e.g., *"What should I bring for Panchakarma therapy?"*).
2. Assistant searches approved Patient FAQ guides and replies with `[Source 1]` and clickable green citation chips.
3. Patient clicks a citation chip to expand the guide title, section, version, and full passage inline.

**What happens next:** Patient receives grounded hospital preparation guidance.

**Alternative conditions:**
- Patient asks for clinical advice or medicine dosage (*"What dose of Ashwagandha should I take?"*): medical triage guard blocks clinical advice and directs the patient to ask the duty physician.
- Local AI language model unavailable: system returns verified passage excerpts or safe fallback.

**Expected result:** Grounded hospital FAQ answers with clickable citations; strict refusal of clinical advice.

**Actual project status:** **Working**.

**Evidence:** Patient Portal `AyurSutra Patient Guide` drawer tested live: `"What should I bring for Panchakarma therapy?"` returned grounded attire guidance + expandable `v1.0` excerpt; `"What dose of Ashwagandha should I take?"` triggered physician referral.

---

### Use Case: Receptionist Verifies Online Arrival via QR / Booking Ref and Checks Patient In

**Actor:** Receptionist

**Starting condition:** Patient has pre-booked online/kiosk and stands at Reception with their booking reference or QR code.

**Trigger:** Receptionist enters/scans booking ref in **Scan Pass / Booking Ref** -> **Find & Verify Pass**, or clicks **Verify & Check In** in **Online Arrivals**.

**Normal workflow:**
1. **Verify Online Arrival** modal opens displaying patient name, age/gender, masked phone, department, and source channel.
2. Duplicate screening engine displays any potential match warnings (`60–79` caution; `80+` block).
3. Receptionist reads name and age aloud, ticks **Identity confirmed verbally by receptionist**, and clicks **Approve & Check In**.
4. System mints/links UHID, writes consents, creates Visit ID, assigns daily token with colour/symbol, updates pre-booking status, and displays the receipt modal.

**What happens next:** Patient appears in Reception **Today's Queue**, Doctor **Waiting for Consultation**, Waiting-Room TV, and Patient **Live OPD Queue**.

**Alternative conditions:**
- Verbal box unticked: **Approve & Check In** stays disabled.
- Duplicate score >= 80: blocked until existing UHID is linked or written override reason given.
- Receptionist types a UHID or already-checked-in patient's name in **Scan Pass**: returns *"No booking found"*.

**Expected result:** Verified atomic check-in across Reception, Doctor, TV, and Patient Portal.

**Actual project status:** **Working**.

**Evidence:** Reception `Scan Pass / Booking Ref` & `Online Arrivals` tested live with `JAA4WG`: opened modal, ticked verbal confirmation, clicked `Approve & Check In` -> issued `AS-00000017`, `V-261201-0001`, `T-001`; persisted across reload and appeared in Doctor queue.

---

### Use Case: Receptionist Registers Walk-In or Checks In Returning Patient

**Actor:** Receptionist

**Starting condition:** Receptionist is signed into Reception Desk.

**Trigger:** Receptionist opens **Register New Patient** or **Check In Patient** / **Find Patient Records**.

**Normal workflow:**
1. For a walk-in, receptionist enters Name, optional Latin name, Phone, Age, Gender, checks consent, and submits **Complete Registration & Issue Token**.
2. For a returning patient, receptionist enters UHID/phone in **Check In Patient** (or clicks **Check In for Consultation** in directory) and issues a token slip.

**What happens next:** Patient enters **Today's Queue** and Doctor's waiting list.

**Alternative conditions:**
- Invalid/unknown UHID (`AS-000000017`): blocked cleanly with *"No patient found"*.
- Returning check-in modal: ignores chosen Consulting Physician dropdown and skips verbal confirmation tick.
- Walk-in phone blur: no inline duplicate warning shown while typing an existing phone number.
- Same patient checked in twice on the same day: issues a second token (`T-02`, `T-03`) without warning.
- Clicking **Slip** in Today's Queue: opens local slip preview without official server reprint logging.

**Expected result:** Accurate walk-in/returning registration with duplicate prevention and logged slips.

**Actual project status:** **Partially Working**.

**Evidence:** Reception `Check In Patient` modal rejected `AS-000000017` cleanly and issued `T-02`/`T-03` for `AS-00000017`; `Slip` opened local preview modal (`*** SAMPLE *** watermark`).

---

### Use Case: Doctor Consults Patient, Classifies Prakriti, and Signs Note

**Actor:** Doctor (Senior/Faculty or PG Scholar)

**Starting condition:** Checked-in patient appears in **Waiting for Consultation**; `prakriti_ann` is Approved by Admin for AI display.

**Trigger:** Doctor clicks **Call Next Patient** or **Examine**.

**Normal workflow:**
1. Active Consultation opens for the patient.
2. Doctor inspects **View 21-Q Responses** in Section 0, picks Doctor-First Primary/Secondary Dosha, and clicks **Classify Prakriti / Patient Type** -> sees Patient Type & calibrated probabilities with `Advisory · AI`.
3. Doctor confirms Allergy & Pregnancy guards (Section 2), writes Exam notes (Section 3), selects Primary/Secondary Diagnosis (Section 4), and adds Prescriptions (Section 6).
4. Doctor clicks **Sign Consultation** -> saves allergies, pregnancy, draft note, and signs consultation; patient leaves waiting queue.

**What happens next:** Faculty finalizes note (`SIGNED`); PG Scholar routes note to Faculty's **Signed & To Sign** tab.

**Alternative conditions:**
- Model in `SHADOW` mode: AI result suppressed; silent agreement logged.
- Invalid BP, `UNKNOWN` allergy, `UNKNOWN` pregnancy (female 12–55), missing primary diagnosis, or Schedule E(1) duration <= 0: blocked with Clinical Safety alert.
- Doctor clicks **Not this patient**: fails with a server invalid-request error because `Examine`/`Call Next` do not mark the visit called on the server.
- Doctor enters Vitals (Section 1) or Panchakarma Courses (Section 5) or clicks `Print Slip`/`Print Prescription`: vitals and courses are **discarded**, `°F` toggle does not convert `36.8`, and print buttons produce no output.

**Expected result:** Complete consultation, vitals, Prakriti, prescriptions, and Panchakarma plans saved and routed.

**Actual project status:** **Partially Working** (Section 0 Prakriti, Safety Guards, Diagnosis, Rx, and Sign-Off are **Working**; Vitals saving, Therapy Plan forwarding, `Not this patient`, `°F` conversion, and Printing are **Broken / UI Only**; Prior Visit box is **Simulated**).

**Evidence:** Doctor `My Patients & Consultation` verified live: `Classify Prakriti` displayed `Vata-Predominant (Eka-Doshaja)` (`Advisory · AI`); `Sign Consultation` persisted and removed `T-01` across reload; `Not this patient` failed with an invalid-request error; `Print Slip`/`Print Prescription` produced no output.

---

### Use Case: Supervisor Schedules Panchakarma Rooms and Publishes Next-Day Roster

**Actor:** Panchakarma Supervisor

**Starting condition:** Supervisor opens **Panchakarma Scheduling & Unit Operations**.

**Trigger:** Supervisor selects **Today's Schedule & Timeline**, **Needs Scheduling**, or **Live Floor Board**.

**Normal workflow (Intended):** Supervisor accepts pending doctor therapy orders, resolves room/therapist conflicts, inserts VIP/emergency sessions, marks absences, and publishes the roster for therapists and patients.

**Actual behaviour:** **Needs Scheduling** and **Live Floor Board** stay permanently empty (`0`), timeline/publish requests are rejected as unauthorized, **Publish Roster** falsely displays a success banner on failure, and conflict/VIP/absence/missed actions update local screen memory only.

**Expected result:** Live constraint-checked room and therapist schedule persisted and pushed to therapists and reception.

**Actual project status:** **Broken / Simulated**.

**Evidence:** Supervisor screen tested live as `Dr. Sandeep Joshi`: timeline & publish failed authorization while UI displayed `"Published next-day roster successfully"`; `Needs Scheduling (0)` and `Live Floor Board` empty.

---

### Use Case: Therapist Executes Therapy Session and Views Duty Roster

**Actor:** Panchakarma Therapist

**Starting condition:** Therapist opens **Treatment Room Terminal**.

**Trigger:** Therapist views **Touch Terminal**, **Detailed Workflow**, or **Duty Roster**.

**Normal workflow (Intended):** Therapist views assigned patient in their room, runs safety precheck, starts/completes therapy, logs Vega/Basti and post-vitals, reports adverse events, and checks tomorrow's roster.

**Actual behaviour:** **Touch Terminal** shows an empty notice; **Detailed Workflow** displays a hardcoded sample session (`Sunita / SES-261122-0014`) whose precheck fails; **Duty Roster** fails server load and displays hardcoded `Deepa Hegde` sample shifts.

**Expected result:** Live assigned sessions, persistent procedure logs, and real therapist roster.

**Actual project status:** **Simulated / Broken**.

**Evidence:** Therapist screen tested live as `Ramesh Naik`: blank Touch Terminal; hardcoded `Sunita / SES-261122-0014` in Detailed Workflow; hardcoded `Deepa Hegde` in Duty Roster.

---

### Use Case: Administrator Manages AI Governance and Staff Accounts

**Actor:** Hospital Administrator

**Starting condition:** Administrator opens **Hospital Administration & Settings**.

**Trigger:** Admin switches to **AI Model & Dataset Hub** or **Staff Accounts**.

**Normal workflow:** Admin reviews datasets/schemas, clicks **Approve NIMHANS Model** (or **Revert to SHADOW**), tests live Clinical RAG queries, executes kill-switch drills, or adds/imports staff accounts.

**What happens next:** Model approval immediately controls whether Doctors see AI Patient Type classifications in Section 0; new staff accounts are saved to hospital records.

**Alternative conditions:**
- Viewing **Staff Accounts** table: remains frozen on 6 hardcoded rows (`Prakash Hegde`, `Kavita Patil`, etc.) instead of showing newly added staff.
- Using **Terminals**, **Settings**, **Activity Log**, or **Phase 5** status card: displays static/local-only data.
- Toggling V2 modules (`Pharmacy`, `IPD`, `Lab`): blocked with *"migration pending"*.

**Expected result:** Live governance across staff, devices, settings, and AI models.

**Actual project status:** **Working** (AI Master Hub & Staff Add/Import) / **Simulated or Broken** (Staff table refresh, Terminals, Settings, Activity Log, Phase 5 card).

**Evidence:** Admin `AI Model & Dataset Hub` tested live (`Approve NIMHANS Model` -> `APPROVED`, live RAG query answered with 3 citations); `Staff Accounts` table showed 6 static mock rows.

---

### Use Case: Pharmacy Dispensing, Billing / GST / TPA, Dietician, and Formal Discharge

**Actor:** Pharmacist, Billing Clerk / Accountant, Dietician, Nurse, Doctor

**Starting condition:** Consultation or therapy course completes.

**Trigger:** Staff attempts to dispense medicine, apply charges/GST, submit TPA claim, track daily Samsarjana Krama meals, or generate a Discharge Summary.

**Normal workflow:** Not present in the application.

**Expected result:** Integrated dispensing, stock deduction, billing/GST/receipts/refunds, TPA claims, diet tracking, and discharge summary.

**Actual project status:** **Not Implemented**.

**Evidence:** Full audit of roles, screens, and hospital modules confirmed zero screens, workflows, or storage for Pharmacy, Billing/GST/Payments/TPA, Inventory/Oil custody, Dietician/Samsarjana daily tracking, Nursing/IPD, or Discharge.

---

## 20. Exception and Failure Scenarios

| # | Scenario | Trigger & Person | Immediate Effect & Resulting Status | Who Must Act Next & Recovery |
|---|---|---|---|---|
| 1 | **Normal OPD Completion** | Patient books -> Reception checks in -> Doctor signs | Visit becomes `CONSULT_DONE`; consultation `SIGNED` (`PENDING_FACULTY_SIGNOFF` if PG). | Faculty co-signs if trainee; rest of care moves offline. |
| 2 | **Missing Required Input** | Patient skips Name/Consent; Reception skips Verbal tick; Doctor skips Allergy/Diagnosis | Form/button blocked with clear error notice. | User completes required field and retries (`WORKING`). |
| 3 | **Invalid Input** | Invalid phone, Systolic <= Diastolic BP, unknown UHID (`AS-000000017`), Schedule E(1) duration `0`, banned PII key | Rejected cleanly with validation message. | User corrects input (`WORKING`). |
| 4 | **Duplicate Patient Detection** | Online arrival matches existing patient (score 60–79 warning; 80+ block) | Reception alerted or blocked until linked/overridden. *(Walk-in tab lacks blur check; Merge screen unlinked.)* | Reception links existing UHID (`PARTIALLY WORKING`). |
| 5 | **User Cancels Operation** | Cancel clicked in Verify, Check-In, DPDP, or Add Staff modals | Modal closes; nothing created. *(Patient cancelling an existing booking: **NOT IMPLEMENTED**.)* | Re-open if needed. |
| 6 | **User Edits After Submission** | Patient updates 21-Q before consultation; Doctor attempts edit after sign | 21-Q updates cleanly before consultation; signed note is locked. | Demographics edit / post-sign addenda UI: **NOT IMPLEMENTED in active screens**. |
| 7 | **Concurrent Staff Action** | Two receptionists open same online arrival | First atomic check-in succeeds; second fails duplicate/status check. | Second receptionist sees updated queue (`WORKING` on server). |
| 8 | **Required Staff Unavailable** | Therapist sick; Supervising faculty away | Supervisor `Mark Absence` is local-only; no automatic live re-assignment in UI. | Manual phone coordination (`SIMULATED`). |
| 9 | **Room / Medicine / Equipment Unavailable** | Occupied room, out-of-stock medicine, missing equipment | Room overlaps blocked in underlying hospital rules; medicine/equipment checks do not exist. | Manual coordination (`NOT IMPLEMENTED`). |
| 10 | **Patient Does Not Arrive** | No-show at Reception or Panchakarma | Pre-booking expires at 30 days; LWS and `Mark Missed` UIs unreachable/local-only. | Cannot record no-show cleanly in active UI (`NOT IMPLEMENTED / SIMULATED`). |
| 11 | **Patient Arrives Late** | Late for OPD or Therapy | OPD bookings are date-based so check-in still works; therapy slot trimming absent. | Therapy lateness: **NOT IMPLEMENTED**. |
| 12 | **Patient Refuses Service / Consent** | Declines mandatory consent or files DPDP ticket | Mandatory consent blocks booking; DPDP ticket created. Therapy refusal UI absent. | Reception/Doctor handles therapy refusal manually. |
| 13 | **Payment Fails or Remains Pending** | Unpaid fee / pending balance | No payment check or billing exists. | Handled outside AyurSutra (`NOT IMPLEMENTED`). |
| 14 | **Unauthorized Role / Permission** | `ACCOUNTANT` logs in; Admin queries clinical note; Supervisor calls timeline | `ACCOUNTANT` blocked (`Access Restricted`); Admin denied clinical; Supervisor timeline is rejected as unauthorized. *(TopBar role switcher improperly exposed outside Presenter Mode.)* | Admin must verify role/session setup (`BROKEN` on Supervisor / TopBar leak). |
| 15 | **Session Timeout / Logout** | Idle 2m (tablet) / 10m (desktop) or Sign Out | Session cleared; user returned to login screen. | Sign in again (`WORKING`). |
| 16 | **Browser Refreshed Mid-Work** | Page reload (`F5`) | Patient & Reception data persist cleanly. **Doctor loses unsaved consultation entries and `Signed & To Sign` local archive list.** | Doctor re-enters unsaved fields (`PARTIALLY WORKING`). |
| 17 | **Cross-Department Sync Failure** | Doctor orders Panchakarma; Supervisor publishes roster | Orders never leave Doctor screen; Therapist sees fake `Sunita`/`Deepa Hegde`. | Cannot proceed in system (`BROKEN`). |
| 18 | **Workflow Stuck** | Wrong patient opened via `Examine`; session in adverse `HOLD` | Doctor `Not this patient` fails with an invalid-request error; Reception lacks `Void Visit`; Supervisor/Doctor lack live clearance controls. | Requires manual admin correction (`BROKEN`). |
| 19 | **Operation Repeated Accidentally** | Returning patient checked in twice on same day | Issues duplicate tokens (`T-02` & `T-03`) in active queue. | Doctor must close both visits separately (`PARTIALLY WORKING`). |
| 20 | **Record Voided / Merged / Reopened** | Duplicate UHID merge, wrong visit void, post-outage back-entry | Both the **Patient Merge** tool and the **Downtime Back-Entry** tool exist as unlinked screens and cannot be reached from the live menus. | Unreachable (`NOT WIRED`). |

---

## 21. Current Working Features

- Patient Portal mobile OTP login (Campus LAN instant OTP), Family Hub, family member registration with Karnataka/Maharashtra location selectors, DPDP consent signing, OPD pre-booking (Booking Ref + Zero-PII QR), reload persistence, and DPDP rights/grievance ticketing.
- Pre-visit 21-question NIMHANS BPI wellness questionnaire in 4 languages with zero clinical leakage to patients and live delivery to Doctor's Consultation Section 0.
- Patient **Hospital Guide AI** chatbot isolated to approved Patient FAQ documents with clickable inline citation excerpts and clinical triage referral guard.
- Reception **Online Arrivals**, 6-character Booking Ref / QR lookup, multi-signal duplicate screening, mandatory verbal confirmation guard, atomic check-in (UHID + Visit + Token + Colour + Symbol), Walk-In registration, and searchable hospital directory.
- Waiting-Room Zero-PII TV Display with wait-time colour alerts and 4-language voice announcements.
- Patient **Live OPD Queue** filtered strictly to today's checked-in visit.
- Doctor Consultation safety guards (BP validation, mandatory allergy, female 12–55 pregnancy check, coded diagnoses, Schedule E(1) warnings & positive-duration check), NIMHANS Prakriti AI classification (`Advisory · AI` when Approved; silent logging when Shadow), consultation sign-off, and Faculty co-sign queue retrieval.
- Admin **AI Model & Dataset Hub** (live catalog, schema modal, Approve/Shadow toggle, live Clinical RAG test console, kill-switch drill audit), expiring-account alerts, Add Staff, and Bulk CSV Import.

---

## 22. Partially Working Features

- **Returning Patient Check-In (`Reception`):** Works for searching and issuing tokens, but ignores selected doctor, bypasses verbal confirmation checkbox, and permits duplicate same-day tokens.
- **Reception Queue Filter & Slip Action (`Reception`):** Queue filter ignores token number (`T-02`); `Slip` displays a local preview without official print/reprint audit logging.
- **Multilingual Translations (`Staff Portal`):** Main headers, tabs, and Online Arrivals translate cleanly across 4 languages, while inner clinical/modal sub-labels fall back to English.
- **Doctor Patient Directory:** Searches patients reliably, but does not open historical visit charts.
- **Panchakarma Scheduling, Shuddhi Grading, Adverse Governance, Merges, Reports, and Downtime Back-Entry:** Business rules exist in the server, but active UI screens are disconnected, broken, or orphaned.

---

## 23. UI-Only, Simulated, and Broken Features

- **Broken — Doctor Vitals & Panchakarma Orders:** Section 1 Vitals and Section 5 Therapy Courses are discarded when signing; `°C/°F` toggle fails to convert values.
- **Broken — Doctor `Not this patient` & Print Buttons:** `Call Next`/`Examine` do not mark the visit active on the server (causing `Not this patient` to fail); `Print Slip`/`Print Prescription` do not trigger real printing.
- **Simulated — Doctor Prior Visit Findings & Pre-Filled Exam/Allergy Defaults:** Every patient shows `"14 days ago"` history, pre-filled lumbar exam text, and default `"Sesame (Tila)"` allergy.
- **Broken / Simulated — Supervisor Scheduling (`Today's Schedule & Timeline`, `Needs Scheduling`, `Live Floor Board`):** Permanently empty `Needs Scheduling` and `Live Floor Board`; unauthorized rejections on timeline/publish; false success banner on `Publish Roster`; local-only modals.
- **Simulated / Broken — Therapist Terminal (`Touch Terminal`, `Detailed Workflow`, `Duty Roster`):** Blank `Touch Terminal`; hardcoded `Sunita / SES-261122-0014` in `Detailed Workflow`; hardcoded `Deepa Hegde` roster on failed `Duty Roster` fetch.
- **Broken / Simulated — Admin Tabs 1–5:** `Staff Accounts` table frozen on 6 mock rows; `Terminals`, `Settings`, `Activity Log`, `Reset Showing Data`, and the `Phase 5` Status card are hardcoded/local-only.
- **Security Defect:** TopBar **Fast Switch User** modal is accessible even with Presenter Mode off.

---

## 24. Missing Functionality

1. Patient-side doctor directory, appointment time-slot selection, booking cancellation, and rescheduling.
2. Pharmacy module (Pharmacist role, prescription queue, dispensing, partial dispensing, stock checks, returns).
3. Billing, GST, Payments, Advances, Discounts, Refunds, Invoices, Receipts, and TPA / Insurance claims.
4. Inventory & Panchakarma Oil Store (batch/expiry, stock receiving, session consumption, low-stock alerts, reordering).
5. Dietician role and Samsarjana Krama daily meal plan & compliance tracking.
6. Inpatient (IPD) wards/beds, Nursing station (vitals/MAR), and formal Discharge Approval & Summary generation.
7. Clinical AI Assistant, Shuddhi grading, Adverse Event register, Outcome scores, Patient Merge, Downtime Back-Entry, and Hospital Reports wired into the active Staff Portal navigation.

---

## 25. End-to-End Workflow Diagrams (Simple Text)

### Diagram 1: Working Hospital OPD Flow Today
```text
[Patient Phone / Kiosk]
  Mobile OTP Login -> Register Member -> Sign DPDP Consent -> Book OPD (Dept + Date)
         |                                                            |
         +--> Fill 21-Q Prakriti Wellness Form (No scores shown)      v
                                                            [6-Char Ref + QR Pass]
                                                                      |
                                                                      v
[Reception Desk]
  Scan Ref / Open Online Arrivals -> Duplicate Check + Verbal Tick -> Check In
         |
         +--> Mints UHID + Visit + Token
         +--> [Waiting-Room TV] Zero-PII Token & Wait Alert
         +--> [Patient Portal] Today's Live OPD Queue Token
         |
         v
[Doctor Consultation]
  Examine Patient -> Section 0 loads 21-Q Answers -> Doctor-First Dosha -> Run Approved AI
         |
         +--> Sees Patient Type & Calibrated Probabilities (Advisory · AI)
         +--> Confirms Allergy & Pregnancy + Exam Notes + Diagnosis + Schedule E(1) Rx
         +--> Sign Consultation (Faculty locks SIGNED; PG routes to Faculty Co-Sign)
```

### Diagram 2: Disconnected & Missing Hospital Flows After Consultation
```text
[Doctor Signs Consultation]
    |
    +--- Therapy Courses (Section 5) --X [Not Saved] --> [Supervisor Needs Scheduling: Empty]
    |                                                            | (Unauthorized / Local-only)
    |                                                            X
    |                                                    [Therapist Terminal]
    |                                                      - Touch Terminal: Empty
    |                                                      - Detailed Flow: Hardcoded "Sunita"
    |                                                      - Duty Roster: Hardcoded "Deepa Hegde"
    |
    +--- Prescriptions (Section 6) ----X [NOT IMPLEMENTED] --> [Pharmacy & Inventory]
    +--- Shuddhi & Diet ---------------X [Unlinked / Missing] -> [Dietician / Samsarjana]
    +--- Charges / Tax / Claims -------X [NOT IMPLEMENTED] --> [Billing, GST & TPA]
    +--- Course Completion ------------X [NOT IMPLEMENTED] --> [Discharge Summary & Follow-Up]
```

---

## 26. Consolidated List of Unresolved Workflow Gaps

1. **Doctor-to-Supervisor Therapy Handoff:** Section 5 Panchakarma courses are discarded on consultation sign, and Supervisor's `Needs Scheduling` never loads real orders.
2. **Supervisor & Therapist Live Operations:** Supervisor scheduling/publish actions are rejected as unauthorized while showing misleading success messages; Therapist terminal and roster rely on hardcoded `Sunita` / `Deepa Hegde` mock data; `Live Floor Board` is always empty.
3. **Clinical Data Fidelity in Doctor Screen:** Section 1 Vitals are never saved; `°C/°F` toggle fails conversion; Section 3 `Prior Visit Findings` and defaults (`Sesame`, lumbar exam) are hardcoded; `Call Next`/`Examine` do not update server status (`Not this patient` fails); `Print` buttons do not trigger real printing.
4. **Orphaned Clinical & Administrative Screens:** Clinical RAG Assistant, Shuddhi Assessment, Adverse Event Register, Patient Merge, Downtime Back-Entry, Hospital Reports, Live Queue LWS, and Patients to Inform exist in project files without any navigation path in the live app.
5. **Admin Staff Directory Sync & Security Exposure:** Admin `Staff Accounts` table stays frozen on 6 mock rows; TopBar `Fast Switch User` remains visible when Presenter Mode is off.
6. **Absent Core Hospital Departments:** Pharmacy, Billing/GST/Payments/Refunds/TPA, Inventory/Oil Store, Dietician/Samsarjana tracker, Nursing/IPD, and Discharge Summary do not exist.

---

## 27. Final Assessment: Can AyurSutra Support a Complete Real-World Patient Journey Today?

**Assessment:** **No—AyurSutra cannot yet support a complete end-to-end hospital journey (including Panchakarma therapy delivery, pharmacy dispensing, diet tracking, billing/TPA, and formal discharge).**

However, **AyurSutra IS very close to supporting a genuine Outpatient (OPD) Digital Front-Desk & Consultation Pilot:**
- **What is genuinely ready for live demonstration/pilot:** Patient mobile registration & DPDP consent, Zero-PII QR pre-booking, 21-question NIMHANS Prakriti intake, Patient Hospital Guide AI with clickable source citations, Reception duplicate-screened atomic check-in, Zero-PII Waiting-Room TV, Doctor Prakriti AI advisory classification, Allergy/Pregnancy/Diagnosis/Schedule E(1) prescription signing, and PG-to-Faculty co-signing.
- **Minimum required before real hospital OPD rollout:** Persist Doctor Section 1 Vitals, clear pre-filled default allergies/notes/hardcoded prior-visit text, wire real `Call Next` / `Not this patient` / `Print` actions, remove TopBar Fast Switch outside Presenter Mode, and expose the Doctor Clinical Assistant & Reports screens.
- **Required before full Ayurvedic hospital / Panchakarma rollout:** Connect Doctor therapy orders to Supervisor scheduling and live Therapist terminals (removing all `Sunita` / `Deepa Hegde` mock screens), fix Supervisor/Therapist authorization, and build the missing Pharmacy, Billing/GST/TPA, Inventory, Dietician, Nursing, and Discharge modules.
