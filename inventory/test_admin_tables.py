from core.test_helpers import grant_inventory_read
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.admin import ItemAdmin
from inventory.models import Item, ItemCategory, StockMovement, Supplier


class ReactiveAdminListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='list-admin', password='test-pass')
        cls.user = get_user_model().objects.create_user(is_staff=True, username='list-viewer', password='test-pass')
        grant_inventory_read(cls.user)
        cls.paper = ItemCategory.objects.create(name='Paper')
        cls.ink = ItemCategory.objects.create(name='Ink')
        for number in range(26):
            item = Item.objects.create(name=f'Paper {number:02}', category=cls.paper,
                                       individual_uom='sheet', pack_uom='ream', pack_quantity=10)
            StockMovement.objects.create(item=item, quantity=2, is_packed=True, pack_quantity=10,
                                         movement_type=StockMovement.DEPOSIT)
            Supplier.objects.create(name=f'Supplier {number:02}', contact_person=f'Contact {number:02}',
                                    email=f'supplier{number}@example.com')
        Item.objects.create(name='Black ink', category=cls.ink, individual_uom='bottle')

    def setUp(self):
        self.client.force_login(self.admin)
        self.items_url = reverse('admin:inventory_item_changelist')
        self.suppliers_url = reverse('admin:inventory_supplier_changelist')

    def test_item_list_keeps_native_search_filters_add_links_and_stock(self):
        response = self.client.get(self.items_url)
        self.assertContains(response, 'id="searchbar"')
        self.assertContains(response, 'name="q"')
        self.assertContains(response, 'id="changelist-filter"')
        self.assertContains(response, reverse('admin:inventory_item_add'))
        self.assertContains(response, 'id="item-list-table"')
        self.assertContains(response, '2 reams')
        self.assertContains(response, 'core/admin_table.js')
        self.assertEqual(response.context['cl'].list_per_page, 20)
        self.assertEqual([header['label'] for header in response.context['reactive_table']['headers']],
                         ['Category', 'Item', 'Unit of Measure', 'Current stock'])

    def test_item_search_and_category_filter_work_together(self):
        response = self.client.get(self.items_url, {'q': 'Paper 07', 'category__id__exact': self.paper.pk},
                                   HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '<html')
        self.assertNotContains(response, 'id="searchbar"')
        self.assertContains(response, 'Paper 07')
        self.assertNotContains(response, 'Paper 08')
        self.assertEqual(response.context['cl'].result_count, 1)
        query = parse_qs(urlsplit(response['HX-Push-Url']).query)
        self.assertEqual(query['q'], ['Paper 07'])
        self.assertEqual(query['category__id__exact'], [str(self.paper.pk)])

    def test_list_breadcrumbs_remain_visible_without_header_result_metadata(self):
        for url, label, query in ((self.items_url, 'items', {'q': 'Paper 07'}),
                                  (self.suppliers_url, 'suppliers', {})):
            response = self.client.get(url, query)
            heading = response.content.decode().split('<h1', 1)[1].split('</h1>', 1)[0]
            self.assertIn('Home', heading)
            self.assertIn(label, heading.lower())
            self.assertNotIn('result', heading)
            self.assertNotIn('total', heading)
            self.assertContains(response, 'results · Page')

    def test_pagination_page_size_and_native_ordering_preserve_search(self):
        response = self.client.get(self.items_url, {'q': 'Paper', 'p': 2, 'page_size': 10}, HTTP_HX_REQUEST='true')
        table = response.context['reactive_table']
        self.assertEqual(len(table['rows']), 10)
        self.assertEqual(table['page'].number, 2)
        self.assertContains(response, 'id="result_list"')
        self.assertContains(response, 'class="ui-table result-list"')
        self.assertNotContains(response, 'class="action-toggle"')
        self.assertNotContains(response, 'name="_selected_action"')
        item_header = next(header for header in table['headers'] if header['label'] == 'Item')
        query = parse_qs(urlsplit(item_header['url']).query)
        self.assertEqual(query['p'], ['1'])
        self.assertEqual(query['q'], ['Paper'])
        self.assertEqual(query['page_size'], ['10'])
        response = self.client.get(item_header['url'], HTTP_HX_REQUEST='true')
        self.assertEqual(response.context['cl'].result_list[0].name, 'Paper 00')
        header = next(header for header in response.context['reactive_table']['headers'] if header['label'] == 'Item')
        response = self.client.get(header['url'], HTTP_HX_REQUEST='true')
        self.assertEqual(response.context['cl'].result_list[0].name, 'Paper 25')

    def test_suppliers_use_shared_table_and_preserve_record_links(self):
        response = self.client.get(self.suppliers_url, {'page_size': 10, 'p': 2}, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'id="supplier-list-table-results"')
        self.assertContains(response, 'ui-data-table-loading')
        self.assertNotContains(response, '<html')
        self.assertEqual(len(response.context['reactive_table']['rows']), 10)
        supplier = response.context['cl'].result_list[0]
        self.assertContains(response, reverse('admin:inventory_supplier_change', args=[supplier.pk]))
        self.assertContains(response, supplier.email)
        self.assertEqual(parse_qs(urlsplit(response['HX-Push-Url']).query)['p'], ['2'])

    def test_item_and_supplier_lists_omit_selection_and_bulk_actions(self):
        for url, widths in ((self.items_url, ['20%', '40%', '20%', '20%']),
                            (self.suppliers_url, ['40%', '30%', '30%'])):
            for headers in ({}, {'HTTP_HX_REQUEST': 'true'}):
                response = self.client.get(url, **headers)
                self.assertNotContains(response, 'id="action-toggle"')
                self.assertNotContains(response, 'name="_selected_action"')
                self.assertNotContains(response, 'name="action"')
                self.assertEqual([column['width'] for column in response.context['reactive_table']['headers']], widths)

    def test_regular_viewers_do_not_gain_actions_or_add_permissions(self):
        self.client.force_login(self.user)
        for url in (self.items_url, self.suppliers_url):
            response = self.client.get(url, HTTP_HX_REQUEST='true')
            self.assertEqual(response.status_code, 200)
            self.assertFalse(any(header['checkbox'] for header in response.context['reactive_table']['headers']))
            self.assertNotContains(response, 'name="_selected_action"')
        with patch.object(ItemAdmin, 'has_view_or_change_permission', return_value=False):
            self.assertEqual(self.client.get(self.items_url, HTTP_HX_REQUEST='true').status_code, 403)

    def test_expired_session_and_history_restore(self):
        response = self.client.get(self.items_url, {'q': 'Paper', 'page_size': 10, 'p': 2},
                                   HTTP_HX_REQUEST='true', HTTP_HX_HISTORY_RESTORE_REQUEST='true')
        self.assertContains(response, '<html')
        self.assertContains(response, 'id="searchbar"')
        self.assertContains(response, 'id="item-list-table"')
        self.client.logout()
        for url in (self.items_url, self.suppliers_url):
            response = self.client.get(url, HTTP_HX_REQUEST='true')
            self.assertIn('/admin/login/', response['HX-Redirect'])

    def test_popup_selection_and_escaped_cell_content(self):
        Item.objects.create(name='<script>unsafe</script>', category=self.paper, individual_uom='sheet')
        response = self.client.get(self.items_url, {'q': 'unsafe', '_popup': 1})
        self.assertContains(response, 'data-popup-opener=')
        self.assertNotContains(response, '<script>unsafe</script>')
        self.assertContains(response, '&lt;script&gt;unsafe&lt;/script&gt;')

    def test_page_size_parameter_is_validated_not_treated_as_a_model_filter(self):
        response = self.client.get(self.items_url, {'page_size': 'invalid'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['cl'].list_per_page, 20)
        response = self.client.get(self.items_url, {'page_size': 25}, HTTP_HX_REQUEST='true')
        self.assertEqual(len(response.context['reactive_table']['rows']), 25)
