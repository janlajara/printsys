# Timekeeping component audit

Reviewed after merging develop (`6f14fe4`). This covers the implemented Phase 1/2
pages and their shared UI dependencies. Later report calculations, timelines,
corrections and publication are not implemented yet.

## Dropdown audit

The established single-select component is a native HTML select using the shared
chevron, padding, theme and disabled-state rules in `core/static/core/admin.css`.
There is no separate custom dropdown JavaScript framework to adopt.

Reviewed these dropdowns:

- Employee modal: existing User and shift.
- Import format: delimiter, encoding, quoting, timestamp layout and event direction.
- Upload: import format.
- Shift modals: period status, punch operation and rule anchor.
- Report: selected report version.
- List/table pagination and inventory/report filters.
- Stock movement purpose, supplier, movement type and price basis.
- Access Management permission levels; relationship/multiple-choice pickers remain
  on their own shared widgets. Unfold autocomplete remains an autocomplete.

Native selects in templates and the shift editor already inherit the shared CSS.
Browser verification found the review instance still cached the pre-merge stylesheet;
the base template now refreshes that asset URL to load the standard chevron rules.
Timekeeping's form styling overwrote existing widget classes instead of retaining
them. `core.form_widgets.style_widget` now centralizes the existing app input-class
addition and preserves widget classes, attributes and validation. Timekeeping,
inventory settings, stock entry/correction and role permission forms use it.

## Components already reused

- The application shell, theme tokens, page gutters and standard button variants.
- Navigation/modal tabs and their keyboard behavior.
- Paginated/reactive tables for employees, schedules, import formats and reports.
- The shared accordion template/renderer for shift day groups and import impacts.
- The shared dialog shell and server-request modal behavior for employee and delete
  forms. Employee fields and change history use the shared rendering partials.
- Import preview selection retains its domain-specific logic around the shared
  table; it is not a second dropdown or table framework.

The approved two-thirds-width layout, compact day/period dialogs, borderless
employee/shift modal footers, employee history tab and top-right primary actions
are intentional adaptations, not inconsistencies to revert.

## Six findings resolved

| Finding | Shared implementation now used |
| --- | --- |
| Shift fields and error presentation | `editor_field.html` and `form_errors.html`; required markers and alert errors match employee/format forms. |
| Private staged modal form builder | Django-rendered templates use `local_editor.html`, `editor_field.html`, `choice_group.html` and `modal_actions.html`. `PrintsysModal.openLocal` in the existing modal controller handles native/domain validation, cleanup, Cancel/Escape and focus restoration. Domain edits remain staged until parent Save. |
| Separate shift audit markup | `shift_history` adapts immutable snapshots to `change_history.html`, showing changed before/after values, actor/time and effective date. |
| Unicode row-action glyphs | `icon_button.html` uses Material Symbols with the existing `ui-history-icon` sizing, hover/focus treatment and accessible labels. |
| Repeated shift confirmation title | The shared shell owns the dialog heading; the standalone fallback owns one page heading. |
| Missing table overflow containment | Import results, recent imports and report-input punches use `ui-table-scroll`. |

Compact 30rem day/period dialogs, paired time fields, the two-thirds shift content
width and borderless staged/employee action footers are preserved. No backend
schedule, import, calculation or report lifecycle policy changes were introduced.

## Deferred report integration

`timekeeping/templates/timekeeping/report_inputs.html` is a Phase 2 input shell. It
currently uses native disclosure elements rather than the final shared nested
accordion. Replace that shell through the already-planned Phase 4 integration;
its missing timelines, issue indicator and inline corrections are deferred work,
not newly introduced component requirements.

No new visual component library is needed. The accepted shared accordion exists;
the interval timeline and issue indicator remain planned additions. Locally staged modal forms now use the existing modal controller and reusable
rendering partials, without a second modal framework.
