# Dashboard PDF export

The **Export** text toggle beside Apply replaces the normal dashboard panels with
a report preview. Shared dates and category apply to the summary, reconciliation,
and supplier values. Apply returns to page one. Page controls run through the
entire report; Download PDF always includes every report page, independently of
dashboard row limits. Turning Export off restores normal dashboard panels.

Reconciliation includes only items with transactions in the selected period.

The current-stock appendix always includes the complete item catalogue, including
zero-stock items and items without activity. Its timestamp is separate from the
historical closing balance. All arithmetic uses individual units and the pack
conversion saved on each movement. Display uses each item's current pack size.

The summary ranks up to ten items by deposit-plus-withdrawal transaction count and
up to ten suppliers by purchase value. The
pie counts all filtered transactions; with more than six categories, the smaller
categories are combined into Other categories. Supplier purchases sum recorded
supplier deposits at `quantity * unit_price`, since a packed deposit's price is
per pack. Unpriced deposits are excluded and counted visibly; no current price or
inventory valuation is substituted. Supplier deposits are the existing model's
purchase records; there is no separate purchase-order or invoice model.

PDFs use ReportLab with bundled SIL-licensed Liberation Sans fonts, including the
peso symbol. Preview and PDF share calculations and measured page boundaries.
Item and category headings wrap, and category headers repeat on continuation
pages. Downloads spool to disk above 4 MiB. No daily movements are exported.
The downloaded document includes period/category context so it remains useful
outside the dashboard. Preview and download each read current database data;
stock changes between requests may change the resulting report.

Install the updated requirements (or rebuild the Docker image). No database
migration is needed. Tests: `python manage.py test core inventory --noinput`.
Client state checks: `node tests/reactive.test.cjs`.
