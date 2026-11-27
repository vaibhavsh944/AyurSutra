# AyurSutra PRD — Phase 4: Clinical Depth

Phase 4 of 10 (Phases 0–9) · Version 1.0 · 22 Nov 2026 · Depends on: every Phase 0 to 3 acceptance test ticked

## 1. Purpose and assumptions

Phase 2 recorded a consultation and ran the floor. Phase 4 adds the clinical records that make Panchakarma documentation real: the Ayurvedic examination, vega and Basti entries, the shuddhi assessment, a proper adverse event review, baseline outcome scores, a short review consultation for patients in a course, and screens that let KLE's doctors test and approve the safety rules. It also prints the clinical forms KLE uses on paper today.

**Assumptions**

- KLE's doctors own all clinical content: examination fields, checklists, criteria, scales, limits. Phase 4 builds engines that load that content from approved files. It never invents any. Demo content is labelled DEMO, as in Phase 2.
- Forms are imported files with versions and an approval step. There is no drag-and-drop form builder in this phase.
- Same five roles. Until a ward nurse role exists, vega and Basti entries are made on the supervisor tablet. Who should enter them on the floor is a KLE decision (section 15).
- Phase 4 adds the baseline outcome score. Mid-course and final scores, the diet tracker and follow-up come in Phase 7.

**Phase 4 exit:** a doctor can examine, order, run and review a full Panchakarma course for a demo patient with every procedure value recorded, an adverse event reviewed and cleared, a baseline score stored and the printed forms produced. Every test in section 13 passes.

## 2. Scope

**Must work in Phase 4**

- Versioned form engine and the Ayurvedic examination panel
- Vega entries (Vamana, Virechana) and Basti entries
- Shuddhi assessment with KLE criteria shown beside the data
- Post-procedure quick vitals where a rule requires them
- Adverse event review, closure and doctor clearance before the next session
- Baseline outcome scores with a generic scoring engine
- Review consultation for course patients and a doctor progress summary
- Rule, form and scale screens: import, test, approve, compare, retire
- Printable OPD Panchakarma Chart and Basti Fitness Form

**Not in Phase 4**

- Mid-course and final scores, Samsarjana diet tracker, follow-up calls (Phase 7)
- Training the models on real data (Phase 5)
- Stock use per session (Phase 6)
- Discharge summary, IPD rounds and nursing tasks
- New roles

## 3. Permissions added

| Role | Permissions added |
| --- | --- |
| DOCTOR | exam:record, shuddhi:assess, adverse:review, adverse:close, adverse:clear\_continue, score:record, review:consult, rule:test, rule:approve and form:approve (approval group only), progress:view |
| SUPERVISOR | procedure:record\_vega, procedure:record\_basti, procedure:record\_postvitals, adverse:view |
| RECEPTION | visit:course\_review (short check-in). No clinical content |
| ADMIN | form:import, rule:import, scale:import, mapping:manage, report:adverse\_counts (counts only, no patient detail) |

## 4. Form engine and Ayurvedic examination

### 4.1 Form engine

- One engine serves the examination, fitness checklists, outcome scales and later forms. A form definition is a file imported by ADMIN, with a version, an effective date and a status DRAFT, APPROVED or RETIRED. Only the approval group can approve.
- Field types: single choice, multiple choice, number with unit, scale (1 to n), yes or no, short text. Each field has translated labels in four languages, a required, optional or skippable flag, and an optional visibility rule such as show only if another answer equals a value.
- Every stored answer carries the form version, so a change in month 4 never corrupts month 1.
- Imports are validated: unknown field types, missing translations, duplicate codes and broken visibility rules are listed and block the import. A preview shows the form exactly as the doctor will see it.
- Answers are stored as codes. Display text comes from translations.

### 4.2 Examination panel in the consultation

- Replaces the single free-text examination field of Phase 2. It is a collapsible panel built from the approved examination form (for example Ashtavidha or Dashavidha elements, Agni, Koshtha, Ama signs), whatever KLE's doctors choose.
- Required fields block Sign and Finish. A skippable field can be skipped with a reason chip. A free-text note stays available.
- A repeat visit pre-fills nothing automatically. The doctor can open the previous values beside the current entry.
- If no approved examination form exists, PRODUCTION shows the Phase 2 free-text field and a notice in the Attention list.

## 5. Procedure records

### 5.1 How procedure forms attach

A procedure in the Procedure Master can name a procedure form (vega, Basti or another). The supervisor tablet shows the right entry screen for the session in progress. Entries are timestamped on the server (device time if offline, labelled), append-only, and corrected by void with a reason, never edited.

### 5.2 Vega entry (Vamana and Virechana)

- Supervisor taps Add Vega for the room. The vega number is automatic. Quantity in millilitres is entered with quick-step buttons and a number pad. A quantity outside 1 to 3000 ml per entry is rejected as impossible (limits are settings marked assumed).
- Each entry may carry content chips from a KLE list. The screen shows the running count and total quantity.
- Undo last entry needs a reason and keeps the original visible to auditors.
- At the end of the session the doctor sees count, quantities, times and total duration.

### 5.3 Basti entry

Fields: type (Anuvasana or Niruha), medicine or oil as text or code, quantity given. Two taps give the retention time without typing: Basti Given and Evacuation. Evacuation response uses chips from KLE's list. Retention time is calculated from the two server times and cannot be negative or above 24 hours (setting).

### 5.4 Post-procedure quick vitals and notes

- The therapist's post-procedure chips from Phase 2 stay (tolerated well, giddiness, nausea, weakness, other).
- If the procedure's rule requires post-procedure vitals, the supervisor enters them. An out-of-range value alerts the on-duty doctor and sets the adverse flag review prompt. If the rule is not configured, the entry is optional and the item appears in Attention needed.

### 5.5 Shuddhi assessment (doctor)

1. After a Vamana or Virechana session ends, it appears on the doctor's To Assess list. The session stays COMPLETED; a Pending assessment flag shows on the day closeout until the doctor acts.
2. The assessment screen shows the recorded data (vega count, quantities, durations, post-procedure notes) beside the criteria text KLE approved for that procedure.
3. The doctor chooses pravara, madhyama or avara. If KLE has supplied numeric criteria rows (metric, comparison, value), the screen also shows an advisory line: Meets the stated criteria, or Does not. The grade is always the doctor's choice. If no criteria are supplied, the doctor picks freely.
4. The grade, the criteria version and the doctor are stored. A grade can be changed only by a dated addendum.
5. Phase 7 will use this grade to start the Samsarjana plan. Phase 4 only stores it.

### 5.6 Printable forms

The system prints the OPD Panchakarma Chart and the Basti Fitness Form (with answers filled in) as A4 PDFs in the patient's language. The layout is generic until KLE gives blank copies of its paper forms, which become the layout of record. Every print is logged; a reprint is marked.

## 6. Adverse event review

Phase 2 raises the flag. Phase 4 completes the loop.

### 6.1 Review screen (doctor)

- Shows the event chips, severity, time, session, the session timeline, nearby vitals and who was alerted and when each acknowledged.
- The doctor records: actions taken (chips), outcome (resolved on the floor, observation, sent to emergency, other), relation to the procedure (related, possibly related, unrelated, unknown), a short note and whether the patient needs follow-up.
- Moderate and severe events need a second faculty review before closing.
- A closed event can be reopened only by an addendum.

### 6.2 Clearance before the next session

- A moderate or severe event puts every later session of that patient into Doctor clearance needed (the severity list is a setting, default moderate and severe). The supervisor's pre-procedure check shows it as a hard stop.
- The doctor chooses Continue, Modify plan or Stop course, with a reason. Continue releases the hard stop. Modify plan opens the Phase 3 plan change flow.
- Mild events show an information banner on the next session's pre-check and the therapist tablet instead.
- The previous event is shown at the next session: Previous event: giddiness, mild, date.

### 6.3 Reporting

- The adverse event register lists events by month, procedure and severity, with time from event to review. Doctors see details. ADMIN sees counts only.
- Events unreviewed after a set time (setting, assumed 24 hours) appear on the doctor's home screen and on the day closeout.

## 7. Outcome scores (baseline)

- A scale is a form definition of kind scale with a scoring rule written by KLE: a sum, a weighted sum, or a lookup into bands. The scoring function is deterministic and unit-tested against example answer sets that come with the definition. A scale whose tests fail cannot be approved.
- A mapping table links diagnosis groups to scales and to the points at which they are collected. KLE chooses which groups are tracked.
- If a diagnosis in a tracked group is signed, the baseline scale opens and must be completed before Sign and Finish. It can be skipped only with a reason (for example patient unable to answer). The screen records who answered (patient or attendant).
- Stored: patient, scale and version, time point, value, band, who answered. Time points BASELINE, MID and FINAL exist; Phase 4 collects only BASELINE.
- If no group is mapped, no score is required, and the Attention list notes that none is configured.

## 8. Review consultation and progress summary

### 8.1 Review visit

- Reception can check in a patient who is mid-course as a Course review. The short form confirms identity and phone only and goes straight to the doctor queue. Consent versions are still checked.
- The doctor's review screen shows, for each complaint on the plan, a choice of better, same or worse, plus vitals, any adverse events since the last visit, a plan change option and an optional free-text note. No full re-examination is required unless the doctor opens the panel.
- Review visits are not created automatically in this phase. Automatic intervals and reminders come with booking in Phase 8.

### 8.2 Doctor progress summary

One screen for a course patient: sessions done, missed and upcoming; vitals trend; complaint trend; scores; adverse events and their reviews; key procedure values (vega counts, shuddhi grade, retention times); signed notes and addenda. Opening it is logged as a clinical record view.

## 9. Rule, form and scale management screens

All clinical content is a versioned, approved file. These screens give KLE's doctors control without engineering.

- **Library:** every rule set, form and scale with versions, status, approver and approval date.
- **Import with tests.** A rule version must be imported with at least three test cases (inputs and the expected pass, warn or stop result). The import runs them. Failing tests block approval.
- **Test bench.** A doctor in the approval group can enter sample inputs and see which rules fire and why, without touching any patient record.
- **Compare versions.** A side-by-side view shows what changed between two versions.
- **Approve and retire.** Approval needs the approval group. The number of approvers required is a setting (default one, assumed). Retiring a version affects only new decisions; stored decisions keep their original rule version.
- **Absolute and relative contraindications.** Each contraindication row is typed ABSOLUTE or RELATIVE. Absolute ones need a second approver on override, as in Phase 2.
- **Monthly override review.** A report per rule shows how often it fired, was overridden and why, for the rule owner. A rule overridden unusually often is listed for review.
- **Fail closed.** A rule that needs a limit KLE has not supplied stays blocking and names the missing item.

## 10. Data model additions

| Group | Tables |
| --- | --- |
| Forms | form\_definition (extended), form\_version\_status, form\_answer (with form version), form\_import\_log |
| Examination | exam\_record |
| Procedure records | procedure\_form\_binding, vega\_entry, basti\_entry, post\_procedure\_vitals, shuddhi\_assessment, shuddhi\_criteria |
| Adverse events | adverse\_review, adverse\_clearance, adverse\_second\_review |
| Scores | scale\_definition, scale\_mapping, outcome\_score |
| Review | review\_consult, complaint\_change |
| Rules | rule\_test\_case, rule\_test\_run, rule\_override\_summary (view) |

All follow the Phase 0 rules: standard columns, versions, void not delete, event log in the same transaction. Procedure entries are append-only.

## 11. Work packages

Two milestones. Stop and run the matching walkthrough steps after each.

| Package | Content |
| --- | --- |
| **Milestone 4A: Content and procedure records** |  |
| WP4.1 | Form engine, import validation, preview, approval status |
| WP4.2 | Examination panel in the consultation |
| WP4.3 | Vega entry and Basti entry screens, void with reason |
| WP4.4 | Post-procedure quick vitals and rules |
| WP4.5 | Shuddhi assessment and To Assess list |
| WP4.6 | Printable OPD Panchakarma Chart and Basti Fitness Form |
| **Milestone 4B: Review, safety and control** |  |
| WP4.7 | Adverse event review, second review, clearance hard stop |
| WP4.8 | Adverse event register and reports |
| WP4.9 | Scale engine, mapping, baseline score in the consultation |
| WP4.10 | Review check-in and review consultation |
| WP4.11 | Doctor progress summary |
| WP4.12 | Rule library, import with tests, test bench, compare, approve, retire |
| WP4.13 | Override review report and demo data for all of the above |

## 12. Manual walkthrough (see it working)

Run in DEMO mode.

1. Admin: import the demo examination form, see the preview, then approve it as a doctor in the approval group.
2. Doctor: open a consultation and fill the examination panel. Leave a required field empty and see Sign blocked. Skip a skippable field with a reason.
3. Doctor: diagnose a demo tracked condition. See the baseline scale open. Complete it and see the score and band.
4. Supervisor: on procedure day, run a Vamana-type session. Tap Add Vega five times with quantities. Undo one with a reason.
5. Run a Basti-type session. Tap Basti Given and Evacuation. See the retention time.
6. Enter post-procedure vitals with an out-of-range value. See the doctor alert.
7. Doctor: open To Assess. See the data beside the demo criteria and record a grade.
8. Therapist: raise a moderate Adverse Event on another demo session. See the doctor alert.
9. Supervisor: try to start that patient's next session. See the hard stop, Doctor clearance needed.
10. Doctor: review the event, add a second faculty review, then choose Continue. The hard stop clears.
11. Reception: check in a course patient as a Course review. Doctor completes a short review.
12. Doctor: open the progress summary and print the OPD Panchakarma Chart and the Basti Fitness Form.
13. Admin: import a rule version with a failing test. See approval blocked. Fix it, compare to the earlier version, approve it.
14. Doctor: open the override report.

## 13. Acceptance tests (Phase 4 is done only when all pass)

**Forms and content**

- [ ] Importing a form with a missing translation, duplicate code or broken visibility rule is refused with a list of errors.
- [ ] An unapproved form version cannot be shown to doctors in PRODUCTION.
- [ ] Every stored answer carries its form version; an older version still displays correctly after a new one is approved.
- [ ] A required examination field blocks Sign; a skipped field stores its reason.
- [ ] A scale whose example tests fail cannot be approved.

**Procedure records**

- [ ] Vega and Basti entries are append-only. A correction is a void with a reason and the original stays visible.
- [ ] A vega quantity outside the impossible limits is rejected by the database as well as the screen.
- [ ] Retention time comes only from the two server times and cannot be negative.
- [ ] Offline vega and Basti taps keep order, carry labelled device time and do not duplicate on retry.
- [ ] A grade can be changed only by addendum, and the criteria version is stored.
- [ ] A completed Vamana or Virechana session without an assessment appears on To Assess and on day closeout.
- [ ] Out-of-range post-procedure vitals alert the on-duty doctor.

**Adverse events**

- [ ] A moderate or severe event blocks the patient's next session until a doctor records Continue, Modify plan or Stop with a reason.
- [ ] A moderate or severe event cannot close without a second faculty review.
- [ ] A mild event shows a banner and does not block.
- [ ] The previous event appears on the next pre-check and therapist tablet.
- [ ] ADMIN sees adverse event counts and no patient detail.

**Scores, review, rules**

- [ ] A signed tracked diagnosis forces the baseline scale; skipping needs a reason and records who answered.
- [ ] Scoring returns the same value for the same answers every time and matches the supplied examples.
- [ ] Course review check-in does not skip the consent version check.
- [ ] Opening the progress summary is logged as a clinical view.
- [ ] A rule version without three passing test cases cannot be approved.
- [ ] Retiring a rule leaves old decisions pointing to their original version.
- [ ] An absolute contraindication override still needs the second approver.

**Print**

- [ ] The OPD Panchakarma Chart and Basti Fitness Form print in all four languages with the bundled fonts, and a reprint is marked.

## 14. Rules for the AI coding agent (added to earlier rules)

- Never invent examination fields, criteria, scales, thresholds, contraindications or translations. Load them from imported files. Use DEMO content for demonstrations only.
- A rule or form that lacks a KLE-supplied value fails closed and names what is missing.
- Procedure entries are append-only. Correct with void and a new row.
- A grade or assessment is the doctor's decision. Computed advice is labelled advisory and never saves a result.
- Write the scoring and rule tests before the engines.
- Do not add a form builder, charts beyond those listed, or new roles.
- Finish one milestone, run its walkthrough, then stop and wait.

## 15. What you must still provide

| Item | For |
| --- | --- |
| Examination form (fields, required or skippable, four-language labels) | Section 4 |
| Procedure forms: vega content chips, Basti medicine and evacuation chips | Section 5 |
| Who enters vega and Basti on the floor (supervisor, nurse, attendant) | Section 5 and Phase 9 roles |
| Shuddhi criteria per procedure, and any numeric thresholds | Section 5.5 |
| Post-procedure vitals rule per procedure | Section 5.4 |
| Adverse event chip list, severity meaning, which severities need clearance and second review | Section 6 |
| Outcome scales, scoring rules with example answer sets, tracked diagnosis groups | Section 7 |
| Number of approvers required for a rule or form | Section 9 |
| Blank copies of the OPD Panchakarma Chart and Basti Fitness Form | Section 5.6 |

## 16. Handoff to Phase 5

Phase 5 receives full clinical records, doctor-verified Prakriti results, examination answers, outcome scores and approved content control. Phase 5 then loads KLE's real dataset and documents, trains and evaluates both models, runs them in shadow mode and takes them to approval.
