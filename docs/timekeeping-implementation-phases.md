# Timekeeping implementation phases

Updated 2026-12-21 against the agreed mockup workflows. Implementation on branch
`timekeeping`; Phase 1 UI review is accepted and Phase 2 is implemented for review.
Phases 3–6 have not started. Read with the
[requirements](dtr-requirements.md), [UI/translation plan](dtr-printsys-plan.md),
and [proposed models](timekeeping-data-models.md).

## Scope and sequencing

Follow the [develop UI convention alignment](timekeeping-ui-conventions.md): reuse
existing headers, forms, tables, modals, cards and toasts; extend shared components
for nested accordions, segmented timelines and multiline issue indicators under
the accepted [shared component contracts](reactive-components.md#shared-expandable-tables-interval-timelines-and-issue-indicators).
These are planned production components, not already implemented templates.

Deliver User-based timekeeping settings, editable schedules/formats with snapshots,
configurable imports, calculations, inline report corrections, timed manual
out-of-office entries, and Draft/Published attendance report versions.
Payroll integration and leave request/approval/denial, balances and accruals remain
future plans; there are no payroll APIs/exports, salary/rate/deduction models or
future-module placeholders in this release.

Review each increment against independently checked examples. Phases describe
implementation dependencies, not application menu pages. Navigation is Imports,
Attendance reports, Settings. Settings contains Employees/Shift schedules; Imports
contains Upload logs/Import formats. The report shell begins in Phase 2 for import
impact integration; complete calculations/corrections/publication arrive in Phases
3–5. No separate daily calculation/attendance/correction screens are built.

## Shared component delivery checkpoints

| Shared component | Build and initial use | Subsequent integration | Acceptance evidence |
| --- | --- | --- | --- |
| `accordion_table.html` | Phase 1: extend the shared table/region pattern and use it for shift day groups | Phase 2: report-grouped import selection; Phase 4: nested Per Employee/Per Day report rows | Keyboard expansion, nested ID/column alignment, independent checkbox/actions, retained expansion/selection through sorting, paging and refresh |
| `interval_timeline.html` | Phase 3: validate engine interval contract only; Phase 4: build shared renderer | Both report groupings and Phase 5 version/print integration where appropriate | Zero/overnight/mixed segments, agreed colors, readable legend, late minutes, accessible status/duration descriptions and both themes |
| `issue_indicator.html` | Phase 3: validate issue data contract only; Phase 4: build warning/disclosure component | Report rows, Requires review and Phase 5 publication checks consume the same issues | Each message on its own line, wrapping/escaping, keyboard/touch access, unclipped disclosure, no hover-only essential information |

Component implementation includes reusable context contracts, scoped styles and
behavior, and meaningful interaction coverage. Do not build a second modal,
pagination or dropdown framework. Phase 6 checks the components across the complete
workflow. Payroll and leave-management scope is unchanged.

## Phase 0 — Agree rules, examples, and user flows

**Outcome:** agreed scope, rules, examples and permissions. This is a planning
checklist, not an Agree the attendance rules application page.

- [x] Inspect the provided `001_GLog.txt` layout: 3,290 valid five-column TSV rows,
  minute-resolution timestamps and leading-zero IDs. See the
  [sample validation](timekeeping-device-sample-validation.md).
- [x] Confirm device semantics: punches contain timestamps only, without IN/OUT.
  Preserve raw undirected events; effective directions belong to processing inputs.
- [x] Infer baseline directions by chronological IN/OUT alternation within each
  employee's resolved scheduled work date, after duplicate-candidate review.
  Require correction of uncertain sequences; do not invent missing events or
  treat an even count alone as proof of valid pairing.
- [x] Treat same-minute repeated rows as separate swipes, retain all evidence and
  require review/confirmation or reasoned exclusion before pairing. Do not silently
  collapse swipes or conflate them with duplicate imports.
- [ ] Validate source/User mappings, cross-file repeat-import matching and
  independently checked daily/period results.
- [x] Use the effective assigned/default shift per work date; support explicit
  dated overrides with recalculation and retained original assignment/history.
  Do not guess a shift from punch times. User participation/login separation and
  inactive historical attendance remain as agreed in the reviewed UI.
- [ ] Integrate remaining access rules from the separate roles/permissions task.
- [x] Match biometric IDs within a stable device/source namespace. Replacement
  devices get separate namespaces; preserve old mappings/history and leading zeros.
  No special same-device ID-reassignment workflow is needed initially.
- [x] Agree scheduled paid/unpaid break treatment, including leave overlapping
  breaks and explicit correction for work during unpaid breaks. See the
  [agreed break rules](dtr-printsys-plan.md#breaks--agreed).
- [x] Use actual minutes for lateness with an optional grace period per shift.
- [x] Use threshold-based grace: no lateness within grace; once exceeded,
  count full lateness from scheduled start without subtracting grace. See the
  [lateness decision](dtr-printsys-plan.md#lateness--actual-minutes-and-threshold-grace-agreed).
- [x] Credit work from actual punch time even when arrival is within grace;
  grace waives lateness only and does not credit missed work time.
- [x] Preserve seconds in calculations and aggregate exact durations; round only
  displayed totals, using up to two decimal places for minutes/hours as needed.
  Keep configured shift adjustments distinct from display-only rounding.
- [x] Use exact punch times by default with optional adjustment rules per shift;
  preserve original device times and snapshot the applicable rules.
- [x] Calculate lateness after manual corrections and before automatic shift
  adjustments; apply the grace threshold to the corrected, unrounded punch time.
- [x] Reject conflicting automatic rules for the same punch type that could apply
  to one punch and produce different times; block shift Save and identify the
  conflicting rules instead of silently selecting one.
- [ ] Validate adjustment-rule boundary examples without changing this precedence.
- [x] Sum the applicable scheduled hours for each date in the report, using dated
  shift assignments and participation; include scheduled no-punch dates and apply
  paid/unpaid break rules. Use the same rule for partial and multiweek ranges.
- [x] Calculate overtime daily from work exceeding that date's scheduled hours;
  shorter days do not offset another day's overtime. Overtime remains a subset of
  worked time, not a second quantity to add to total Work.
- [x] Record scheduled rest-day work separately as a breakdown of Work; exclude
  those hours from overtime and do not add the breakdown to Work again.
- [x] Count scheduled time covered by neither credited work nor a valid timed
  out-of-office entry as unaccounted; extra work outside the schedule does not
  offset the gap. Compute scheduled interval coverage, not net period subtraction.
- [x] Credit only valid IN/OUT intervals; flag unmatched punches without inventing
  times, keep affected totals provisional rather than confirmed absence, and block
  Publish until corrected or explicitly excluded with a reason. Preserve valid
  intervals and apply no automatic monetary penalty.
- [x] Include late time in Unaccounted; Late describes the same missed time and
  is not added again. Within-grace missed work still counts as Unaccounted despite
  zero Late. Timeline spans appear once, yellow for late and gray for other gaps.
- [x] Assign overnight attendance to the scheduled shift's start date, including
  its after-midnight punches, breaks and leave. A report ending that date still
  needs next-day clock-out evidence; preserve actual timestamps/day offsets.
- [x] Filter imports by inclusive originating work dates and match report impacts
  by those dates. Include available next-day punches for selected overnight shifts,
  retain actual timestamps, and flag uncertain allocations for review.
- [ ] Validate ambiguous/out-of-schedule boundary events against representative
  schedules/files; do not guess allocations or invent absent next-day evidence.
- [x] Use the reviewed timed classifications and partial/mixed-day scenarios.
  Block out-of-office Save when credited coverage overlaps worked time or another
  entry; show conflicts, require an explicit correction, and do not trim or pick
  a winning entry automatically. Apply the agreed break policy to credited spans.
- [ ] Validate half-day/mixed leave, work–leave–work and combined timeline examples
  against independently checked expected results.
- [x] Allow Publish with confirmed unaccounted hours; unresolved missing punches
  still block publication. Do not require verified gaps to be recategorized.
- [x] Restrict Publish, Reopen and explicit schedule refresh to active superusers
  initially, enforcing checks server-side. Broader roles/permissions are owned by
  a separate task; do not build the proposed HR/management/operator split now.
- [ ] Validate publication checks against unresolved punch/assignment/coverage
  issues, preserving the agreed allowance for confirmed unaccounted hours.
  Coordinate remaining operation permissions with the separate task.
- [x] Retain published schedule/assignment snapshots by default on reopen,
  including import-created drafts. Explicit authorized refresh requires a reason
  and preview of changed dates/totals; apply and audit it in the draft only.
  Earlier published versions remain unchanged.
- [x] Record the reviewed page/breadcrumb/shared-component contract in the
  translation plan, including expandable imports, inline corrections and versions.
- [ ] Validate the implementation against that contract during phase acceptance.
- [x] Keep historical `.dtr` reports as legacy records and start new reports in
  Printsys. No `.dtr` import/export, workspace reopening or historical migration.
- [x] Configure employee mappings, assignments and shifts manually against existing
  Users. No workbook import, Excel migration or Graph configuration dependency.
- [x] Support configurable delimited TXT, CSV and TSV exports initially; no Excel
  or fixed-width parser is required for the confirmed biometric devices.
- [x] Use Asia/Manila by default, configurable per import format; interpret local
  device/schedule times, store event instants in UTC and preserve source timezone.
- [x] Apply no automatic evidence deletion initially; retain original files/rows,
  punches, corrections, history and published snapshots after draft/format removal.
  Define a separate retention policy later; no purge workflow in this release.
- [x] Capture the supplied regular shift fixture: Monday–Thursday 07:00–18:00,
  Friday 07:00–16:00, paid breaks 09:00–09:15 and 15:00–15:15, unpaid lunch
  12:00–13:00, Saturday/Sunday rest. Expected 10/8 daily and 48 weekly hours.
- [x] Confirm employees punch OUT/IN for both paid breaks and lunch. A normal
  complete day has eight punches; retain paid-break credit without double-counting
  and exclude unpaid lunch. Never fabricate events to reach the expected count.
- [x] Include late returns from paid breaks and lunch in Late, using scheduled
  break ends and corrected pre-adjustment IN times. Include the same missed time
  once in Unaccounted; current grace is zero. Keep shift-start/break-return detail.
- [x] Set regular-shift grace to 0 minutes/0 seconds, matching the current no-grace
  policy; retain optional threshold grace as a configurable feature.
- [x] Configure an explicit regular-shift early IN adjustment to 07:00; preserve
  the original early punch and keep lateness based on corrected pre-adjustment time.
- [x] Apply the regular-shift start-of-shift IN rule from 05:00 through 07:00
  inclusive, adjusting work-credit start to 07:00. Preserve source values and
  scope it to shift-start IN; it does not adjust times outside that window or
  internal break returns. Include exact-second boundary fixtures.
- [x] Use an explicit regular-shift end-of-shift OUT rule to adjust late exits
  back to 18:00 Monday–Thursday or 16:00 Friday, preserving original timestamps
  and excluding the adjusted-away trailing time from work/overtime credit.
- [x] Define the final OUT adjustment window as scheduled end through end plus
  2 hours inclusive: 18:00–20:00 Monday–Thursday, 16:00–18:00 Friday. Store a
  relative duration (7,200 seconds), not one fixed cutoff for all weekdays.
- [x] Require review before confirming work/overtime for a final OUT beyond the
  two-hour adjustment window. Preserve actual timestamps, flag affected results
  provisional and resolve the issue explicitly before publication; do not auto-trim
  or auto-confirm trailing time. Test weekday-specific and exact-second boundaries.
- [x] Allow an explicit per-punch exception to the late OUT adjustment for verified
  extra work, with a reason and actor/time/history. Recalculate work/daily overtime
  in the draft without altering the shared rule or published versions.
- [x] Approve reference case TK-REG-001: employee `000000017`, 16 September 2025,
  Regular shift; 10 expected hours, 9 h 59 min Work including paid breaks, 1 min
  Late and the same 1 min Unaccounted, no overtime. User confirmed the assignment
  and totals. Preserve [exact reference data](timekeeping-reference-cases.json).
- [ ] Confirm additional employee/date assignments and expected cases for repeated
  swipes, missing punches, Friday exits and overnight work. One approved fixture
  does not establish full-file correctness or a passed production-engine test.
- [ ] Validate exact format presets, local-to-UTC and overnight boundaries against
  representative files and independently checked results.
- [x] Record payroll/leave management as future plans only.

**Checkpoint:** review rules, model boundaries, sample outcomes and current scope
before development; unsettled formulas remain explicit decisions.

## Phase 1 — User participation and editable schedules

**Status:** implemented for review; see the [delivery and verification notes](timekeeping-phase1.md).
The user accepted the Phase 1 UI review. Separate access-control integration remains
pending. Migrations are applied only to the isolated review database and disposable
test databases; the main application database is unchanged.

**Depends on:** Phase 0 identity, schedule and access decisions.

**Outcome:** administrators can configure timekeeping without a second Employee
master or configuration version UI.

Deliver:

- Timekeeping navigation and settings tabs, shared detail headers/breadcrumbs,
  buttons, existing reusable modal, numeric/date cells and empty-state patterns.
- Build the shared `accordion_table.html` foundation on the existing data-table and
  reactive-region patterns; support stable row IDs, native expansion controls,
  nested detail rows, column alignment and independent actions/selection.
- User participation/effective dates, source-aware biometric identities, dated
  ShiftAssignment and participation audit. Address forced staff status safely.
- Employees Add existing User, row modal, Active/Inactive status and Show inactive.
  Login access remains separately managed; no employee deletion.
- Shift list with multiple representative schedules, Add, Show archived, dedicated
  status column, middle-aligned rows; row opens dedicated detail page. Use full
  left two-thirds of content width above 1000px, full width below, matching the
  employee settings layout and shared gutters.
- One editable Shift with weekday groups, work/paid/unpaid periods, overnight
  offsets and IN/OUT adjustment rules. Nested day expansion; CRUD modals with
  same-row icons. Save/Discard and unsaved badge at top right. Reject conflicting
  same-punch-type automatic adjustments in editor and server-side validation.
- Effective-date/before-after ShiftChange history; no ShiftVersion or version picker.
  Referenced shifts Archive, unused shifts Delete, bottom-left confirmation.
  Historical references remain; archived schedules are read-only.

**Checkpoint:** configure regular, mid and night schedules; validate ambiguous
identity, overlapping defaults/days/times and invalid coverage. Stage/edit/discard
nested configuration. Verify inactivity leaves login/history independent and
archiving retains existing assignments. Demonstrate timestamped schedule history,
two-thirds-width shift list, keyboard expansion and focus/column alignment in day details.

## Phase 2 — Formats, preserved imports and report impact selection

**Status:** implemented for review; see [delivery notes](timekeeping-phase2.md).
Validation: 198 Django tests passed across core/inventory/timekeeping, including
42 timekeeping checks and real PostgreSQL import concurrency cases. All nine
JavaScript suites and migration consistency checks passed. Browser validation
covered mixed impacts, new-report date errors and refresh retention.

**Depends on:** Phase 1 configuration/identity and Phase 0 import policies.

**Outcome:** operators parse different exports, review grouped impacts, and explicitly
choose report updates while retaining all evidence.

Deliver:

- One editable ImportProfile, list/detail/Add, top Save/Discard/unsaved indicator
  and bottom-left Delete confirmation. No format versioning or Archive.
- Declarative mappings/patterns/timezone/direction settings and legacy delimited
  presets. Test parsing is extraction only: Row/Source/Employee/Local timestamp/Event.
  No matching, duplicates, Validation/Report columns, or attendance calculations here.
- Native upload form, format selection, inclusive start/end work-date filter and
  Preview, including after-midnight evidence for selected originating work dates.
  Full preview validation matches Users, detects duplicates/invalid/outside rows.
- Reuse the Phase 1 shared accordion for Import preview, grouped by
  report/uncovered/unmatched, with
  Select/Report/New punches/Result. Expand to Row/Employee/Local timestamp/Event/
  Validation. No separate parsed preview table or View report button.
- Existing updates default checked, New create-draft unchecked. Selecting New opens
  compact required dates below the punch table; inline validation for missing,
  reversed, non-covering or overlapping ranges. Stable Report column and New label.
- Valid/duplicate/unresolved pills and Import in one footer row, bottom-right action;
  explicit skip acknowledgment when unresolved rows are retained without processing.
- Immutable AttendanceImport format snapshot, file, every ImportRow, canonical Punch
  and persisted ImportReportImpact selection/outcome. Detect repeats against original
  event values even after updates/exclusions; no duplicate credit. Preserve separate
  same-minute physical swipes and require conservative review before pairing;
  source/employee/minute alone is not a unique physical-event key.
- Minimal report/revision/input-membership foundation to support draft creation and
  selected imports. Draft updates keep vN; selected published updates create next
  draft automatically; active drafts are reused. Unchecked reports stay unchanged.
  Uncovered Logs only retains evidence without creating a report.
- Atomic/idempotent commit with report-state concurrency checks. Remain on import
  page with Import result; reports are available through Attendance reports.

**Checkpoint:** two layouts yield equivalent normalized events. Demonstrate mixed
file coverage of draft, published and uncovered dates, each checkbox combination,
custom new ranges, checkbox/expansion independence, selection retention through
refresh, duplicate-only/no-version behavior, errors/skip acknowledgment,
and retry/concurrent state changes. Delete/edit a format and prove old batch
snapshots survive. This phase does not claim final attendance totals are ready.

## Phase 3 — Calculation engine and validation only

**Depends on:** Phases 1–2 and agreed attendance policies.

**Outcome:** reproducible revision-specific inputs produce tested quantities and
intervals. There is no daily calculation application page or navigation entry.

Deliver:

- Scheduled employee/workdays including no-punch days; dated assignments and report
  schedule/rule snapshots, kept separate from live editable configurations.
- Chronological explicit/inferred pairing, multiple intervals, overnight boundaries,
  deterministic break/rounding rules, source/correction/rule provenance.
- Exact-unit expected/work/paid-break/leave/unaccounted/late quantities and agreed
  overtime/rest-day/absence indicators. Keep classified categories distinct in storage.
- Timed out-of-office duration computation with unpaid-break/overlap policy, mixed
  work/leave spans and exclusive timeline segments. No duplicate credited absence.
- Validate presentation-neutral timeline inputs (range/timezone, ordered exclusive
  segments, status identities and durations) and issue-list inputs against the
  shared contracts. Phase 3 delivers data and tests, not UI components or pages.
- Test lateness from manually corrected effective punches before automatic shift
  adjustments; rounding may change work credit but cannot hide actual lateness.
- AttendanceIssue generation for repeated/duplicate punches, missing IN/OUT and
  invalid chronology. Separate publication-blocking issues from unaccounted time.
- Calculation implementation identifier, input fingerprint and revision-specific
  results/intervals. Do not infer financial deduction authority from missing punches.

**Checkpoint:** automated engine tests against independent examples for partial/
multiweek periods, no punches, overnight, rest-day work, paid/unpaid breaks, half-day
and mixed leave, work–leave–work, lateness and unaccounted time. Validate additive
segments and output breakdowns; rest-day work is excluded from overtime. Inspect fixtures/results
or report integration; do not build an extra calculation screen for this review.

## Phase 4 — Inline attendance review and corrections

**Depends on:** Phase 3 engine; uses the report shell established in Phase 2.

**Outcome:** corrections happen inside expanded rows on Attendance report.

Deliver:

- Extend/reuse the Phase 1 aligned accordion tables for nested Per Employee/Per Day
  views and Requires review
  filtering. Yellow issue icon beside employee name; each issue on its own tooltip
  line with accessible disclosure. Build shared `issue_indicator.html` for this
  behavior, including focus/Escape and touch disclosure; no verbose Needs review marker.
- Employee/date rows with Work/Leaves/Late/Unaccounted, dash for zeros, no Expected
  or Review/action navigation column. Combined leave hours only. Hide date headers;
  align indentation and numeric columns through expanded contents. Non-working
  rest-day rows without hours are not expandable; scheduled missing days are.
- Implement shared `interval_timeline.html` using the tested engine input contract;
  one thin horizontal timeline with genuine statuses/durations; green-500 Worked,
  green-300 Paid break, blue leave, yellow Late, darker gray Unaccounted than unpaid
  break. Late legend in minutes and no warning icon in its bar.
- Expanded timeline, one Attendance punches table, separate Out-of-office list and
  scoped history. No duplicated all-logs/time-status tables, separate daily page,
  eye detail modal or edit-attendance page.
- Pencil update, X exclude/restore and Add punch via shared modal; Save/Exclude
  submit labels, reason/actor/time, retained original values and chronological sort.
- Per-punch late OUT adjustment exception in the existing update modal: require
  a reason, show the normal adjustment and verified effective timestamp, preserve
  rule/exception provenance and recalculate draft work/daily overtime only.
- Out-of-office Add/edit/delete via same modal; start/end and computed read-only
  hours on the same row. Save/Delete labels; deletion confirms without a reason.
- Explicit work-date shift override in the existing report review/modal flow,
  retaining original assignment and before/after schedule snapshots. Recalculate
  affected and neighboring overnight dates; do not alter unrelated dates or
  published versions.
- Revision-specific correction/reversal audit, concurrent edit checking, recalculation
  of affected/neighboring days. History restricted to employee/date/version and
  using the existing timestamped audit-event timeline pattern.

**Checkpoint:** correct missing/duplicate punches, restore exclusion, add a punch
between existing ones, update/delete timed leave. Show all mixed timeline colors,
work–leave–work and partial-day leave. Confirm scoped history and both report views
stay consistent. Verify multiline issue wrapping/escaping and keyboard/touch
disclosure without clipping; validate midnight/zero/mixed timeline inputs in both
themes and nested focus after refresh. Manual leave entries do not submit requests
or imply approval.

## Phase 5 — Publish, reopen, history and printing

**Depends on:** Phase 4 review/corrections and Phase 2 impact semantics.

**Outcome:** complete versioned reporting with immutable Published results.

Deliver:

- Multiple-period report list and report detail with Work/Leave/Lates minutes/
  Unaccounted summary cards. Compact header view dropdown, no View label.
- Top-right version dropdown (Draft vN / Published vN, (Current) marker), Publish or
  Reopen period, then printer icon. No separate draft pill/return-current button.
- Enforce initial active-superuser access for Publish, Reopen and schedule refresh
  on both UI visibility and server endpoints; do not introduce custom roles while
  the separate roles/permissions task defines them.
- Publish confirmation and issue checks; atomically freeze employee display data,
  dated assignments, complete schedule/rules, inputs, calculations and totals.
- Manual Reopen with reason and automatic import-created next draft; at most one
  active draft. Preserve all published versions read-only and keep version numbers
  monotonic even after discard. Import cannot mutate historical versions.
- Draft schedule refresh action using the shared modal: retain published snapshots
  by default; require authorization and a reason, preview changed dates/totals,
  apply explicitly, retain before/after snapshot references and recalculate the
  draft only. No automatic refresh or alteration of historical published versions.
- Bottom-left Delete only for never-published draft, Discard draft for reopened
  report, confirmation modal. Preserve imports/corrections; latest Published becomes
  current after discard. No attendance-report Archive or published deletion.
- Printer preview for all employees and dates, current grouping and selected version,
  company/range/version, dash zeros, no edit controls or hardcoded leave example.

**Checkpoint:** publish, alter live configuration, reimport with selected/unchecked
impacts, and verify published reproduction and unchanged unselected inputs. Reopen,
correct, publish next version, switch old/new versions and print both. Test explicit reasoned schedule refresh and its impact preview, discard
and never-published deletion; evidence and earlier snapshots survive. Confirm stable identities, exact
units, category detail and provenance for future payroll without implementing it.

## Phase 6 — Pilot and release validation checklist

**Depends on:** complete Phase 5 workflow. No Pilot review application page.

- [ ] Reconcile regular/overnight/rest-day/partial-period results against independent
  examples and legacy output, documenting intentional fixes instead of copying bugs.
- [ ] Exercise mixed import coverage, explicit new dates, duplicate/skip behavior,
  inactive employees, schedule snapshots/effective history and format deletion.
- [ ] Correct mixed worked/paid/unpaid/late/leave/unaccounted examples in both views;
  check numeric alignment, zero dashes, tooltip lines and scoped history.
- [ ] Verify roles, concurrency, publication/reopen/import races, draft deletion/
  discard, immutable historical reports and full print preview.
- [ ] Validate all three accepted shared components against their app-wide
  contracts in settings, imports and both report views, including expansion state,
  issue disclosure and mixed/overnight timeline accessibility.
- [ ] Review every breadcrumb, shared header/modal/button/empty-state/history pattern,
  keyboard/focus behavior, tooltip accessibility, narrow screens and both themes.
- [ ] Check representative file sizes, query costs, timezone boundaries, evidence
  retention/backup/recovery and existing User/inventory behavior.
- [ ] Validate manually entered User/biometric mappings and dated shift schedules.
  Workbook import and historical `.dtr` report migration are excluded.
- [ ] Complete operator guide and release readiness review. Production deployment is
  a separate action and is not implied by completing planning or mockups.

**Checkpoint:** end-to-end upload → selected draft impacts → inline corrections →
publication → historical printout; resolve discrepancies before release.

Review this plan before starting development. Phases 0–6 do not authorize payroll
or leave-management implementation and do not create additional product pages.
