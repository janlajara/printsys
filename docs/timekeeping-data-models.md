# Proposed timekeeping data models

Updated 2026-12-21 to match the reviewed interactive mockups. This records the target model design
for branch `timekeeping`. Phase 1 configuration and Phase 2 import/report-input
models and migrations are implemented; calculation/correction/publication models
remain planned. See [Phase 2 delivery](timekeeping-phase2.md) for concrete scope.
Read with the [requirements](dtr-requirements.md),
[translation plan and UI contract](dtr-printsys-plan.md), and
[implementation phases](timekeeping-implementation-phases.md).

## Scope and design boundaries

Current scope is User-backed timekeeping participation, dated schedules,
configurable file imports, preserved source evidence, corrections, manual timed
out-of-office entries, calculations, and versioned attendance reports.

Payroll integration and staff leave requests with HR/management approval or denial
are future plans only. Do not add payroll runs, payslips, rates, deduction engines,
exports/APIs, leave requests, approvals, balances, accruals, or placeholder foreign
keys for these future modules. Published timekeeping records will supply attendance
quantities; they do not establish pay treatment or approved leave entitlement.

Only attendance reports have business versions. Import formats and shift schedules
are single editable configurations. Immutable snapshots and audit history preserve
the settings used without adding format/schedule version selectors or tables.

## Relationships

```mermaid
erDiagram
    User ||--o{ BiometricIdentity : identified_by
    User ||--o{ ShiftAssignment : assigned
    User ||--o{ ParticipationChange : participation_history
    Shift ||--o{ ShiftAssignment : used_by
    Shift ||--o{ ShiftSchedule : contains
    ShiftSchedule ||--o{ SchedulePeriod : contains
    ShiftSchedule ||--o{ TimeAdjustmentRule : contains
    Shift ||--o{ ShiftChange : change_history

    ImportProfile o|--o{ AttendanceImport : selected_format
    AttendanceImport ||--o{ ImportRow : preserves
    ImportRow }o--o| Punch : resolves_to
    BiometricIdentity o|--o{ Punch : identifies
    AttendanceImport ||--o{ ImportReportImpact : records
    AttendanceReport o|--o{ ImportReportImpact : affected_report
    ReportRevision o|--o{ ImportReportImpact : target_revision

    AttendanceReport ||--|{ ReportRevision : has
    ReportRevision ||--o{ ReportScheduleSnapshot : freezes_configuration
    ReportRevision ||--o{ ReportDayInput : includes
    User ||--o{ AttendanceDay : has
    AttendanceDay ||--o{ ReportDayInput : represented_in
    ReportDayInput ||--o{ ReportPunchInput : includes
    Punch o|--o{ ReportPunchInput : original_evidence
    ReportDayInput ||--o{ AttendanceCorrection : records
    ReportPunchInput o|--o{ AttendanceCorrection : targets
    ReportDayInput ||--o{ OutOfOfficeEntry : classifies
    ReportDayInput ||--o| AttendanceResult : calculates
    ReportScheduleSnapshot o|--o{ AttendanceResult : calculated_under
    AttendanceResult ||--o{ AttendanceInterval : partitions_time
    AttendanceResult ||--o{ AttendanceIssue : flags
```

Actor references (uploader, editor, publisher, etc.) point to User and are omitted
for readability. Snapshot content freezes values, not just references to mutable
rows. Stable AttendanceDay identifies the employee/work date; its inputs and
results are revision-specific. Raw punches are not permanently assigned to a work
date: overnight rules and corrections determine originating workday allocation.
The agreed overnight rule uses the scheduled shift's start date for its attendance,
including after-midnight punches, breaks and leave. Preserve actual timestamp and
timezone/day-offset evidence; a report ending on the start date may require punches
from the following calendar date.

## Employees and editable schedules

| Model | Proposed fields and responsibility |
| --- | --- |
| User (existing) | Employee name/identity and login fields; add timekeeping participation, effective start/end dates as needed. No second Employee master. Login `is_active` and timekeeping participation are independent. |
| ParticipationChange | User, actor/time, before/after participation, identity/assignment changes or references. Preserve when participation is disabled. |
| BiometricIdentity | User, stable source/device namespace key, exact external identifier and optional validity dates. Preserve leading zeros; enforce unambiguous source/identifier ownership. IDs may collide across different devices. Replacement devices use new namespaces; retain old mappings and historical User links. No automatic same-device reassignment. |
| ShiftAssignment | User, Shift, effective start/end, default/eligible status. Preserve dated assignments and prevent conflicting defaults. |
| Shift | Name, effective-from date, active/archived state, weekly target or derived total, optional lateness grace duration (exact seconds; disabled/zero by default). Apply threshold grace to corrected punches before automatic adjustments. One editable configuration; no revision number. |
| ShiftSchedule | Shift, weekday group, rest/night flags, expected daily duration. Each weekday must have an unambiguous assignment. |
| SchedulePeriod | Schedule, start/end clock times and day offsets, category Worked/Paid break/Unpaid break. Validate chronology, overlap, and required coverage. |
| TimeAdjustmentRule | Schedule, IN/OUT operation and shift-start/final-OUT scope where required, absolute local window or relative scheduled-boundary offsets, replacement time or scheduled-boundary target, day offsets. A 2-hour late OUT rule stores end-relative offsets 0 to 7,200 seconds and targets that day's scheduled end; preserve this configuration in snapshots. Reject rules of the same operation whose windows could match one punch but produce different adjusted timestamps; validate server-side and identify the conflict on Save. Retain rule identity in calculated provenance. |
| ShiftChange | Shift, actor/time, effective date, immutable before/after configuration payloads including children, change summary. History supports dated lookup without a ShiftVersion model. |
| ReportScheduleSnapshot | ReportRevision, Shift identity when available, effective coverage, immutable complete schedule/rule payload and dated User assignments. Freeze names, targets, grace settings, periods, and rules used. Deduplication of identical payloads is an implementation option. |

Biometric identity is scoped to the device/source, not merely a physical location
or globally unique employee number. A replacement device can issue the same ID to
a different User without colliding with the old source's identity. Use a stable
namespace key independently of its display label and retain that key in import
snapshots and original Punch evidence. Do not silently remap historical events.

Employee Add selects an existing User and enables/configures timekeeping. Inactive
employees are hidden unless Show inactive is selected; status changes happen in
the employee modal. There is no employee Delete. Do not cascade-delete history
when participation or login access changes. Address the current `User.save()`
forcing `is_staff=True` when separating employee participation from access.

Shift Add opens a dedicated detail page. Edit one configuration, stage child edits,
and Save or Discard changes. Retain effective dates and timestamped change history.
Referenced shifts are archived, not deleted; exclude archived shifts from new
assignment choices while retaining existing references. Unreferenced shifts may
be deleted with confirmation. Existing reports keep their own snapshots; changing
a schedule must not silently recalculate even an existing draft. A reopened draft
retains the published snapshot by default, including when created by import. An
explicit authorized refresh requires a reason and changed-date/total preview;
record actor/time and before/after snapshot references, capture the effective
configuration used and recalculate the draft only. Earlier published versions
remain unchanged; existing snapshot payloads are never mutated.

## Editable formats and immutable import evidence

| Model | Proposed fields and responsibility |
| --- | --- |
| ImportProfile | Name, declarative parser type, delimiter/encoding/quoting, header rows, column mappings, combined/split timestamps and patterns, timezone, identity namespace, IN/OUT mapping or explicit inference mode. One editable configuration; no ImportProfileVersion. |
| AttendanceImport | Optional live profile reference, complete immutable format snapshot, original file/hash, actor/time, inclusive work-date filter dates and explicit filter basis, outcome/status, valid/duplicate/unresolved/outside-range counts, skipped-row acknowledgment and processing metadata. Format deletion must not remove its snapshot. |
| ImportRow | Batch, source row number, raw content, extracted identifier/timestamp/event, derived originating work date and allocation provenance when resolved, validation issues/outcome, optional canonical Punch and duplicate-row reference. Preserve invalid, duplicate, and filtered-out rows too. |
| Punch | Immutable normalized device event, original identifier/source, resolved identity/User when known, timestamp with timezone semantics, nullable device-supplied direction, first source row. These devices provide timestamps only; never write inferred IN/OUT back into this immutable record. Several import rows can reference one canonical punch. |
| ImportReportImpact | Batch, existing/created report and target revision if applicable, selected update/create flag, configured new range, action/result, added/duplicate counts and included row references. Persist the reviewed import decision and distinguish Logs only/No update from applied changes. |

Asia/Manila is the agreed default import timezone, configurable per format.
Store normalized event instants in UTC while retaining original device values and
source timezone. Calculate originating work dates using the local scheduled shift
start; snapshot the timezone context used so UTC date boundaries or subsequent
format edits cannot move historical attendance to a different work date.

Import filters and report impacts use originating work dates, including available
next-day punches belonging to a selected overnight shift. Preserve actual event
timestamps. Derived row allocation records the schedule/assignment context used;
uncertain allocation remains a review issue, not a guessed report. The canonical
Punch itself is not permanently assigned to a work date.

Test parsing extracts Row, Source, Employee identifier, Local timestamp, Event only.
It performs syntax parsing checks, not User matching, duplicate checks, report
matching, or attendance calculations. Full validation occurs in upload Preview.

The provided devices are confirmed to emit undirected timestamps. Store missing
device direction as null, not a fabricated IN/OUT. Direction is resolved in the
revision-specific processing inputs with inference/correction provenance, not by
Test parsing. A format configured for timestamp-only events must accept absent
direction; uncertainty in pairing becomes a review issue. The agreed baseline alternates IN/OUT chronologically within each employee's
resolved scheduled work date after duplicate-candidate review. Persist inference
provenance; uncertain sequences require correction, and even counts do not prove
valid pairing. Repeated same-minute rows are confirmed separate physical swipes. Preserve each
and require conservative review/confirmation or reasoned exclusion before pairing;
never automatically collapse them by source/employee/minute timestamp.

Minimum usable input is an identifier plus timestamp. Direction can be inferred
only when explicitly configured. Use exact source-aware identity matching. Keep
raw file/row content unchanged; corrected or excluded punches must still deduplicate
against original values. Repeated imports of the same evidence earn no additional time. Separate physical
swipes may share the same source/employee/minute timestamp; retain source row/sequence
and batch provenance instead of treating that tuple as a unique event identity.
Review same-minute groups before pairing; ambiguous cross-file matching remains
reviewable, without silently deleting or merging physical swipes. Reprocessing cannot silently replace a
committed interpretation; retain prior evidence and processing provenance.

A format can be deleted with confirmation, even after use, because each batch
owns its settings snapshot. Use nullable live references or protected evidence
identities; never cascade historical evidence from deleting a format.

## Revision-specific inputs, corrections, and out-of-office entries

| Model | Proposed fields and responsibility |
| --- | --- |
| AttendanceDay | User and originating work date; unique stable identity. Include scheduled days with no punches. Do not store one globally mutable result/review status here. |
| ReportDayInput | ReportRevision, AttendanceDay, captured employee display/participation data, original dated assignment/schedule snapshot reference, optional explicit work-date shift override and selected snapshot reference, input fingerprint and edit token. Unique per revision/day. |
| ReportPunchInput | ReportDayInput, optional canonical Punch, immutable original snapshot/reference, effective timestamp/direction, explicit/inferred/manual direction provenance and rule/input references, optional reasoned late-OUT adjustment exception/effective work-credit timestamp with audit provenance, inclusion/exclusion state, manual flag and correction provenance. Supports multiple intervals and retained excluded rows. |
| AttendanceCorrection | ReportDayInput, target input when applicable, action, before/after values or schedule snapshot references, reason, actor/time, reversal/supersession reference. Add/update/exclude/restore punches or record the applicable day impact of an explicit schedule refresh without mutating raw evidence. |
| OutOfOfficeEntry | ReportDayInput, stable entry identity, full-label classification, start/end instants or times with day offsets, calculated duration, actor/time, audit/tombstone history. No manually entered hours. |

A reopened draft starts with copies/references to the published revision's exact
inputs. New edits only affect the draft; publishing locks those inputs. Historical
snapshots must not follow the latest correction or out-of-office row. Draft discard
retains its evidence/audit but does not apply its edits to the published result.

Shift selection uses the effective assigned/default shift for the originating
work date, not punch-time inference. An explicit dated override belongs to that
revision's day input, preserving original assignment and schedule snapshot
references plus override history. Recalculate affected/neighboring overnight
allocations only in the draft; do not rewrite other dates or published inputs.
Missing or conflicting assignments remain review issues.

Correction reasons are required for attendance punch changes; retain author/time
and reversals. Original values appear inline with Updated/Excluded/Manually added
states in a single punch table. Sort effective punches chronologically, including
new manual entries. Restore is a recorded reversal. Date/direction/shift exceptions
need calculation support; their exact controls and permissions remain to be agreed
where the mockup does not show them.

Out-of-office classification choices are Holiday, Rest day, No work, Suspension,
Vacation leave, Sick leave, Service incentive leave. Store stable descriptive
identifiers such as `sick_leave`, not legacy abbreviations. Keep categories separate
in storage even though tables combine them into Leaves. Derive duration from the
start/end range using the agreed unpaid-break/overlap policy. Support partial-day,
multiple classifications, and work–leave–work. Block Save on overlap with credited
worked time or another out-of-office entry, identify the conflicting range, and
require explicit correction rather than automatic trimming or precedence. Apply
break rules to credited spans; recheck conflicts after related input changes. Update/delete through the shared modal. Delete asks for confirmation only,
not a reason; retain the deleted entry's audit for historical versions.

Change history queries must use both employee and originating work date and obey
the selected report revision. Show timestamp, actor, change, and reason when present.
An out-of-office entry is a manual attendance classification, not an approved
leave request, entitlement, or statement of pay eligibility.

## Reports, publication, and exact results

| Model | Proposed fields and responsibility |
| --- | --- |
| AttendanceReport | Inclusive start/end, stable identity, current revision pointer, creator/time, never-published deletion marker if needed. Reporting range is not a payroll run. No Archive state. |
| ReportRevision | Report, monotonic version number, Draft/Published/Discarded internal lifecycle, parent published revision, creation actor/time/reason, publish actor/time, calculation implementation identifier, snapshots/input fingerprint and concurrency token. Unique report/version; at most one active draft. Discarded versions are retained internally, not shown as selectable published versions. |
| AttendanceResult | ReportDayInput, exact expected/work/classified/unaccounted/late and agreed overtime/rest-day quantities, category breakdown, calculation implementation identifier, fingerprint, provisional/completeness state and selected schedule snapshot. Frozen on publication. |
| AttendanceInterval | Result, start/end with overnight semantics, exclusive timeline status Worked/Paid break/Unpaid break/Late/Unaccounted or classification, counted duration and source/correction/rule provenance. Can include non-punch segments so the horizontal timeline is reproducible. |
| AttendanceIssue | Result, stable issue type, severity/publication-blocking flag, affected input references and display message. Derive from inputs on recalculation; do not equate every unaccounted interval with a malformed punch. |

Store durations in exact integer seconds and preserve second-level timestamp
precision. Aggregate exact values; do not round punches, intervals or daily inputs
before calculating totals. Round displayed totals only, using up to two decimal
places as needed for hours and lateness minutes (7 minutes 30 seconds is 7.5 min).
Keep configured shift adjustments distinct from display rounding and preserve the
display rule with published results. Calculate lateness after manual punch
corrections but before automatic shift adjustments, applying grace to the corrected,
unrounded time. Preserve all three time layers and the applied rule references;
never derive Late from an automatically rounded work-credit timestamp. Late
includes both shift-start arrival and late paid-break/lunch returns, comparing
return IN to scheduled break end. Retain per-occurrence origin/boundary detail;
the same missed duration contributes once to Unaccounted and is not added twice.
Missing/uncertain return punches remain provisional, without invented late times. Retain paid-break quantities
separately even if counted in Work. Distinguish additive timeline segments from
output breakdowns: overtime and rest-day work are subsets of total Work, not
additional hours to add again. Under the agreed policy, scheduled rest-day work
is excluded from overtime; calculate overtime daily on scheduled working days
without offsetting it against shorter days.
Unaccounted duration is uncovered scheduled time after credited work and valid
out-of-office coverage, applying the agreed break policy. Outside-schedule work
does not offset a scheduled gap; preserve interval coverage rather than netting
all Work against Expected. Include late duration in Unaccounted without adding
it twice; Late is a separate measure of the same missed time. Grace waives the
Late measure only, not the unaccounted scheduled gap. Timeline intervals remain
exclusive: yellow late spans and gray other gaps each appear once; the Unaccounted
total includes both. Do not sum Late and Unaccounted as independent absences.
Credit only valid IN/OUT intervals; retain unmatched-punch issues and mark affected
results provisional so uncertain coverage is not reported as confirmed absence.
Do not fabricate missing events. Publish is blocked until unresolved punches are
corrected or explicitly excluded with a reason and no blocking pairing issue
remains. Valid paired intervals retain their credit; no automatic monetary penalty.
Expected hours remain engine data even though the report tables omit Expected.
No inferred financial penalty may become a payroll deduction in this scope.

A reasoned exception can bypass the late OUT adjustment for a particular verified
punch. Preserve the original/corrected time, normal rule outcome and exception's
effective work-credit time with actor/reason/history; recalculate the draft only.
Do not mutate the shared rule or published snapshots. This is an attendance
correction, not a payroll or overtime-pay approval model.

A final OUT beyond the configured late-exit adjustment window is a review issue,
not automatically confirmed overtime or an instruction to extend the adjustment.
Keep the source event, affected result's provisional state and reviewed resolution
provenance. Resolve that issue before publishing; unaffected valid intervals retain
their credit. An exact end-plus-two-hours OUT is within the agreed inclusive window.

Initial authorization for Publish, Reopen and explicit schedule refresh is
active-superuser-only, enforced server-side. Broader roles/permissions are being
defined separately; do not add timekeeping-specific role models or assume an
HR/management/operator split. Preserve actor references independently of future
permission assignments.

Lifecycle and invariants:

1. Create Draft v1 for an explicit range. Draft corrections recalculate its inputs
   and totals in place; Save does not create another report version.
2. Publish checks permissions, concurrency, and blocking punch issues, then freezes
   inputs, employee labels, assignments, schedules, rule/calculation identity,
   intervals and totals atomically. Confirmed unaccounted time is displayed and
   does not block publication. Unresolved missing-punch uncertainty remains blocking;
   a verified gap must not be treated as a blocking issue merely because its
   Unaccounted duration is positive.
3. Reopen a published report with a reason to create the next Draft vN, preserving
   all published versions. Version dropdown labels are Draft vN/Published vN with
   (Current) on the current selection; older published versions are read-only.
4. Importing selected new valid punches into a published report automatically creates
   its next draft, with an import-linked reason. Update an existing draft in place.
   Do not create another draft for repeated/duplicate-only imports.
5. Keep canonical imported evidence separate from each revision's included inputs.
   Unchecked reports remain unchanged even if new punches are stored globally.
   Later explicit import/reopen may include available evidence; never auto-refresh
   a published or unchecked revision from global Punch queries during rendering.
6. Delete a never-published draft report with confirmation while retaining imports,
   punches and correction evidence. For a reopened draft use Discard draft instead;
   latest published becomes current. Never delete published versions or archive a
   report. Never reuse a discarded version number.

Import commit must atomically persist batch evidence, impact decisions and selected
report input updates, or provide an explicit failed outcome with no partial report
updates. Use idempotency and lock/check report revisions and ranges so concurrent
preview/commit or Publish/import cannot silently overwrite a report. Reject new
report ranges overlapping existing active reports or other selected new ranges;
require ranges to cover their listed log dates. Overnight timestamp-to-workdate
impact near report boundaries requires agreed tests, not naive calendar matching.

## Initial evidence retention

No automatic evidence deletion is included in the initial release. Retain original
files/rows, canonical punches, corrections/audit history and published snapshots
when reports or formats are removed from active use. Protect those records from
cascading deletion; draft removal/discard is a lifecycle operation, not a purge.
A separate retention policy will be designed later. Do not add retention jobs or
purge endpoints now.

## Boundaries for future integration

A future payroll consumer can select an explicit Published report/version by User
and work dates with units, distinct categories and reproducible evidence. No
payroll consumer/API/export is built now. Preserve every published version even
when a later draft or publication exists; future payroll reconciliation policy is
a separate design task.

Future approved leave requests may produce traceable timed out-of-office entries.
Reconcile cancellation, manual entries and duplicate credit when designing that
module. Do not introduce a request relation before its lifecycle is agreed.

Names and physical storage choices are proposals. Validate policies and constraints
in Phase 0 before migrations; immutable payloads need an explicit schema/retention
strategy and must never contain executable configuration.

## Phase 2 implementation mapping

`ConfigurationChange` implements the logical ParticipationChange and ShiftChange
records described above. Phase 2 adds ImportProfile, AttendanceImport, ImportRow,
Punch, ImportReportImpact, AttendanceReport, ReportRevision, AttendanceDay,
ReportScheduleSnapshot, ReportDayInput and ReportPunchInput. A singleton
ImportCommitLock serializes import/range creation, including an empty report table.
Original files currently use bounded binary database storage, not a mutable file
URL. Complete-export/occurrence evidence keys preserve swipe multiplicity; partial
cross-file overlaps without stable per-event IDs remain unresolved. No calculated
results, leave workflow or publication endpoint is implied by these foundation
models. Future lifecycle paths must obey their snapshot/membership and lock contracts.
