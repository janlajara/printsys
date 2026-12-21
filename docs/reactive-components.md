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
