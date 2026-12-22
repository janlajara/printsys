import inflect

from django.contrib import admin
from django import forms
from django.shortcuts import redirect
from django.urls import path, reverse, reverse_lazy
from django.shortcuts import render
from django.contrib import messages
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.html import format_html
from core.utils import format_currency, to_link, pluralize_uom
from core.ui import paginated_table, reactive_admin_view
from django.http import Http404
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
from core.admin_tables import ReactiveAdminTableMixin
from core.admin_forms import DetailFormMixin, configure_detail_form
from .models import Item, ItemCategory, StockMovement, Supplier, StockMovementPurpose

p = inflect.engine()

class WithdrawForm(forms.Form):
    current_quantity = forms.CharField(disabled=True, required=False)
    timestamp = forms.SplitDateTimeField(required=False, initial=timezone.now, widget=UnfoldAdminSplitDateTimeWidget)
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
        return cleaned_data

    def __init__(self, *args, item=None, **kwargs):
        super().__init__(*args, **kwargs)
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
        required=False, widget=UnfoldAdminSelect2Widget
    )
    unit_price = forms.DecimalField(decimal_places=2, required=False,
                                    widget=UnfoldAdminIntegerFieldWidget)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['supplier'].widget = UnfoldRelatedFieldWidgetWrapper(
            self.fields['supplier'].widget,
            StockMovement._meta.get_field('supplier').remote_field,
            admin_site=admin.site,
            can_add_related=True,
        )


class StockMovementInline(TabularInline):
    verbose_name = "Stock History"
    verbose_name_plural = "Stock History"
    model = StockMovement
    tab = True
    hide_title = True
    can_delete = True
    ordering = ('-timestamp',)
    per_page = 10
    extra = 0
    min_num = 0
    max_num = 0

    def get_fields(self, request, obj=None):
        if request.user.is_superuser:
            return ('timestamp', 'movement_type', 'quantity', 'uom_display', 'unit_price', 'user', 'supplier', 'purpose_display', 'remarks')
        else:
            return ('timestamp', 'movement_type_display', 'quantity_display', 'unit_price_display', 'user', 'supplier', 'purpose_display', 'remarks')
    
    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return ('timestamp', 'uom_display', 'user', 'purpose_display', 'remarks')
        else:
            return ('movement_type_display', 'quantity_display', 'unit_price_display', 'timestamp', 'user', 'supplier', 'purpose_display', 'remarks')

    def has_view_permission(self, request, obj=None):
        return request.user.is_active

    def unit_price_display(self, obj):
        return format_currency(obj.unit_price) if obj.unit_price else ""
    unit_price_display.short_description = "Unit Price"

    def movement_type_display(self, obj):
        style = "color: var(--color-green-400)" if obj.movement_type == StockMovement.DEPOSIT else "color: var(--color-red-400)"
        return format_html('<span style="{};">{}</span>', style, obj.movement_type)

    def quantity_display(self, obj):
        style = "color: var(--color-green-400)" if obj.movement_type == StockMovement.DEPOSIT else "color: var(--color-red-400)"
        unit_of_measure = obj.item.pack_uom if obj.is_packed else obj.item.individual_uom
        if obj.quantity:
            quantity = pluralize_uom(obj.quantity, unit_of_measure)
            if obj.is_packed:
                quantity += f" ( x {pluralize_uom(obj.pack_quantity, obj.item.individual_uom)} )"
            return format_html('<span style="{};">{}</span>', style, quantity)
        else:
            return "-"
    quantity_display.short_description = "Quantity"

    def uom_display(self, obj):
        return obj.item.pack_uom if obj.is_packed else obj.item.individual_uom
    uom_display.short_description = "Unit of Measure"

    def purpose_display(self, obj):
        return obj.purpose.name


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
        return request.user.is_active
    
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
        return request.user.is_active
    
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
    ui_wide_fields = ('name', 'attributes', 'attributes_display')
    ui_summary_fields = ('current_stock',)
    ui_title_actions = True
    ui_action_variants = {'deposit': 'deposit', 'withdraw': 'withdraw'}
    ui_form_layout = 'stacked'

    class Media:
        css = {'all': ('core/reactive.css',)}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js', 'core/item_form.js')

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context['ui_category_attributes'] = {str(category.pk): category.attributes for category in ItemCategory.objects.all()}
        if change and obj:
            # Validation may mutate the bound instance. Current stock must use
            # the saved unit/pack configuration until the form saves successfully.
            stock_item = (self.get_object(request, str(obj.pk)) or obj) if request.method == 'POST' else obj
            total = stock_item.current_quantity
            stats = []
            if stock_item.pack_uom and stock_item.pack_quantity > 1:
                packs, remainder = divmod(total, stock_item.pack_quantity)
                stats.append({'label': 'Full packs', 'value': f'{packs:,}', 'unit': p.plural(stock_item.pack_uom, packs)})
                stats.append({'label': 'Remaining individual units', 'value': f'{remainder:,}',
                              'unit': p.plural(stock_item.individual_uom, remainder)})
                footer = f'{stock_item.pack_quantity:,} {p.plural(stock_item.individual_uom, stock_item.pack_quantity)} per {stock_item.pack_uom}'
            else:
                stats.append({'label': 'Individual units', 'value': f'{total:,}',
                              'unit': p.plural(stock_item.individual_uom, total)})
                footer = 'This item is tracked in individual units.'
            context['ui_sidebar_cards'] = {'general': {
                'id': 'item-stock-card', 'title': 'Current stock', 'stats': stats, 'footer': footer,
            }}
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_urls(self):
        return [path('<path:object_id>/suppliers/', reactive_admin_view(require_GET(self.suppliers_view)),
                     name='inventory_item_suppliers')] + super().get_urls()

    def suppliers_view(self, request, object_id):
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
            return [StockMovementInline, ItemSupplierInline]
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
        permissions=["change"]
    )
    def deposit(self, request, object_id):
        user = request.user
        item = Item.objects.get(pk=object_id)
        form = DepositForm(request.POST or None, item=item)
        
        if request.method == "POST":
            if form.is_valid():
                try:
                    individual_quantity = form.cleaned_data.get("individual_quantity")
                    pack_quantity = form.cleaned_data.get("pack_quantity", None)

                    unit_price = form.cleaned_data.get("unit_price", None)
                    purpose = form.cleaned_data.get("purpose", None)
                    supplier = form.cleaned_data.get("supplier", None)
                    remarks = form.cleaned_data.get("remarks", None)

                    if individual_quantity:
                        item.deposit(individual_quantity, user, False, supplier, remarks, purpose, unit_price)
                    if pack_quantity:
                        item.deposit(pack_quantity, user, True, supplier, remarks, purpose, unit_price)
                    
                    messages.success(request, f"'{item.name}' deposited successfully")
                    return redirect(
                        f"{reverse_lazy('admin:inventory_item_change', args=[object_id])}#movements"
                    )
                except ValidationError as e:
                    messages.error(request, f"{e}")
            else:
                messages.error(request, form.errors)

        return render(
            request,
            "item/stock_action.html",
            {
                "form": form,
                "object": item,
                "title": "Deposit",
                **self.admin_site.each_context(request),
            },
        )
    
    @action(
        description="Withdraw",
        url_path="withdraw",
        attrs={"target": "_self", "style": "color: var(--color-red-400)"},
        permissions=["change"]
    )
    def withdraw(self, request, object_id):
        user = request.user
        item = Item.objects.get(pk=object_id)
        form = WithdrawForm(request.POST or None, item=item)
        
        if request.method == "POST":
            if form.is_valid():
                try:
                    purpose = form.cleaned_data.get("purpose", None)
                    remarks = form.cleaned_data.get("remarks", None)
                
                    individual_quantity = form.cleaned_data.get("individual_quantity")
                    pack_quantity = form.cleaned_data.get("pack_quantity", None)
                    
                    if individual_quantity and pack_quantity:
                        total_individual = individual_quantity + (pack_quantity * item.pack_quantity)
                        if total_individual > item.current_quantity:
                            raise ValidationError(f"Total quantity to withdraw exceeds current stock.")

                    if individual_quantity:
                        item.withdraw(individual_quantity, user, False, remarks, purpose)
                    if pack_quantity:
                        item.withdraw(pack_quantity, user, True, remarks, purpose)
                    
                    messages.success(request, f"'{item.name}' withdrawn successfully")
                    return redirect(
                        f"{reverse_lazy('admin:inventory_item_change', args=[object_id])}#movements"
                    )
                except ValidationError as e:
                    messages.error(request, f"{e}")
            else:
                messages.error(request, form.errors)

        return render(
            request,
            "item/stock_action.html",
            {
                "form": form,
                "object": item,
                "title": "Withdraw",
                "current_individual_quantity": item.current_quantity,
                "current_pack_quantity": item.current_quantity / item.pack_quantity if item.pack_quantity > 0 else item.current_quantity,
                **self.admin_site.each_context(request),
            },
        )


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
            return [SupplierItemInline]
        return []


class InventorySettingsAdmin(BaseAdmin):
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_delete_permission(self, request, obj=None):
        return self.has_module_permission(request)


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
