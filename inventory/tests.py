from core.test_helpers import grant_inventory_read
from decimal import Decimal

from django.test import TestCase
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.utils import timezone

from inventory.models import (
    Item, Supplier, StockMovement, StockMovementPurpose
)

User = get_user_model()


class InventoryModelTests(TestCase):
    """
    Unit tests for inventory models with inline fixtures.
    Data is created once per class via setUpTestData().
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="tester", password="testpass123")
        grant_inventory_read(cls.user)

        cls.supplier = Supplier.objects.create(
            name="Acme Supplies",
            contact_person="John Doe",
            email="acme@example.com",
            phone="123456789",
            address="123 Warehouse Lane",
            notes="Preferred supplier",
        )

        cls.purpose = StockMovementPurpose.objects.create(
            name="Purchase",
            description="Stock purchased from supplier",
            is_active=True,
        )

        cls.item = Item.objects.create(
            name="Printer Ink",
            description="Black ink cartridge",
            individual_uom="piece",
            pack_uom="box",
            pack_quantity=10,
        )

    def test_initial_stock_is_zero(self):
        self.assertEqual(self.item.current_quantity, 0)

    def test_deposit_individual_units(self):
        self.item.deposit(quantity=5, user=self.user, purpose=self.purpose)
        self.assertEqual(self.item.current_quantity, 5)

    def test_deposit_packed_units(self):
        self.item.deposit(quantity=2, user=self.user, is_packed=True, supplier=self.supplier)
        self.assertEqual(self.item.current_quantity, 20)

    def test_withdraw_individual_units(self):
        self.item.deposit(quantity=10, user=self.user)
        self.item.withdraw(quantity=4, user=self.user)
        self.assertEqual(self.item.current_quantity, 6)

    def test_withdraw_packed_units(self):
        self.item.deposit(quantity=5, user=self.user, is_packed=True)
        self.item.withdraw(quantity=2, user=self.user, is_packed=True)
        self.assertEqual(self.item.current_quantity, 30)

    def test_withdraw_insufficient_stock_raises_error(self):
        self.item.deposit(quantity=3, user=self.user)
        with self.assertRaises(ValidationError):
            self.item.withdraw(quantity=5, user=self.user)

    def test_deposit_negative_quantity_raises_error(self):
        with self.assertRaises(ValidationError):
            self.item.deposit(quantity=-10, user=self.user)

    def test_withdraw_negative_quantity_raises_error(self):
        with self.assertRaises(ValidationError):
            self.item.withdraw(quantity=-2, user=self.user)

    def test_supplier_tracking_on_deposit(self):
        self.item.deposit(quantity=10, user=self.user, supplier=self.supplier)
        total = self.supplier.total_supplied_for_item(self.item)
        self.assertEqual(total, 10)

    def test_supplier_total_summary(self):
        self.item.deposit(quantity=10, user=self.user, supplier=self.supplier)
        self.item.deposit(quantity=1, user=self.user, is_packed=True, supplier=self.supplier)
        total = self.supplier.total_supplied_for_item(self.item)
        self.assertEqual(total, 20)

    def test_supplied_between_dates(self):
        now = timezone.now()
        earlier = now - timezone.timedelta(days=5)
        later = now + timezone.timedelta(days=5)
        self.item.deposit(quantity=10, user=self.user, supplier=self.supplier)
        results = self.supplier.supplied_between(earlier, later)
        self.assertEqual(results.count(), 1)

    def test_item_suppliers_summary(self):
        self.item.deposit(quantity=5, user=self.user, supplier=self.supplier)
        summary = list(self.item.suppliers_summary())
        self.assertEqual(summary[0]['supplier__name'], self.supplier.name)
        self.assertEqual(summary[0]['total'], 5)

    def test_movement_str_representation(self):
        self.item.deposit(quantity=2, user=self.user, is_packed=True, supplier=self.supplier)
        movement = StockMovement.objects.first()
        self.assertIn("DEPOSIT", str(movement))
        self.assertIn("box", str(movement))
        self.assertIn("Acme Supplies", str(movement))

    def test_quantity_in_individual_units_property(self):
        movement = StockMovement.objects.create(
            item=self.item,
            user=self.user,
            movement_type=StockMovement.DEPOSIT,
            quantity=3,
            is_packed=True,
            pack_quantity=self.item.pack_quantity,
        )
        self.assertEqual(movement.quantity_in_individual_units, 30)


class SupplierItemSummaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.supplier = Supplier.objects.create(name='Summary supplier')
        cls.item = Item.objects.create(
            name='Printing ink', individual_uom='bottle', pack_uom='box', pack_quantity=12,
        )

    def purchase(self, quantity, price, **kwargs):
        values = dict(
            supplier=self.supplier, item=self.item, movement_type=StockMovement.DEPOSIT,
            quantity=quantity, unit_price=price,
        )
        values.update(kwargs)
        return StockMovement.objects.create(**values)

    def summary(self):
        return self.supplier.items_summary().get(item__id=self.item.pk)

    def row(self):
        from inventory.admin import SupplierItemInline
        return SupplierItemInline.summary_row(self.summary())

    def test_historical_worth_and_quantity_use_recorded_pack_sizes(self):
        self.purchase(2, Decimal('1000.00'), is_packed=True, pack_quantity=10)
        self.purchase(5, Decimal('120.00'))
        self.purchase(1, Decimal('1800.00'), is_packed=True, pack_quantity=12)
        self.purchase(3, Decimal('999.00'), movement_type=StockMovement.WITHDRAW)
        other_supplier = Supplier.objects.create(name='Other supplier')
        self.purchase(8, Decimal('999.00'), supplier=other_supplier)

        summary = self.summary()
        self.assertEqual(summary['total'], 37)
        self.assertEqual(summary['total_worth'], Decimal('4400.00'))
        self.assertEqual(summary['latest_price'], Decimal('150.00'))
        self.assertEqual(summary['missing_prices'], 0)
        row = self.row()
        self.assertIn('12 bottles per box', row[0])
        self.assertIn('3 boxes + 1 bottle', row[1])
        self.assertIn('37 bottles total', row[1])
        self.assertIn('₱ 1,800.00 / box', row[2])
        self.assertIn('₱ 150.00 / bottle', row[2])
        self.assertIn('₱ 4,400.00', row[3])

    def test_latest_price_is_scoped_to_item_and_supplier(self):
        self.purchase(1, Decimal('120.00'))
        other_item = Item.objects.create(name='Paper', individual_uom='sheet')
        self.purchase(1, Decimal('999.00'), item=other_item)
        other_supplier = Supplier.objects.create(name='Other supplier')
        self.purchase(1, Decimal('888.00'), supplier=other_supplier)
        self.purchase(1, None)
        self.assertEqual(self.summary()['latest_price'], Decimal('120.00'))
        self.assertEqual(self.supplier.items_summary().count(), 2)

    def test_missing_prices_are_flagged_without_inventing_a_total(self):
        self.purchase(1, None)
        self.assertEqual(self.row()[2], '—')
        self.assertIn('Prices missing', self.row()[3])
        self.assertNotIn('₱', self.row()[3])
        self.purchase(2, Decimal('15.00'))
        self.assertIn('₱ 30.00', self.row()[3])
        self.assertIn('Partial · some prices missing', self.row()[3])
        self.assertEqual(self.summary()['total'], 3)

    def test_zero_prices_and_latest_timestamp_ties(self):
        now = timezone.now()
        self.purchase(1, Decimal('150.00'), timestamp=now)
        self.purchase(1, Decimal('0.00'), timestamp=now)
        self.assertEqual(self.summary()['latest_price'], Decimal('0.00'))
        self.assertIn('₱ 0.00 / box', self.row()[2])
        self.assertIn('₱ 0.00 / bottle', self.row()[2])
        self.assertNotIn('Partial', self.row()[3])

    def test_individual_only_items_and_untrusted_unit_labels(self):
        self.item.pack_uom = ''
        self.item.save()
        self.purchase(1000, Decimal('2.50'))
        self.assertEqual(self.row()[1], '1,000 bottles')
        self.assertEqual(self.row()[2], '₱ 2.50 / bottle')
        self.item.pack_uom = '<script>box</script>'
        self.item.save()
        row = self.row()
        self.assertNotIn('<script>', row[0])
        self.assertNotIn('<script>', row[1])
        self.assertNotIn('<script>', row[2])
        self.assertIn('&lt;script&gt;', row[2])

    def test_exact_packs_and_empty_supplier(self):
        self.assertEqual(list(self.supplier.items_summary()), [])
        self.purchase(8, Decimal('1800.00'), is_packed=True, pack_quantity=12)
        self.assertIn('8 boxes', self.row()[1])
        self.assertIn('96 bottles total', self.row()[1])
        self.assertNotIn(' + ', self.row()[1])

    def test_supplier_admin_renders_the_summary_table(self):
        from django.urls import reverse

        user = User.objects.create_superuser(username='summary-admin', password='testpass123')
        self.client.force_login(user)
        self.purchase(2, Decimal('1800.00'), is_packed=True, pack_quantity=12)
        self.purchase(1, Decimal('150.00'))
        response = self.client.get(reverse('admin:inventory_supplier_change', args=[self.supplier.pk]))
        self.assertContains(response, 'Total worth purchased')
        self.assertContains(response, 'data-label="Total worth purchased"')
        self.assertNotContains(response, 'data-label="<span')
        self.assertContains(response, '2 boxes + 1 bottle')
        self.assertContains(response, '25 bottles total')
        self.assertContains(response, '₱ 1,800.00 / box')
        self.assertContains(response, '₱ 150.00 / bottle')
        self.assertContains(response, '₱ 3,750.00')
        self.assertContains(response, 'aria-sort="ascending"')
        self.assertContains(response, 'Rows per page')
        self.assertContains(response, 'items_sort=-item')
        self.assertContains(response, 'items_sort=worth')
        inline = response.context['inline_admin_formsets'][0]
        self.assertContains(response, '#' + inline.formset.prefix)

    def test_fractional_individual_price_preserves_pack_price(self):
        self.item.individual_uom = 'sheet'
        self.item.pack_uom = 'ream'
        self.item.pack_quantity = 500
        self.item.save()
        self.purchase(12, Decimal('240.00'), is_packed=True, pack_quantity=500)
        self.assertEqual(self.summary()['latest_price'], Decimal('0.48'))
        self.assertIn('₱ 240.00 / ream', self.row()[2])
        self.assertIn('₱ 0.48 / sheet', self.row()[2])

    def summary_context(self, **params):
        from django.test import RequestFactory
        from inventory.admin import SupplierItemInline

        return SupplierItemInline.summary_context(RequestFactory().get('/', params), self.supplier)

    def test_sorting_uses_numeric_worth_with_missing_values_last(self):
        for name, price in [('alpha', '100.00'), ('Beta', '9.00'), ('Zero', '0.00'), ('Missing', None)]:
            item = Item.objects.create(name=name, individual_uom='piece')
            self.purchase(1, Decimal(price) if price is not None else None, item=item)

        def names(sort):
            return [row['item__name'] for row in self.summary_context(items_sort=sort)['page']]

        self.assertEqual(names('worth'), ['Zero', 'Beta', 'alpha', 'Missing'])
        self.assertEqual(names('-worth'), ['alpha', 'Beta', 'Zero', 'Missing'])
        self.assertEqual(names('item'), ['alpha', 'Beta', 'Missing', 'Zero'])
        self.assertEqual(names('-item'), ['Zero', 'Missing', 'Beta', 'alpha'])
        self.assertEqual(names('invalid'), names('item'))

    def test_pagination_sizes_and_links_preserve_sort_and_tab_parameters(self):
        from urllib.parse import parse_qs, urlsplit

        for number in range(26):
            item = Item.objects.create(name=f'Item {number:02}', individual_uom='piece')
            self.purchase(1, Decimal(number), item=item)
        context = self.summary_context(items_sort='-worth', items_page=2, items_page_size=10, keep='yes')
        self.assertEqual(context['page'].paginator.count, 26)
        self.assertEqual(len(context['rows']), 10)
        self.assertEqual([row['total_worth'] for row in context['page']],
                         [Decimal(number) for number in range(15, 5, -1)])
        next_params = parse_qs(urlsplit(context['next_url']).query)
        self.assertEqual(next_params, {'items_sort': ['-worth'], 'items_page': ['3'],
                                      'items_page_size': ['10'], 'keep': ['yes']})
        worth_params = parse_qs(urlsplit(context['headers'][3]['url']).query)
        self.assertEqual(worth_params['items_sort'], ['worth'])
        self.assertEqual(worth_params['items_page'], ['1'])
        size_params = parse_qs(urlsplit(context['page_sizes'][1]['url']).query)
        self.assertEqual(size_params['items_page_size'], ['25'])
        self.assertEqual(size_params['items_page'], ['1'])
        self.assertEqual(size_params['items_sort'], ['-worth'])
        for size in (10, 25, 50, 100):
            self.assertEqual(len(self.summary_context(items_page_size=size)['rows']), min(size, 26))
        invalid = self.summary_context(items_page='bad', items_page_size='999')
        self.assertEqual(invalid['page'].number, 1)
        self.assertEqual(len(invalid['rows']), 10)
        self.assertEqual(self.summary_context(items_page=999)['page'].number, 3)

    def test_item_sort_includes_displayed_attributes(self):
        for size in ('Z', 'A'):
            item = Item.objects.create(name='Paper', individual_uom='sheet', attributes={'Size': size})
            self.purchase(1, Decimal('1.00'), item=item)
        for sort, expected in [('item', ['A', 'Z']), ('-item', ['Z', 'A'])]:
            rows = self.summary_context(items_sort=sort)['page']
            self.assertEqual([row['item__attributes']['Size'] for row in rows], expected)


class SupplierReactiveTableTests(TestCase):
    """HTTP behavior for table-only updates inside the supplier edit form."""

    @classmethod
    def setUpTestData(cls):
        cls.supplier = Supplier.objects.create(name='Summary supplier')
        cls.admin_user = User.objects.create_superuser(username='reactive-admin', password='testpass123')
        for number in range(26):
            item = Item.objects.create(name=f'Reactive item {number:02}', individual_uom='piece')
            StockMovement.objects.create(supplier=cls.supplier, item=item, quantity=1,
                                         movement_type=StockMovement.DEPOSIT, unit_price=Decimal(number))

    def setUp(self):
        from django.urls import reverse

        self.client.force_login(self.admin_user)
        self.url = reverse('admin:inventory_supplier_items', args=[self.supplier.pk])
        self.change_url = reverse('admin:inventory_supplier_change', args=[self.supplier.pk])

    def test_partial_sort_pagination_and_page_size(self):
        for params, expected in [({'items_sort': '-worth'}, Decimal(25)),
                                 ({'items_sort': '-worth', 'items_page': 2}, Decimal(15)),
                                 ({'items_sort': '-worth', 'items_page_size': 25}, Decimal(25))]:
            response = self.client.get(self.url, params, HTTP_HX_REQUEST='true')
            self.assertEqual(response.status_code, 200)
            table = response.context['table']
            self.assertEqual(table['page'][0]['total_worth'], expected)
            self.assertContains(response, 'id="supplier-items-table"')
            self.assertContains(response, 'hx-target="#supplier-items-table"')
            self.assertContains(response, 'hx-params="items_page_size"')
            self.assertNotContains(response, '<html')
            self.assertNotContains(response, '<form')
            self.assertNotContains(response, 'window.location.assign')
            self.assertEqual(response['HX-Push-Url'], table['url'])
            self.assertTrue(table['url'].startswith(self.change_url + '?'))
            self.assertTrue(table['url'].endswith('#inventory-item'))
            self.assertIn('HX-Request', response['Vary'])
            if params.get('items_page_size'):
                self.assertEqual(len(table['rows']), 25)

    def test_normal_navigation_and_history_restore_return_full_edit_form(self):
        response = self.client.get(self.url, {'items_page': 2})
        self.assertEqual(response.status_code, 302)
        response = self.client.get(self.change_url, {'items_page': 2},
                                   HTTP_HX_REQUEST='true', HTTP_HX_HISTORY_RESTORE_REQUEST='true')
        self.assertContains(response, 'id="supplier_form"')
        self.assertContains(response, 'id="supplier-items-table"')
        self.assertContains(response, 'hx-sync="this:replace"')
        self.assertContains(response, 'hx-history="false"')
        self.assertContains(response, 'core/reactive.js')
        self.assertContains(response, 'value="Summary supplier"')

    def test_session_expiry_redirects_the_whole_page_to_login(self):
        self.client.logout()
        response = self.client.get(self.url, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertIn('/admin/login/', response['HX-Redirect'])
        self.assertNotContains(response, 'supplier-items-table')

    def test_fragment_respects_object_permission_and_method(self):
        from unittest.mock import patch
        from inventory.admin import SupplierAdmin

        with patch.object(SupplierAdmin, 'has_view_or_change_permission', return_value=False):
            self.assertEqual(self.client.get(self.url, HTTP_HX_REQUEST='true').status_code, 403)
        self.assertEqual(self.client.post(self.url, HTTP_HX_REQUEST='true').status_code, 405)
        self.assertEqual(self.client.get(self.url.replace(f'/{self.supplier.pk}/items/', '/999999/items/'),
                                         HTTP_HX_REQUEST='true').status_code, 404)

    def test_component_can_render_another_queryset_with_independent_parameters(self):
        from django.db.models.functions import Lower
        from django.template.loader import render_to_string
        from django.test import RequestFactory
        from core.ui import paginated_table

        request = RequestFactory().get('/', {'parts_sort': '-name', 'parts_page_size': 25,
                                            'items_page': 3})
        table = paginated_table(request, Item.objects.all(), [
            {'label': 'Name', 'key': 'name', 'order_by': Lower('name')},
            {'label': 'Unit'},
        ], lambda item: [item.name, item.individual_uom], table_id='parts-table', label='Parts',
            page_url='/parts/', fragment_url='/parts/table/', prefix='parts')
        self.assertEqual(len(table['rows']), 25)
        self.assertEqual(table['headers'][0]['aria_sort'], 'descending')
        self.assertIn('items_page=3', table['next_url'])
        markup = render_to_string('components/reactive/table_region.html', {'table': table})
        self.assertIn('id="parts-table"', markup)
        self.assertIn('hx-target="#parts-table"', markup)
        self.assertIn('name="parts_page_size"', markup)
        self.assertNotIn('supplier-items', markup)
