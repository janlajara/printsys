# Daily Time Records: high-level requirements

Legacy extraction reviewed on 2026-12-21; Printsys requirements updated on the same
date to reflect the agreed mockups. Reference application:
[BJLPP Employee Daily Time Records](https://bjlprintingpress.com/utils/dtr/).

Implementation sequencing is documented in the
[phased implementation plan](timekeeping-implementation-phases.md).

## Purpose and evidence

Add an attendance processing module to Printsys that converts biometric clock
exports into employee daily time records and period summaries. The reference
workflow supports manual corrections, out-of-office classifications, printing,
and saving/reopening attendance workspaces.

The sign-in page was inspected in the browser. Functional behavior below was
inferred from the publicly served page and JavaScript; authenticated screens,
actual employee records, and live configuration were not accessed. This is a
requirements extraction, not an implementation or verified end-to-end test.

Public sources:

- [Page and settings forms](https://bjlprintingpress.com/utils/dtr/)
- [Imports, corrections, summaries, workspace files](https://bjlprintingpress.com/utils/dtr/js/main.js)
- [Attendance and schedule models and calculations](https://bjlprintingpress.com/utils/dtr/js/bom.js)
- [Employee and schedule persistence](https://bjlprintingpress.com/utils/dtr/js/graph.js)
- [Status codes and constants](https://bjlprintingpress.com/utils/dtr/js/data.js)
- [Sign-in and configuration loading](https://bjlprintingpress.com/utils/dtr/js/auth.js)

## Legacy reference workflow

1. Sign in and load employee and shift configuration.
2. Select an ISO calendar week (Monday–Sunday) or an inclusive custom date range.
3. Import a biometric device text export, or reopen a saved `.dtr` workspace.
4. Review each employee's punches and calculated daily attendance.
5. Correct punches, assign shift exceptions, and classify non-working hours.
6. Recalculate summaries, save the workspace, and print the reports.

## Agreed Printsys workflow

1. Configure User timekeeping participation, biometric mappings, dated assignments,
   editable shifts and import formats in Settings/Imports.
2. Upload a file, select a format and inclusive date filter, then Preview.
3. Inspect expandable Import preview groups, choose existing reports to update and
   optionally select New with an explicit start/end range to create Draft v1.
4. Import valid events with preserved evidence. Stay on Import result, then use
   Attendance reports to review affected drafts. A mixed batch may affect several
   reports; selected published reports automatically get a new draft version.
5. Review Per Employee or Per Day, filter Requires review, expand daily rows and
   correct punches/out-of-office entries inline using reusable modals.
6. Publish after issue checks; later Reopen or selected new imports create a new
   draft while preserving all Published versions. Preview/print the selected version.

The [translation plan](dtr-printsys-plan.md) is the detailed page/component contract;
the [model proposal](timekeeping-data-models.md) specifies persistence and invariants.
Mockups illustrate behavior, not production calculation correctness.

## Current functional requirements

| ID | Capability | Agreed requirement |
| --- | --- | --- |
| DTR-01 | Access | Use Printsys accounts/roles for view, import, correction, configuration, Publish/Reopen and removal permissions. Separate login access from timekeeping participation. |
| DTR-02 | Employees | Existing User is the employee master. Add an existing User to timekeeping, configure exact source-aware identifiers and dated shift assignments. Row modal changes Active/Inactive; Show inactive reveals hidden participants. No employee Delete; retain history. |
| DTR-03 | Shifts | One editable shift with weekday groups, work/paid/unpaid periods, overnight offsets and IN/OUT rules. Dedicated detail page, Save/Discard, effective dates and audit history. Snapshot schedules/assignments with reports; no shift versions. Archive referenced shifts, Delete unused shifts with confirmation. |
| DTR-04 | Periods | List multiple reports with week/custom inclusive ranges. Require explicit dates for new reports selected at import; reject invalid, non-covering or overlapping ranges. Support originating workday allocation and overnight boundary evidence. |
| DTR-05 | Import formats | Editable declarative TXT/CSV/TSV configurations for identity, timestamps, timezone and direction; these initial file types are confirmed, with no Excel/fixed-width parser required. Test parsing extracts only; full validation happens in upload Preview. No format versions or Archive. Save settings snapshot per batch; confirmed Delete preserves historical batches. |
| DTR-06 | Import preview/commit | File upload, format and date filter; one report-grouped accordion with selection and nested Row/Employee/Local timestamp/Event/Validation. Preserve every original row; flag invalid/unknown/outside/duplicate data, acknowledge skips, prevent duplicate credit. |
| DTR-07 | Report impacts | Selected draft updates in place; selected published report gets next draft automatically; existing active draft is reused. Unchecked reports remain unchanged. Optional New creates Draft v1 with explicit range; otherwise retain Logs only. Duplicate-only import creates no version. Persist selections/results and commit atomically/idempotently. |
| DTR-08 | Calculation | Pair chronological IN/OUT intervals with dated rules, multiple spans and overnight allocation; include scheduled days with no punches. Compute exact expected/work/leave/unaccounted/late and agreed other attendance quantities. Phase 3 is calculation engine/validation only, no page. |
| DTR-09 | Corrections | Correct inside Attendance report daily accordions. One punch table preserves original/effective differences; pencil update, X exclude/restore, Add missing punch, chronological sorting. Reusable modals, reasons for punch corrections, author/time/reversals, recalculation and concurrency checks. No separate daily/correction screen or source-evidence column. |
| DTR-10 | Out-of-office | Separate list below punches. Full classifications with start/end and automatically calculated read-only duration; support half-day/mixed leave and work–leave–work. Add/edit/delete through shared modal; deletion confirms without asking for a reason. Preserve audit; validate overlap/double credit. |
| DTR-11 | Attendance report UI | Per Employee/Per Day dropdown and Requires review filter. Nested aligned Work/Leaves/Late/Unaccounted tables; combined Leaves hours, lateness minutes, dash for zeros. No Expected/Review columns. Warning-icon badge lists each issue on its own tooltip line; rest-day rows with no hours do not expand. |
| DTR-12 | Timeline/history | Expanded daily content uses one thin shared status timeline, punches, out-of-office and scoped change history. Worked green-500, Paid break green-300, blue leaves, yellow late, darker gray Unaccounted than unpaid break. No warning icon in late bar; late legend minutes. History restricted to employee/work date/selected version with actor/timestamp. |
| DTR-13 | Publication | Draft vN/Published vN selector with (Current) marker. Publish freezes inputs, schedules/assignments, calculations and totals after checks; Reopen with reason creates next draft. Old Published versions are read-only/reproducible. No separate draft pill, format/shift version controls, or Finalized terminology. |
| DTR-14 | Removal | Delete only never-published draft reports; Discard draft for reopened reports restores latest Published. Confirm both and preserve imported/correction evidence. No report Archive, no published-version deletion. |
| DTR-15 | Print | Printer icon beside Publish/Reopen; full selected report/version in either grouping with all employees/dates, company/range/version, dash zeros and no editing controls or hardcoded sample totals. |
| DTR-16 | Shared layout | Menu Imports/Attendance reports/Settings; tabs within Imports and Settings. Consistent top-right detail actions, bottom-left destructive actions, content-sized buttons, reusable accordion/modal/timeline/history/empty states, date formatting and right-aligned numeric cells. Breadcrumb links only for real parent pages; no Back buttons. |

## Out-of-office classifications

Use full labels in Printsys rather than requiring staff to learn abbreviations.
The legacy mapping below documents the reference app and is used only if legacy
data import is implemented.

| Printsys label | Reference summary grouping | Legacy import code |
| --- | --- | --- |
| Holiday | Holiday hours | HD |
| Rest day | No work/rest day | RD |
| No work | No work/rest day | NW |
| Suspension | Suspension hours | SP |
| Vacation leave | Leave hours | VL |
| Sick leave | Leave hours | SL |
| Service incentive leave | Included with leave in the displayed summary; also used separately in overtime calculations | SIL |

Store each classification with a stable descriptive internal identifier, such as
`vacation_leave`, and a full display label. Display labels are not calculation
keys; wording changes must not change historical classification identity. No
abbreviated codes are required in the new user interface or current data entry.
These classifications do not establish pay eligibility or premium rates.

## Legacy behavior and remaining policy decisions

- **Period baseline:** summaries compare against the employee's weekly required
  hours even when a custom date range is selected. Define expected hours for
  partial weeks and multiweek periods before implementing this calculation.
- **Overtime:** the reference uses work hours plus service incentive leave hours above the weekly
  baseline; otherwise it falls back to hours worked on rest days. Confirm how
  these categories should interact and whether approval is required.
- **Absences:** the displayed absence figure subtracts regular work hours from
  the weekly baseline. Unaccounted absences also subtract classified
  out-of-office hours. These formulas can produce negative figures; define
  intended limits and the meaning of each total.
- **Missing punches:** a manually marked missing punch currently incurs
  `3 × 5 = ₱15` per marked IN or OUT. An unpaired punch produces zero interval
  duration and does not automatically receive that penalty. Confirm the policy
  before adopting any missing-punch indicator. The current scope does not add
  monetary deduction/rate calculations.
- **Rounding and breaks:** rules replace times within configured windows;
  paid breaks can add credit and unpaid breaks can deduct time. The code also
  exempts a first clock-in during a paid break from rounding. Actual live shift
  values were not available, and commented example schedules are not evidence
  of current policy.
- **Employees with no punches:** reports are generated from identifiers present
  in the imported file, so employees absent for the entire period can be omitted.
  Printsys includes scheduled participating employees even without punches; validate
  expected coverage against dated participation and assignments.
- **Input quality:** the reference assumes punch order and skips some invalid
  rows. Printsys should report import errors, unknown employees, unmatched
  punches, and invalid chronology so corrections are reviewable.
- **Configuration screens:** employee name/default-shift editing is implemented.
  Employee creation/deletion controls are hidden, and the Shifts tab has no
  implemented editor in the inspected code. Shift administration in Printsys
  would therefore be a deliberate addition to the available UI.
- **Historical results:** `.dtr` files store dates and attendance data but do not
  snapshot shift rules. Reopening recomputes with current configuration. Printsys
  instead preserves Published report versions with exact inputs, configuration
  snapshots and calculation provenance.

## Printsys integration decisions

- Add Timekeeping with Imports, Attendance reports, Settings using existing roles,
  authentication and reactive UI patterns; no extra Phase 0/3/6 application pages.
- Store User mappings, schedules, imports, raw punches, corrections, classifications
  and report versions in PostgreSQL. Excel and local `.dtr` files are not ongoing
  storage dependencies.
- Keep immutable evidence, revision-specific included inputs, computed outputs and
  editable configuration separate. A live format/shift edit, unchecked import or
  draft correction cannot silently change a Published result.
- Use exact duration units, stable employee/category identities, calculation
  provenance, protected history and transactional/concurrency safeguards.
- Historical `.dtr` reports stay as legacy records; start new reports in Printsys.
  No historical migration or `.dtr` compatibility is required. Set up employee
  mappings and shifts manually against existing Users; no workbook importer or
  Excel/Graph configuration dependency is required.

## Future plans: payroll integration and leave management

Timekeeping outputs will be used by a future payroll module. Preserve distinct
work, overtime, rest-day, holiday, leave, and absence categories, along with the
employee, work dates, units, calculation rules, and correction history behind
each result. Published report versions must remain reproducible. Classification
of time does not itself establish payable hours, rates, or deductions.

A future leave management feature will let staff submit leave requests and
HR/management approve or deny them. Current scope remains manual dated
out-of-office entries. Record their author and history, and retain individual
leave classifications so a future approved-request integration can be added
without changing historical attendance. A manual leave entry is not evidence
of an approved leave request.

Payroll models, integrations/exports, salary computation, and leave request,
approval/denial, entitlement, balance, and accrual workflows are outside the
current scope. No future module tables or placeholder foreign keys are proposed.
See the [data-model proposal](timekeeping-data-models.md) for current models and
the boundary for these future integrations.

## Scope boundary and open questions

The inspected code does not establish payroll computation, salary rates,
statutory deductions, holiday premiums, night differential pay, leave balances,
leave requests/approval, employee self-service clocking, live device connections,
or payroll-system export. Payroll integration and leave management are confirmed
future plans; their implementation remains outside the current timekeeping scope.

Before implementation, confirm the calculation policies above, obtain representative
device exports and expected reports, validate manual employee/shift setup,
and define who may view, edit, review, and publish/reopen attendance. Report
publication/versioning is already agreed; exact permissions and publication
blockers still require confirmation.
