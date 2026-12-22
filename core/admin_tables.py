"""Adapt Django admin change lists to the shared reactive table renderer."""

from urllib.parse import parse_qs, urlencode, urlsplit

from django.contrib.admin.templatetags.admin_list import items_for_result, result_headers
from django.utils.cache import patch_vary_headers
from django.utils.safestring import mark_safe
from django.utils.text import capfirst

from core.ui import reactive_admin_view


class ReactiveAdminTableMixin:
    change_list_template = 'components/reactive/admin_change_list.html'
    reactive_page_sizes = (10, 20, 25, 50, 100)
    reactive_column_widths = ()
    reactive_numeric_columns = ()

    def get_urls(self):
        urls = super().get_urls()
        name = f'{self.opts.app_label}_{self.opts.model_name}_changelist'
        for pattern in urls:
            if pattern.name == name:
                # Guard session expiry before the native admin redirect can be
                # inserted into an HTMX target instead of opening the login page.
                pattern.callback = reactive_admin_view(pattern.callback)
        return urls

    def get_changelist(self, request, **kwargs):
        base = super().get_changelist(request, **kwargs)
        choices = self.reactive_page_sizes

        class TableChangeList(base):
            def get_filters_params(self, params=None):
                lookups = super().get_filters_params(params)
                lookups.pop('page_size', None)
                return lookups

            def get_results(self, request):
                size = request.GET.get('page_size', str(self.list_per_page))
                if size in tuple(map(str, choices)):
                    self.list_per_page = int(size)
                super().get_results(request)

        return TableChangeList

    def reactive_table(self, request, cl):
        page = cl.paginator.get_page(cl.page_num)
        page.object_list = cl.result_list
        table_id = f'{self.opts.model_name}-list-table'
        target = f'#{table_id}-results'

        def url(**changes):
            return request.path + cl.get_query_string({'p': page.number, 'page_size': cl.list_per_page, **changes})

        headers = []
        has_actions = 'action_checkbox' in cl.list_display
        widths = iter(self.reactive_column_widths)
        for field, header in zip(cl.list_display, result_headers(cl)):
            checkbox = field == 'action_checkbox'
            link = request.path + header['url_primary'] if header.get('sortable') else None
            if link:
                params = parse_qs(urlsplit(link).query)
                params.update(p=['1'], page_size=[str(cl.list_per_page)])
                link = request.path + '?' + urlencode(params, doseq=True)
            width = 5 if checkbox else next(widths, 20) * (.95 if has_actions else 1)
            headers.append({
                'label': 'Select' if checkbox else capfirst(header['text']), 'checkbox': checkbox,
                'numeric': field in self.reactive_numeric_columns,
                'width': f'{width:g}%', 'url': link, 'request_url': link,
                'aria_sort': ('ascending' if header.get('ascending') else 'descending') if header.get('sorted') else 'none',
                'indicator': ('↑' if header.get('ascending') else '↓') if header.get('sorted') else '↕',
            })

        # Let Django retain escaping, display methods, record/popup links, and
        # action checkboxes. Only its generated outer td/th tags are replaced.
        rows = [[mark_safe(str(cell).partition('>')[2].rpartition('</')[0])
                 for cell in items_for_result(cl, record, None)] for record in cl.result_list]
        return {
            'id': table_id, 'table_html_id': 'result_list', 'target': target,
            'label': str(self.opts.verbose_name_plural).capitalize(), 'headers': headers, 'rows': rows,
            'page': page, 'url': url(),
            'page_links': [dict(label=number, current=number == page.number,
                                url=url(p=number) if number != cl.paginator.ELLIPSIS else None,
                                request_url=url(p=number) if number != cl.paginator.ELLIPSIS else None)
                           for number in cl.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)],
            'previous_url': url(p=page.previous_page_number()) if page.has_previous() else None,
            'previous_request_url': url(p=page.previous_page_number()) if page.has_previous() else None,
            'next_url': url(p=page.next_page_number()) if page.has_next() else None,
            'next_request_url': url(p=page.next_page_number()) if page.has_next() else None,
            'size_parameter': 'page_size',
            'size_request_url': request.path + cl.get_query_string({'p': 1, 'page_size': None}),
            'page_sizes': [dict(size=size, selected=size == cl.list_per_page) for size in self.reactive_page_sizes],
        }

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context=extra_context)
        context = getattr(response, 'context_data', None)
        if context is not None and 'cl' in context:
            table = self.reactive_table(request, context['cl'])
            context['reactive_table'] = table
            if (request.method == 'GET' and request.headers.get('HX-Request') == 'true'
                    and request.headers.get('HX-History-Restore-Request') != 'true'):
                response.template_name = 'components/reactive/admin_results.html'
                response['HX-Push-Url'] = table['url']
            patch_vary_headers(response, ('HX-Request', 'HX-History-Restore-Request', 'Cookie'))
        return response
