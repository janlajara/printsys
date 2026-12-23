"""Shared helpers for progressively enhanced admin pages."""

from functools import wraps
from urllib.parse import urlencode, urlsplit

from django.contrib import admin
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.urls import reverse
from django.utils.html import format_html


def modal_link(url, label, modal_id='ui-modal', css_class='ui-table-link', title=''):
    """A normal navigation link enhanced to load a reusable dialog."""
    return format_html(
        '<a class="{}" title="{}" href="{}" hx-get="{}" hx-target="#{}-body" '
        'hx-swap="innerHTML" hx-sync="#{}:replace" hx-push-url="false">{}</a>',
        css_class, title, url, url, modal_id, modal_id, label,
    )


def reactive_admin_view(view):
    """Apply normal admin protection, including full-page login for HTMX requests."""
    protected = admin.site.admin_view(view)

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.headers.get("HX-Request") == "true" and not admin.site.has_permission(request):
            # A normal redirect would insert the login page into the report panel.
            response = HttpResponse()
            response["HX-Redirect"] = reverse("admin:login") + "?" + urlencode({"next": request.get_full_path()})
            response["Cache-Control"] = "no-store"
            return response
        return protected(request, *args, **kwargs)

    return wrapped


def paginated_table(request, queryset, columns, row_formatter, *, table_id, label,
                    page_url, fragment_url, prefix='table', default_sort=None,
                    stable_order=('pk',), page_sizes=(10, 25, 50, 100), fragment=''):
    """Build a sortable HTMX table from trusted column expressions and a queryset.

    Each column has a label, optional sort key/order_by expression, and numeric
    alignment. URLs preserve other query parameters; each table owns its prefix.
    Only visible rows are formatted. Unknown totals sort last in both directions.
    """
    sort_parameter, page_parameter, size_parameter = (
        f'{prefix}_sort', f'{prefix}_page', f'{prefix}_page_size',
    )
    sortable = {column['key']: column for column in columns if column.get('key')}
    default_sort = default_sort or next(iter(sortable), '')
    sort = request.GET.get(sort_parameter, default_sort)
    if sort.lstrip('-') not in sortable or sort.startswith('--'):
        sort = default_sort
    size = request.GET.get(size_parameter, str(page_sizes[0]))
    size = int(size) if size in tuple(map(str, page_sizes)) else page_sizes[0]
    if sortable:
        expression = sortable[sort.lstrip('-')]['order_by']
        order = expression.desc(nulls_last=True) if sort.startswith('-') else expression.asc(nulls_last=True)
        queryset = queryset.order_by(order, *stable_order)
    else:
        queryset = queryset.order_by(*stable_order)
    page = Paginator(queryset, size).get_page(request.GET.get(page_parameter))

    def url(**changes):
        params = request.GET.copy()
        params[sort_parameter] = sort
        params[size_parameter] = size
        params[page_parameter] = page.number
        for key, value in changes.items():
            params[key] = value
        return page_url + '?' + params.urlencode() + ('#' + fragment if fragment else '')

    def request_url(browser_url):
        return fragment_url + '?' + urlsplit(browser_url).query

    headers = []
    for column in columns:
        key = column.get('key')
        active = key is not None and sort.lstrip('-') == key
        descending = active and sort.startswith('-')
        link = url(**{sort_parameter: '-' + key if active and not descending else key,
                      page_parameter: 1}) if key else None
        headers.append({
            'label': column['label'], 'numeric': column.get('numeric', False),
            'width': column.get('width'), 'url': link,
            'request_url': request_url(link) if link else None,
            'aria_sort': ('descending' if descending else 'ascending') if active else 'none',
            'indicator': ('↓' if descending else '↑') if active else '↕',
        })

    def page_link(number):
        link = url(**{page_parameter: number}) if number != Paginator.ELLIPSIS else None
        return {'label': number, 'url': link, 'request_url': request_url(link) if link else None,
                'current': number == page.number}

    previous = page_link(page.previous_page_number()) if page.has_previous() else None
    following = page_link(page.next_page_number()) if page.has_next() else None
    return {
        'id': table_id, 'target': '#' + table_id, 'state_prefix': prefix,
        'label': label, 'url': url(), 'headers': headers,
        'rows': [row_formatter(row) for row in page], 'page': page,
        'page_links': [page_link(number) for number in page.paginator.get_elided_page_range(
            page.number, on_each_side=1, on_ends=1)],
        'previous_url': previous['url'] if previous else None,
        'previous_request_url': previous['request_url'] if previous else None,
        'next_url': following['url'] if following else None,
        'next_request_url': following['request_url'] if following else None,
        'size_parameter': size_parameter,
        'size_request_url': request_url(url(**{page_parameter: 1})),
        'page_sizes': [{'size': option, 'selected': option == size,
                        'url': url(**{size_parameter: option, page_parameter: 1})} for option in page_sizes],
    }
