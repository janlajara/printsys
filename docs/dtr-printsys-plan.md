# Translating DTR into Printsys

Planning proposal updated 2026-12-21 to reflect the reviewed mockups. No application
implementation is included. Read with the [requirements](dtr-requirements.md),
[proposed models](timekeeping-data-models.md), and
[implementation phases](timekeeping-implementation-phases.md).

## Legacy workbook mapping

The public [Microsoft Graph adapter](https://bjlprintingpress.com/utils/dtr/js/graph.js)
reads five workbook tables. This describes fields consumed by the reference app,
not a verified inventory of every column in the live workbook.

| Workbook table | Consumed information | Printsys destination |
| --- | --- | --- |
| Users | Biometric identifier, full name, semicolon-separated eligible shifts; first shift is default | Existing User, BiometricIdentity, dated ShiftAssignment |
| Shifts | Internal name, display label, expected weekly hours, shift key | Editable Shift |
| ShiftSchedules | Parent shift, schedule name, weekdays, expected daily hours, night/rest flags | ShiftSchedule |
| ShiftSchedTime | Parent schedule, start/end, paid and working flags | SchedulePeriod with work/paid/unpaid category and overnight offsets |
| ShiftSchedRules | Parent schedule, IN/OUT operation, window start/end, replacement time | TimeAdjustmentRule |

Excel row indices are storage metadata, not employee fields. Out-of-office codes
and legacy penalty constants come from JavaScript, not the workbook. Punches come
from device uploads; corrections and classifications were saved in `.dtr` files.
Historical `.dtr` reports remain legacy records and will not be migrated; start new
reports in Printsys. Do not build `.dtr` import/export compatibility or a workbook
configuration importer. Configure employee biometric mappings and shifts manually
against existing Users; the workbook mapping above is reference material only.

## Product navigation and shared UI contract

The [UI convention alignment](timekeeping-ui-conventions.md) maps this design to
the merged develop components and the three accepted shared extensions. Their
canonical contracts are in the [app-wide design conventions](reactive-components.md#shared-expandable-tables-interval-timelines-and-issue-indicators). Use its
current theme, gutters, settings widths, record breadcrumbs, audit presentation
and feedback conventions when the older mockup-specific wording below differs.

Timekeeping menu order is **Imports → Attendance reports → Settings**. Settings
has Employees and Shift schedules tabs. Imports has Upload logs and Import formats.
There are no separate daily calculation, daily attendance, correction, Agree the
attendance rules, or Pilot review pages. Phases 0 and 6 are document checklists;
Phase 3 is an engine and validation phase. Phase numbers are planning structure,
not required application navigation.

| Page | Breadcrumb | Primary action and details |
| --- | --- | --- |
| Employees | Timekeeping / Settings / Employees | Title Timekeeping settings; Add and Show inactive; row opens employee modal |
| Shift list | Timekeeping / Settings / Shift schedules | Same settings title/tabs; Add and Show archived; multiple sample schedules |
| Shift detail | Timekeeping / Settings / Shift schedules / name | Dedicated page; Save top right, Discard changes and shared unsaved indicator |
| Upload logs | Timekeeping / Imports / Upload logs | Upload form and Preview; expandable Import preview with Import in footer |
| Format list | Timekeeping / Imports / Import formats | Add; row opens dedicated format detail |
| Format detail | Timekeeping / Imports / Import formats / name or New import format | Save top right, Discard changes, shared unsaved indicator; Test parsing |
| Report list | Timekeeping / Attendance reports | Multiple periods and their totals/state; row opens report |
| Report detail | Timekeeping / Attendance reports / Attendance report | Date-range subtitle; version selector, Publish or Reopen period, printer icon top right |

Only parent breadcrumb items that lead to actual pages are links. Timekeeping,
Settings, and Imports are plain text containers; current page is plain text with
current-page semantics. Shift schedules, Import formats, and Attendance reports
are links when ancestors of their detail pages. No standalone Back buttons.

Use reusable detail headers, accordion tables, accessible modals, icon actions,
timeline, tooltip, date formatting, numeric cells, history and empty-state patterns.
Buttons share height, font, radius and padding; widths fit content. Compact icon
buttons are square and labeled accessibly. Keep top actions together on wrap.
Display dates as day/short month/year and local timestamps consistently; native
date inputs and raw format examples retain their native/source representation.
Numeric table columns align right with tabular figures; rows align vertically in
the middle. All lists have useful empty states, including formats and shifts.

Shift and attendance change histories use the existing collapsible timestamped
audit-event timeline pattern with actor/change and relevant reason/effective date. History is available
on demand, not an additional always-visible narrative section. Avoid redundant
headings, instructions, sample-cohort labels and trailing empty space.

## Employees and schedules

Use User as the only employee master. Employees Add selects an existing app User;
configure source-aware biometric identity, shift and effective date in a reusable
modal. Preserve leading zeros and reject ambiguous source/identifier matches.
Do not create users silently from imports or approximate employee names.

Timekeeping Active/Inactive is separate from login access, which remains managed
in user administration. Status is editable in the employee modal; Show inactive is
a list filter, not a second disable action. Preserve historical attendance and
assignments on inactivity; there is no employee Delete. Address forced staff
status in current `User.save()` without removing existing authorized access.

The Shift schedules and Employees tables use the left two-thirds of available
content width above 1000px and full width below, within the shared page gutters.
Shift list shows days, time span, weekly hours, effective date and a dedicated
Active/Archived status column. Row click opens a dedicated detail page. Within it,
weekday groups expand to periods and punch-adjustment rules; support add/edit/delete
for days, time periods and rules with same-row icon actions and reusable modals.
Support overnight offsets and work, paid break, unpaid break periods. Validate
chronology, overlapping days/times, and required weekday/time coverage before Save.

Keep one editable schedule. Save retains effective dates and before/after change
history; each report freezes assignments and complete schedule/rule settings.
No ShiftVersion model, schedule version dropdown, or config revision counter.
Referenced shifts use Archive; unreferenced shifts use Delete. Both sit bottom left
and require confirmation. Archived configurations remain inspectable/read-only and
historical assignments remain valid; Show archived reveals them in the list.

## Configurable formats

Initial scope is declarative delimited TXT, CSV and TSV formats, confirmed to
match the biometric devices' exports. Excel/XLSX and fixed-width parsers are not
required for the first release. Validate exact presets against representative
files; do not infer delimiter/column semantics from extensions alone. Never
execute operator-supplied parser code.

Configure name, source namespace, delimiter/encoding/header handling, identifier
column, combined or split date/time columns and patterns, timezone, direction
column and IN/OUT value mapping. Minimum processing data is exact employee identity
plus timestamp; permit direction inference only with an explicit configured policy.

Format detail Test parsing displays **Row / Source / Employee / Local timestamp /
Event**. Employee means extracted identifier at this stage. Parsing errors may be
reported, but do not perform User matching, duplicate detection, report assignment,
or attendance calculations. No Validation or Report columns in this test table.

Maintain one editable format; no format version selectors/counters/history.
Save a complete settings snapshot on every committed batch. Bottom-left Delete
uses a confirmation modal and can remove a used format without losing batch
provenance. No format Archive is needed. Saving/deleting formats never changes
previous imports.

## Upload, preview, and selected report updates

1. Upload file, select format, set inclusive start/end work-date filter, then Preview.
   Parse and resolve employee/schedule context before filtering by originating work
   date. Include available after-midnight punches belonging to selected work dates;
   preserve actual timestamps and all raw evidence. Flag uncertain allocations for
   review instead of silently excluding them by punch calendar date.
2. Parse, match Users, normalize timestamps/events, identify invalid/unknown rows
   and duplicates. Original corrected/excluded punches still count for duplicate
   detection. Retain errors and duplicate evidence; do not silently credit repeats.
3. Show one **Import preview** accordion table with Select, Report, New punches,
   Result. No separate parsed preview table or View report buttons. Group by affected
   report; unmatched rows have their own group. Expand to **Row / Employee / Local
   timestamp / Event / Validation**. Duplicate-only groups remain inspectable but
   cannot trigger an update/version.
4. Existing report checkboxes default selected. Uncovered groups show **New**, with
   create-draft checkbox initially clear. Selecting it expands the group. Below
   its punch table, show compact Start date/End date fields; keep New visible and
   Report column width stable. Dates are required, ordered, cover listed log dates,
   and must not overlap an existing report or another selected new range. Show
   inline errors next to these fields and disable Import until resolved.
5. Show concise results such as Update Draft v1, Create Draft v2, New Draft v1,
   No update, Logs only. Keep valid/duplicates/unresolved pills and Import on the
   same footer row, Import bottom right. No timezone label in the footer. Unresolved
   rows require resolution or explicit skip acknowledgment before valid rows commit.
6. Import preserves file, every row, format snapshot, filter, actor/time, processing
   outcomes and selected report impacts. It stays on the import page showing Import
   result; review reports through Attendance reports. Do not add a separate post-import
   corrections page or automatic single-report redirect for a multi-report batch.

| Imported data touches | Selected action | Result |
| --- | --- | --- |
| Existing draft | Update checked | Add valid new punches to that draft; same vN |
| Published report with no active draft | Update checked | Preserve Published vN and automatically create Draft vN+1 with import provenance |
| Published report with active draft | Update checked | Update that draft; do not create another version |
| Any existing report | Update unchecked | Preserve that report/version and its inputs unchanged |
| Uncovered dates | New checked and valid custom range | Create Draft v1 for chosen range, including available valid evidence |
| Uncovered dates | New unchecked | Retain imported evidence only; no report created |
| Duplicate-only rows | No update | Retain duplicate provenance; no additional time or new draft |

One file may touch all these cases. Store accepted canonical punches separately
from each report revision's included inputs. Unchecked reports cannot change just
because global evidence grows. A later explicit import/reopen may incorporate
available evidence; render published versions from their own snapshots. Re-preview
or fail safely when report state changes between Preview and Import; commit
selected impacts atomically and idempotently.

## Attendance reports and corrections

List multiple reporting periods, with totals and Draft/Published status. Detail
contains Work hours, combined classified leave, total lates in minutes and
unaccounted hours cards. Expected remains calculation data, not a displayed column.

A table-header dropdown contains **Per Employee / Per Day** without a View label.
Beside it, Requires review filters entries needing review/correction. Per Employee
expands employee totals into work dates; Per Day expands dates into employees.
Totals and daily tables have Work, Leaves, Late, Unaccounted duration columns,
aligned with one another. Leaves shows hours only. Zero hours/minutes display a
dash. Hide the work-date header; indent work dates and align all expanded content
with that indentation, with right padding. Rest-day rows with no expected/logged
hours do not expand; scheduled no-punch days remain reviewable. The exact behavior
for unscheduled punches on rest days must be validated with calculation examples.

A compact yellow warning-icon badge beside the name flags issues; tooltip lists
each issue on its own line, e.g. duplicate/repeated punch or missing OUT. Do not
use a verbose Needs review marker. Keep issue details accessible beyond hover.

Expanded work dates contain the shared thin horizontal timeline, Attendance punches,
Out-of-office, and employee/date-scoped history. No eye modal, eye/pencil navigation
column, duplicated All punch logs, second time/status table, or separate daily page.
No redundant daily-breakdown titles, regular-shift captions or notes.

Timeline colors use defined Tailwind swatches: Worked green-500, Paid break
green-300, leave blue, Late yellow, Unaccounted gray darker than Unpaid break.
Keep variants readable in both themes. Late has no warning icon/bar text; show
minutes in its legend. Other legend/tooltips identify actual status and durations;
no invented phrases such as within leave span or returned until end of shift.
Use the same component in Per Employee/Per Day and all expanded report contexts.

Punch table is a single chronological list. Show original/effective differences
inline, preserving excluded and updated source values. Pencil updates, X excludes
(or restores an excluded punch); Add creates a manual punch. Modal actions use
Save or Exclude, not Save punch/Exclude punch. Capture correction reason and actor,
retain reversals, surface pairing consequences, and sort added rows into place.
Do not show a Source evidence column; retain source evidence for traceability.

Out-of-office entries appear separately below punches. Add, pencil edit, X delete
use the same reusable modal infrastructure. Start time, end time and calculated
hours share a row; hours are read-only computed output. Delete asks for confirmation
only, no reason. Use Save/Delete labels. Support half-day leave, work then multiple
leave types, work–leave–work, and mixed late/work/paid-break/leave/unaccounted days.
Each update recalculates affected dates/totals, including overnight neighbors.

## Report publication and history

Report detail is the standard page layout: version dropdown, Publish/Reopen period,
printer icon in that order at top right. Options say Draft v2 (Current), Published
v1, etc.; no separate status pill, Current-only option, or Return to current button.
Selecting an old published version displays read-only frozen data. Printer preview
covers all employees/dates in the selected grouping and selected version, uses dash
for zeros, includes company/range/version, and omits editing controls.

Publish confirms and freezes quantities, inputs, employee labels, assignments,
schedule/rules and calculation provenance. Block unresolved malformed punch/pairing
issues. Confirmed unaccounted hours do not block Publish: a report may accurately
record missed scheduled work. Unresolved missing-punch uncertainty remains blocking;
do not treat it as confirmed absence or automatically impose a monetary penalty.
Reopen requires a reason, creates a new draft with published evidence preserved,
and permits inline corrections. Selected new imports can create that draft
automatically. Repeated imports into an active draft do not increment vN.

Bottom left, Delete is available only for a draft never published; Discard draft
for a reopened draft restores latest Published as current. Both confirm and preserve
source/correction evidence. No report Archive and no deletion of published versions.
Use Publish/Published consistently throughout UI and documents.

## Agreed attendance policies

### Breaks — agreed

- Define paid and unpaid breaks in each shift schedule.
- Unpaid breaks are excluded from expected work hours and leave duration.
- Paid breaks count toward expected and credited hours. During leave, an overlapping
  paid break counts within leave duration, without also crediting it as worked time.
- Working through a scheduled unpaid break does not automatically earn additional
  credited hours; recognizing that work requires an explicit correction.
- Example: leave from 11:00 to 14:00 with a 12:00–13:00 unpaid lunch counts as
  2 hours of leave. If that break is paid, it counts as 3 hours of leave.

### Lateness — actual minutes and threshold grace agreed

Calculate lateness using actual elapsed minutes, with an optional grace period
configurable per shift. Grace is a threshold: arrival within the grace period
has no lateness; arrival beyond it counts the full elapsed time from scheduled
start. Do not subtract the grace period from lateness or automatically round
lateness to fixed intervals. Example: a 07:00 start with 10-minute grace and a
07:12 arrival produces 12 minutes late. Grace waives lateness only; credited
work starts at the actual punch time, not scheduled start. Example: a 07:08
arrival within a 10-minute grace period has no lateness, but work starts counting
at 07:08 rather than 07:00. The missed time is not credited as worked time.
Second-level precision and display-only rounding follow the agreed rule below.

### Punch times and adjustment rules — agreed

Use exact punch times by default. Allow optional time adjustment rules configured
per shift; do not apply implicit rounding when no rule is configured. Preserve
original device timestamps and distinguish manual corrections from rule-adjusted
values. Capture the applicable rule settings with the report schedule snapshot.
Validate rule boundaries during Phase 0. Lateness follows the agreed order below,
using manually corrected punch times before automatic shift adjustments.

### Expected hours — agreed

Calculate expected hours by summing the scheduled hours for each date in the
reporting period, using the employee's effective shift assignment and timekeeping
participation dates. Include scheduled dates without punches. Apply the agreed
paid/unpaid break rules; do not substitute a full weekly baseline for partial
weeks or custom ranges. Example: Tuesday–Thursday at 8 scheduled hours per day
expects 24 hours. Multiweek ranges use the same per-date sum.

### Daily overtime — agreed

Calculate overtime daily as worked hours exceeding that date's scheduled hours,
with a minimum of zero. Sum daily overtime for period totals; do not offset it
against shorter hours on another day. Example: 10 worked hours against 8 scheduled
hours produces 2 overtime hours, retained even if another day is short.
Overtime is a classification of worked time, not additional time to add again to
Work totals. Scheduled rest-day work follows the separate rule below rather than
treating a zero scheduled target as overtime. No payroll rates or pay calculation
are introduced.

### Rest-day work — agreed

Record actual work on a scheduled rest day as rest-day work and exclude those
hours from overtime. Rest-day work is a breakdown of total Work, not extra time
to add to Work again. Example: 6 hours worked on a scheduled rest day means
6 hours Work, 6 hours Rest-day work and 0 hours Overtime. Do not infer a scheduled
rest day merely because an employee lacks a valid schedule or participation;
those situations need their own validation. Pay treatment remains future payroll
scope.

### Unaccounted hours — agreed

Scheduled time covered by neither credited work nor a valid timed out-of-office
entry is unaccounted. Apply the agreed paid/unpaid break rules when determining
scheduled coverage. Example: 8 expected hours, 6 credited work hours within the
schedule and 1 leave hour produce 1 unaccounted hour. Extra work outside the
schedule does not erase a gap within the schedule; compute coverage from intervals,
not by subtracting all period work from expected hours. Include late time in
Unaccounted; Late is a separate measure describing the same missed time, never
additional duration to add again. Example: 15 minutes late contributes 0.25 hours
to Unaccounted, not another 0.25 hours on top. Arrival within grace has zero Late,
but its missed scheduled time is still Unaccounted because work credit starts at
the actual punch. In the timeline, show late spans once in yellow and other
unaccounted spans in gray; the Unaccounted total includes both, without overlapping
segments. Missing-punch uncertainty follows the rule below.

### Missing punches — agreed

Credit only intervals with a valid IN and OUT. Flag unmatched punches for review;
do not invent missing times or assume the scheduled shift end as an OUT. Preserve
any valid paired intervals, but show affected totals as provisional until resolved.
Do not present uncertain time as confirmed absence. Block Publish until unresolved
punches have been corrected or explicitly excluded with a reason and the effective
sequence has no remaining blocking punch issues. Apply no automatic monetary
penalty. Example: an IN at 13:00 without an OUT does not earn hours for that interval
until a valid OUT is supplied; its original evidence and correction history remain.

### Publication with unaccounted hours — agreed

Allow publication with confirmed unaccounted hours. Do not require a verified gap
to be replaced with worked time or out-of-office merely to publish the report.
Unresolved missing punches still block publication under the rule above. Example:
verified attendance with 1 unaccounted hour can be published; a missing OUT must
first be corrected or explicitly excluded with a reason and remaining blocking
pairing issues resolved. Other permissions and validation rules still apply.

### Overnight work date — agreed

Assign overnight attendance to the date the scheduled shift starts. After-midnight
punches, work intervals, breaks and timed out-of-office coverage belonging to that
shift retain the originating work date. Example: Monday 22:00 through Tuesday
06:00 belongs to Monday. A report ending Monday needs Tuesday's clock-out evidence
to complete that shift. Preserve actual timestamps/timezone and day offsets;
do not change Tuesday's physical event timestamp to Monday. Never invent a missing
clock-out just because the report ends. Ambiguous/out-of-schedule allocation rules
still need representative validation examples.

### Import dates — work dates agreed

Apply inclusive import filters to originating work dates, not punch calendar dates.
Selecting Monday includes available Tuesday punches belonging to Monday's scheduled
overnight shift. Preview retains actual local timestamps and groups punches under
the report containing their work date. Do not import Tuesday's separate shift merely
because its punches fall on the same calendar date as Monday's clock-out. If shift
allocation is uncertain, flag it for review; do not guess a report or silently drop
the event. Retain invalid, unresolved and out-of-range evidence. Store the work-date
filter basis and allocation provenance with the import. Missing next-day evidence
remains a missing-punch issue; it cannot be reconstructed.

### Schedule refresh when reopening — agreed

Reopened reports retain the published version's schedule and assignment snapshots
by default. Current live schedule edits never silently replace those snapshots.
Allow an explicit authorized refresh in the draft when correcting the schedule,
requiring a reason and a preview of affected dates and changed totals before the
refresh is applied. Capture the effective dated configuration used, record actor,
time and before/after snapshot references, and recalculate only the draft. Preserve
all earlier published versions unchanged. Apply the same default when an import
automatically creates a reopened draft. Refresh does not itself publish the draft.

### Calculation precision and display rounding — agreed

Preserve seconds in calculation inputs and duration arithmetic; do not round each
punch, interval or daily quantity before aggregation. Configured shift adjustment
rules remain explicit policy transformations, separate from display formatting.
Calculate thresholds and totals from exact values. Round only displayed totals;
show minutes/hours with up to two decimal places as needed, omitting unnecessary
trailing zeros. Example: 7 minutes 30 seconds late displays as 7.5 min. Published
snapshots retain exact values and the display rule, not merely rounded strings.

### Lateness calculation order — agreed

Calculate lateness from effective punch times after manual corrections and
exclusions/restorations, but before automatic shift adjustment rules. Apply the
agreed grace threshold to that corrected, unrounded time. A manual correction of
an incorrect device timestamp can change lateness; automatic rule-based rounding
or replacement must not hide actual lateness. Example: a genuine 07:07 arrival
remains 7 minutes late from a 07:00 start even if an automatic work-credit rule
adjusts it to 07:00, unless the agreed grace threshold waives the lateness.
Keep original, manually corrected and automatically adjusted values distinct.

### Biometric identifiers across replacement devices — agreed

Employee IDs are unique within a biometric device/source namespace, not globally.
Reuse within the same device is unlikely; the expected collision is a replacement
or additional device issuing an ID already present on the old device. Give the
new device its own stable source key and map its identifiers to existing Users.
The same external ID may belong to different people on different devices, or one
User may have mappings on multiple devices. Import uses the explicitly configured
source plus exact identifier; preserve leading zeros and never guess by ID alone.
Keep old source mappings, import snapshots and historical User links unchanged.
No special within-device ID-reassignment workflow is required initially; ambiguous
or attempted reassignment must require review, not overwrite an existing mapping.
A renamed source label must not create a new identity namespace silently.

### Historical reports — no migration agreed

Keep existing `.dtr` reports as legacy records outside the new report workflow.
Start new attendance reports in Printsys; do not build a historical `.dtr` importer,
workspace reopening or `.dtr` exporter. No historical report migration or legacy
calculation reconstruction is required. Existing legacy files are not deleted or
rewritten. Employee mappings and shifts are configured manually as agreed below; this does
not remove support for new biometric log imports.

### Initial employee and shift setup — manual agreed

Set up employee biometric mappings, dated shift assignments and shift schedules
manually in Printsys, linking to existing Users. No workbook importer, Microsoft
Graph configuration connection or one-time Excel migration is required. Keep the
legacy workbook field inventory as a reference for manual setup/validation only.
This decision concerns employee/schedule configuration, not biometric attendance
log uploads, which remain supported through configurable formats.

### Initial attendance file types — agreed

Support configurable delimited TXT, CSV and TSV attendance log exports in the
first release. The biometric devices provide these formats. No Excel/XLSX or
fixed-width parser is required now. Actual delimiter, headers, timestamp patterns,
identity and event mappings still need representative export validation; this
format confirmation does not establish parsing correctness for every device.

### Timezone handling — agreed

Use Asia/Manila as the default timezone for biometric exports, configurable per
import format. Interpret device-local timestamps and scheduled work dates in the
applicable timezone, normalize event instants to UTC for storage, and preserve the
original device value plus source timezone in import evidence. Report/schedule
snapshots retain the timezone used so a later format change cannot alter historical
work-date allocation. Overnight allocation uses the local scheduled shift-start
date, not the UTC calendar date. Validate next-day boundaries in import fixtures.

### Evidence retention — separate policy later

Do not automatically delete attendance evidence in the initial release. Retain
original uploaded files, source rows, device punches, corrections, change history
and published report snapshots, including when an unpublished draft, reopened
draft or editable import format is deleted/discarded. Removal from the active UI
must not cascade into evidence destruction. A separate retention/purge policy
will be defined later; no retention scheduler or purge workflow is in scope now.

### Conflicting shift adjustment rules — validation agreed

Block saving a shift when two automatic rules for the same punch type can apply
to the same punch and produce different adjusted timestamps. Report the conflicting
rules and windows instead of silently choosing a winner. Validate clock times,
seconds and overnight day offsets consistently in both nested rule editors and
the server-side shift Save. IN and OUT are distinct operation types; their windows
are not conflicting merely because the clock ranges overlap. Preserve original
punches and the agreed lateness-before-automatic-adjustment order.

### Effective shift selection and dated overrides — agreed

Use the employee's effective assigned/default shift for the originating work date;
do not infer or silently switch shifts from punch times. If a different shift was
worked, allow an explicit override for that work date, preserving the original
dated assignment and recording the override/history. Recalculate the affected
draft work date and relevant neighboring overnight allocations under the override.
Retain original versus selected schedule snapshot references with the report
inputs; an override must not rewrite other dates or a published version. Missing
or conflicting effective assignments require review rather than a guessed shift.
Expose the dated override through the existing report review/modal patterns, not
a separate attendance page. Broader access rules follow the separate permissions
task; publishing and reopening retain the agreed superuser-only initial policy.

### Out-of-office overlap validation — agreed

Block saving a timed out-of-office entry if its credited range overlaps credited
worked time or another out-of-office entry. Show the conflicting range so the
operator can adjust the entry or correct the punches. Do not silently trim an
entry or choose a winning classification. Apply the agreed break treatment when
checking credited coverage, including excluding unpaid break spans. Recheck
coverage after related punch/shift changes; preserve evidence and flag conflicts
for review rather than double-crediting time. Out-of-office deletion remains a
confirmation-only action with no required deletion reason.

### Regular shift configuration — supplied for validation

| Days | Shift | Expected credited hours |
| --- | --- | --- |
| Monday–Thursday | 07:00–18:00 | 10 per day |
| Friday | 07:00–16:00 | 8 |
| Saturday–Sunday | Scheduled rest days | 0 |

On working days, 09:00–09:15 and 15:00–15:15 are paid breaks; 12:00–13:00 is
unpaid lunch. Expected hours include the two paid breaks (30 minutes total) and
exclude lunch. The full regular week therefore expects 48 hours (40 + 8), or
172,800 seconds. These are scheduled targets, not automatically credited actual
attendance. Preserve the distinction between scheduled work periods (9.5 hours
Monday–Thursday, 7.5 Friday) and credited paid breaks (0.5 hours per working day).

Employees punch OUT and back IN for both paid breaks and unpaid lunch. A normal
complete working day therefore has eight punches: shift IN, morning break OUT/IN,
lunch OUT/IN, afternoon break OUT/IN, shift OUT. This is a validation expectation,
not proof of direction or a requirement to fabricate absent swipes. Apply paid
break credit without counting the same period twice when an employee works during
part of a paid break. A normal paid-break OUT/IN gap is not automatically an
unaccounted absence; unpaid lunch remains excluded under the agreed rules.

Use this configuration as a validation fixture. Confirm which sample employees
have this effective assignment and their expected directions/totals before treating
any sample day's attendance as independently verified. The regular
shift currently has zero grace (0 seconds); any positive lateness is recorded
under the agreed actual-time policy. Optional per-shift grace remains supported
for future configuration. The user selected an explicit early clock-in
adjustment to 07:00 for this regular shift: a 06:58 device punch is retained as
original evidence, but credited work starts at 07:00. This is configured policy,
not implicit rounding or a change to the exact-time default. Lateness still uses
manually corrected time before automatic adjustment. Apply that early start-of-shift IN rule from 05:00 through 07:00 local time,
inclusive, on regular working days: replace the work-credit start with 07:00.
A punch at 07:00 is unchanged. This rule alone does not adjust punches before
05:00 or after 07:00, unrelated punches, or internal break returns. Retain raw
and manually corrected timestamps plus the applied rule reference. Validate
04:59:59, 05:00, 06:58, 07:00 and 07:00:01 boundary cases.

### Regular-shift late clock-out adjustment — agreed

Use an explicit end-of-shift OUT adjustment to return late clock-outs to scheduled
end: 18:00 Monday–Thursday and 16:00 Friday. Preserve the original device and
manually corrected times and record the applied adjustment rule in the report.
Do not automatically credit the adjusted-away trailing time as work/overtime.
This applies to the assigned regular shift's final OUT, not internal break OUTs
or scheduled rest-day work. Configure the window relative to the applicable
scheduled end, lasting 2 hours (7,200 seconds), inclusive of its endpoint. Thus
Monday–Thursday OUT punches from 18:00 through 20:00 adjust to 18:00; Friday OUT
punches from 16:00 through 18:00 adjust to 16:00. Store a relative end offset rather
than a fixed 20:00 clock time so weekday-specific shift ends resolve correctly.
At exactly scheduled end the punch is unchanged; this rule does not apply before
scheduled end, beyond end plus 2 hours, or to events belonging to another shift.
For final OUT punches beyond end plus 2 hours, require review before confirming
work/overtime. Preserve the actual punch, flag the affected sequence/result as
provisional and do not automatically trim the exit or confirm all trailing time
as work/overtime. An explicit reviewed decision must resolve it before publication;
keep valid unaffected intervals intact. Do not silently extend the adjustment rule.
Validate exact-second boundaries and preserve raw, corrected and adjusted timestamp
provenance. Verified extra work inside the window follows the explicit exception
policy below; the rule is not bypassed silently.

### Explicit punch adjustment exception — agreed

Allow a reviewer to bypass the automatic late OUT adjustment for a specific punch
when actual work through the verified exit is confirmed. Require a reason and
retain the original timestamp, manual corrections, normal rule/adjusted outcome,
exception actor/time and effective work-credit timestamp. Recalculate the draft's
work and daily overtime using that explicit exception; do not change the shared
shift rule, other punches/dates or any published version. Example: a Monday 19:00
OUT normally adjusts to 18:00, but a reasoned exception can retain 19:00 for work
credit when verified. Overtime still follows the agreed daily formula; an exception
is not a payroll approval or automatic financial entitlement. Expose it through
the existing punch-update/reusable-modal flow, not a separate attendance page.

### Regular-shift grace value — confirmed

Set the current regular shift's grace period to zero minutes (0 seconds), matching
the current policy of no grace. Do not populate a positive sample/default grace
value for this shift. The previously agreed optional threshold-grace configuration
remains available for later shift settings; the current value does not change
original punch preservation or the lateness-before-automatic-adjustment order.

### Late returns from breaks — agreed

Include late returns from both paid breaks and unpaid lunch in the Late total,
using the scheduled break end as the expected return time and the effective
manually corrected IN before automatic adjustment as actual return. For the
current regular shift, grace is zero. The uncovered scheduled time is also part
of Unaccounted, not extra time to add twice. Example: return at 15:16 after the
15:15 paid-break end adds 1 minute Late and the same 1 minute Unaccounted. Keep
timeline segments exclusive: display that missed minute as Late once, and include
it once in the Unaccounted aggregate. Preserve a breakdown of shift-start lateness
versus break-return lateness while summing both for daily/period Late totals.
A missing or uncertain return remains a provisional pairing issue, not a fabricated
late duration. Scope of any future positive grace on break returns still needs an
explicit setting/decision; do not assume it from the current zero-grace fixture.

### Initial publication access — agreed

Restrict Publish, Reopen and explicit draft schedule refresh to active superusers
initially, with server-side checks on every action endpoint. Do not implement the
proposed operator versus HR/management role split now. Broader user-role and
permission definitions are being handled in a separate task; consume that design
when available instead of inventing timekeeping roles here. This decision settles
these three actions, not a new access policy for all other timekeeping operations.

The policy decisions in this section are confirmed. Remaining work is validating
the agreed rules against representative inputs/expected results and integrating
the separate roles/permissions design; do not reopen settled decisions merely
because their implementation or tests are still pending.

### Device direction and inference baseline — agreed

The biometric devices record punch timestamps only and do not distinguish IN from
OUT. Store those original events as undirected punches. Assign effective directions
in the attendance processing layer after identity/work-date allocation, preserving
inference provenance separately from device evidence. Missing direction is not an
invalid source row when the format explicitly supports direction inference. Manual
corrections can specify or change effective direction with the usual history; do
not mutate the canonical raw event or imply the device recorded the inferred value.
Test parsing displays Event as not provided, without assigning directions.

Use chronological IN → OUT → IN → OUT alternation as the baseline within each
employee's resolved scheduled work date, after reviewing duplicate candidates.
Keep uncertain sequences flagged for correction; do not invent missing punches.
Alternation is an inference, not device evidence: missed punches can shift later
interpretations and an even count alone does not prove correct pairing. Retain
inference inputs/provenance and manual corrections. Same-minute repeated swipes follow the conservative review rule below; do not
silently drop them to force parity.

### Repeated same-minute swipes — conservative review agreed

The user confirmed the repeated employee/device/timestamp rows in `001_GLog.txt`
are separate physical swipes: employees punch repeatedly to confirm registration.
Retain each row as distinct original evidence; do not automatically collapse,
exclude or alternate directions across these groups as if each swipe were a
confirmed change of attendance state. Flag repeated same-minute groups for review
and require explicit confirmation/selection or reasoned exclusion before using
them in IN/OUT pairing. Preserve the reviewed result, actor and correction history.

Distinguish repeat-import detection from repeated swipes within a source file.
Reimporting the same evidence must not create extra credited time, but a key of
source + employee + minute timestamp is insufficient to uniquely identify physical
swipes. Retain source row/sequence and batch provenance. Do not assume the source
sequence is globally unique across device exports without validation. Ambiguous
cross-file repeat matching must be flagged rather than silently deleting swipes.

## Actual device export inspection

The user supplied `001_GLog.txt`; see the
[sample validation and proposed mapping](timekeeping-device-sample-validation.md).
All 3,290 data rows parse as five-column tab-delimited records with an irregularly
padded header, leading-zero IDs and minute-resolution timestamps. The file has no
IN/OUT column, and the user confirmed the devices produce undirected events. The
chronological alternation baseline is agreed, with review required for uncertain
sequences. Repeated same-minute swipes require conservative review as agreed; do not treat a parse success as validated
attendance or automatically discard repeat candidates before pairing.

The first accepted attendance reference is **TK-REG-001**, employee `000000017`
on 16 September 2025, confirmed by the user as Regular shift with 10 expected hours,
9 h 59 min credited Work including paid breaks, 1 min Late and the same 1 min
Unaccounted, zero overtime. Preserve the [reference data](timekeeping-reference-cases.json)
for Phase 3 acceptance tests; full-file matching and other edge cases still need
validation. This is a planning fixture, not production implementation/test execution.

## Future plans and remaining validation

Future payroll consumes explicit Published versions with stable User/work dates,
exact units, category details and provenance. Combined UI Leaves must not erase
individual leave categories. No payroll implementation or approval workflow now.
Future leave management will support staff requests and HR/management approve/deny;
manual entries today do not imply approval or balance entitlement.

Phase 0 still needs representative device files and independently checked results
for parsing, adjustment boundaries, ambiguous overnight allocation and validation
of publication checks. Broader roles/permissions remain owned by the separate task;
Publish, Reopen and schedule refresh are superuser-only initially. Historical `.dtr` migration and workbook configuration import are
excluded; setup is manual. The existence of
Publish/report versions is already agreed and is not an open scope question.
