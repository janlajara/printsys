# Timekeeping UI convention alignment

Reviewed 2026-12-21 against `origin/develop` at `2df0d5f` (merged UI enhancements,
including `8b7ad5c`). The local develop checkout was behind that reference at review
time. No branch merge or production UI component implementation is included here.

The interactive timekeeping mockup has been aligned with that reference. Functional
scope remains as described in the [translation plan](dtr-printsys-plan.md) and
[implementation phases](timekeeping-implementation-phases.md). This document records
reuse decisions and accepted component work for implementation, not a second UI
system. The app-wide [shared component contracts](reactive-components.md#shared-expandable-tables-interval-timelines-and-issue-indicators)
are the canonical specification for the three additions. It supersedes earlier mockup-specific dimensions/history styling where they
conflict with the shared conventions below.

The Phase 1/2 implementation now shares field/error rendering, audit history,
Material Symbol row actions, table overflow wrappers and locally staged modal
forms. Compact layouts and borderless action footers approved during review remain
supported variants. See the [component audit](timekeeping-component-audit.md) and
[local modal contract](reactive-components.md#local-staged-modal-forms).

## Existing components to reuse

| Pattern | Existing source on develop | Timekeeping application |
| --- | --- | --- |
| Application gutter/theme | `admin/base.html`, `core/admin.css`, Unfold theme in `printsys/settings.py` | Same breadcrumb/body edges; 32px desktop, 24px below 1024px, 16px at/below 640px. Blue primary and neutral base tokens, both themes. |
| Detail identity/actions | `components/forms/record_heading.html`, `detail_save.html`, `detail_actions.html` | Shift/format record title with Save at right; report version/Publish/Reopen/print actions use the same header geometry. Read-only states omit Save. |
| Lists/Add | `components/forms/list_heading.html` | Add beside list title for Import formats; persistent header while list controls update. Settings Add remains in the section toolbar, matching Inventory Settings. |
| Settings width/tabs | `components/navigation/tabs.html`, `.ui-settings-layout` | Employees/Shift schedules full-width tab row; employee table occupies left two-thirds above 1000px and full width below. Shift schedules table also uses the left two-thirds above 1000px and full width below. Import tabs use the same styling. |
| Form fields | `components/forms/admin_fieldset.html`, `.ui-editor-fields` | Two-column labeled fields, shared spacing, narrow-screen stacking and field errors. Timekeeping's start/end/computed duration group is a domain layout within this pattern. |
| Tables | `components/reactive/table_region.html`, `data_table.html`, `core.ui.paginated_table` | Shared row/header density, numeric alignment, sorting, pagination/page size, fixed widths and contained horizontal overflow. Preserve selected reports and expanded rows through fragment updates. |
| Modal | `components/reactive/modal.html`, `core/modal.js` | Standard 32rem shell, optional 40rem wide variant; native focus/Escape, loading, validation and request failure behavior. Do not create a new modal framework. |
| Modal actions | `components/forms/modal_actions.html`, `.ui-editor-actions` | Default divided sticky footer or approved `plain_footer=True` variant; Cancel then Save/Exclude/Delete. Keep out-of-office delete as confirmation only, no reason. |
| Buttons/icons | `core/admin.css`, `.ui-history-icon` | Shared height/padding/radius, outlined destructive controls and compact row icons. Keep content-sized widths as requested; do not force every button to the same width. |
| Audit | Existing `.ui-audit-list`, `.ui-audit-event`, `.ui-audit-reason` in `reactive.css` | Collapsible change history uses the existing timestamped event timeline style, with actor/reason/effective date and employee/date/version scoping. Extract a generic rendering partial from the inventory-specific presentation if needed; do not invent another audit style. |
| Data cards | `components/forms/data_card.html` | Report summary cards use the existing border/radius, muted label and numeric typography; a horizontal row is an orientation variant, not a second card system. |
| Feedback/empty/loading | `components/notifications/toasts.html`, `core/toasts.js`, `empty_state.html`, `form_errors.html`, `request_error.html`, `spinner.html` | Success toasts upper right, newest first, maximum three, five-second expiry, pause on hover/focus and manual dismissal. Inline validation/errors remain visible; no success banner at page bottom. Reuse request spinners during real server operations. |

Existing record detail breadcrumbs omit the repeated record-name leaf; the record
name belongs in H1. Parent Shift schedules/Import formats remain clickable. Create
pages retain their New entry; Timekeeping, Imports and Settings remain plain text
containers. Custom report detail retains its report-page breadcrumb and date-range
subtitle; no standalone Back button is introduced.

Mockup interactions now demonstrate shared tab semantics/keyboard navigation,
sortable/paginated lists, scoped audit events, standard dialog proportions, and
escaped/dismissible bounded success toasts. Backend integration must still use the
app's existing HTMX request/URL/history contracts and permission checks; the mockup
does not simulate real network loading or implement Django components.

## Accepted additions to the shared convention

These three patterns are now included in the app-wide design conventions. They
are used by the mockup but their production implementation remains scheduled work.
Names below are implementation targets, not existing template files; follow the
canonical shared component contracts linked above.

| Accepted addition | Contract and reuse |
| --- | --- |
| Expandable table rows (`accordion_table.html`, extending shared data tables) | Accessible row expansion, nested employee/date levels, stable column widths and numeric alignment, indentation, non-expandable rest rows, selection checkboxes independent of expansion, and preserved expansion through sorting/filtering/refresh. Used by import preview, report views and shift day groups. |
| Segmented interval timeline (`interval_timeline.html`) | Explicit start/end, segments with actual status/duration, theme-aware Tailwind color tokens, accessible labels and legend; lateness in minutes. Preserve Worked green-500/Paid break green-300, blue leave, yellow late, darker gray unaccounted than unpaid break. Reused in every report grouping. |
| Issue indicator/list tooltip (`issue_indicator.html`) | Small yellow warning icon with each issue on its own line, escaped text, keyboard/touch disclosure, and an accessible list alternative. Reuse it without introducing verbose row markers or hover-only essential information. |

The report version dropdown uses the existing select/header controls and domain
state rules; it does not need a new dropdown framework. Unsaved indicators can use
existing badges, and report input snapshots are data-model behavior rather than
new visual components. Reusing/extracting audit markup and adapting the existing
card orientation are extensions of established patterns.

## Verification for implementation

- Preserve all agreed timekeeping workflows and snapshots while adopting components.
- Verify two-thirds-width Shift schedules and employee lists, title/action
  alignment, breadcrumb links and settings widths in both themes
  and narrow layouts, including keyboard tab navigation and modal focus return.
- Use real persistent reactive regions for table loading/error recovery; sort/page
  controls must not wipe unsaved forms, report selection or unrelated table state.
- Exercise nested accordion keyboard behavior and multiline issue disclosure, plus
  midnight/mixed-status timelines. Do not rely only on screenshots.
- Existing payroll and leave-management future scope remains unchanged.
