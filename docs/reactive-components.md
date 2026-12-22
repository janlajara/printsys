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
