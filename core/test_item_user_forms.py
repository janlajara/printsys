from core.test_helpers import grant_inventory_read
from django import forms
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.admin.models import LogEntry
from django.test import Client, TestCase
from django.urls import reverse

from core.models import Role
from inventory.models import Item, ItemCategory, StockMovement, Supplier


class ItemUserFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='form-admin', password='test-pass')
        cls.user = get_user_model().objects.create_user(username='form-user', is_staff=True, password='old-test-password')
        grant_inventory_read(cls.user)
        cls.viewer = get_user_model().objects.create_user(is_staff=True, username='form-viewer', password='test-pass')
        grant_inventory_read(cls.viewer)
        cls.role = Role.objects.create(name='Operator')
        cls.category = ItemCategory.objects.create(name='Paper', attributes=['Brand', 'Size'])
        cls.plain = ItemCategory.objects.create(name='No attributes')
        cls.item = Item.objects.create(name='Paper', category=cls.category, individual_uom='sheet',
                                       pack_uom='ream', pack_quantity=500, attributes={'Brand': 'Acme', 'Size': 'A4'})
        cls.sso = apps.get_model('django_microsoft_sso', 'MicrosoftSSOUser').objects.create(
            user=cls.user, microsoft_id='test-provider-id', locale='en-PH')

    def setUp(self):
        self.client.force_login(self.admin)
        self.item_url = reverse('admin:inventory_item_change', args=[self.item.pk])
        self.user_url = reverse('admin:core_user_change', args=[self.user.pk])

    def inline_data(self, response):
        data = {}
        for inline in response.context['inline_admin_formsets']:
            formset = inline.formset
            data.update({f'{formset.prefix}-{key}': value for key, value in formset.management_form.initial.items()})
            for form in formset.forms:
                for name in form.fields:
                    bound = form[name]
                    value = bound.value()
                    if isinstance(bound.field.widget, forms.CheckboxInput):
                        if value:
                            data[bound.html_name] = 'on'
                    elif value is not None:
                        data[bound.html_name] = value
        return data

    def item_data(self):
        return {'name': 'Paper', 'category': self.category.pk, 'individual_uom': 'sheet', 'pack_uom': 'ream',
                'pack_quantity': 500, 'kvfield-attributes_Brand': 'Acme', 'kvfield-attributes_Size': 'A4', '_continue': 'Save'}

    def user_data(self):
        data = self.inline_data(self.client.get(self.user_url))
        data.update(username='form-user', email='user@example.com', first_name='Alex', last_name='Santos',
                    is_active='on', roles=[self.role.pk], _continue='Save')
        return data

    def assert_single_save(self, response):
        self.assertContains(response, 'name="_continue" class="ui-button ui-button-primary">Save</button>', count=1)
        self.assertNotContains(response, 'Save and continue editing')
        self.assertNotContains(response, 'Save and add another')
        self.assertTemplateUsed(response, 'components/forms/admin_fieldset.html')
        self.assertContains(response, 'ui-form-two-column')
        self.assertContains(response, 'data-ui-tabs')

    def test_all_four_pages_use_shared_layout_and_single_save(self):
        for url in (self.item_url, reverse('admin:inventory_item_add'), self.user_url, reverse('admin:core_user_add')):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assert_single_save(response)
        item = self.client.get(self.item_url)
        self.assertContains(item, 'id="item-stock-card"')
        self.assertContains(item, 'Deposit')
        self.assertContains(item, 'Withdraw')
        html = item.content.decode()
        header = html.split('class="ui-record-header"', 1)[1].split('role="tablist"', 1)[0]
        self.assertIn('ui-button-deposit', header)
        self.assertIn('ui-button-withdraw', header)
        self.assertEqual(html.count('ui-button-deposit'), 1)
        self.assertEqual(html.count('ui-button-withdraw'), 1)
        self.assertNotContains(item, reverse('admin:inventory_item_history', args=[self.item.pk]))
        self.assertNotContains(item, reverse('admin:inventory_item_add'))
        user = self.client.get(self.user_url)
        self.assertNotContains(user, '>Personal info</a>')
        self.assertContains(user, 'First name')
        self.assertContains(user, 'Last name')
        self.assertContains(user, 'Microsoft SSO')
        self.assertContains(user, 'data-relationship-picker')
        self.assertNotContains(user, reverse('admin:core_user_history', args=[self.user.pk]))
        self.assertNotContains(user, reverse('admin:core_user_add'))

    def test_item_create_and_edit_save_attributes_and_continue(self):
        data = self.item_data()
        data['name'] = 'New paper'
        response = self.client.post(reverse('admin:inventory_item_add'), data)
        item = Item.objects.get(name='New paper')
        self.assertRedirects(response, reverse('admin:inventory_item_change', args=[item.pk]))
        self.assertEqual(item.attributes, {'Brand': 'Acme', 'Size': 'A4'})
        data = self.inline_data(self.client.get(self.item_url)) | self.item_data()
        data['kvfield-attributes_Size'] = 'A3'
        response = self.client.post(self.item_url, data)
        self.assertRedirects(response, self.item_url)
        self.item.refresh_from_db()
        self.assertEqual(self.item.attributes['Size'], 'A3')

    def test_category_without_attributes_saves_empty_mapping(self):
        data = self.item_data()
        data.update(name='Plain item', category=self.plain.pk)
        data = {key: value for key, value in data.items() if not key.startswith('kvfield-')}
        response = self.client.post(reverse('admin:inventory_item_add'), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Item.objects.get(name='Plain item').attributes, {})

    def test_item_validation_preserves_category_attributes(self):
        data = self.item_data()
        data['name'] = ''
        response = self.client.post(reverse('admin:inventory_item_add'), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="kvfield-attributes_Brand" value="Acme"')
        self.assertContains(response, 'ui-form-errors')

    def test_user_create_opens_new_record_with_password_and_roles(self):
        response = self.client.post(reverse('admin:core_user_add'), {
            'username': 'new-form-user', 'email': 'new@example.com', 'password1': 'New-example-password-849',
            'password2': 'New-example-password-849', 'roles': [self.role.pk], '_continue': 'Save',
        })
        self.assertEqual(response.status_code, 302, response.context and response.context['adminform'].form.errors)
        user = get_user_model().objects.get(username='new-form-user')
        self.assertRedirects(response, reverse('admin:core_user_change', args=[user.pk]))
        self.assertTrue(user.check_password('New-example-password-849'))
        self.assertEqual(list(user.roles.all()), [self.role])
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.timekeeping_enabled)

    def test_user_edit_preserves_password_and_sso_and_saves_roles(self):
        response = self.client.post(self.user_url, self.user_data())
        self.assertEqual(response.status_code, 302, response.context and response.context['adminform'].form.errors)
        self.assertRedirects(response, self.user_url)
        self.user.refresh_from_db()
        self.sso.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Alex')
        self.assertTrue(self.user.check_password('old-test-password'))
        self.assertEqual(list(self.user.roles.all()), [self.role])
        self.assertEqual(self.sso.microsoft_id, 'test-provider-id')
        self.assertEqual(self.sso.locale, 'en-PH')

    def test_personal_field_errors_select_the_combined_account_tab(self):
        data = self.user_data()
        data['first_name'] = 'A' * 151
        response = self.client.post(self.user_url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-error-tab="account-settings"')
        self.assertContains(response, 'ui-form-errors')

    def test_sso_inline_validation_selects_its_tab(self):
        data = self.user_data()
        inline = self.client.get(self.user_url).context['inline_admin_formsets'][0]
        data[inline.formset.forms[0].add_prefix('locale')] = 'x' * 1000
        response = self.client.post(self.user_url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'data-error-tab="{inline.formset.prefix}"')
        self.sso.refresh_from_db()
        self.assertEqual(self.sso.locale, 'en-PH')

    def test_permissions_readonly_items_and_popup_saves_are_preserved(self):
        self.client.force_login(self.viewer)
        response = self.client.get(self.item_url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="_continue"')
        self.assertEqual(self.client.get(self.user_url).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:core_user_add')).status_code, 403)
        self.client.force_login(self.admin)
        for url in (self.item_url, self.user_url):
            response = self.client.get(url, {'_popup': 1})
            self.assertContains(response, 'name="_save" class="ui-button ui-button-primary">Save</button>')

    def test_password_modal_uses_native_validation_and_audit_log(self):
        url = reverse('admin:auth_user_password_change', args=[self.user.pk])
        response = self.client.get(url, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'data-modal-title=')
        self.assertNotContains(response, '<html')
        response = self.client.post(url, {'password1': 'a', 'password2': 'b'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 422)
        response = self.client.post(url, {'password1': 'Updated-example-password-839',
                                         'password2': 'Updated-example-password-839',
                                         'usable_password': 'true', 'set-password': 'Save'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        self.assertIn('ui-modal-saved', response['HX-Trigger'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Updated-example-password-839'))
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.user.pk)).exists())
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(url, HTTP_HX_REQUEST='true').status_code, 403)
        self.client.logout()
        self.assertIn('/admin/login/', self.client.get(url, HTTP_HX_REQUEST='true')['HX-Redirect'])

    def test_password_form_keeps_csrf_protection(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        response = client.post(reverse('admin:auth_user_password_change', args=[self.user.pk]), {}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 403)

    def test_stock_history_uses_readonly_shared_table_and_separate_corrections(self):
        movement = StockMovement.objects.create(item=self.item, quantity=2, movement_type=StockMovement.DEPOSIT,
                                                is_packed=True, pack_quantity=500, unit_price=250)
        detail = self.client.get(self.item_url)
        self.assertTemplateUsed(detail, 'components/reactive/data_table.html')
        self.assertContains(detail, 'id="item-history-table"')
        data = self.inline_data(detail) | self.item_data()
        data['movements-0-quantity'] = 99
        response = self.client.post(self.item_url, data)
        self.assertEqual(response.status_code, 302)
        movement.refresh_from_db()
        self.assertEqual(movement.quantity, 2)

    def test_item_suppliers_reuses_reactive_table_and_pack_prices(self):
        for number in range(12):
            supplier = Supplier.objects.create(name=f'Purchase supplier {number:02}')
            StockMovement.objects.create(item=self.item, supplier=supplier, quantity=2, movement_type=StockMovement.DEPOSIT,
                                         is_packed=True, pack_quantity=500, unit_price=250)
        url = reverse('admin:inventory_item_suppliers', args=[self.item.pk])
        response = self.client.get(url, {'suppliers_page': 2, 'suppliers_page_size': 10}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'components/reactive/data_table.html')
        self.assertContains(response, 'ui-data-table-loading')
        self.assertContains(response, '2 reams')
        self.assertContains(response, '250.00 / ream')
        self.assertContains(response, '0.50 / sheet')
        self.assertNotContains(response, '<html')
        self.assertEqual(len(response.context['table']['rows']), 2)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.post(url, HTTP_HX_REQUEST='true').status_code, 405)

    def test_stock_card_shows_full_packs_and_remaining_units(self):
        StockMovement.objects.create(item=self.item, quantity=25, movement_type=StockMovement.DEPOSIT,
                                     is_packed=True, pack_quantity=500)
        StockMovement.objects.create(item=self.item, quantity=250, movement_type=StockMovement.WITHDRAW)
        response = self.client.get(self.item_url)
        self.assertTemplateUsed(response, 'components/forms/data_card.html')
        card = response.context['ui_sidebar_cards']['general']
        self.assertEqual([(stat['value'], stat['unit']) for stat in card['stats']], [('24', 'reams'), ('250', 'sheets')])
        self.assertEqual(card['footer'], '500 sheets per ream')
        self.assertContains(response, 'ui-form-sidebar-layout')
        self.assertNotContains(response, 'ui-form-summary')

    def test_zero_exact_pack_and_individual_only_stock_cards(self):
        response = self.client.get(self.item_url)
        self.assertEqual([stat['value'] for stat in response.context['ui_sidebar_cards']['general']['stats']], ['0', '0'])
        StockMovement.objects.create(item=self.item, quantity=2, movement_type=StockMovement.DEPOSIT,
                                     is_packed=True, pack_quantity=500)
        response = self.client.get(self.item_url)
        self.assertEqual([stat['value'] for stat in response.context['ui_sidebar_cards']['general']['stats']], ['2', '0'])
        self.item.pack_uom = ''
        self.item.pack_quantity = 1
        self.item.save()
        response = self.client.get(self.item_url)
        stats = response.context['ui_sidebar_cards']['general']['stats']
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]['value'], '1,000')
        self.assertEqual(stats[0]['label'], 'Individual units')

    def test_create_never_shows_stock_card_and_invalid_edits_use_saved_pack_size(self):
        url = reverse('admin:inventory_item_add')
        self.assertNotContains(self.client.get(url), 'id="item-stock-card"')
        data = self.item_data()
        data['name'] = ''
        self.assertNotContains(self.client.post(url, data), 'id="item-stock-card"')
        StockMovement.objects.create(item=self.item, quantity=12250, movement_type=StockMovement.DEPOSIT)
        data.update(self.inline_data(self.client.get(self.item_url)))
        data['pack_quantity'] = 100
        response = self.client.post(self.item_url, data)
        self.assertEqual(response.status_code, 200)
        card = response.context['ui_sidebar_cards']['general']
        self.assertEqual([stat['value'] for stat in card['stats']], ['24', '250'])
        self.assertEqual(card['footer'], '500 sheets per ream')
