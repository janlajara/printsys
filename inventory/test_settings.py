from core.test_helpers import grant_inventory_read
import json
from urllib.parse import parse_qs, urlsplit

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from inventory.models import Item, ItemCategory, StockMovement, StockMovementPurpose


class InventorySettingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='settings-admin', password='test-pass')
        cls.user = get_user_model().objects.create_user(is_staff=True, username='settings-user', password='test-pass')
        grant_inventory_read(cls.user)
        cls.category = ItemCategory.objects.create(name='Paper', attributes=['Size'])
        cls.purpose = StockMovementPurpose.objects.create(name='Purchase')
        cls.item = Item.objects.create(name='Paper A4', individual_uom='sheet', category=cls.category)
        cls.movement = StockMovement.objects.create(item=cls.item, purpose=cls.purpose, quantity=10,
                                                   movement_type=StockMovement.DEPOSIT)

    def setUp(self):
        self.client.force_login(self.admin)

    def url(self, action='', kind='categories', pk=None):
        if not action:
            return reverse('inventory-settings')
        kwargs = {'kind': kind}
        if pk is not None:
            kwargs['pk'] = pk
        return reverse('inventory-settings-' + action, kwargs=kwargs)

    def test_combined_page_uses_reusable_tables_and_dialog(self):
        response = self.client.get(self.url())
        self.assertContains(response, 'Item Categories')
        self.assertContains(response, 'Stock Action Purpose')
        self.assertContains(response, 'data-ui-modal aria-labelledby=', count=1)
        self.assertContains(response, 'core/modal.js')
        self.assertContains(response, 'core/tabs.js')
        self.assertTemplateUsed(response, 'components/navigation/tabs.html')
        for kind in ('categories', 'purposes'):
            self.assertContains(response, f'href="#settings-{kind}"')
            self.assertContains(response, f'aria-controls="settings-{kind}"')
            self.assertContains(response, f'aria-labelledby="inventory-settings-settings-{kind}-tab"')
        self.assertContains(response, 'id="settings-categories-table"')
        self.assertContains(response, 'id="settings-purposes-table"')
        self.assertContains(response, 'ui-modal-saved[detail.tableId')
        self.assertContains(response, '>Add</a>', count=2)
        self.assertNotContains(response, 'Save preview')

    def test_regular_user_cannot_access_settings_or_legacy_admin_routes(self):
        self.client.force_login(self.user)
        for path in [self.url(), self.url('table'), self.url('add'), self.url('edit', pk=self.category.pk),
                     self.url('delete', pk=self.category.pk), self.url('table', 'purposes'),
                     self.url('add', 'purposes'), self.url('edit', 'purposes', self.purpose.pk),
                     self.url('delete', 'purposes', self.purpose.pk),
                     reverse('admin:inventory_itemcategory_changelist'),
                     reverse('admin:inventory_stockmovementpurpose_changelist'),
                     reverse('admin:inventory_itemcategory_add'),
                     reverse('admin:inventory_stockmovementpurpose_change', args=[self.purpose.pk])]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, HTTP_HX_REQUEST='true').status_code, 403)
                self.assertEqual(self.client.post(path, {'name': 'Unauthorized'}, HTTP_HX_REQUEST='true').status_code, 403)
        self.assertFalse(ItemCategory.objects.filter(name='Unauthorized').exists())

    def test_sidebar_hides_settings_for_regular_users_and_removes_inventory_tabs(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('admin:inventory_item_changelist'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('admin:inventory_supplier_changelist'))
        self.assertNotContains(response, 'href="' + self.url() + '"')
        self.assertNotContains(response, 'Stock Action Purpose')
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:inventory_item_changelist'))
        self.assertContains(response, 'href="' + self.url() + '"')
        from django.conf import settings
        self.assertFalse(any('inventory.item' in group.get('models', []) for group in settings.UNFOLD['TABS']))
        group = settings.UNFOLD['SIDEBAR']['navigation'][1]
        self.assertEqual([entry['title'] for entry in group['items']], ['Items', 'Suppliers', 'Settings'])
        self.assertTrue(all('icon' not in entry for entry in group['items']))

    def test_expired_session_redirects_whole_page_to_login(self):
        self.client.logout()
        response = self.client.get(self.url('add'), HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertIn('/admin/login/', response['HX-Redirect'])

    def test_create_edit_validation_and_audit_log(self):
        response = self.client.get(self.url('add'), HTTP_HX_REQUEST='true')
        self.assertNotContains(response, '<html')
        self.assertContains(response, '>Save</button>')
        self.assertNotContains(response, '>Delete</a>')
        response = self.client.post(self.url('add'), {'name': 'Ink', 'description': 'Printing ink',
                                                    'attributes': 'Brand,Color'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(json.loads(response['HX-Trigger'])['ui-modal-saved']['tableId'], 'settings-categories-table')
        record = ItemCategory.objects.get(name='Ink')
        self.assertEqual(record.attributes, ['Brand', 'Color'])
        response = self.client.post(self.url('edit', pk=record.pk), {'name': 'Ink updated', 'attributes': 'Brand'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        record.refresh_from_db()
        self.assertEqual(record.name, 'Ink updated')
        self.assertEqual(record.attributes, ['Brand'])
        response = self.client.post(self.url('add'), {'name': 'Paper'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 422)
        self.assertContains(response, 'already exists', status_code=422)
        self.assertNotIn('HX-Trigger', response)
        self.assertEqual(list(LogEntry.objects.order_by('action_time').values_list('action_flag', flat=True)), [ADDITION, CHANGE])

    def test_purpose_active_toggle_and_delete_confirmation_preserve_movements(self):
        response = self.client.post(self.url('edit', 'purposes', self.purpose.pk),
                                   {'name': 'Purchase', 'description': 'Incoming purchases'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        self.purpose.refresh_from_db()
        self.assertFalse(self.purpose.is_active)
        response = self.client.get(self.url('delete', 'purposes', self.purpose.pk), HTTP_HX_REQUEST='true')
        self.assertContains(response, '1 linked stock movement')
        self.assertContains(response, '>Confirm delete</button>')
        self.assertTrue(StockMovementPurpose.objects.filter(pk=self.purpose.pk).exists())
        response = self.client.post(self.url('delete', 'purposes', self.purpose.pk), HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        self.movement.refresh_from_db()
        self.assertIsNone(self.movement.purpose_id)
        self.assertTrue(LogEntry.objects.filter(action_flag=DELETION).exists())

    def test_category_deletion_keeps_linked_items_and_stock(self):
        response = self.client.get(self.url('delete', pk=self.category.pk), HTTP_HX_REQUEST='true')
        self.assertContains(response, '1 linked item')
        response = self.client.post(self.url('delete', pk=self.category.pk), HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        self.item.refresh_from_db()
        self.assertIsNone(self.item.category_id)
        self.assertEqual(self.item.current_quantity, 10)

    def test_table_pagination_and_sort_are_independent(self):
        ItemCategory.objects.bulk_create([ItemCategory(name=f'Category {number:02}') for number in range(23)])
        response = self.client.get(self.url('table'), {'categories_page': 2, 'purposes_page': 3,
                                                      'categories_sort': '-name'}, HTTP_HX_REQUEST='true')
        self.assertNotContains(response, 'settings-purposes-table')
        self.assertContains(response, 'settings-categories-table')
        self.assertNotContains(response, '<html')
        self.assertEqual(response.context['table']['page'].number, 2)
        self.assertEqual(response.context['table']['headers'][0]['aria_sort'], 'descending')
        self.assertEqual(parse_qs(urlsplit(response['HX-Push-Url']).query)['purposes_page'], ['3'])
        self.assertEqual(self.client.post(self.url('table')).status_code, 405)

    def test_full_page_fallback_and_csrf_protection(self):
        response = self.client.get(self.url('edit', pk=self.category.pk))
        self.assertContains(response, '<html')
        response = self.client.post(self.url('add', 'purposes'), {'name': 'Return', 'is_active': 'on'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(StockMovementPurpose.objects.get(name='Return').is_active)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(self.url('delete', pk=self.category.pk), HTTP_HX_REQUEST='true').status_code, 403)
        self.assertTrue(ItemCategory.objects.filter(pk=self.category.pk).exists())

    def test_unknown_kind_and_record_return_404(self):
        self.assertEqual(self.client.get(self.url('table', 'unknown')).status_code, 404)
        self.assertEqual(self.client.get(self.url('edit', pk=999999)).status_code, 404)
