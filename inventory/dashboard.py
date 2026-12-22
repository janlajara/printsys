"""Report data shared by the full dashboard and its independently refreshed panels."""

from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit

from django.core.paginator import Paginator
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.timezone import localtime

from core.utils import pluralize_uom, to_link
from inventory.models import Item, StockMovement


def dashboard_context(filters, panel=None):
    start, end = filters["start_date"], filters["end_date"]
    category = filters["category"]
    summary_page = filters.get("summary_page") or 1
    history_page = filters.get("history_page") or 1
    summary_size = filters.get("summary_size") or 6
    history_size = filters.get("history_size") or 8
    active_report = panel if panel in ("summary", "history") else filters.get("report") or "history"

    def filtered(queryset):
        return queryset.filter(item__category=category) if category else queryset

    def report_url(**overrides):
        params = {"start_date": start.isoformat(), "end_date": end.isoformat()}
        if category:
            params["category"] = category.pk
        params.update(summary_page=summary_page, history_page=history_page, report=active_report,
                      summary_size=summary_size, history_size=history_size)
        params.update(overrides)
        return reverse("dashboard") + "?" + urlencode(params)

    context = {"report_start": start, "report_end": end, "report_category": category,
               "active_report": active_report, "summary_size": summary_size, "history_size": history_size}
    pages = {}

    if panel in (None, "reports", "summary"):
        summary = filtered(StockMovement.get_summary(start, end)).order_by("item__name", "item__id")
        page = Paginator(summary, summary_size).get_page(summary_page)
        summary_page = page.number
        context["summary_table"] = {
            "headers": ["Item", "Deposited", "Withdrawn", "Net change"],
            "numeric_columns": [1, 2, 3],
            "rows": [
                [to_link("admin:inventory_item_change", row["item__id"],
                         Item.generate_name(row["item__name"], row["item__attributes"])),
                 pluralize_uom(row["total_deposit"], row["item__individual_uom"]),
                 pluralize_uom(row["total_withdraw"], row["item__individual_uom"]),
                 pluralize_uom(row["net_quantity"], row["item__individual_uom"])]
                for row in page
            ],
        }
        pages["summary"] = page

    if panel in (None, "reports", "history"):
        history = filtered(StockMovement.get_movement_history(start, end)).order_by("-timestamp", "-pk")
        page = Paginator(history, history_size).get_page(history_page)
        history_page = page.number
        context["history_table"] = {
            "headers": ["Date & time", "Item", "Quantity", "Purpose", "Remarks"],
            "rows": [
                [format_html('<time datetime="{}" title="{}">{}</time>',
                             row["timestamp"].isoformat(), date_format(localtime(row["timestamp"]), "DATETIME_FORMAT"),
                             date_format(localtime(row["timestamp"]), "M j, H:i")),
                 to_link("admin:inventory_item_change", row["item__id"],
                         Item.generate_name(row["item__name"], row["item__attributes"])),
                 format_html(
                     '<span class="ui-quantity-action"><span class="ui-quantity">{}</span>'
                     '<span class="ui-action-badge ui-movement-{}">{}</span></span>',
                     pluralize_uom(row["quantity"], row["uom"] or "pack"),
                     row["movement_type"].lower(), row["movement_type"].capitalize()),
                 row["purpose__name"] or "—", row["remarks"] or "—"]
                for row in page
            ],
        }
        pages["history"] = page

    for name, page in pages.items():
        parameter = f"{name}_page"

        def page_link(number):
            return {"label": number, "active": number == page.number,
                    "url": report_url(**{parameter: number, "report": name})}

        context[f"{name}_pagination"] = {
            "page": page,
            "links": [page_link(number) if number != Paginator.ELLIPSIS else {"label": number}
                      for number in page.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)],
            "previous_url": report_url(**{parameter: page.previous_page_number(), "report": name}) if page.has_previous() else None,
            "next_url": report_url(**{parameter: page.next_page_number(), "report": name}) if page.has_next() else None,
            "target": f"#dashboard-{name}", "panel": name, "parameter": parameter,
            "size_parameter": f"{name}_size", "size": page.paginator.per_page,
            "size_choices": (6, 10, 25, 50, 100) if name == "summary" else (8, 10, 25, 50, 100),
            "size_params": [(key, value) for key, value in parse_qsl(urlsplit(
                report_url(**{parameter: 1, "report": name})
            ).query) if key != f"{name}_size"],
        }

        # Adapt the dashboard's existing independent report state to the same
        # renderer used by Supplier items. A report update replaces its panel,
        # keeping the tab attributes and the sibling report intact.
        pagination = context[f'{name}_pagination']
        table = context[f'{name}_table']
        widths = ('40%', '20%', '20%', '20%') if name == 'summary' else ('18%', '26%', '24%', '14%', '18%')
        table.update({
            'id': f'dashboard-{name}-table', 'target': pagination['target'],
            'label': f'Stock movement {name}', 'embedded': True,
            'empty_label': 'No movements found',
            'headers': [dict(label=label, numeric=index in table.get('numeric_columns', []), width=width)
                        for index, (label, width) in enumerate(zip(table['headers'], widths))],
            'panel': name, 'page_parameter': parameter,
            'page': page,
            'page_links': [dict(link, current=link.get('active', False),
                                request_url=link['url'] + f'&panel={name}' if link.get('url') else None)
                           for link in pagination['links']],
            'previous_url': pagination['previous_url'],
            'previous_request_url': pagination['previous_url'] + f'&panel={name}' if page.has_previous() else None,
            'next_url': pagination['next_url'],
            'next_request_url': pagination['next_url'] + f'&panel={name}' if page.has_next() else None,
            'size_parameter': pagination['size_parameter'],
            'size_request_url': report_url(**{parameter: 1, 'report': name}) + f'&panel={name}',
            'page_sizes': [dict(size=size, selected=size == page.paginator.per_page)
                           for size in pagination['size_choices']],
        })

    if panel is None:
        daily = {row["day"]: row for row in filtered(StockMovement.get_movement_by_day(start, end))}
        labels, deposits, withdrawals = [], [], []
        current = start
        while current <= end:
            row = daily.get(current, {})
            labels.append(current.isoformat())
            deposits.append(row.get("total_deposit", 0))
            withdrawals.append(row.get("total_withdraw", 0))
            current += timedelta(days=1)
        context["movement_chart"] = {
            "labels": labels,
            "datasets": [
                {"label": "Deposits", "data": deposits, "backgroundColor": "var(--color-green-400)"},
                {"label": "Withdrawals", "data": withdrawals, "backgroundColor": "var(--color-red-400)"},
            ],
        }
        context["has_movements"] = any(deposits) or any(withdrawals)

    context["report_url"] = report_url()
    context["summary_tab_url"] = report_url(report="summary")
    context["history_tab_url"] = report_url(report="history")
    return context
