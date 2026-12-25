"""Admin-only inventory settings with independently refreshed tables and dialogs."""

import json
from functools import wraps
from urllib.parse import urlsplit

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.functions import Lower
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.html import format_html
from django.views.decorators.http import require_GET, require_http_methods

from core.ui import modal_link, paginated_table, reactive_admin_view
from core.access import allowed
from inventory.forms import ItemCategorySettingsForm, StockPurposeSettingsForm
from inventory.models import ItemCategory, StockMovementPurpose


SETTINGS = {
    'categories': (ItemCategory, ItemCategorySettingsForm, 'category'),
    'purposes': (StockMovementPurpose, StockPurposeSettingsForm, 'stock action purpose'),
}


def settings_admin_view(view):
    @reactive_admin_view
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not allowed(request.user, 'inventory_settings'):
            raise PermissionDenied
        name = request.resolver_match.url_name
        if name == 'inventory-settings-delete' and not request.user.is_superuser:
            raise PermissionDenied
        if (request.method == 'POST' or name == 'inventory-settings-add') and not allowed(request.user, 'inventory_settings', True):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return guarded


def state_url(request, name, **kwargs):
    query = request.GET.urlencode()
    return reverse(name, kwargs=kwargs) + ('?' + query if query else '')


def settings_table(request, kind):
    model, _, _ = SETTINGS[kind]
    columns = [
        {'label': 'Name', 'key': 'name', 'order_by': Lower('name'),
         'width': '32%'},
        {'label': 'Description', 'width': '68%' if kind == 'categories' else '48%'},
    ]
    if kind == 'purposes':
        columns.append({'label': 'Active', 'width': '20%'})

    def row(record):
        edit_url = state_url(request, 'inventory-settings-edit', kind=kind, pk=record.pk)
        cells = [modal_link(edit_url, record.name), record.description or '—']
        if kind == 'purposes':
            label = 'Active' if record.is_active else 'Inactive'
            cells.append(format_html(
                '<span class="material-symbols-outlined ui-status-icon ui-status-{}" role="img" aria-label="{}" title="{}">{}</span>',
                'active' if record.is_active else 'inactive', label, label,
                'check' if record.is_active else 'close',
            ))
        return cells

    table = paginated_table(
        request, model.objects.all(), columns, row,
        table_id=f'settings-{kind}-table', label='Item categories' if kind == 'categories' else 'Stock action purposes',
        prefix=kind, page_url=reverse('inventory-settings'),
        fragment_url=reverse('inventory-settings-table', kwargs={'kind': kind}),
        fragment=f'settings-{kind}',
    )
    table['refresh_url'] = reverse('inventory-settings-table', kwargs={'kind': kind}) + '?' + urlsplit(table['url']).query
    table['embedded'] = True
    return table


@settings_admin_view
@require_GET
def inventory_settings(request):
    context = {
        **admin.site.each_context(request), 'title': 'Inventory settings',
        'ui_breadcrumbs': [{'title': 'Inventory'}, {'title': 'Settings'}],
        'settings_tabs': [
            {'key': 'settings-categories', 'label': 'Item Categories', 'panel_id': 'settings-categories'},
            {'key': 'settings-purposes', 'label': 'Stock Action Purpose', 'panel_id': 'settings-purposes'},
        ],
        'categories_table': settings_table(request, 'categories'),
        'purposes_table': settings_table(request, 'purposes'),
        'can_write_settings': allowed(request.user, 'inventory_settings', True),
        'add_category_url': state_url(request, 'inventory-settings-add', kind='categories'),
        'add_purpose_url': state_url(request, 'inventory-settings-add', kind='purposes'),
    }
    response = render(request, 'inventory_settings/page.html', context)
    patch_vary_headers(response, ('HX-Request', 'Cookie'))
    return response


@settings_admin_view
@require_GET
def inventory_settings_table(request, kind):
    get_settings(kind)
    table = settings_table(request, kind)
    if request.headers.get('HX-Request') != 'true':
        return redirect(table['url'])
    response = render(request, 'components/reactive/data_table.html', {'table': table})
    response['HX-Push-Url'] = table['url']
    return response


def get_settings(kind):
    from django.http import Http404
    if kind not in SETTINGS:
        raise Http404
    return SETTINGS[kind]


def saved_response(request, kind, action='saved'):
    noun = SETTINGS[kind][2]
    notice = {'title': noun.capitalize() + ' ' + action, 'message': f'The {noun} was {action} successfully.'}
    if request.headers.get('HX-Request') == 'true':
        response = HttpResponse(status=204)
        response['HX-Trigger'] = json.dumps({'ui-modal-saved': {
            'modalId': 'ui-modal', 'tableId': f'settings-{kind}-table',
        }, 'ui-toast': notice})
        return response
    messages.success(request, notice['message'])
    return redirect(state_url(request, 'inventory-settings') + f'#settings-{kind}')


@settings_admin_view
@require_http_methods(['GET', 'POST'])
def inventory_settings_edit(request, kind, pk=None):
    model, form_class, noun = get_settings(kind)
    record = get_object_or_404(model, pk=pk) if pk is not None else None
    form = form_class(request.POST if request.method == 'POST' else None, instance=record)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            record = form.save()
            model_admin = admin.site._registry[model]
            if pk is None:
                model_admin.log_addition(request, record, 'Added from Inventory settings.')
            else:
                model_admin.log_change(request, record, 'Changed from Inventory settings.')
        return saved_response(request, kind)

    context = {
        **admin.site.each_context(request), 'title': ('Edit ' if pk is not None else 'Add ') + noun,
        'form': form, 'action_url': request.get_full_path(),
        'cancel_url': state_url(request, 'inventory-settings') + f'#settings-{kind}',
        'readonly': not allowed(request.user, 'inventory_settings', True),
        'delete_url': state_url(request, 'inventory-settings-delete', kind=kind, pk=pk) if pk is not None and request.user.is_superuser else None,
        'partial': request.headers.get('HX-Request') == 'true',
    }
    response = render(request, 'inventory_settings/editor.html' if context['partial'] else 'inventory_settings/editor_page.html',
                      context, status=422 if request.method == 'POST' else 200)
    patch_vary_headers(response, ('HX-Request', 'Cookie'))
    return response


@settings_admin_view
@require_http_methods(['GET', 'POST'])
def inventory_settings_delete(request, kind, pk):
    model, _, noun = get_settings(kind)
    record = get_object_or_404(model, pk=pk)
    if request.method == 'POST':
        with transaction.atomic():
            admin.site._registry[model].log_deletions(request, [record])
            record.delete()
        return saved_response(request, kind, 'deleted')
    count = record.items.count() if kind == 'categories' else record.movements.count()
    effect = (f'{count} linked item{"s" if count != 1 else ""} will retain stock and have no category.' if kind == 'categories'
              else f'{count} linked stock movement{"s" if count != 1 else ""} will be kept without this purpose.')
    context = {
        **admin.site.each_context(request), 'title': f'Delete {noun}', 'record': record,
        'delete_confirmation': True, 'delete_effect': effect, 'action_url': request.get_full_path(),
        'cancel_url': state_url(request, 'inventory-settings') + f'#settings-{kind}',
        'partial': request.headers.get('HX-Request') == 'true',
    }
    return render(request, 'inventory_settings/editor.html' if context['partial'] else 'inventory_settings/editor_page.html', context)
