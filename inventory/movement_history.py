"""Presentation and transactional corrections for the Item stock register."""
from decimal import Decimal
from datetime import datetime

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Case, When, F, IntegerField, Q
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from core.ui import paginated_table, modal_link
from core.utils import p
from inventory.models import Item, StockMovement, MovementAudit, StockMovementPurpose


def units_text(value, unit):
    return f'{value:,} {p.plural(unit or "unit", value)}'


def price_text(value):
    whole, fraction = f'{Decimal(value):,.10f}'.split('.')
    return '₱' + whole + '.' + fraction.rstrip('0').ljust(2, '0')


def stock_text(total, item):
    if item.pack_uom and item.pack_quantity > 1:
        packs, units = divmod(total, item.pack_quantity)
        return f'{units_text(packs, item.pack_uom)} + {units_text(units, item.individual_uom)}'
    return units_text(total, item.individual_uom)


def history_context(request, item):
    records = StockMovement.all_objects.filter(item=item).select_related('item', 'user', 'supplier', 'purpose')
    query = request.GET.get('history_q', '').strip()[:200]
    kind = request.GET.get('history_type', '')
    status = request.GET.get('history_status', 'active')
    if status not in ('active', 'deleted', 'all'):
        status = 'active'
    if status != 'all':
        records = records.filter(is_deleted=status == 'deleted')
    if kind in (StockMovement.DEPOSIT, StockMovement.WITHDRAW):
        records = records.filter(movement_type=kind)
    else:
        kind = ''
    if query:
        records = records.filter(Q(supplier__name__icontains=query) | Q(purpose__name__icontains=query)
                                 | Q(remarks__icontains=query) | Q(user__username__icontains=query)
                                 | Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query))
    records = records.annotate(normalized=F('quantity') * Case(
        When(is_packed=True, then=F('pack_quantity')), default=1, output_field=IntegerField()))
    page_url = reverse('admin:inventory_item_change', args=[item.pk])
    fragment_url = reverse('admin:inventory_item_stock_history', args=[item.pk])

    def row(record):
        stamp = timezone.localtime(record.timestamp)
        date = format_html('<div>{}</div><span class="ui-cell-secondary">{}</span>{}',
                           stamp.strftime('%b %d, %Y'), stamp.strftime('%I:%M %p'),
                           format_html('<span class="ui-history-deleted-label">Deleted</span>') if record.is_deleted else '')
        unit = (item.pack_uom or 'pack') if record.is_packed else item.individual_uom
        color = 'deleted' if record.is_deleted else record.movement_type.lower()
        quantity = format_html('<div class="ui-history-quantity ui-history-{}">{}{}</div>{}',
            color, '+' if record.movement_type == StockMovement.DEPOSIT else '−', units_text(record.quantity, unit),
            format_html('<span class="ui-cell-secondary">{}</span>', units_text(record.normalized, item.individual_uom)) if record.is_packed else '')
        price = '—'
        if record.unit_price is not None:
            price = format_html('<div>{} / {}</div>{}', price_text(record.unit_price), unit,
                format_html('<span class="ui-cell-secondary">{} / {}</span>', price_text(record.unit_price / record.pack_quantity), item.individual_uom)
                if record.is_packed else '')
        url = reverse('admin:inventory_item_movement', args=[item.pk, record.pk, 'view'])
        identifier = modal_link(url, str(record.pk), title=f'View movement {record.pk}')
        return [identifier, date, quantity, price, str(record.supplier) if record.supplier_id else '—',
                (record.user.get_full_name() or record.user.get_username()) if record.user_id else '—']

    table = paginated_table(request, records, [
        {'label': 'ID', 'width': '8%'},
        {'label': 'Date & time', 'key': 'date', 'order_by': F('timestamp'), 'width': '18%'},
        {'label': 'Quantity', 'key': 'quantity', 'order_by': F('normalized'), 'width': '20%'},
        {'label': 'Unit price', 'width': '18%'}, {'label': 'Supplier', 'width': '21%'},
        {'label': 'Recorded by', 'width': '15%'},
    ], row, table_id='item-history-table', label='Item stock history', prefix='history',
        page_url=page_url, fragment_url=fragment_url, default_sort='-date', stable_order=('-pk',), fragment='movements')
    table['target'] = '#item-stock-history'
    table['sort'] = request.GET.get('history_sort', '-date') if request.GET.get('history_sort', '-date') in ('date', '-date', 'quantity', '-quantity') else '-date'
    table['page_size'] = table['page'].paginator.per_page
    return {'table': table, 'history_q': query, 'history_type': kind, 'history_status': status,
            'history_url': fragment_url, 'history_refresh_url': fragment_url + '?' + request.GET.urlencode(),
            'stock_text': stock_text(item.current_quantity, item), 'pack_text': units_text(item.pack_quantity, item.individual_uom), 'item': item}


class CorrectionForm(forms.ModelForm):
    revision = forms.IntegerField(widget=forms.HiddenInput)
    reason = forms.CharField(label='Reason for correction', widget=forms.TextInput)

    class Meta:
        model = StockMovement
        fields = ('timestamp', 'movement_type', 'quantity', 'unit_price', 'supplier', 'purpose', 'remarks')
        widgets = {'timestamp': forms.DateTimeInput(format='%Y-%m-%dT%H:%M:%S', attrs={'type': 'datetime-local', 'step': '1'}),
                   'remarks': forms.Textarea(attrs={'rows': 2}), 'unit_price': forms.NumberInput(attrs={'step': 'any', 'min': '0'})}
        labels = {'timestamp': 'Date & time', 'movement_type': 'Movement'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['revision'].initial = self.instance.revision
        self.fields['quantity'].min_value = 1
        self.fields['unit_price'].min_value = Decimal('0')
        self.fields['timestamp'].input_formats = ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M']
        self.fields['purpose'].queryset = StockMovementPurpose.objects.filter(Q(is_active=True) | Q(pk=self.instance.purpose_id))
        for field in self.fields.values():
            field.widget.attrs['class'] = (field.widget.attrs.get('class', '') + ' ui-input').strip()

    def clean_timestamp(self):
        value = self.cleaned_data['timestamp']
        original = self.instance.timestamp
        return original if value == original.replace(microsecond=0) else value

    def clean_quantity(self):
        value = self.cleaned_data['quantity']
        if value < 1:
            raise ValidationError('Quantity must be positive.')
        return value

    def clean_unit_price(self):
        value = self.cleaned_data.get('unit_price')
        if value is not None and value < 0:
            raise ValidationError('Price cannot be negative.')
        return value


class DeletionForm(forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput)
    reason = forms.CharField(label='Reason for deletion', widget=forms.Textarea(attrs={'rows': 2, 'class': 'ui-input'}))


def snapshot_values(snapshot):
    if not snapshot:
        return {}
    unit = (snapshot['pack_unit'] or 'pack') if snapshot['is_packed'] else snapshot['individual_unit']
    price = snapshot.get('unit_price')
    return {
        'Date & time': timezone.localtime(datetime.fromisoformat(snapshot['timestamp'])).strftime('%b %d, %Y, %I:%M:%S %p'),
        'Movement': snapshot['movement_type'].title(),
        'Quantity': units_text(snapshot['quantity'], unit),
        'Unit price': f'{price_text(price)} / {unit}' if price is not None else '—',
        'Supplier': snapshot.get('supplier') or '—', 'Purpose': snapshot.get('purpose') or '—',
        'Recorded by': snapshot.get('recorded_by') or '—',
        **({'Pack size': units_text(snapshot['pack_quantity'], snapshot['individual_unit']) + ' / ' + snapshot['pack_unit']} if snapshot['is_packed'] else {}),
        'Remarks': snapshot.get('remarks') or '—', 'Status': 'Deleted — excluded from stock' if snapshot.get('is_deleted') else 'Active',
    }


def audit_context(record):
    events = []
    for event in record.audit_events.all():
        before, after = snapshot_values(event.before), snapshot_values(event.after)
        changes = [{'field': field, 'before': before.get(field, '—'), 'after': value}
                   for field, value in after.items() if before.get(field) != value]
        if event.kind == 'created':
            changes = []
        audit_units = event.after.get('individual_unit', record.item.individual_uom)
        def historical_stock(total):
            size = event.after.get('item_pack_quantity', record.item.pack_quantity)
            pack_unit = event.after.get('pack_unit', record.item.pack_uom)
            if pack_unit and size > 1:
                packs, units = divmod(total, size)
                return f'{units_text(packs, pack_unit)} + {units_text(units, audit_units)}'
            return units_text(total, audit_units)
        impact = None if event.stock_before is None else event.stock_after - event.stock_before
        events.append({'impact_text': ('+' if impact > 0 else '−' if impact < 0 else '') + units_text(abs(impact), audit_units) if impact is not None else None, 'kind': event.get_kind_display(), 'actor': event.actor_name, 'when': event.changed_at,
                       'changes': changes, 'reason': event.reason,
                       'impact': None if event.stock_before is None else event.stock_after - event.stock_before,
                       'stock_before': historical_stock(event.stock_before) if event.stock_before is not None else None,
                       'stock_after': historical_stock(event.stock_after) if event.stock_after is not None else None,
                       'deleted_values': snapshot_values(event.before) if event.kind == 'deleted' else None})
    return events


def correct_movement(request, item, record_id, action):
    """Lock ordering matches deposits/withdrawals; retain original author and pack size."""
    with transaction.atomic():
        item = Item.objects.select_for_update().get(pk=item.pk)
        record = get_object_or_404(StockMovement.all_objects.select_for_update(), pk=record_id, item=item)
        if record.is_deleted:
            raise ValidationError('This record has already been deleted. Reopen its details to see the history.')
        before, stock_before, revision = record.audit_snapshot(), item.current_quantity, record.revision
        form = (DeletionForm(request.POST) if action == 'delete' else CorrectionForm(request.POST, instance=record, auto_id='id_correction_%s'))
        if form.is_valid():
            if form.cleaned_data['revision'] != revision:
                form.add_error(None, 'This record has changed. Close and reopen the form before trying again.')
            else:
                stock_after = stock_before - (before['quantity'] * (before['pack_quantity'] if before['is_packed'] else 1) * (1 if before['movement_type'] == 'DEPOSIT' else -1))
                if action != 'delete':
                    stock_after += record.signed_units
                if stock_after < 0:
                    form.add_error(None, 'This change would make current stock negative.')
                else:
                    record.is_deleted = action == 'delete'
                    record.revision = revision + 1
                    record.save()
                    MovementAudit.objects.create(movement=record, kind='deleted' if action == 'delete' else 'corrected',
                        actor=request.user, actor_name=request.user.get_full_name() or request.user.get_username(),
                        before=before, after=record.audit_snapshot(), reason=form.cleaned_data['reason'],
                        stock_before=stock_before, stock_after=stock_after)
                    from django.contrib import admin
                    admin.site._registry[Item].log_change(request, item, f'Movement #{record.pk} {action}: {form.cleaned_data["reason"]}')
                    return record, form, True
        # ModelForm validation mutates its instance; the GET/invalid summary must
        # still describe the saved record rather than these tentative changes.
        saved = StockMovement.all_objects.get(pk=record_id)
        return saved, form, False
