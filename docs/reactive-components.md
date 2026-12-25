# Reactive UI components

Selected pages use the HTMX, Alpine.js, and Chart.js versions already bundled
with Unfold. There are no extra CDN scripts, npm packages, or frontend build steps.
Ordinary admin pages continue to use their existing behavior.

## Dashboard behavior

- Date and category filters refresh the chart and both tables together.
- A compact date-range dropdown applies Today, Last 7 days, This month, This year, or Last
  30 days immediately; custom dates remain editable.
- Stock summary and Movement history share a tabbed report area. Each table
  paginates independently, preserving the other table's current page.
- Each report has a Rows per page selector with options up to 100. Page sizes
  are independent, persist in the URL and during filtering, and changing a size
  resets only that report to page one. Compact defaults remain 6 summary rows and
  8 history rows; both also offer 10, 25, 50, and 100.
- This year selects January 1 through today. Full leap-year ranges are supported.
- The active report is stored in the `report` URL parameter and retained when
  filtering. Switching tabs refreshes only the report area; the chart stays in place.
  Tabs support arrow keys, Home, and End.
- Movement history combines quantity, unit of measure, and a labeled action badge
  in one Quantity column. Report descriptions have been removed.
- Report filters and page numbers live in the URL, so links can be bookmarked or
  shared. Browser Back/Forward restores the corresponding full dashboard.
- Applying filters resets both tables to page one. Pagination uses the applied
  report filters even if the inputs have since been edited.
- Reports default to the last 30 calendar days, including today. Date ranges are
  limited to 366 days to bound daily chart rendering.
- Daily charts count movements. Summary tables show quantities per item in its
  individual units; these are period changes, not current stock balances.
- Invalid filters display inline messages while the last successful report stays
  visible. A failed request also preserves the current report.
- Filters and pagination also expose ordinary GET actions and links. Date preset
  shortcuts and Unfold's layout behavior use Alpine.js.

The normal admin landing URL remains `/admin/`. A normal request returns the full
Unfold page; an HTMX request returns reports, or one table when `panel=summary`
or `panel=history`. Tab navigation uses `panel=reports` to refresh both report
panels and their tabs together. Dashboard state is no longer written to the session. The
previous session-mutating date/page POST endpoints have been removed.

## Reusing the patterns

Shared templates are under `templates/components/reactive/`; behavior and styles
are in `core/static/core/reactive.js` and `reactive.css`.

| Component | Purpose |
| --- | --- |
| `assets.html` | Loads the application stylesheet and Alpine component definitions; include once in the page's `extrahead` block. |
| `date_range.html` | Labeled start/end date fields. The enclosing form uses `dateRangeFilter`, `x-ref="dateRangeForm"`, and fields with `x-ref="start"` / `x-ref="end"`. |
| `request_status.html` / `request_error.html` | Accessible request feedback inside a `reactiveRegion` Alpine scope. |
| `form_errors.html` | Escaped field and form validation messages. |
| `empty_state.html` | Empty results with optional `empty_title` and `empty_description`. |
| `pagination.html` | GET links enhanced with HTMX targets, compact page ranges, and result counts. Each panel supplies its name, target, and page parameter. |
| `table.html` | Compact semantic tables with numeric alignment and contained horizontal scrolling on narrow screens. |
| `table_region.html` | Persistent request status/error scope for an independently updated sortable table. Include with `table` from `core.ui.paginated_table`. |
| `data_table.html` | Swappable table with optional sortable headers, pagination, page-size selection, spinner overlay, and fixed column widths. Used by Supplier items, Stock Summary, and Movement History. |
| `modal.html` | Reusable native dialog with loading, request errors, keyboard dismissal, and an HTMX fragment target. Load `core/modal.js` once. |
| `spinner.html` | Shared, reduced-motion-aware spinner used by tables and dialogs. |
| `chart.html` | Chart.js bar chart initialized by Alpine, with a theme observer and cleanup when removed. |

The dashboard template shows how to connect `reactiveRegion` to HTMX's request
lifecycle events. `hx-sync="this:replace"` on the shared region cancels earlier
requests when a newer action starts. Keep those events on a persistent ancestor
outside the swapped content. Mark the result container with `data-ui-results`
and the inline validation container with `data-ui-form-errors`.

Views can use `core.ui.reactive_admin_view` to retain normal admin protection and
send expired sessions to a full login page through `HX-Redirect`. The dashboard
returns validation fragments with HTTP 422 and `HX-Retarget` / `HX-Reswap` headers;
the shared script allows those fragments to be displayed. Follow the same response
contract when adding another reactive form.

Pagination links are synchronized with the current URL after updates so one table
cannot reset the other's page. The page parameter comes from each link's
`data-page-parameter`; the `panel` query parameter selects the fragment to return.

The CSS uses Unfold's theme variables, supports light/dark modes, and is scoped
to `ui-` component classes. New Tailwind utility names are not assumed to exist in
Unfold's compiled stylesheet.

## Reusable sortable tables

`core.ui.paginated_table` accepts a queryset, trusted column definitions, a row
formatter, a unique table ID, and separate full-page and fragment URLs. Columns
have a `label`, optional `key` and Django `order_by` expression for sorting,
optional `numeric` alignment, and optional CSS `width` (such as `35%`). The table
uses a fixed layout so columns keep their widths across pages; columns without
explicit widths share the remaining space. Pass a stable tie-break order for aggregate queries.
Only the current page's rows are formatted; sorting and pagination run in the database.

Give each table its own parameter `prefix` and ID when several appear on one page.
The helper preserves other query parameters and validates sort keys and page sizes.
Changing sort or page size resets the table to page one. Missing numeric totals
stay last in either sort direction. The optional `fragment` retains an admin tab.

Include `components/reactive/table_region.html` on the full page. Load
`core/reactive.css` and `core/reactive.js` once, through admin `Media` or the shared
assets include. The region stays in place while HTMX replaces `data_table.html`.
The table works inside an existing admin form: it creates no nested forms and
limits request parameters to its controls, leaving unsaved edit fields untouched.

For a protected fragment endpoint, use `reactive_admin_view` and `require_GET`,
check the object's normal view permission, then return `data_table.html` with the
same table context. Set `HX-Push-Url` to `table['url']` so the address always names
the full page. Normal visits to the fragment URL should redirect to that URL.
The full page must render the table during history restoration; the Supplier
change-form override shows this integration. Do not attach the dashboard-specific
`data-ui-pagination` or `data-ui-page-size` attributes to these independent controls.

The dashboard adapts its existing report pagination into this same table context,
with `target` pointing to the enclosing report panel and `embedded` suppressing a
second surface border. Its optional `panel` and `page_parameter` metadata keeps
the sibling report's state synchronized in paging links and page-size selectors.
Supplier tables target their own table ID. Both integrations use the existing
persistent request scope and the same spinner, table markup, and pagination styles.

Stock Summary widths are 40% for Item and 20% for each quantity column. Movement
History uses 18% for Date & time, 26% for Item, 24% for Quantity, 14% for Purpose,
and 18% for Remarks. Long dates and quantity badges wrap within their columns.

Loading uses a centered spinner overlay inside the table area, with dimmed rows
and no added layout space. It includes an accessible loading label and respects
reduced-motion preferences. The overlay is part of `data_table.html` and responds
to the persistent region's busy state.

The persistent region cancels superseded requests, reports failures without
replacing successful table content, and disables history snapshots of edit forms.
Expired sessions use `HX-Redirect` to show the full login page.

## Shared record tabs and forms

The shared `admin/base.html` layout places `components/forms/record_heading.html`
before model tabs on existing-record detail pages. It displays the escaped record
representation (`original`) as the page's H1. The top bar becomes a breadcrumb
navigation landmark and omits the record-name leaf on those pages. All registered
models use this layout, including Django and SSO admin models. Create, list,
dashboard, Settings, and history pages retain their existing headings.
`core/admin.css` loads globally so the title wraps and follows light/dark themes
even on models without reactive component assets. The local base layout follows
Unfold's structure and should be checked when upgrading Unfold.

`components/navigation/tabs.html` renders hash-linked tabs from `tabs` entries
with `key`, `label`, and `panel_id`. Supply a unique `tab_id`, `tab_label`, and
an enclosing Alpine `activeTab` state. Panels use matching IDs, `role="tabpanel"`,
`aria-labelledby`, and `x-show`. The shared `core/tabs.js` adds wrapping arrow-key
navigation and Home/End. Hash changes restore the selected tab; unknown hashes
fall back to the first tab. `force_first_tab` exposes form errors on the first
panel. Load the shared stylesheet and tabs script once through admin Media.

The dashboard and record tabs share `.ui-tabs` / `.ui-tab` styling. Its existing
report controller continues to handle HTMX report switching. Unfold's tab hook
uses the shared component when a ModelAdmin supplies request-scoped
`ui_detail_tabs` and `ui_force_general`; other admin pages keep native tabs.

`components/forms/admin_fieldset.html` renders a native Django admin fieldset
with `.ui-form-surface`, label/value rows, readonly values, help text, and field
errors. It preserves native bound widgets and posts to the existing admin form.
Include it for each `adminform` fieldset; desktop rows place labels alongside
controls and narrow screens stack them. Styles are opt-in and support dark mode.
`components/forms/admin_actions.html` styles Django's normal permission-aware
save/delete controls; optional `panel_key` shows them only on that panel.
The Supplier's model-specific `submit_line.html` extends shared
`admin_submit_line.html`. The optional `admin_object_tools.html` component is
available for pages that need History or View on site buttons.
These use the same `ui-button`, `ui-button-primary`, and `ui-button-danger` classes
as Settings dialogs, with `ui-actions` for their action rows. Reuse those thin
template overrides for another model to adopt the same buttons while keeping
Django's permission flags, form targets, and save action names.
Supplier create and detail pages set `ui_save_continues` so their single Save
button uses Django's native `_continue` action. Create opens the new record for
editing, and detail saves stay on that record. The separate continue/add-another
buttons are hidden on both pages. Popup saves retain the native popup response.
Pass `layout='two-column'` to `admin_fieldset.html` for equal-width columns with
labels above controls; fields retain their normal order. The variant stacks into
one column below 761px and keeps inline help, errors, readonly values, and dark mode.
Supplier forms use it on both create and detail pages.

Supplier details use these components for General and Item. Add supplier is
omitted from the detail toolbar, as is History. The Item summary is
informational, so it has no editable extra inline forms to block saving General.

## Reusing complete model forms

`core.admin_forms.DetailFormMixin` applies the shared create/detail presentation
while Django continues to bind, validate, authorize, and save its normal forms.
Item and User use `components/forms/change_form.html`; Supplier shares the same
configuration helper, fields, tabs, and button components. Set `ui_fieldset_tabs`
for named fieldset tabs, `ui_wide_fields` for full-width controls, and
`ui_summary_fields` for readonly summary fields. Inline formsets retain management
fields and their normal permissions. Validation selects the tab with errors.
Popups retain their native save handshake and expose all sections.

The User layout preserves the SSO package's registered User admin subclass and
uses the shared relationship picker for direct roles and group membership. The
Access tab uses two equal desktop columns: Groups and a bordered Roles section
with Direct roles above Inherited roles on the left, and a separate bordered
Effective access section on the right. Only granted areas appear, with an empty
state when none apply. `core/user_access.js` listens to the shared pickers’ native
change events and previews pending inherited roles and permissions through a
superuser-only read-only endpoint. Preview responses never save assignments;
aborted/stale responses cannot overwrite newer selections. Editable group and role fields use
full-width searchable chips to assign existing records. Groups and Direct roles
open their selector by clicking the field or the plus button inside its right edge;
the same native button supports keyboard access. Password changes use the reusable dialog and delegate to
Django's native password view for validation, audit logging and session updates;
ordinary navigation still has a full-page fallback. SSO metadata retains its
readonly fields and native inline validation. Both create and detail pages have
one Save button using `_continue`.

Item category changes rebuild attribute inputs from escaped JSON metadata with
`core/item_form.js`, retaining values for shared keys. Bound forms use the posted
category when displaying validation errors. The read-only Suppliers summary
uses the shared paginated table, fixed widths, spinner and pack/unit equivalents.
Its fragment endpoint preserves unsaved Item fields. Stock History uses a read-only register with audited correction dialogs.
Stock History write permits corrections; voiding remains superuser-only.
Set `ui_title_actions` to place native detail actions beside the record heading
instead of in the tab row. `ui_action_variants` maps action URL suffixes to shared
button variants. Item uses `deposit` and `withdraw`, with Tailwind green/red theme
tokens, tinted backgrounds, and hover/focus/dark states. Narrow layouts wrap the
actions beneath the title. Action URLs and permission filtering remain native.

Item forms use the shared `two-column` field layout. Every field, including Name
and Attributes, occupies one column. Attribute inputs stack within their column.
Fields stack on narrow screens. On detail pages, the General section
places the form beside a reusable `data_card.html` sidebar, with full packs and
remaining individual units calculated using integer quotient/remainder from the
existing stock balance. For example, 12,250 sheets at 500 per ream show 24 reams
+ 250 sheets in one combined display. Exact packs retain an explicit zero remainder. Items without pack
configuration show individual units only. Validation errors keep the card tied to
the saved unit configuration. Create pages show the form without a stock card.
The sidebar stacks below the form on narrow screens; other models keep their
existing layouts. `ui_sidebar_cards` maps a form-section key to a card with `id`,
`title`, `stats` (label/value/unit), and optional `footer`. Cards also support
`combined` statistics, equivalent-price `secondary` text, an `empty_message`, and
`details` label/value rows with optional links. Supplying `stack_id` and
`related_cards` renders `data_card_stack.html`, allowing one out-of-band swap to
refresh the complete sidebar.

The Item detail sidebar places Latest price below Current stock. It uses the most
recent active, priced deposit by movement date and primary key, displaying its date
and supplier (or “Not recorded”). Newer unpriced deposits are skipped; deleted
movements are excluded. Packed prices are normalized using the movement's saved
pack size, then shown per current pack and individual unit. Items without packs
show the individual price only. No qualifying deposit displays “No price recorded”.
Create pages omit both cards.

## Inventory navigation and Settings

The Items and Suppliers change lists use `core.admin_tables.ReactiveAdminTableMixin`
to render Django's native ChangeList through the shared table component. It keeps
admin permissions, escaped display cells, record links, popup selection, bulk
actions when enabled, and the Items search/category filter. Items and Suppliers
disable bulk actions, so their tables have no selection checkbox column.
Sorting, pagination and page sizes
replace only the results; `core/admin_table.js` preserves search/filter state and
reinitializes Unfold bulk selection after replacement. The mixin accepts column
widths and numeric-column names on each ModelAdmin. Native filter navigation and
bulk-action POSTs retain their usual admin behavior.

Inventory is a collapsible sidebar group with text-only Items, Suppliers, and
Settings links. The old navigation tabs between inventory models are removed;
individual record tabs (such as a supplier's Item tab) remain. Settings requires Inventory settings read. Its page and table fragments permit
read-only viewing, create/edit operations require write, and deletion remains
superuser-only. Legacy category/purpose admin routes enforce the same policy.

Inventory Settings combines Item Categories and Stock Action Purpose. Each section
uses the shared table with its own sorting, pagination, spinner, and page size.
`state_prefix` lets the shared script merge current sibling-table parameters into
links and refresh requests. The Add links use `data-ui-state-link` to carry the
current table state into dialogs. Saving or deleting refreshes only the affected
table, including clamping its page after the last record on a page is deleted.

Category forms preserve the existing Attributes field. Writes use normal Django
validation, CSRF protection, transactions, and the admin audit log. Deleting a
category clears linked items' category without deleting their stock. Deleting a
purpose clears its reference on existing stock movements without deleting them;
the confirmation explains these effects before the POST.

## Reusable reactive dialogs

Include `components/reactive/modal.html` once and load `core/modal.js` alongside
the shared stylesheet. The default modal ID is `ui-modal`; override `modal_id` to
reuse it elsewhere. `core.ui.modal_link(url, label, modal_id)` creates a normal
link enhanced to request content into `#<modal_id>-body`. Use the same target and
`hx-sync="#<modal_id>:replace"` for other dialog openers.

Return a fragment with `data-modal-title` and a normal CSRF-protected POST form,
enhanced with `hx-post`, `hx-target`, and `hx-swap="innerHTML"`. Return a full
editor page for ordinary navigation. Validation responses use HTTP 422 and remain
inside the dialog. Other failures keep the current content and show a retryable
error. Close/Cancel buttons use `data-ui-modal-close`; Escape uses native dialog
behavior. Closing cancels an outstanding dialog request, and superseded responses
cannot clear the current request's loading indicator.

On success, return HTTP 204 with an `HX-Trigger` event such as:

```json
{"ui-modal-saved": {"modalId": "ui-modal", "tableId": "settings-categories-table"}}
```

The shared dialog closes, and a table with `refresh_url` reloads when that event's
`tableId` matches its ID. The table continues using its persistent request scope.
This contract keeps CRUD, dialog lifecycle, and table rendering independent of
the underlying model or page. Both dialogs and tables use overlay spinners that
add no layout space and respect reduced-motion preferences.

## Local verification

The fixture-backed dashboard tests load the project's categories, purposes, and
items in an isolated test database, then exercise packed deposits and withdrawals.
To seed the local development database before running the suite:

```bash
docker compose -f docker-compose.dev.yml exec django python manage.py loaddata fixtures/itemcategory.json fixtures/stockmovementpurpose.json fixtures/item.json
docker compose -f docker-compose.dev.yml exec django python manage.py test --noinput
docker compose -f docker-compose.dev.yml exec --user "$(id -u):$(id -g)" django python manage.py collectstatic --noinput
```

After changing JavaScript or CSS, collect static files and reload the browser.
The Docker build also collects static assets for deployment.
If template edits do not appear under Gunicorn, restart the local Django container
with `docker compose -f docker-compose.dev.yml restart django` to clear its template
cache.


Item stock actions use the shared modal and `item/stock_action_editor.html`, with
`data-modal-size="wide"` opting into a 40rem dialog. Links retain full-page fallbacks.
`core/stock_action.js` previews full packs plus remaining units, equivalent prices,
total deposit worth, and stock after the operation. Switching price basis converts
the entered value. Blank prices remain unknown rather than becoming zero.
The server validates the same inputs, serializes modal actions with an item row lock,
and saves both quantities atomically. Prices retain the existing per-movement-unit
meaning (pack price for packed rows; individual price for individual rows), using
Decimal and ten fractional digits in storage; reports continue to format currency
at the display boundary. Date/time input is applied to both movement records.
Successful HTMX responses replace the stock and latest-price card stack via out-of-band
swaps and close the dialog after swapping; unsaved item form edits remain intact.
Validation responses return 422 inside the open modal. Existing history inline edits
are preserved rather than replacing the parent form after a stock operation.


Success notifications use `components/notifications/toasts.html` and
`core/toasts.js` / `core/toasts.css`, loaded once by the admin base template.
Django success messages are consumed once as hidden, escaped plain-text seeds;
other message levels retain their existing inline display. This covers standard
model create/update/delete and bulk admin successes without changing redirects.
Reactive stock and Inventory settings successes emit `ui-toast` with `title` and
`message` alongside their existing close/refresh events. The stock action no longer
inserts an inline success notice. No success toast is emitted for validation failures.
To reuse, dispatch `ui-toast` with `{title, message}` or return that payload in an
HTMX trigger header. Strings are inserted with `textContent`, never as HTML.
Toasts appear at the upper right, stack newest first (up to three), dismiss after
five seconds, pause while hovered or keyboard-focused, and support manual dismissal.
The region announces additions politely without moving keyboard focus. Styles include
dark mode, a mobile inset, and reduced-motion support.

Item Stock History uses the shared `data_table.html` and reactive region behavior,
with fixed column widths, overlay spinner, search, movement/status filters, sorting,
and pagination/page size. `stock_history_inline.html` keeps an empty, read-only
Django formset for native form compatibility; movement corrections are saved separately.
The leftmost ID links open movement details for both roles. Admins can open the
correction modal from those details; non-admins have read-only access.
The endpoints enforce active user/view access, superuser-only corrections/deletion,
CSRF, item scoping, and allowed methods. Local modal tabs reuse the shared tabs without
changing the Item page hash. Save/Delete buttons and success toasts use shared components.

`StockMovement.objects` and reverse movement managers include active rows only;
`all_objects` is reserved for the register and audit lookup. Dashboard joins explicitly
filter `is_deleted=False`, so retained deletions do not affect current stock, supplier
purchase totals, or reports. Correction/deletion transactions lock the Item and movement,
reject stale revisions, require a reason, and reject negative resulting stock. The original
author, recorded unit basis, and historical pack size cannot be changed through the form.
Creation snapshots are recorded for new movements; pre-existing/imported rows are not
given fabricated history. Their first correction records the complete original snapshot.

`MovementAudit` captures actor identity/name, server time, full before/after snapshots,
reason, and stock before/after. Related names and decimal prices are stored in snapshots
so later supplier/purpose/user changes do not erase historical context. Audit events have
no editing endpoints and existing events cannot be saved again. Soft deletion retains the
movement and its events; the Deleted records filter opens its details and timeline.
If an Item is removed through the existing native delete flow, audit snapshots remain
even after the movement relationship is cleared. Past changes/deletions made before
this feature cannot be reconstructed.

Successful Deposit/Withdraw/correction/deletion responses refresh both data cards,
register, and toast without replacing the parent Item form. Background register refreshes
preserve the active tab; table navigation pushes filter/pagination state into the URL.
`core/stock_history.js` previews a correction's stock impact, and the server recalculates
and validates it while holding the Item lock. The main Item Save action cannot modify
movement rows through crafted inline form fields.

Individual-only deposits automatically use the individual price basis and disable the pack option. Any existing pack price is converted to its individual equivalent; entering packs re-enables the pack choice. Server validation also rejects a pack price basis when only individual units are deposited.

Model detail pages share a title row with Save at the far right. The title and
Item Deposit/Withdraw actions stay grouped on the left and wrap on narrow screens.
`detail_save` uses Django's native submit-row permission and visibility rules; its
external button targets the model form and saves with `_continue` when viewing is
permitted. The bottom submit row retains Delete and custom actions, with Save
variants omitted on detail pages. Create pages and popup saves retain their existing
placement. Read-only detail pages have no Save button.

All model lists use `list_heading.html` and the same `ui-record-title` and header
layout as details. The plural model name appears above the list, with a single
“Add” link at the right when native add permission permits it. The link preserves
list filters, popup selection, and `to_field` parameters using Django's admin tag.
The global change-list wrapper removes Add from the top navigation. Reactive list
responses replace only results, keeping this title/action row in place.

Inventory Settings uses the shared tab component in a full-width navigation row.
Each tab displays its table in the left two-thirds of the available content width,
leaving the right third open; tables use full width below 1000px. Tab keys match
the existing `settings-categories` and `settings-purposes` fragments, so deep links
and table navigation retain the selected section.
Both tables keep their independent reactive pagination and sorting. Settings and
Deposit/Withdraw share `modal_actions.html`, `ui-editor-fields` for field spacing,
and `ui-editor-actions` for the divided, sticky modal footer. The existing shared
modal shell retains its centered layout, loading overlay, and focus behavior.
Stock editors still opt into the wider modal; Settings uses the standard width.

All pages beside the sidebar share `admin/base.html`; the custom-page
`unfold/layouts/base_simple.html` extends that shell without model headings/tabs.
Navigation, body, messages, and footer use `ui-page-gutter`, controlled by one
`--ui-page-gutter` variable: 32px desktop, 24px below 1024px, and 16px at 640px or
below. The shared page container uses the available width rather than breakpoint
max-widths, so Items, Suppliers, Dashboard, and Settings retain the same edges.
Internal card padding and intentionally narrow editor forms remain component rules.

Users, Groups and Roles lists share Admin → Access Management. Permission-filtered
navigation tabs use the shared tab component and reactive admin table adapter.
Each tab uses the Inventory settings bordered section and table header with Add;
the table occupies the left two-thirds above 1000px and full width below it.
Canonical tab URLs retain search, sorting and pagination; legacy list links redirect
to the matching tab. Detail and create forms retain their existing routes.
Inventory and Admin share the same submenu styling and highlight only the
current page. User detail combines account and personal fields in Account
settings with First name and Last name first; Account settings uses two-thirds
width above 1000px. Access fills the content width with two equal columns,
stacking below 1000px. Group and role assignment fields fill their column. Unfold switches retain their native track
and thumb geometry; square sizing applies only to ordinary checkboxes.
Create pages retain their current form width.


## Admin access forms and reusable relationship picker

Admin is the last sidebar group and contains Access Management, whose Users,
Groups and Roles tabs are permission-filtered. Groups use a two-thirds editor/member field and one-third role sidebar;
Role details use the left two-thirds for metadata and the bordered permission
matrix. Both stack to full width on narrow screens. Save stays in the heading;
Delete group/role stays in the footer and uses the shared confirmation dialog.

`RelationshipPicker(collection, mode)` in `core/access_forms.py` provides compact
lists with a Manage dialog and searchable chips for users, groups and roles.
Group Members uses the same full-width chips and field-click selector as User
Groups and Direct roles, configured with `RelationshipPicker('users')`. Its template lives at
`core/templates/components/forms/relationship_picker.html`; JavaScript and styles
live in `core/static/core/relationship_picker.js` and `core/static/core/access.css`.
All chip pickers have a plus button inside the right edge, vertically centered
beside wrapping chips. Clicking the field also opens the selector. The plus
selects existing records; related-object creation shortcuts remain absent.
`configure_relationship_pickers` runs on the final admin form to remove related
object creation wrappers, including wrappers regenerated by Django form subclasses.
Both modes retain the native multiple-select form payload, stage edits until the
parent Save, and share authorization, search and validation behavior. Search is
paginated and superuser-only. Large initial choice sets are bounded; without
JavaScript, Load all choices opts into a complete native selector. Read-only
assignments have no editing controls. See [access control](access-control.md) for
permissions, audit records, rollout and verification.


Disabled native inputs, selects and textareas share the state styles and light/dark
color tokens in `core/static/core/admin.css`, loaded by the app base template.
Keep widget classes when adding `ui-input`: Unfold selects depend on their
`appearance-none` utility to suppress the browser arrow beside the widget icon.

Standard single-select dropdowns share the chevron rules in `core/admin.css`,
covering detail forms, modals, filters, pagination, price units and permission
levels. The shared SVG replaces both browser arrows and Unfold’s adjacent icon,
with light/dark colors and reserved right padding. Multiple/size listboxes and
Select2 autocomplete widgets retain their own behavior. Preserve existing widget
classes when adding app input styling.
Use `core.form_widgets.style_widget(widget)` when styling a custom Django form.
It adds the app input class while retaining widget classes, attributes, choices,
validation and rendering. Timekeeping forms, inventory settings and movement forms,
and role permission selects share this helper. Native template/JavaScript selects
use `ui-input` and inherit the same global dropdown rules; do not add a second
chevron or replace a relationship/multi-select widget with a single select.

## Shared expandable tables, interval timelines, and issue indicators

These three components are accepted app-wide design conventions. Phase 1 provides
`accordion_table.html` and `core/accordion.js` with a dynamic renderer used by the
staged shift editor. Nested import/report integrations remain in later phases.
The interval timeline and issue indicator are still delivery targets, not existing
production templates; follow the timekeeping implementation plan. Reuse the existing Unfold tokens, HTMX/Alpine assets, tables, buttons,
loading/error scopes and modal framework. No new frontend framework or build step.

| Component target | Purpose | Initial consumers |
| --- | --- | --- |
| `components/reactive/accordion_table.html` | Semantic data table with expandable detail rows, including nested levels | Shift day groups; import preview report groups; attendance employee/date groups |
| `components/reactive/interval_timeline.html` | Compact proportional timeline of classified time intervals | Expanded attendance rows in Per Employee and Per Day views |
| `components/reactive/issue_indicator.html` | Compact warning indicator with individually readable issue messages | Attendance employee/date rows and their review filters |

### Expandable table contract

Extend the shared table/region conventions instead of creating an independent
sorting, pagination, selection or request framework. Keep ordinary data tables as
the default when row details are unnecessary.

- Context supplies a unique table ID, column definitions/widths/numeric alignment,
  stable row keys, escaped labels/cells, optional actions and selection controls,
  `expandable` state, and detail content or an authorized detail-fragment URL.
  Detail content is rendered from trusted templates, never untrusted HTML strings.
- Each expandable row has a native button with a meaningful name, stable ID,
  `aria-expanded` and `aria-controls`. Render details in a separate table row whose
  cell spans every visible column. Hide collapsed content from keyboard and screen
  readers. A visual chevron indicates state; whole-row pointer activation is an
  enhancement, not the only interaction.
- Enter/Space toggles the trigger. Keep native focus order; buttons, links, inputs
  and selection checkboxes perform their own actions without toggling expansion.
  Checkbox selection and expansion are separate state values.
- Support nested groups through unique IDs and consistent indentation. Related
  employee/date duration columns align, and all expanded content shares the same
  left indent and right padding. Do not visually invent a second table header if
  the nested data has the same columns; retain accessible column associations.
- Non-expandable rows have no chevron or expansion button. A rest day without hours
  is an example; a scheduled day with missing punches still needs review details.
- Expansion mode is configurable per table (single open row or multiple). Preserve
  expansion by row key, not index, through sort/filter/page and HTMX refreshes;
  keep off-page state without rendering off-page details. Do not reopen another row
  when sorting changes order. Selection must not disappear during fragment updates.
- Each table retains its independent query-parameter prefix, existing sort/page-size
  behavior, empty state, loading overlay and retryable error behavior. Newer requests
  supersede stale responses. When replacing a focused trigger, restore focus to its
  equivalent trigger or the nearest surviving control.
- Constrain horizontal overflow to the table wrapper at narrow sizes. Keep focus
  rings visible and avoid nested page-level scrolling containers.

Settings uses an explicit width choice rather than forcing all tables to be narrow.
Employee/configuration lists, including **Timekeeping / Settings / Shift schedules**,
use the left two-thirds pattern above 1000px and full width below, respecting the
shared page gutter. Other tables may opt into full width where their page requires
it; this does not change existing Inventory Settings or employee-list widths.

### Segmented interval timeline contract

This is a presentation component; the attendance calculation engine supplies the
intervals and durations. The component must not infer attendance, leave entitlement,
publication readiness, or payroll treatment.

- Context supplies a unique ID, accessible label, start/end instants, timezone,
  ordered non-overlapping segments, stable category identities/display labels,
  counted durations and display-unit rules. End can be on the next date; never
  normalize overnight periods into a negative or zero-duration day.
- Segment widths represent elapsed time relative to the displayed range. Use one
  thin horizontal bar (timekeeping default 24px) with clear start/end labels. Do
  not turn zero durations into visible credited segments or assign gaps a status
  without an explicit engine result. Handle an empty/invalid range with a concise
  empty state, not division by zero.
- Use explicit theme-aware CSS token mappings rather than constructing Tailwind
  classes that may not exist in Unfold's compiled stylesheet. Timekeeping maps
  Worked to green-500, Paid break to green-300, leave to blue, Late to yellow,
  Unaccounted to gray darker than Unpaid break. Preserve the agreed tokens in both
  report groupings; keep adequate text contrast in each theme.
- Never depend on color alone: accessible segment descriptions contain start/end,
  status and duration; a wrapping legend includes each status and total. Preserve
  separate leave identities in data even when summary tables combine Leaves.
- Late has no warning icon or duration text inside its bar; its legend uses minutes.
  Other segment labels appear only if they fit; never hide essential information
  when a segment is too small. Tooltips supplement accessible text/legend.
- Use only actual statuses (Worked, Paid break, Unpaid break/lunch, Late,
  Unaccounted, or the full out-of-office classification). No explanatory invented
  statuses such as “within leave span.” Share the same renderer in all views.
- Keep labels/legend readable on narrow screens, respect reduced motion, and avoid
  animations or input controls that imply this display edits attendance.

### Issue indicator and multiline disclosure contract

- Context supplies a unique ID, an escaped issue list with stable identities and
  messages, severity/accessible name and optional detail target. Do not infer
  issues from a yellow color or from formatted duration strings. An empty list
  renders no warning indicator.
- Default timekeeping presentation is a small yellow warning-icon badge beside
  the employee name. Use the established icon sizing/focus treatment and avoid a
  verbose Needs review label or an extra table column.
- Show one issue per line using an actual list or preserved line breaks; messages
  wrap independently. Bound the disclosure to the visible page and prevent
  clipping by table scroll/surface containers or nested accordions.
- Hover and keyboard focus reveal the supplemental tooltip. Escape dismisses it;
  it remains available while the pointer moves over its content. Provide touch/
  click disclosure and a screen-reader-readable issue list/description, so review
  information is not hover-only. Keep interactive actions outside tooltip content.
- The accessible name conveys that issues exist; associate the list/description
  with the trigger. Announce changed issue counts politely without moving focus.
  Escape all messages; no HTML insertion from imported files or error text.
- The server owns issue generation and publication-blocking decisions. Requires
  review filtering, row indicators and publication validation use the same issue
  data; rendering the tooltip must not change domain state.

### Delivery and acceptance

Implement the expandable-table foundation in Phase 1 and reuse it in the Phase 2
import preview. Phase 3 supplies tested interval/issue data only, with no new page.
Implement the shared timeline and issue disclosure in Phase 4 and reuse all three
in the Phase 5 report workflow. Phase 6 validates them end to end.

Acceptance covers keyboard and touch use, focus after fragment swaps, independent
selection/expansion, nested column alignment, two-thirds-width shift lists, narrow and
light/dark layouts, multiline messages, escaped content, zero/overnight intervals,
and preservation of report state during refresh. Add meaningful shared-component
interaction tests and domain engine tests; avoid page-specific copies of these
components or tests that only check duplicated markup.

## Shared change history and editor sidebar

`components/history/change_history.html` renders the stock movement audit timeline
and the timekeeping employee history. Supply `events` with `kind`, `actor`, `when`,
optional `effective`, and `changes` containing `field`, `before`, `after`. Optional
`reason`, `deleted_values` and stock-impact fields preserve movement history details.
Text is escaped and line breaks in values use the existing audit-diff styles.
`empty_message` customizes the empty state. Adapt domain snapshots to this context;
do not duplicate the audit markup or present unchanged current form values as history.

`ui-editor-history-layout` places a form in the left two-thirds and audit history
in the right third, stacking below 800px. The shared modal's `extra-wide` size is
72rem maximum, bounded by viewport insets. `ui-editor-date-pair` groups effective
start/end fields. `components/forms/editor_field.html` shares labels, errors,
help text and inline checkbox presentation. This layout also applies to full-page
fallback forms; it does not couple history rendering to an editing endpoint.

Timekeeping's employee editor uses the existing `wide` (40rem) modal, keeping its
effective-date fields side by side. Its Details and Change history tabs reuse
`components/navigation/tabs.html` with `local_tabs=True` and `core/tabs.js`, as in
stock movement. Details is selected on opening and validation responses; switching
tabs uses `x-show` so unsaved edits remain intact. Save/Cancel belong to Details,
while the read-only history tab has Close. Tab changes do not alter the page URL. It retains the shared history renderer
and stored audit records; the optional sidebar/extra-wide layout remains available
for other editors that need it.

Shared modal editor labels omit trailing colons and mark required non-checkbox
fields with `*`. Form-level validation uses `ui-field-error` with `role="alert"`.
The shared modal's initial-focus selector skips disabled and readonly fields,
including controls disabled through a fieldset, and targets an editable control.


Timekeeping's employee modal separates tabs from the Details form by 1.25rem;
Change history uses the shared audit renderer's equivalent top spacing. Include the
scoped event count in the tab label, e.g. `Change history (2)`, matching stock
movement. The shared form footer accepts `plain_footer=True` for borderless,
non-sticky actions; existing editors retain their default footer behavior.
Shift day/period editors reuse the shared modal shell with `compact` (30rem) sizing,
inline checkboxes and paired start/end controls. Shift detail content uses the left
two-thirds above 1000px and full width below; header actions remain at top right.

The shared accordion template now accepts `selection_column=True` and optional
`selection_name` (default `selected`). Include a selection heading in `columns`;
rows supply `key`, `selected` and `enabled`. Checkboxes expose `data-ui-row-select`
and remain independent of expansion triggers. Column `width` is honored for stable
report impact layout. Import-specific behavior lives in `timekeeping/imports.js`.


## Local staged modal forms

`components/forms/local_editor.html` renders forms that edit parent-page state
before the parent Save. It uses `editor_field.html`, `form_errors.html` and the
existing `modal_actions.html` with `plain_footer=True`. The shift editor's day,
period and adjustment templates provide domain fields through that wrapper.
`choice_group.html` renders accessible checkbox groups using `ui-choice-grid`;
`icon_button.html` renders native buttons with Material Symbols and the existing
`ui-history-icon` styling. Inputs retain the standard dropdown widget/styles.

Call `PrintsysModal.openLocal({template, title, size, values, onSubmit, restoreFocus})`
from `core/modal.js`, passing the ID of an inert HTML template containing the local
form. Values populate native controls, including checkbox groups. `onSubmit` is a
synchronous local state update: throwing an error keeps the form open with an
alert and retains its values. Native required/time validation runs first.
Cancel/Escape never submit; the existing close lifecycle clears the editor and
restores the triggering control through `restoreFocus` (or the connected opener).
A resolver supports parent re-rendering that replaces the original button. Use
`message` for text-only confirmations, never injected HTML. No server write occurs
until the parent form is saved. Server/HTMX dialogs retain their existing flow.

Shift change history now uses the common audit renderer via a snapshot adapter;
labels, schedule names, periods and adjustment rules come from retained before/after
payloads rather than current editable configuration. Table overflow wrappers apply
to import-result, recent-import and report-input tables as well as the shared lists.
