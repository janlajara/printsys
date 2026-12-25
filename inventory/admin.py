import json
from decimal import Decimal

import inflect

from django.contrib import admin
from django import forms
from core.form_widgets import style_widget
from django.shortcuts import redirect
from django.urls import path, reverse, reverse_lazy
from django.shortcuts import render
from django.contrib import messages
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.html import format_html
from django.template.loader import render_to_string
from core.utils import format_currency, to_link, pluralize_uom
from core.ui import paginated_table, reactive_admin_view
from django.http import Http404, HttpResponseNotAllowed
from django.views.decorators.http import require_GET
from django.utils.cache import patch_vary_headers

from unfold.decorators import action
from unfold.admin import StackedInline, TabularInline
from unfold.contrib.inlines.admin import NonrelatedTabularInline
from unfold.widgets import (
    UnfoldAdminTextInputWidget, UnfoldAdminIntegerFieldWidget, 
    UnfoldAdminSelectWidget, UnfoldAdminSelect2Widget,
    UnfoldBooleanSwitchWidget, UnfoldAdminTextareaWidget,
    UnfoldAdminSplitDateTimeWidget, UnfoldRelatedFieldWidgetWrapper
)
from unfold.contrib.forms.widgets import ArrayWidget


from core.admin import KeyValueFieldWidget, BaseAdmin
from core.access import allowed
from core.admin_tables import ReactiveAdminTableMixin
from core.admin_forms import DetailFormMixin, configure_detail_form
from .models import Item, ItemCategory, StockMovement, Supplier, StockMovementPurpose

p = inflect.engine()

class WithdrawForm(forms.Form):
    current_quantity = forms.CharField(disabled=True, required=False)
    timestamp = forms.SplitDateTimeField(label='Date and time', required=False, initial=timezone.now, widget=forms.SplitDateTimeWidget(
        date_attrs={'type': 'date', 'class': 'ui-input', 'aria-label': 'Date'}, time_attrs={'type': 'time', 'class': 'ui-input', 'step': '1', 'aria-label': 'Time'}))
    individual_quantity = forms.IntegerField(min_value=1, required=False, 
                                             widget=UnfoldAdminTextInputWidget)
    pack_quantity = forms.IntegerField(min_value=1, required=False, 
                                       widget=UnfoldAdminTextInputWidget)
    purpose = forms.ModelChoiceField(
        queryset=StockMovementPurpose.objects.filter(is_active=True),
        required=True, widget=UnfoldAdminSelectWidget
    )
    remarks = forms.CharField(required=False, widget=UnfoldAdminTextareaWidget)

    def clean(self):
        cleaned_data = super().clean()
        individual_quantity = cleaned_data.get("individual_quantity")
        pack_quantity = cleaned_data.get("pack_quantity")
        if not individual_quantity and not pack_quantity:
            self.add_error("individual_quantity", "Please enter a value to either individual quantity or pack quantity.")
        if self.item and self.item.current_quantity < (individual_quantity or 0) + (pack_quantity or 0) * self.item.pack_quantity and not isinstance(self, DepositForm):
            raise ValidationError('Quantity to withdraw exceeds current stock.')
        return cleaned_data

    def __init__(self, *args, item=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.item = item
        self.order_fields(['current_quantity', 'timestamp', 'pack_quantity', 'individual_quantity', 'purpose', 'supplier', 'unit_price', 'price_unit', 'remarks'])
        for field in self.fields.values():
            style_widget(field.widget)
        self.fields["remarks"].widget.attrs["rows"] = 2
        if item:
            self.fields['individual_quantity'].widget.attrs['suffix'] = item.individual_uom
            if item.pack_quantity > 1 and item.pack_uom:
                self.fields['pack_quantity'].widget.attrs['suffix'] = item.pack_uom
            else:
                self.fields['pack_quantity'].disabled = True
            self.fields['current_quantity'].initial = item.current_stock_display

class DepositForm(WithdrawForm):
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.all(),
        required=False, widget=forms.Select
    )
    price_unit = forms.ChoiceField(choices=(), required=False)
    unit_price = forms.DecimalField(decimal_places=10, max_digits=20, min_value=0, required=False,
                                    widget=UnfoldAdminIntegerFieldWidget)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        packed = bool(self.item and self.item.pack_uom and self.item.pack_quantity > 1)
        self.fields['price_unit'].choices = ([('pack', self.item.pack_uom)] if packed else []) + [('individual', self.item.individual_uom)]
        self.fields['price_unit'].initial = 'pack' if packed else 'individual'
        style_widget(self.fields['price_unit'].widget)
        self.fields['price_unit'].widget.attrs['aria-label'] = 'Price unit'
        self.fields['unit_price'].widget = forms.NumberInput(attrs={'class': 'ui-input', 'min': '0', 'step': 'any'})

    def clean(self):
        data = super().clean()
        if data.get('individual_quantity') and not data.get('pack_quantity') and data.get('price_unit') == 'pack':
            self.add_error('price_unit', 'Choose the individual price unit when no packs are deposited.')
        # Older full-page clients used price per movement unit. New forms always
        # submit an explicit basis shared by both quantities.
        if data.get('unit_price') is not None and not data.get('price_unit'):
            data['price_unit'] = 'legacy'
        return data



class StockMovementInline(TabularInline):
    """Read-only register presentation; corrections use their own audited modal."""
    model = StockMovement
    template = 'item/stock_history_inline.html'
    verbose_name = 'Stock History'
    verbose_name_plural = 'Stock History'
    extra = 0
    max_num = 0
    can_delete = False

    def has_view_permission(self, request, obj=None):
        return allowed(request.user, 'stock_history')

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).none()

    def get_formset(self, request, obj=None, **kwargs):
        from inventory.movement_history import history_context
        formset = super().get_formset(request, obj, **kwargs)
        formset.history_context = history_context(request, obj) if obj else {}
        return formset


class SupplierItemInline(NonrelatedTabularInline):
    model = Item
    tab = True
    template = 'supplier/items_inline.html'
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return allowed(request.user, 'items') and allowed(request.user, 'suppliers') and allowed(request.user, 'stock_history')
    
    def get_form_queryset(self, obj):
        return Item.objects.none()
    
    def save_new_instance(self, parent, instance):
        pass

    @classmethod
    def summary_context(cls, request, supplier):
        # Item.save keeps description equal to the displayed name plus attributes.
        return paginated_table(
            request, supplier.items_summary(), [
                {'label': 'Item', 'key': 'item', 'order_by': Lower('item__description'), 'width': '35%'},
                {'label': 'Total quantity supplied', 'width': '25%'},
                {'label': 'Latest price', 'width': '20%'},
                {'label': 'Total worth purchased', 'key': 'worth',
                 'order_by': F('total_worth'), 'numeric': True, 'width': '20%'},
            ], cls.summary_row,
            table_id='supplier-items-table', label='Supplied items', prefix='items',
            page_url=reverse('admin:inventory_supplier_change', args=[supplier.pk]),
            fragment_url=reverse('admin:inventory_supplier_items', args=[supplier.pk]),
            stable_order=('item__id',), fragment='inventory-item',
        )

    @staticmethod
    def summary_row(summary):
        """Format a supplier's item totals with pack and individual equivalents."""
        individual_uom = summary['item__individual_uom']
        pack_uom = summary['item__pack_uom']
        pack_quantity = summary['item__pack_quantity']
        packed = bool(pack_uom and pack_quantity > 1)
        total = summary['total']

        def units(quantity, uom):
            return f"{quantity:,} {p.plural(uom, quantity)}"

        def cell(primary, secondary=None):
            if secondary is None:
                return primary
            return format_html(
                '<div>{}<span class="block mt-1 text-xs text-font-subtle-light dark:text-font-subtle-dark">{}</span></div>',
                primary, secondary,
            )

        item = to_link(
            'admin:inventory_item_change', summary['item__id'],
            Item.generate_name(summary['item__name'], summary['item__attributes']),
        )
        quantity = units(total, individual_uom)
        if packed:
            item = cell(item, f"{units(pack_quantity, individual_uom)} per {pack_uom}")
            packs, remainder = divmod(total, pack_quantity)
            parts = [units(packs, pack_uom)] if packs else []
            if remainder or not parts:
                parts.append(units(remainder, individual_uom))
            quantity = cell(' + '.join(parts), f"{units(total, individual_uom)} total")

        latest_price = summary['latest_price']
        price = '—'
        if latest_price is not None:
            price = f"{format_currency(latest_price)} / {individual_uom}"
            if packed:
                price = cell(f"{format_currency(latest_price * pack_quantity)} / {pack_uom}", price)

        worth = '—'
        if summary['total_worth'] is not None:
            worth = format_currency(summary['total_worth'])
            if summary['missing_prices']:
                worth = cell(worth, 'Partial · some prices missing')
        elif summary['missing_prices']:
            worth = cell(worth, 'Prices missing')

        return [item, quantity, price, format_html('<div class="text-right tabular-nums">{}</div>', worth)]

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)

        # Attach extra context as a property of the formset class
        formset.custom_context_data = {
            'item_summary': self.summary_context(request, obj),
        } if obj else {}
        return formset


class ItemSupplierInline(NonrelatedTabularInline):
    model = Supplier
    tab = True
    template = 'item/suppliers_inline.html'
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return allowed(request.user, 'items') and allowed(request.user, 'suppliers') and allowed(request.user, 'stock_history')
    
    def get_form_queryset(self, obj):
        return Supplier.objects.none()
    
    def save_new_instance(self, parent, instance):
        pass

    @classmethod
    def summary_context(cls, request, item):
        def row(summary):
            total = summary['total'] or 0
            quantity = f'{total:,} {p.plural(item.individual_uom, total)}'
            price = '—'
            packed = bool(item.pack_uom and item.pack_quantity > 1)
            if packed:
                packs, remainder = divmod(total, item.pack_quantity)
                parts = [pluralize_uom(packs, item.pack_uom)] if packs else []
                if remainder or not parts:
                    parts.append(pluralize_uom(remainder, item.individual_uom))
                quantity = format_html('<div>{}<span class="ui-cell-secondary">{}</span></div>', ' + '.join(parts), quantity)
            if summary['latest_price'] is not None:
                individual_price = f"{format_currency(summary['latest_price'])} / {item.individual_uom}"
                price = individual_price
                if packed:
                    price = format_html('<div>{}<span class="ui-cell-secondary">{}</span></div>',
                                        f"{format_currency(summary['latest_price'] * item.pack_quantity)} / {item.pack_uom}", individual_price)
            return [to_link('admin:inventory_supplier_change', summary['supplier__id'], summary['supplier__name']), quantity, price]
        return paginated_table(
            request, item.suppliers_summary(), [
                {'label': 'Supplier', 'key': 'supplier', 'order_by': Lower('supplier__name'), 'width': '40%'},
                {'label': 'Total quantity supplied', 'width': '30%'},
                {'label': 'Latest price', 'width': '30%'},
            ], row, table_id='item-suppliers-table', label='Item suppliers', prefix='suppliers',
            page_url=reverse('admin:inventory_item_change', args=[item.pk]),
            fragment_url=reverse('admin:inventory_item_suppliers', args=[item.pk]),
            stable_order=('supplier__id',), fragment='inventory-supplier',
        )

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)

        # Attach extra context as a property of the formset class
        formset.custom_context_data = {'supplier_summary': self.summary_context(request, obj)} if obj else {}
        return formset


class ItemAdminForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = "__all__"
        labels = {'individual_uom': 'Individual unit', 'pack_uom': 'Pack unit'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        instance = kwargs.get('instance')

        # We dont want to allow these actions in this form
        if 'category' in self.fields:
            self.fields['category'].widget.can_add_related = False
            self.fields['category'].widget.can_change_related = False
            self.fields['category'].widget.can_delete_related = False
            self.fields['category'].widget.can_view_related = False
            
            self.fields['category'].required = True
            self.fields['category'].widget.attrs['data-ui-item-category'] = 'true'
            if hasattr(self.fields['category'].widget, 'widget'):
                self.fields['category'].widget.widget.attrs['data-ui-item-category'] = 'true'

        # Populate the attributes based on the selected category
        category_pk = instance.category.pk if instance and instance.category else None
        if self.is_bound:
            try:
                category_pk = int(self.data.get(self.add_prefix('category'), ''))
            except (ValueError, TypeError):
                category_pk = None
        self.attribute_keys = {x['pk']: x['attributes'] for x in list(ItemCategory.objects.all().values("pk", "attributes"))}
        default_keys = self.attribute_keys.get(category_pk, [])

        if 'attributes' in self.fields:
            self.fields['attributes'].widget = KeyValueFieldWidget(default_keys=default_keys, attrs={'data-ui-item-attributes': 'true'})

    def clean_attributes(self):
        category = self.cleaned_data.get('category', None)
        attributes = self.cleaned_data.get('attributes') or {}

        if category is None:
            raise ValidationError("Please select a category first.")

        required_attributes = self.attribute_keys.get(category.pk)
        if category and required_attributes:
            self.fields['attributes'].widget.default_keys = required_attributes
            if not attributes:
                raise ValidationError("Please enter applicable attributes.")
            if list(attributes.keys()) != required_attributes:
                raise ValidationError("Mismatching attributes. Re-enter values if applicable.")
        
        return attributes


@admin.register(Item)
class ItemAdmin(DetailFormMixin, ReactiveAdminTableMixin, BaseAdmin):
    form = ItemAdminForm
    actions = None

    actions_detail = ["deposit", "withdraw"]
    list_display_links = ["category", "description_display"]
    list_display = ["category", "description_display", "uom_display", "current_stock"]
    list_filter = ["category"]
    ordering = ["category", "name"]
    search_fields = ['description']
    list_per_page = 20
    reactive_column_widths = (20, 40, 20, 20)
    reactive_numeric_columns = ('current_stock',)
    change_form_template = 'components/forms/change_form.html'
    ui_wide_fields = ()
    ui_summary_fields = ('current_stock',)
    ui_title_actions = True
    ui_action_variants = {'deposit': 'deposit', 'withdraw': 'withdraw'}
    ui_form_layout = 'two-column'

    class Media:
        css = {'all': ('core/reactive.css',)}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js', 'core/item_form.js', 'core/modal.js', 'core/stock_action.js', 'core/stock_history.js')

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context['ui_stock_modal'] = bool(change and obj)
        context['ui_category_attributes'] = {str(category.pk): category.attributes for category in ItemCategory.objects.all()}
        if change and obj:
            # Validation may mutate the bound instance. Current stock must use
            # the saved unit/pack configuration until the form saves successfully.
            stock_item = (self.get_object(request, str(obj.pk)) or obj) if request.method == 'POST' else obj
            context['ui_sidebar_cards'] = {'general': self.stock_card(stock_item, request)}
        return super().render_change_form(request, context, add, change, form_url, obj)

    @staticmethod
    def stock_card(stock_item, request=None):
        total = stock_item.current_quantity
        stats = []
        if stock_item.pack_uom and stock_item.pack_quantity > 1:
            packs, remainder = divmod(total, stock_item.pack_quantity)
            stats = [
                {'label': 'Full packs', 'value': f'{packs:,}', 'unit': p.plural(stock_item.pack_uom, packs)},
                {'label': 'Remaining individual units', 'value': f'{remainder:,}', 'unit': p.plural(stock_item.individual_uom, remainder)},
            ]
            footer = f'{stock_item.pack_quantity:,} {p.plural(stock_item.individual_uom, stock_item.pack_quantity)} per {stock_item.pack_uom}'
        else:
            stats = [{'label': 'Individual units', 'value': f'{total:,}', 'unit': p.plural(stock_item.individual_uom, total)}]
            footer = 'This item is tracked in individual units.'
        return {'id': 'item-stock-card', 'title': 'Current stock', 'stats': stats, 'footer': footer,
                'combined': True, 'stack_id': 'item-data-cards', 'related_cards': [ItemAdmin.latest_price_card(stock_item, request)] if request is None or allowed(request.user, 'stock_history') else []}

    @staticmethod
    def latest_price_card(item, request=None):
        from inventory.movement_history import price_text
        card = {'id': 'item-latest-price-card', 'title': 'Latest price', 'stats': []}
        latest = StockMovement.objects.filter(item=item, movement_type=StockMovement.DEPOSIT,
                    unit_price__isnull=False).exclude(is_packed=True, pack_quantity=0).select_related('supplier').order_by('-timestamp', '-pk').first()
        if latest is None:
            card['empty_message'] = 'No price recorded'
            return card
        individual_price = latest.unit_price / latest.pack_quantity if latest.is_packed else latest.unit_price
        if item.pack_uom and item.pack_quantity > 1:
            stat = {'value': price_text(individual_price * item.pack_quantity), 'unit': '/ ' + item.pack_uom,
                    'secondary': price_text(individual_price) + ' / ' + item.individual_uom}
        else:
            stat = {'value': price_text(individual_price), 'unit': '/ ' + item.individual_uom}
        card['stats'] = [stat]
        card['details'] = [
            {'label': 'Price as of', 'value': timezone.localtime(latest.timestamp).strftime('%d %b %Y, %I:%M %p')},
            {'label': 'Supplier', 'value': (str(latest.supplier) if latest.supplier_id else 'Not recorded') if request is None or allowed(request.user, 'suppliers') else 'Restricted',
             'url': reverse('admin:inventory_supplier_change', args=[latest.supplier_id]) if latest.supplier_id and (request is None or allowed(request.user, 'suppliers')) else None},
        ]
        return card

    def get_urls(self):
        urls = super().get_urls()
        for pattern in urls:
            if pattern.name in ('inventory_item_deposit', 'inventory_item_withdraw'):
                pattern.callback = reactive_admin_view(pattern.callback)
        return [path('<path:object_id>/movements/<int:record_id>/<str:mode>/', reactive_admin_view(self.movement_view),
                     name='inventory_item_movement'),
                path('<path:object_id>/stock-history/', reactive_admin_view(require_GET(self.stock_history_view)),
                     name='inventory_item_stock_history'),
                path('<path:object_id>/suppliers/', reactive_admin_view(require_GET(self.suppliers_view)),
                     name='inventory_item_suppliers')] + urls

    def stock_history_view(self, request, object_id):
        if not allowed(request.user, 'stock_history'):
            raise PermissionDenied
        from inventory.movement_history import history_context
        item = self.get_object(request, object_id)
        if item is None:
            raise Http404
        if not self.has_view_or_change_permission(request, item):
            raise PermissionDenied
        if request.headers.get('HX-Request') != 'true' or request.headers.get('HX-History-Restore-Request') == 'true':
            return redirect(reverse('admin:inventory_item_change', args=[item.pk]) + '?' + request.GET.urlencode() + '#movements')
        response = render(request, 'item/stock_history.html', history_context(request, item))
        if request.headers.get('HX-Trigger') != 'item-stock-history':
            response['HX-Push-Url'] = reverse('admin:inventory_item_change', args=[item.pk]) + '?' + request.GET.urlencode() + '#movements'
        patch_vary_headers(response, ('HX-Request', 'HX-History-Restore-Request', 'Cookie'))
        return response

    def movement_view(self, request, object_id, record_id, mode):
        from inventory.movement_history import CorrectionForm, DeletionForm, correct_movement, audit_context, snapshot_values, stock_text
        from django.shortcuts import get_object_or_404
        if mode not in ('view', 'edit', 'delete'):
            raise Http404
        if request.method not in (('GET',) if mode == 'view' else ('GET', 'POST')):
            return HttpResponseNotAllowed(['GET'] if mode == 'view' else ['GET', 'POST'])
        item = self.get_object(request, object_id)
        if item is None:
            raise Http404
        if (not self.has_view_or_change_permission(request, item) or not allowed(request.user, 'stock_history')
                or (mode == 'edit' and not allowed(request.user, 'stock_history', True))
                or (mode == 'delete' and not request.user.is_superuser)):
            raise PermissionDenied
        record = get_object_or_404(StockMovement.all_objects.select_related('item', 'user', 'supplier', 'purpose'), pk=record_id, item=item)
        partial = request.headers.get('HX-Request') == 'true'
        cancel_url = reverse('admin:inventory_item_change', args=[item.pk]) + '#movements'
        form = None
        if mode != 'view':
            if record.is_deleted:
                return render(request, 'item/movement_conflict.html', {'title': 'Movement already deleted', 'cancel_url': cancel_url}, status=422 if partial else 409)
            form = (DeletionForm(initial={'revision': record.revision}) if mode == 'delete'
                    else CorrectionForm(instance=record, auto_id='id_correction_%s'))
            if request.method == 'POST':
                try:
                    record, form, saved = correct_movement(request, item, record_id, mode)
                except ValidationError as error:
                    form = DeletionForm(request.POST) if mode == 'delete' else CorrectionForm(request.POST, instance=record, auto_id='id_correction_%s')
                    form.is_valid()
                    form.add_error(None, error)
                    saved = False
                if saved:
                    if partial:
                        response = render(request, 'item/stock_action_success.html', {'card': self.stock_card(item, request)})
                        response['HX-Trigger-After-Swap'] = json.dumps({
                            'ui-modal-saved': {'modalId': 'ui-modal'}, 'ui-stock-updated': {},
                            'ui-toast': {'title': 'Movement deleted' if mode == 'delete' else 'Movement saved',
                                         'message': 'Current stock and change history have been updated.'},
                        })
                        patch_vary_headers(response, ('HX-Request', 'Cookie'))
                        return response
                    messages.success(request, 'Movement deleted.' if mode == 'delete' else 'Movement saved.')
                    return redirect(cancel_url)
        events = audit_context(record)
        before_stock = item.current_quantity
        delta = -record.signed_units if mode == 'delete' else 0
        context = {
            **self.admin_site.each_context(request), 'title': 'Deleted movement' if record.is_deleted else ('Correct movement' if mode == 'edit' else 'Delete movement?' if mode == 'delete' else 'Movement details'),
            'item': item, 'record': record, 'mode': mode, 'partial': partial, 'form': form,
            'values': snapshot_values(record.audit_snapshot()), 'events': events,
            'can_correct': allowed(request.user, 'stock_history', True) and not record.is_deleted,
            'can_delete_movement': request.user.is_superuser and not record.is_deleted,
            'edit_url': reverse('admin:inventory_item_movement', args=[item.pk, record.pk, 'edit']),
            'delete_url': reverse('admin:inventory_item_movement', args=[item.pk, record.pk, 'delete']),
            'action_url': request.get_full_path(), 'cancel_url': cancel_url,
            'audit_tabs': [{'key': 'details', 'label': 'Details', 'panel_id': 'movement-details-panel'},
                           {'key': 'changes', 'label': f'Change history ({len(events)})', 'panel_id': 'movement-changes-panel'}],
            'stock_before': stock_text(before_stock, item), 'stock_after': stock_text(before_stock + delta, item),
            'correction_config': {'total': before_stock, 'oldSigned': record.signed_units,
                                  'packSize': record.pack_quantity if record.is_packed else 1,
                                  'packUnit': item.pack_uom or '', 'itemPackSize': item.pack_quantity,
                                  'individualUnit': item.individual_uom, 'individualPlural': p.plural(item.individual_uom),
                                  'packPlural': p.plural(item.pack_uom) if item.pack_uom else ''},
        }
        response = render(request, 'item/movement_editor.html' if partial else 'item/movement_page.html', context,
                          status=422 if partial and request.method == 'POST' else 200)
        patch_vary_headers(response, ('HX-Request', 'Cookie'))
        return response

    def suppliers_view(self, request, object_id):
        if not allowed(request.user, 'suppliers') or not allowed(request.user, 'stock_history'):
            raise PermissionDenied
        item = self.get_object(request, object_id)
        if item is None:
            raise Http404
        if not self.has_view_or_change_permission(request, item):
            raise PermissionDenied
        table = ItemSupplierInline.summary_context(request, item)
        if request.headers.get('HX-Request') != 'true' or request.headers.get('HX-History-Restore-Request') == 'true':
            return redirect(table['url'])
        response = render(request, 'components/reactive/data_table.html', {'table': table})
        response['HX-Push-Url'] = table['url']
        patch_vary_headers(response, ('HX-Request', 'HX-History-Restore-Request', 'Cookie'))
        return response

    def get_inlines(self, request, obj):
        if obj:
            return ([StockMovementInline] if allowed(request.user, 'stock_history') else []) + ([ItemSupplierInline] if allowed(request.user, 'suppliers') and allowed(request.user, 'stock_history') else [])
        return []

    def get_fieldsets(self, request, obj=None):
        attribute_field = "attributes"
        if not self.has_change_permission(request, obj):
            attribute_field = "attributes_display"
    
        fieldsets = [
            (
                None, { "fields": ["name", "category", "individual_uom", "pack_uom", "pack_quantity", attribute_field] }
            )
        ]
        if obj:
            fieldsets.insert(0, (
                None, { "fields": ["current_stock"] },
            ))
        return fieldsets
 
    def attributes_display(self, obj):
        attrs = ""
        for key, value in obj.attributes.items():
            if key and value:
                attrs += f"{key}: {value} \n"
        return attrs
    attributes_display.short_description = "Attributes"

    def description_display(self, obj):
        return obj.description or obj.name
    description_display.short_description = "Item"
    description_display.admin_order_field = 'description'

    def uom_display(self, obj):
        if obj:
            uom = obj.individual_uom
            if obj.pack_quantity > 1 and obj.pack_uom:
                uom = f"{obj.pack_quantity} {p.plural(obj.individual_uom, obj.pack_quantity)} per {obj.pack_uom}"
            return uom
    uom_display.short_description = "Unit of Measure"

    def current_stock(self, obj):
        if obj and obj.pk:
            #current_quantity = obj.current_quantity
            return obj.current_stock_display #f"{current_quantity} {p.plural(obj.individual_uom, current_quantity)}"

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ["current_stock"]
        else:
            return []

    @action(
        description="Deposit",
        url_path="deposit",
        attrs={"target": "_self", "style": "color: var(--color-green-400)"},
        permissions=["stock_action"]
    )
    def deposit(self, request, object_id):
        return self.stock_action(request, object_id, 'Deposit')
    
    @action(
        description="Withdraw",
        url_path="withdraw",
        attrs={"target": "_self", "style": "color: var(--color-red-400)"},
        permissions=["stock_action"]
    )
    def withdraw(self, request, object_id):
        return self.stock_action(request, object_id, 'Withdraw')

    def has_stock_action_permission(self, request, obj=None):
        return allowed(request.user, 'stock_actions')

    def stock_action(self, request, object_id, action):
        if request.method not in ('GET', 'POST'):
            return HttpResponseNotAllowed(['GET', 'POST'])
        item = self.get_object(request, object_id)
        if item is None:
            raise Http404
        if not allowed(request.user, 'stock_actions') or (request.method == 'POST' and not allowed(request.user, 'stock_actions', True)):
            raise PermissionDenied
        if not allowed(request.user, 'stock_actions', True):
            context = {**self.admin_site.each_context(request), 'object': item, 'title': action + ' stock',
                       'partial': request.headers.get('HX-Request') == 'true',
                       'cancel_url': reverse('admin:inventory_item_change', args=[item.pk])}
            return render(request, 'item/stock_action_readonly_editor.html' if context['partial'] else 'item/stock_action_readonly.html', context)
        partial = request.headers.get('HX-Request') == 'true'
        form_class = DepositForm if action == 'Deposit' else WithdrawForm
        form = form_class(request.POST if request.method == 'POST' else None, item=item, auto_id='id_stock_%s')
        if request.method == 'POST':
            # Lock the item for the entire combined operation: two quantities
            # either succeed together or create no movements.
            with transaction.atomic():
                item = Item.objects.select_for_update().get(pk=item.pk)
                form = form_class(request.POST, item=item, auto_id='id_stock_%s')
                if form.is_valid():
                    data = form.cleaned_data
                    try:
                        with transaction.atomic():
                            for field, packed in (('pack_quantity', True), ('individual_quantity', False)):
                                quantity = data.get(field)
                                if not quantity:
                                    continue
                                price = data.get('unit_price')
                                if price is not None and data.get('price_unit') != 'legacy':
                                    # Prices remain per stored movement unit, as expected by
                                    # supplier summaries and reports. Never round to cents here.
                                    if data['price_unit'] == 'pack' and not packed:
                                        price /= Decimal(item.pack_quantity)
                                    elif data['price_unit'] == 'individual' and packed:
                                        price *= item.pack_quantity
                                    if price >= Decimal('10000000000'):
                                        raise ValidationError('Converted price is too large.')
                                # Existing model methods retain all stock validation.
                                if action == 'Deposit':
                                    movement = item.deposit(quantity, request.user, packed, data.get('supplier'), data.get('remarks'), data['purpose'], price, timestamp=data.get('timestamp'))
                                else:
                                    movement = item.withdraw(quantity, request.user, packed, data.get('remarks'), data['purpose'], timestamp=data.get('timestamp'))
                    except ValidationError as error:
                        form.add_error(None, error)
                    else:
                        if partial:
                            response = render(request, 'item/stock_action_success.html', {
                                'card': self.stock_card(item, request), 'action': action,
                            })
                            response['HX-Trigger-After-Swap'] = json.dumps({
                                'ui-modal-saved': {'modalId': 'ui-modal'},
                                'ui-stock-updated': {},
                                'ui-toast': {'title': 'Stock deposited' if action == 'Deposit' else 'Stock withdrawn',
                                             'message': 'The stock movement was recorded and current stock was updated.'},
                            })
                            patch_vary_headers(response, ('HX-Request', 'Cookie'))
                            return response
                        messages.success(request, f"'{item.name}' {action.lower()} completed successfully")
                        return redirect(reverse('admin:inventory_item_change', args=[item.pk]) + '#movements')
        context = {
            **self.admin_site.each_context(request), 'form': form, 'object': item,
            'title': action + ' stock', 'action': action, 'partial': partial,
            'action_url': request.path, 'cancel_url': reverse('admin:inventory_item_change', args=[item.pk]),
            'stock_config': {'total': item.current_quantity, 'packSize': item.pack_quantity,
                             'packUnit': item.pack_uom if item.pack_uom and item.pack_quantity > 1 else '',
                             'individualUnit': item.individual_uom, 'individualPlural': p.plural(item.individual_uom),
                             'packPlural': p.plural(item.pack_uom) if item.pack_uom else '', 'action': action},
        }
        response = render(request, 'item/stock_action_editor.html' if partial else 'item/stock_action.html', context,
                          status=422 if partial and request.method == 'POST' else 200)
        patch_vary_headers(response, ('HX-Request', 'Cookie'))
        return response


@admin.register(Supplier)
class SupplierAdmin(ReactiveAdminTableMixin, BaseAdmin):
    actions = None
    list_display = ["name", "contact_person", "email"]
    change_form_template = 'supplier/change_form.html'
    reactive_column_widths = (40, 30, 30)

    class Media:
        css = {'all': ('core/reactive.css',)}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js')

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        tabs = [
            {'key': 'general', 'label': 'General', 'panel_id': 'supplier-general-panel'},
        ]
        for inline in context.get('inline_admin_formsets', ()):
            tabs.append({
                'key': inline.formset.prefix, 'label': 'Item',
                'panel_id': inline.formset.prefix + '-group',
            })
        configure_detail_form(request, context, tabs)
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_urls(self):
        return [path('<path:object_id>/items/', reactive_admin_view(require_GET(self.items_view)),
                     name='inventory_supplier_items')] + super().get_urls()

    def items_view(self, request, object_id):
        if not allowed(request.user, 'items') or not allowed(request.user, 'stock_history'):
            raise PermissionDenied
        supplier = self.get_object(request, object_id)
        if supplier is None:
            raise Http404
        if not self.has_view_or_change_permission(request, supplier):
            raise PermissionDenied
        table = SupplierItemInline.summary_context(request, supplier)
        if (request.headers.get('HX-Request') != 'true'
                or request.headers.get('HX-History-Restore-Request') == 'true'):
            return redirect(table['url'])
        response = render(request, 'components/reactive/data_table.html', {'table': table})
        response['HX-Push-Url'] = table['url']
        patch_vary_headers(response, ('HX-Request', 'HX-History-Restore-Request', 'Cookie'))
        return response

    def get_inlines(self, request, obj):
        if obj:
            return [SupplierItemInline] if allowed(request.user, 'items') and allowed(request.user, 'stock_history') else []
        return []


class InventorySettingsAdmin(BaseAdmin):
    pass


@admin.register(ItemCategory)
class ItemCategoryAdmin(InventorySettingsAdmin):
    formfield_overrides = {
        ArrayField: {
            "widget": ArrayWidget,
        }
    }
    
    list_display = ["name", "description"]


@admin.register(StockMovementPurpose)
class StockMovementPurposeAdmin(InventorySettingsAdmin):
    list_display = ["name", "description", "is_active"]
