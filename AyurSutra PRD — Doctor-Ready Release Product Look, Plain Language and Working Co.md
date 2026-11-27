# AyurSutra PRD — Doctor-Ready Release: Product Look, Plain Language and Working Core

A quality release that sits between the phases · Version 1.0 · 23 Nov 2026 · Applies to everything already built and to every later phase

## 1. Why this release exists

The current build shows the engineering scaffolding instead of a hospital product. From the screenshots:

- Work-package badges (WP0.4 Active, WP0.7 Multilingual, WP0.1–WP0.10 ACTIVE, Verified, Ready) and specification codes (P0-AUTH-1, P0-PRINT-1, P0-LANG-2) are printed on screen.
- A yellow DEMO MODE strip and a row of quick demo logins sit at the top of every page.
- A Section 11 Role Switcher lists seven roles, including ACCOUNTANT and RESEARCHER. The agreed design has five roles.
- Port cards (4100, 5439, 8100, 5179), Zero-PII and Zero CDN tags, an Advanced Telemetry line, font names, a session token ID and a device ID are visible to every user.
- The page background is white while the cards are dark, so the screen looks unfinished.
- Connected and All Synced badges appear to be fixed text, not live status.

A doctor does not need any of that. A doctor needs a clean screen that shows the next patient, the next action and the result, in words a clinician uses. This release fixes the look, the language and the working core, and sets the standard every later phase must meet.

**Assumptions**

- Same five roles: Administrator, Reception Desk, Doctor, Panchakarma Supervisor, Therapist. Senior Doctor and PG Scholar are job titles on a Doctor account, not separate roles.
- Real patient data and clinical content still come only from KLE. Sample records can be shown, but they must always be recognisable as sample (section 7).
- Everything an engineer needs still exists, but only on one administrator-only page, System status.
- This release does not replace Phases 1 to 5. It decides how they look, which parts are shown, and in what order they are finished.

## 2. Principles

1. Show only what this person needs for this job, right now.
2. Use hospital words, never engineering words.
3. One theme, filling the whole screen.
4. Every visible button works. A feature that is not ready is not shown, and no Coming soon tiles.
5. Every number and status on screen comes from the database. Nothing is typed in as fixed text.
6. A mistake is easy to undo or clearly confirmed. A failure says what happened and what to do next.
7. Developer information lives on System status and nowhere else.

## 3. Never show to a user

The following must not appear on any page except the administrator's System status:

| Remove or replace | Why |
| --- | --- |
| Work package names, Phase names, specification IDs (WP0.x, P0-xxx, Section 11) | Meaningless to clinicians |
| Verified, Ready, Active engineering badges | Looks like a test report |
| Port numbers, database or service names, version numbers | Developer detail |
| Zero-PII, Zero CDN, Argon2id, Noto Sans and similar tags | Developer detail |
| Session token ID, device ID, lockout rules text | Security detail, and confusing |
| Demonstration panels for languages or fallbacks, Advanced Telemetry | Not a hospital function |
| Quick demo logins and role switcher on the login page | Sign-in must look like a real hospital system |
| ACCOUNTANT and RESEARCHER roles | Not in scope; remove from the seed data and the interface |
| Footer text such as All systems operational | Fixed text that is not true or false on its own |

An automated test (section 10) scans every non-administrator page for these patterns and fails the build if one appears.

## 4. Plain-language copy

| Now | Use |
| --- | --- |
| Hospital Authentication Terminal | Sign in |
| USER ID | Staff ID |
| PIN or password (Argon2id min 6 chars) | PIN or password |
| Sign In to Terminal | Sign in |
| Not logged in (Guest) | Nothing (the login page needs no label) |
| Role names ADMIN, SUPERVISOR | Administrator, Panchakarma Supervisor |
| Connected, All Synced | Shown only when something is wrong: a slim bar reading Reconnecting… or 3 changes waiting to sync |
| System Diagnostics | Administrator → System status |
| Error: HTTP 401 | Your session has ended. Please sign in again. |
| Account locked | Too many wrong tries. Try again in 10 minutes, or ask the administrator. |

Rules: sentences under 15 words, no abbreviations a patient would not know, every message says what to do next, every screen is translated into all four languages (a missing string shows English, never blank).

The hospital name and logo are settings (hospital\_name, hospital\_logo). They default to AyurSutra until the project owner enters KLE's official name and supplies the logo file. The system never invents an official name.

## 5. Visual design standard

### 5.1 One theme that fills the screen

- Colours come from design tokens (CSS variables). No page colour is typed into a component.
- html, body and the app root all take the page colour and a minimum height of the full window, so there is never a white gap, white overscroll or white area behind short pages.
- Two themes: **Dark** (default) and **Light**. A user switches theme from the user menu and the choice is remembered. Both must pass the checks below. The therapist tablet uses a high-contrast variant.

Starting colours (adjust only if contrast stays at or above the stated ratios):

| Token | Dark | Light |
| --- | --- | --- |
| Page | #0E1A17 | #F4F1EA |
| Card | #14251F | #FFFFFF |
| Raised (menus, dialogs) | #1B3128 | #FFFFFF with shadow |
| Border | #29443A | #DDD6C8 |
| Text | #EAF2EE | #1D2B26 |
| Muted text | #A9BDB4 | #55655E |
| Main action button | #E3A82B with dark text | #1F6B4F with white text |
| Success, Warning, Danger, Information | #3FB67F, #F2B33D, #F26D6D, #5BB5E6 | #1E7A52, #A66A00, #B3261E, #1A6FA3 |

Contrast: normal text at least 4.5 to 1, therapist screens at least 7 to 1. Status never relies on colour alone; every status has a word and an icon.

### 5.2 Layout and type

- Fonts: the bundled Noto fonts only. Body 16 px on desk, 18 px on tablet, 22 px on therapist screens.
- Spacing on an 8 px grid. Cards have one radius and one border style across the product.
- Content width is capped on large monitors and centred; cards never stretch edge to edge on 1920 px screens.
- Buttons: 44 px high on desk, 56 px on tablet, 72 px or more on therapist screens. One main action per screen, in the main action colour.
- Icons: one set (Lucide), always with a text label on main actions.
- Motion: short fades only. No animated counters or decorative effects.
- Tables: sticky header, row height 44 px, zebra off, live rows highlight softly for 2 seconds when they change.

### 5.3 Screens that must exist in every state

Every list and screen has: a loading view, an empty view in friendly words (for example No patients waiting right now), an error view with a Try again button, and a success confirmation.

## 6. Navigation and home screens

### 6.1 Sign-in screen

Hospital logo and name, Staff ID, PIN or password, language choice, Sign in. Nothing else. A wrong PIN says Staff ID or PIN is not correct. A locked account says how long to wait. Sign-in succeeds into the person's own home screen.

### 6.2 Top bar (after sign-in)

Logo and hospital name; patient search where the role may search; language; theme; user menu showing the person's name and job title (for example Dr. Anita Desai, Senior Doctor) with Sign out. Nothing from section 3 appears here. A slim bar appears below it only when the connection drops or changes are waiting to sync.

### 6.3 Side navigation and home by role

| Role | Navigation (only items that work) | Home screen shows |
| --- | --- | --- |
| Reception Desk | Queue, New patient, Find patient | Today's date; counts Waiting and Seen; big New patient and Check in buttons; the live queue |
| Doctor | My patients, To sign (senior doctors and PGs), Find patient | The next patient card with Call next; the list of waiting patients; items waiting for signature |
| Panchakarma Supervisor | Today's schedule, Needs scheduling, Floor board | Today's sessions by room, patients waiting, items needing a decision |
| Therapist | None (one screen) | The current patient in large type and the Start, End, Need help buttons |
| Administrator | Users, Devices, Settings, Activity log, System status | Pending account requests, devices needing attention, last backup result |

A module appears in navigation only when it is switched on and has passed its checks (section 9).

## 7. Sample data without looking like a demo

- The yellow banner and quick logins are removed. The login page is the same as production.
- The invented records stay marked. Every sample patient shows a small neutral Sample tag next to the name, and a slip printed for a sample patient carries the word SAMPLE. This prevents a sample record from being mistaken for a real person and it can never be hidden.
- Presenter menu: the administrator can switch on Presenter mode in Settings. It adds Switch user to the user menu so a presenter can move between the five roles without typing PINs. It is off by default, off in production and never appears on the sign-in page.
- Sample data: about 30 patients with Kannada, Hindi, Marathi and English names, a few already waiting in the queue, a sample course scheduled across the week, and sample therapists and rooms. Names and details are invented.
- Reset showing data is on System status, administrator only, with a confirmation that names what will be erased.
- Real patient data and the sample data never mix. PRODUCTION still refuses to start while sample records are active.

## 8. Functions that must work properly

This release does not redefine the flows. It sets the priority and the quality bar for the parts a doctor will judge. Each function follows its detailed rules in the Phase 0, 1, 2 and 3 documents, with the cuts below.

| Priority | Function | Must be able to |
| --- | --- | --- |
| 1 | Sign-in and sessions | Sign in with Staff ID and PIN; clear messages for wrong PIN, lockout and ended session; automatic sign-out after idle time with a 15-second warning; Sign out always works |
| 1 | Language | Switch the whole interface, not a demonstration panel; remembered per user; no text cut off in Kannada, Hindi or Marathi on any screen |
| 1 | Administrator essentials | Create a user with name, role and title; reset a PIN; disable a user; set an end date; register and disable a device; edit hospital name and logo; view the activity log |
| 1 | Reception | Find a patient by name, phone or number with spelling tolerance; register a new patient with the required fields and a duplicate warning; record the general consent; check in; print the slip; see the live queue |
| 2 | Doctor | See the waiting list; Call next; enter vitals; record allergy status; write complaints, diagnosis and a prescription; add a treatment plan; sign; print the prescription |
| 2 | Supervisor | See Needs scheduling; get a proposed course; accept or change a day; see the live floor board |
| 2 | Therapist | See the patient; Start; End; Need help; Adverse event |
| 3 | Everything else (AI panels, reports, rule screens, stock) | Stay hidden until built and checked. Not shown, not teased |

The three priorities set the order of work. Priority 1 must be finished before any later priority is shown.

## 9. Switching modules on safely

- Each module has an on or off switch per environment. Off means no menu item, no route and no tile.
- A module can be switched on only when its checklist is green: all its screens load, every button works, no developer text, all four languages, and its acceptance tests pass.
- The administrator sees the modules and their state on System status, with a plain note of what blocks a module that is off.

## 10. Quality gates (automated, run on every change)

- **Developer-text scan:** renders every page for each role and fails on patterns such as WP followed by digits, P0- codes, the word Phase, Demo, port numbers, Zero-, Argon, token ID and device ID. The scan skips System status only.
- **No dead buttons:** a crawler signs in as each role, clicks every visible button and link, and fails on any error page, console error, blank screen or no response.
- **No white gaps:** screenshot comparison at 1366×768, 1920×1080 and a 1280×800 tablet in both themes confirms the page colour fills the window, including on short pages and when scrolled.
- **Translation completeness:** every key exists in all four languages or is listed. A pixel check finds clipped or overlapping text in Kannada, Hindi and Marathi.
- **Contrast check:** automated colour contrast on every theme and size class.
- **Truthful status:** tests stop the server, then the connection, and confirm the bars appear, then recover and disappear. No status text may be hard-coded.
- **Real data only:** a test fails if a page shows a count or status that does not match the database.
- **Speed:** first screen after sign-in under 2 seconds on the hospital LAN; screen changes under 300 ms.

## 11. Work packages

Ship each package as soon as its gates pass. Do not show an unfinished one.

| Package | Content | Done when |
| --- | --- | --- |
| R1 | Design tokens, two themes, full-window background, layout, type and button sizes, empty, loading and error views | No white gap in any screenshot; contrast gate passes |
| R2 | Clean sign-in, top bar, user menu, role homes, side navigation, plain-language copy, removal of everything in section 3, removal of the two extra roles | Developer-text scan passes; five roles only |
| R3 | Administrator essentials and System status page (services, last backup, clock, devices, sync backlog, module switches, reset showing data) | Every admin task works without a database tool |
| R4 | Presenter mode and sample data with Sample tags and SAMPLE slip text | Switch user works only when Presenter mode is on |
| R5 | Reception flow (Phase 1 essentials) | Register, check in, slip and queue work end to end |
| R6 | Doctor flow (Phase 2 essentials: queue to signed prescription) | Doctor completes a consultation and prints |
| R7 | Supervisor scheduling and live board, therapist tablet | Proposed course accepted; Start and End appear on the board |
| R8 | Quality gates in the build, screenshots of every role and flow | All gates green |

## 12. Acceptance tests

**Look and language**

- [ ] On every page, in both themes, the page colour fills the window with no white area at any tested size.
- [ ] No page except System status contains any text from section 3.
- [ ] The sign-in page has no role switcher, no demo strip, no device ID and no technical text.
- [ ] Only the five roles exist anywhere in the interface or the seed data.
- [ ] Every screen is fully translated in all four languages, with no clipped text.
- [ ] Dark and light themes both pass the contrast check; the therapist screens pass 7 to 1.

**Working**

- [ ] Every button and link visible to each role works; the crawler finds no dead end.
- [ ] Wrong PIN, lockout, idle sign-out and ended session each show the plain-language message.
- [ ] The connection bar appears when the server is stopped and disappears when it returns. Nothing claims Connected while offline.
- [ ] Administrator can create, disable and set an end date for a user, and register a device, without a database tool.
- [ ] A person with the Doctor role cannot open an administrator page, and the reverse.
- [ ] A module that is switched off has no menu item and its address shows Not available.

**Sample data**

- [ ] Every sample patient shows a Sample tag; every slip for one prints SAMPLE.
- [ ] Switch user appears only with Presenter mode on and never on the sign-in page.
- [ ] PRODUCTION refuses to start with sample records active.

## 13. Rules for the AI coding agent

- Do not put work-package names, specification IDs, phase names, ports, version numbers or status badges on any screen outside System status.
- Do not add roles, modules or screens that are not in the documents. If something seems missing, ask.
- Never hard-code a status, count or connection state. Read it from the server.
- Use design tokens for every colour and size. No colours typed into components.
- Write every user-facing string as a translation key with four languages. Short sentences. Say what to do next.
- Do not call a package finished until the section 10 gates pass and screenshots of every role's home and every finished flow, in both themes at the three sizes, have been attached for the project owner to check.
- Do not add Coming soon, placeholder or lorem text anywhere a user can see.
- Finish packages in order and stop after each for review.

## 14. Decisions needed from the project owner

1. Default theme: Dark (assumed) or Light.
2. Hospital official name and logo file.
3. Job titles to show on staff accounts (for example Senior Doctor, PG Scholar, Intern).
4. Which of R5 to R7 should be visible to the doctor on the first showing. Only finished and checked flows should be switched on.
5. Whether to keep Presenter mode available during the showing.

## 15. Later list (not in this release)

Stock and oils, outcome scores and follow-up, bookings and messages, AI panels, reports and rule screens return in their own phases and must follow the standard in this document.
