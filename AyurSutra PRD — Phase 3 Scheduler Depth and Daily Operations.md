# AyurSutra PRD — Phase 3: Scheduler Depth and Daily Operations

Phase 3 of 10 (Phases 0–9) · Version 1.0 · 22 Nov 2026 · Depends on: every Phase 0, 1 and 2 acceptance test ticked

## 1. Purpose and assumptions

Phase 2 built a scheduler that plans a course once, on a good day. Phase 3 makes it survive real days: patients arrive late or not at all, therapists fall sick, a room breaks, a VIP walks in, a washroom overruns, a doctor changes a plan. It also adds the planner screen the supervisor works from all day, the next-day roster, and the checks that keep the schedule correct when master data changes.

**Assumptions**

- The Phase 2 tables, six hard constraints and exclusion constraints stay as they are. Phase 3 adds to them and never loosens them.
- The scheduler is a deterministic rule-based planner (earliest feasible, minimum disturbance), not a learning model. It must give the same answer for the same input and must be able to explain every choice in plain words.
- No messaging yet (Phase 8). Wherever the specification sends a patient message, Phase 3 creates a task on a Patients to inform list for reception to phone.
- Same five roles. All KLE-dependent numbers are settings marked assumed, as before. Rules that lack a signed value fail closed.
- Washroom booking, deferred in Phase 2, is built here.

**Phase 3 exit:** the manual walkthrough in section 12 runs without a single constraint violation, the randomised stress test in section 13 runs 1,000 simulated days with zero overlaps and zero hard-constraint violations, and every acceptance test passes.

## 2. Scope

**Must work in Phase 3**

- Availability calendars for therapists, rooms, washrooms and equipment
- Washrooms as separate bookable resources, attached or shared
- Supervisor day planner (timeline) with move, swap and live status
- Late, missed and no-show handling with re-proposal
- Therapist absence and room or equipment breakdown handling
- VIP and emergency insertion with a cascade preview and one-click revert
- Overrun handling with delay proposals
- Plan change flow with impact preview
- Course sequencing and gap rules
- Next-day roster publish, CHANGED markers, printable rosters
- Patients to inform list
- Schedule integrity check and master-data change checks
- Utilisation and actual-duration reports
- Randomised stress test of the scheduler

**Not in Phase 3**

- Learned duration or no-show prediction (data is collected for it; the model comes later and stays advisory)
- Automatic optimisation across many days (global solvers)
- Messages to patients (Phase 8), stock reservation (Phase 6), IPD bed linkage
- New roles

## 3. Permissions added

| Role | Permissions added |
| --- | --- |
| SUPERVISOR | planner:use, schedule:move, schedule:cascade, schedule:revert, resource:manage\_availability, roster:publish, roster:print, session:mark\_missed, report:utilisation |
| DOCTOR | plan:change (with impact preview), plan:set\_gap\_override, alert:course\_order |
| RECEPTION | inform:view, inform:record |
| THERAPIST | roster:view\_own (read-only next-day list on the room tablet) |
| ADMIN | resource:edit\_master, integrity:run, report:utilisation, setting:edit |

## 4. Resources and availability

### 4.1 Availability calendars

- Each therapist, room, washroom and equipment item has an availability calendar: weekly shift pattern, breaks, planned leave, maintenance windows, and one-off unavailable periods with a reason.
- The scheduler may only place a segment inside an available period. Unavailable periods are stored as reservations of type BLOCK, so the same exclusion constraint protects them.
- Marking a resource unavailable from a time forward immediately lists the sessions it affects (section 5.3).
- Therapist maximum sessions per shift is a soft warning, limit set in settings \[KLE to decide\].

### 4.2 Washrooms as separate resources

Phase 2 used a fixed buffer. Phase 3 replaces it with real segments. Each therapy room records whether its washroom is attached (is\_attached\_to\_room) or points to a shared washroom pool.

| Segment | Resource held | When |
| --- | --- | --- |
| THERAPY | Room, therapist, equipment, patient | Start to planned end |
| WASHROOM | Attached: the room itself. Shared: one washroom from the pool | After therapy, for the washroom minutes in settings |
| CLEANING | Room (and the washroom if the setting says shared washrooms need cleaning) | After the patient leaves, for the cleaning minutes |
| BUFFER | Room | After cleaning, for the buffer minutes |

With a shared washroom the room is free for the next patient as soon as the therapy ends plus transfer minutes. This removes the wasted 10 to 15 minutes per slot that a locked room would cost. A session may only be saved if all its segments can be reserved together, in one transaction.

### 4.3 Planned time versus real time

Reservations are plans. Real taps (Start, End, Washroom, Cleaning) are stored as events. If a real phase runs past its plan, the system does not stretch the reservation, because it could collide with the next booking. It shows the overrun on the board and opens a delay proposal (section 5.7) for the supervisor to approve.

## 5. Daily changes

All changes use the same pattern: **detect, list affected sessions, propose with an explanation, supervisor confirms, apply as one change set**. Nothing moves silently.

### 5.1 Rules shared by every change

- **Frozen sessions.** Sessions in ARRIVED, IN\_PROCEDURE, WASHROOM, CLEANING or HOLD are never moved automatically. Sessions starting within the freeze window (assumed 60 minutes) are moved only if the supervisor asks.
- **Minimum disturbance.** The planner prefers the smallest set of moved patients, then the smallest total delay, then the fewest day changes.
- **Same constraints.** Every proposed move passes all six hard constraints plus gaps and sequence.
- **Stability.** A session keeps its therapist and room where possible (setting prefer\_same\_therapist, default on).
- **Change sets.** Every change is stored as a change\_set with each old and new value. It can be reverted by the supervisor until any affected session has started. A revert is itself logged.
- **Patients to inform.** Any change to a session whose schedule the patient already knows creates a task (section 8).
- **Explanations.** Every proposal states why in plain words, for example: Moved to 10:30 because Room 2 is free then and Therapist B is the only qualified female therapist.

### 5.2 Late, missed and no-show

| Event | What the scheduler does | Who decides |
| --- | --- | --- |
| Patient late | Amber after the grace period (assumed 15 minutes). At 30 minutes it offers the next gap in the same room and a new day. The slot is never released automatically | Supervisor taps Release or Hold |
| Patient does not come | Supervisor marks MISSED with a reason. Later sessions are re-proposed using the course gap rules. Reception gets a call task | Supervisor; the doctor is alerted if the maximum gap in the course order is now exceeded |
| Course order affected | Doctor sees Course order affected with the old and new dates and chooses: continue, change plan, or stop course | Doctor |
| Early stop | Remaining sessions are CANCELLED with a reason and every resource is freed at once | Doctor or supervisor |

### 5.3 Therapist absence and room or equipment breakdown

1. The supervisor marks the resource unavailable with a time range (or open-ended) and a reason.
2. The system lists every session in that range that has not started.
3. For each session it proposes, in order: (a) same time with another therapist or room who passes all constraints; (b) the nearest later time the same day; (c) the nearest slot on another day.
4. The supervisor accepts per session or presses Apply suggested for all. One change set is created.
5. If no option exists, the session is listed as Needs decision with the blocking constraint named.

### 5.4 VIP or emergency insertion

1. The supervisor presses Insert, selects the patient and procedure, and the earliest acceptable time.
2. The system shows up to three options ranked by cost. Each option lists which sessions move and by how many minutes, and how many patients are affected.
3. Cost = (patients affected × 100) + (total delay minutes × 1) + (days moved × 500). The weights are settings marked assumed.
4. A single shift is capped (assumed 120 minutes); beyond that the session moves to another day or to Needs decision.
5. Accepting applies one change set, marks each moved session CHANGED and creates Patients to inform tasks. Revert is available.

### 5.5 Plan change by the doctor

1. The doctor edits the plan and chooses a reason chip.
2. An impact preview lists sessions to add, remove or move, and the effect on the course gaps.
3. The doctor confirms. The scheduler re-proposes only the changed sessions, the supervisor is alerted, and the patient is added to Patients to inform.
4. The log keeps who changed what, when, why, and the old and new values.

### 5.6 Course sequence and gaps

- Each plan item has a sequence number, a minimum gap and an optional maximum gap in days. Defaults come from the Procedure Master; the doctor may override with a reason (plan:set\_gap\_override).
- A procedure that must follow another (for example a preparatory step before a main one) is stored as a dependency row supplied by KLE. No dependency means no constraint. The scheduler never places a dependent session before its predecessor completes.
- Repeating a procedure too soon stays a soft warning for the doctor and a hard check in the scheduler when the gap is set.

### 5.7 Overruns and delay proposals

- Washroom or cleaning running past plan, or a therapy running past its planned end plus 15 minutes (setting), turns the tile amber on the board.
- The system proposes shifting the next sessions on the same resources by the overrun. The supervisor approves, re-times, or leaves them. Approval creates a change set and CHANGED markers.
- A delay of more than 30 minutes \[KLE to decide\] adds a Patients to inform task for the affected patients.

## 6. Supervisor day planner

The main working screen on the supervisor tablet and desktop.

- Timeline: rooms as rows, time as columns, one block per segment. Colours follow session state; symbols and text repeat every colour.
- Side lists: Needs scheduling, Needs decision, Attention needed (section 9), Patients to inform status.
- Actions: tap a block for details; Move shows only options that pass all constraints; Swap exchanges two sessions after rechecking both; Hold, Release, Mark missed.
- Live updates within about 2 seconds, with the Phase 0 reconnecting bar. Two supervisors editing at once: the later save is refused with This slot was just taken and the planner reloads.
- Views: Day (default), Week by course, Therapist workload, Resource availability.
- Large touch targets on the tablet; no drag is required (Move opens a list), although drag works on desktop.

## 7. Next-day roster

- At the publish time (assumed 17:00) the supervisor presses Publish, or the system publishes automatically if a setting says so. Publishing locks a snapshot and produces: the board list, the supervisor roster, each therapist's list on the room tablet, a per-room list and a printable PDF.
- After publishing, any change to tomorrow is marked CHANGED, shown to the affected therapists and added to Patients to inform where a patient is affected.
- The roster PDFs are printed automatically at the downtime print times in settings (assumed 07:30 and 13:00) so a server failure never leaves the floor blind.
- The supervisor must resolve Needs decision items or accept them as unscheduled before publishing, and the screen says how many remain.

## 8. Patients to inform

- Created by: any change to a known session, a MISSED session, clinic closed, delay over the threshold, and a published-roster change.
- Each task holds: patient, full phone number (visible to reception only), old and new time, reason in plain words, language, status (To call, Called, Not reachable, Informed, Visit planned), caller, time.
- Reception works the list in priority of earliest affected time. A task that stays To call for more than 60 minutes (setting) turns red and shows on the supervisor planner.
- When Phase 8 adds messaging, these same tasks gain a message channel. Nothing is redesigned.

## 9. Integrity and master-data changes

- **Nightly integrity check** (and on demand by ADMIN): verifies no overlapping reservations, no session outside its resource availability, no session whose therapist lacks the current qualification, no session for a retired procedure, no orphaned reservations. Results go to an Attention needed list and the event log. It never repairs anything on its own.
- **Master data change guard.** Changing a qualification, room type, procedure window or availability triggers a recheck of all future sessions. Sessions that now break a rule are flagged Attention needed and are not moved without the supervisor.
- **Fail closed.** A procedure or room missing its duration, window or type cannot be scheduled and is listed with the missing item.

## 10. Planner algorithm (for the coding agent)

1. Inputs: plan items, patient attributes, resource calendars, existing reservations, settings.
2. For each session in sequence order, walk forward day by day inside the procedure's allowed window on the grid (assumed 15 minutes).
3. For each candidate start, test in this order and stop at the first failure so the failure can be explained: room type, qualified therapist and gender rule, equipment, all segments free, patient free, gaps and sequence.
4. Among candidates on the first feasible day, pick the earliest start; break ties by keeping the same therapist and room as the earlier sitting, then the therapist with the fewest sessions that day, then the lowest resource ID. This makes the output deterministic.
5. For changes, run the same search for the affected sessions only, treat frozen sessions as fixed, and compute the cost in 5.4 for each option.
6. Reserve all segments of a session in one transaction. Lock resources in ascending ID order to avoid deadlocks. On an exclusion violation, retry the search once with fresh data, then report This slot was just taken.
7. Targets: auto-proposal of a 10-session course in under 3 seconds and a cascade preview in under 2 seconds with 20 rooms, 20 therapists and 300 sessions in the week.

## 11. Reports and data capture

- Room and therapist utilisation per day and week: planned, actual, idle, overrun.
- Planned versus actual duration per procedure, from session events. This is stored for a later advisory duration model. Until that model is approved by KLE, standard durations are always used.
- Missed, late and rescheduled counts, and how many changes each reason caused.
- Patients to inform: time to first call, outcomes.
- Screens and CSV/PDF export. No patient names in exports unless the viewer has clinical access.

## 12. Manual walkthrough (see it working)

Run in DEMO mode. A seed command creates 30 patients with courses over the coming week.

1. Supervisor: open the Day planner and read the timeline. Open one block and see why it was placed there.
2. Mark a therapist absent for tomorrow morning. See the affected sessions and the suggested replacements. Apply one, then Revert it.
3. Mark a room unavailable. Watch its sessions re-propose; create one Needs decision by blocking every alternative.
4. Switch a room to a shared washroom pool and see room blocks shorten on the timeline.
5. Mark a patient MISSED. See later sessions re-proposed and the Course order affected alert on the doctor's screen.
6. Press Insert for an emergency. Compare the three options and accept the cheapest. Check CHANGED markers and Patients to inform tasks.
7. Revert the insertion. Everything returns to the earlier state.
8. On the room tablet, run a therapy past its plan. See the amber tile and the delay proposal. Approve it.
9. Doctor: change a plan, read the impact preview, confirm.
10. Two browsers: try to move two sessions into the same slot. One is refused.
11. Publish the next-day roster, then change one session. See CHANGED on the therapist's tablet.
12. Reception: work the Patients to inform list and record outcomes.
13. Admin: change a therapist's qualification and watch affected sessions appear in Attention needed. Run the integrity check.
14. Open the utilisation report.

## 13. Acceptance tests (Phase 3 is done only when all pass)

**Constraints and concurrency**

- [ ] Randomised stress test: 1,000 simulated days with random absences, breakdowns, late patients, no-shows and insertions ends with zero overlapping reservations and zero hard-constraint violations.
- [ ] 20 parallel moves into one slot: exactly one succeeds.
- [ ] No session is ever placed outside a resource's availability.
- [ ] A shared washroom is never double-booked; an attached washroom blocks its room.
- [ ] Frozen sessions are never moved by an automatic proposal.
- [ ] Lock ordering test: 50 parallel change sets produce no deadlock that reaches a user.

**Changes**

- [ ] Every proposal includes a plain-language explanation.
- [ ] Cascade options show patients affected, delay minutes and cost, and the cheapest is listed first.
- [ ] A shift above the cap is not offered.
- [ ] A revert restores every session exactly, and is blocked once an affected session has started.
- [ ] A missed session re-proposes later sessions within the gap rules and alerts the doctor if the maximum gap is broken.
- [ ] A dependent session is never scheduled before its predecessor.
- [ ] No option exists: the session is listed as Needs decision and names the blocking constraint.
- [ ] Plan change impact preview matches what the scheduler later does.

**Roster and informing**

- [ ] A change after publishing is marked CHANGED and reaches the therapist's tablet within 2 seconds.
- [ ] The roster PDF prints automatically at the configured times.
- [ ] Every change to a known session creates exactly one Patients to inform task per patient.
- [ ] Only reception sees the full phone number on that list.

**Integrity**

- [ ] Removing a therapist's qualification flags their future sessions and moves none.
- [ ] The integrity check detects a deliberately injected overlap (owner role) and repairs nothing.
- [ ] A procedure without duration cannot be scheduled and is listed.

**Performance**

- [ ] Auto-proposal of a 10-session course under 3 seconds; cascade preview under 2 seconds, at the stated size.

## 14. Work packages

Two milestones. Stop and run the matching walkthrough steps after each.

| Package | Content |
| --- | --- |
| **Milestone 3A: Resources and changes** |  |
| WP3.1 | Availability calendars, BLOCK reservations, master-data change guard |
| WP3.2 | Segments and washroom resources, attached or shared |
| WP3.3 | Change-set engine: apply, revert, explanations, frozen rules |
| WP3.4 | Late, missed, early stop, sequence and gap rules, doctor course-order alert |
| WP3.5 | Absence and breakdown handling |
| WP3.6 | Insert with cascade preview and cost ranking |
| **Milestone 3B: Screens and operations** |  |
| WP3.7 | Supervisor Day planner and side lists |
| WP3.8 | Overrun detection and delay proposals |
| WP3.9 | Plan change flow with impact preview |
| WP3.10 | Roster publish, CHANGED markers, therapist next-day list, PDFs and auto-print |
| WP3.11 | Patients to inform list |
| WP3.12 | Integrity check, reports, duration capture |
| WP3.13 | Stress test harness and demo week seed |

## 15. Rules for the AI coding agent (added to earlier rules)

- Never weaken or bypass an exclusion constraint to make a feature work. If a feature collides with one, stop and ask.
- Build the stress test harness first and run it after every scheduler change.
- Every automatic move must be a proposal that a person confirms, except the Phase 2 first-time auto-proposal of a new course.
- No hidden randomness. Same input, same output.
- Do not invent clinical gaps, windows, dependencies or durations. Use settings and demo data.
- Never write or send a patient message. Create a Patients to inform task.

## 16. What you must still provide

| Item | For |
| --- | --- |
| Room and washroom layout (attached or shared) and travel time between them | Section 4.2 |
| Therapist shifts, breaks, leave rules and per-shift session limit | Section 4.1 |
| Procedure order and gap rules signed by KLE's doctors | Section 5.6 |
| Freeze window, grace period, cascade cap and cost weights | Section 5 |
| Delay threshold for informing patients, and publish time | Sections 5.7 and 7 |
| Whether the supervisor must inspect each room before it becomes ready | Phase 2 floor flow |
| One real week of KLE's schedule (anonymised) to test against | Stress and walkthrough data |

## 17. Handoff to Phase 4

Phase 4 receives a scheduler that survives real days, with change sets, a planner screen, rosters and an integrity check. Phase 4 adds clinical depth (Ayurvedic examination, vega and Basti entries, shuddhi grade, adverse event review, baseline outcome scores) on top without changing these tables.
