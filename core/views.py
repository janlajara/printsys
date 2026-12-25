import json
from tempfile import SpooledTemporaryFile
from urllib.parse import urlencode, urlsplit

from django.contrib import admin
from django.shortcuts import render
from django.http import FileResponse
from django.core.exceptions import PermissionDenied
from core.access import allowed
from django.urls import reverse
from django.views.decorators.http import require_GET

from core.ui import reactive_admin_view
from inventory.dashboard import dashboard_context
from inventory.forms import DashboardFilterForm
from inventory.reporting import build_report
from inventory.report_pdf import report_pdf


def export_context(filters, include_suppliers=True):
    report = build_report(filters, include_suppliers=include_suppliers)
    count = len(report['pages'])
    number = min(filters.get('export_page') or 1, count)
    params = {'start_date': filters['start_date'].isoformat(), 'end_date': filters['end_date'].isoformat(),
              'mode': 'export', 'report': filters.get('report') or 'history',
              'summary_size': filters.get('summary_size') or 6,
              'history_size': filters.get('history_size') or 8}
    if filters['category']:
        params['category'] = filters['category'].pk

    def url(page):
        return reverse('dashboard') + '?' + urlencode({**params, 'export_page': page})

    return {'export_mode': True, 'inventory_report': report, 'export_current': report['pages'][number - 1],
            'export_number': number, 'export_count': count,
            'export_options': [{'number': n, 'url': url(n)} for n in range(1, count + 1)],
            'export_previous': url(number - 1) if number > 1 else None,
            'export_next': url(number + 1) if number < count else None,
            'report_url': url(number), 'active_report': params['report'],
            'summary_size': params['summary_size'], 'history_size': params['history_size'],
            'export_pdf_url': reverse('dashboard-pdf') + '?' + urlencode(params)}


@reactive_admin_view
@require_GET
def dashboard(request):
    if not allowed(request.user, 'stock_history'):
        if request.GET.get('panel') or request.GET.get('mode') == 'export':
            raise PermissionDenied
        return render(request, 'dashboard/restricted.html', {
            **admin.site.each_context(request), 'title': 'Dashboard'})
    form = DashboardFilterForm(request.GET)
    context = {**admin.site.each_context(request), 'title': 'Dashboard', 'filter_form': form}
    is_partial = (request.headers.get('HX-Request') == 'true'
                  and request.headers.get('HX-History-Restore-Request') != 'true')

    if not form.is_valid():
        if is_partial:
            response = render(request, 'components/reactive/form_errors.html', {'form': form}, status=422)
            response['HX-Retarget'] = '#dashboard-filter-errors'
            response['HX-Reswap'] = 'innerHTML'
        else:
            response = render(request, 'admin/index.html', context, status=400)
    else:
        panel = request.GET.get('panel') if is_partial else None
        if panel not in (None, 'reports', 'summary', 'history'):
            return render(request, 'components/reactive/form_errors.html', {
                'message': 'This report section is not available. Please refresh the dashboard.'
            }, status=400)
        if form.cleaned_data.get('mode') == 'export':
            context.update(export_context(form.cleaned_data, include_suppliers=allowed(request.user, 'suppliers')))
            template = 'dashboard/export.html'
        else:
            context.update(dashboard_context(form.cleaned_data, panel=panel))
            template = f'dashboard/{panel}.html' if panel else 'dashboard/results.html'
        response = render(request, template if is_partial else 'admin/index.html', context)
        if is_partial:
            current = urlsplit(request.headers.get('HX-Current-URL', ''))
            current_path = current.path + ('?' + current.query if current.query else '')
            if current_path != context['report_url']:
                response['HX-Push-Url'] = context['report_url']
            response['HX-Trigger-After-Swap'] = json.dumps({
                'report-selected': {'report': context['active_report'],
                                    'mode': 'export' if context.get('export_mode') else 'dashboard',
                                    'filters': {'start_date': form.cleaned_data['start_date'].isoformat(),
                                                'end_date': form.cleaned_data['end_date'].isoformat(),
                                                'category': str(form.cleaned_data['category'].pk) if form.cleaned_data['category'] else ''},
                                    'summary_size': context['summary_size'],
                                    'history_size': context['history_size']}
            })

    # Full pages and fragments share a URL but must never share a cached response.
    response['Vary'] = 'HX-Request, Cookie'
    return response


@reactive_admin_view
@require_GET
def dashboard_pdf(request):
    if not allowed(request.user, 'stock_history'):
        raise PermissionDenied
    form = DashboardFilterForm(request.GET)
    if not form.is_valid():
        return render(request, 'components/reactive/form_errors.html', {'form': form}, status=400)
    report = build_report(form.cleaned_data, include_suppliers=allowed(request.user, 'suppliers'))
    output = SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode='w+b')
    try:
        report_pdf(report, output)
    except Exception:
        output.close()
        raise
    filename = f"inventory-{report['start'].isoformat()}-{report['end'].isoformat()}.pdf"
    return FileResponse(output, as_attachment=True, filename=filename, content_type='application/pdf')
