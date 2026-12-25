from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from inventory.models import Item, ItemCategory, StockMovement, StockMovementPurpose, Supplier


class StockModalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='stock-admin', password='test-pass')
        cls.category = ItemCategory.objects.create(name='Paper')
        cls.item = Item.objects.create(name='Paper', category=cls.category, individual_uom='sheet', pack_uom='ream', pack_quantity=500)
        cls.purpose = StockMovementPurpose.objects.create(name='Purchase')
        cls.supplier = Supplier.objects.create(name='Paper supplier')

    def setUp(self):
        self.client.force_login(self.admin)
        self.deposit = reverse('admin:inventory_item_deposit', args=[self.item.pk])
        self.withdraw = reverse('admin:inventory_item_withdraw', args=[self.item.pk])
        self.data = {'pack_quantity': 2, 'individual_quantity': 50, 'purpose': self.purpose.pk,
                     'supplier': self.supplier.pk, 'unit_price': '250', 'price_unit': 'pack', 'remarks': 'Delivery'}

    def test_modal_and_page_fallback(self):
        for url in (self.deposit, self.withdraw):
            response = self.client.get(url, HTTP_HX_REQUEST='true')
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, 'item/stock_action_editor.html')
            self.assertContains(response, 'data-stock-action')
            self.assertNotContains(response, '<html')
            self.assertTemplateUsed(self.client.get(url), 'item/stock_action.html')
        self.assertContains(self.client.get(self.deposit, HTTP_HX_REQUEST='true'), 'name="price_unit"')
        self.assertNotContains(self.client.get(self.withdraw, HTTP_HX_REQUEST='true'), 'name="unit_price"')
        detail = self.client.get(reverse('admin:inventory_item_change', args=[self.item.pk]))
        self.assertContains(detail, 'id="ui-modal"', count=1)
        self.assertContains(detail, 'hx-target="#ui-modal-body"', count=2)

    def test_unpacked_item_disables_pack_quantity_in_both_modals(self):
        self.item.pack_uom = ''
        self.item.save(update_fields=['pack_uom'])
        for url in (self.deposit, self.withdraw):
            response = self.client.get(url, HTTP_HX_REQUEST='true')
            form = response.context['form']
            self.assertTrue(form.fields['pack_quantity'].disabled)
            self.assertIn('disabled', str(form['pack_quantity']))
        response = self.client.post(self.deposit, self.data | {'individual_quantity': 3, 'price_unit': 'individual'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.current_quantity, 3)
        self.assertFalse(self.item.movements.filter(is_packed=True).exists())

    def test_pack_price_mixed_units_and_out_of_band_stock_card(self):
        response = self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertIn('ui-modal-saved', response['HX-Trigger-After-Swap'])
        self.assertContains(response, 'id="item-stock-card"')
        self.assertContains(response, 'hx-swap-oob="outerHTML"')
        self.assertEqual(self.item.current_quantity, 1050)
        self.assertEqual(self.item.movements.get(is_packed=True).unit_price, Decimal('250'))
        self.assertEqual(self.item.movements.get(is_packed=False).unit_price, Decimal('.5'))
        self.assertEqual(sum(m.quantity*m.unit_price for m in self.item.movements.all()), Decimal('525'))

    def test_individual_price_conversion_and_small_price_precision(self):
        self.data.update(price_unit='individual', unit_price='.001234')
        response = self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.movements.get(is_packed=True).unit_price, Decimal('.617'))
        self.assertEqual(self.item.movements.get(is_packed=False).unit_price, Decimal('.001234'))
        self.data.update(price_unit='pack', unit_price='1', individual_quantity=1, pack_quantity=1)
        self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        self.assertEqual(self.item.movements.order_by('-pk').first().unit_price, Decimal('.002'))

    def test_validation_retains_inputs_and_creates_no_partial_movements(self):
        for changes in ({'purpose': ''}, {'unit_price': '-1'}, {'pack_quantity': '-1'},
                        {'price_unit': 'invalid'}, {'pack_quantity': '', 'individual_quantity': ''}):
            response = self.client.post(self.deposit, self.data | changes, HTTP_HX_REQUEST='true')
            self.assertEqual(response.status_code, 422)
            self.assertFalse(self.item.movements.exists())
        self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        before = self.item.movements.count()
        response = self.client.post(self.withdraw, {'pack_quantity': 2, 'individual_quantity': 51, 'purpose': self.purpose.pk}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.item.movements.count(), before)
        self.assertEqual(self.item.current_quantity, 1050)
        self.assertContains(response, 'Quantity to withdraw exceeds current stock.', status_code=422)
        original = Item.deposit
        def fail_second(item, quantity, *args, **kwargs):
            if quantity == 50:
                raise ValidationError('Failed')
            return original(item, quantity, *args, **kwargs)
        with patch.object(Item, 'deposit', autospec=True, side_effect=fail_second):
            response = self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.item.movements.count(), before)

    def test_withdraw_updates_stock_and_timestamp_is_saved(self):
        self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        response = self.client.post(self.withdraw, {'pack_quantity': 1, 'individual_quantity': 25, 'purpose': self.purpose.pk,
                                                  'timestamp_0': '2026-12-20', 'timestamp_1': '10:30:00'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.current_quantity, 525)
        self.assertEqual(StockMovement.objects.filter(movement_type='WITHDRAW').count(), 2)
        self.assertTrue(all(m.timestamp.day == 20 for m in self.item.movements.filter(movement_type='WITHDRAW')))

    def test_unpacked_item_and_optional_price(self):
        self.item.pack_uom = ''
        self.item.pack_quantity = 1
        self.item.save()
        response = self.client.post(self.deposit, {'individual_quantity': 3, 'purpose': self.purpose.pk, 'price_unit': 'individual'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.item.current_quantity, 3)
        self.assertIsNone(self.item.movements.get().unit_price)
        self.assertEqual(self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true').status_code, 422)

    def test_auth_permissions_methods_and_csrf(self):
        self.client.logout()
        response = self.client.get(self.deposit, HTTP_HX_REQUEST='true')
        self.assertIn('HX-Redirect', response)
        viewer = get_user_model().objects.create_user(username='viewer', is_staff=True, password='test-pass')
        self.client.force_login(viewer)
        self.assertEqual(self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true').status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.put(self.deposit, HTTP_HX_REQUEST='true').status_code, 405)
        self.assertEqual(self.client.get(self.deposit.replace(str(self.item.pk)+'/deposit', '999999/deposit'), HTTP_HX_REQUEST='true').status_code, 404)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(self.deposit, self.data, HTTP_HX_REQUEST='true').status_code, 403)

    def test_history_fragment_refreshes_after_stock_actions(self):
        url = reverse('admin:inventory_item_stock_history', args=[self.item.pk])
        before = self.client.get(url, HTTP_HX_REQUEST='true')
        self.assertContains(before, 'data-stock-history')
        self.assertContains(before, 'ui-stock-updated from:body')
        self.assertNotContains(before, '<html')
        self.client.post(self.deposit, self.data, HTTP_HX_REQUEST='true')
        after = self.client.get(url, HTTP_HX_REQUEST='true')
        self.assertEqual(after.context['table']['page'].paginator.count, 2)
        response = self.client.post(self.withdraw, {'individual_quantity': 1, 'purpose': self.purpose.pk}, HTTP_HX_REQUEST='true')
        import json
        self.assertIn('ui-stock-updated', json.loads(response['HX-Trigger-After-Swap']))
        after = self.client.get(url, HTTP_HX_REQUEST='true')
        self.assertEqual(after.context['table']['page'].paginator.count, 3)
        self.assertIn('−1 sheet', str(after.context['table']['rows'][0][2]))
        invalid = self.client.post(self.withdraw, {'individual_quantity': 99999, 'purpose': self.purpose.pk}, HTTP_HX_REQUEST='true')
        self.assertNotIn('HX-Trigger-After-Swap', invalid)

    def test_history_fragment_is_protected_and_get_only(self):
        url = reverse('admin:inventory_item_stock_history', args=[self.item.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post(url, HTTP_HX_REQUEST='true').status_code, 405)
        self.assertEqual(self.client.get(url.replace(str(self.item.pk)+'/stock-history', '999999/stock-history'), HTTP_HX_REQUEST='true').status_code, 404)
        self.client.logout()
        self.assertIn('HX-Redirect', self.client.get(url, HTTP_HX_REQUEST='true'))

    def test_deposit_supplier_options_render_and_bound_selection_is_retained(self):
        self.item.deposit(1,self.admin,supplier=self.supplier,purpose=self.purpose)
        other=Supplier.objects.create(name='Another supplier')
        for partial in (False,True):
            response=self.client.get(self.deposit,HTTP_HX_REQUEST='true' if partial else 'false')
            self.assertContains(response,f'value="{self.supplier.pk}">{self.supplier.name}</option>')
            self.assertContains(response,f'value="{other.pk}">{other.name}</option>')
        response=self.client.post(self.deposit,self.data|{'purpose':''},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,422)
        self.assertContains(response,f'value="{self.supplier.pk}" selected>{self.supplier.name}</option>',status_code=422)

    def test_individual_only_deposit_rejects_pack_price_basis(self):
        data=self.data | {'pack_quantity':'','individual_quantity':50,'price_unit':'pack','unit_price':'250'}
        response=self.client.post(self.deposit,data,HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,422)
        self.assertContains(response,'Choose the individual price unit',status_code=422)
        self.assertFalse(self.item.movements.exists())
        response=self.client.post(self.deposit,data|{'price_unit':'individual','unit_price':'.5'},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.item.movements.get().unit_price,Decimal('.5'))
        self.assertEqual(self.item.current_quantity,50)
