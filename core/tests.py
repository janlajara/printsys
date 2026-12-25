from core.test_helpers import grant_inventory_read
import json
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import Item, ItemCategory, StockMovement, StockMovementPurpose


class ReactiveDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(is_staff=True, username='dashboard', password='test-pass', is_active=True)
        grant_inventory_read(cls.user)
        cls.category = ItemCategory.objects.create(name='Paper')
        cls.other_category = ItemCategory.objects.create(name='Ink')
        cls.today = timezone.localdate()
        cls.items = []
        for number in range(12):
            item = Item.objects.create(name=f'Paper {number:02}', category=cls.category,
                                       individual_uom='sheet', pack_uom='ream', pack_quantity=100)
            cls.items.append(item)
            item.deposit(quantity=2, user=cls.user, is_packed=True)
            item.deposit(quantity=1, user=cls.user)
        cls.other_item = Item.objects.create(name='Ink', category=cls.other_category, individual_uom='bottle')
        cls.other_item.deposit(quantity=5, user=cls.user)
        cls.old_item = Item.objects.create(name='Old stock', individual_uom='piece')
        cls.old_item.deposit(quantity=9, user=cls.user)
        StockMovement.objects.filter(item=cls.old_item).update(timestamp=timezone.now() - timedelta(days=90))

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse('dashboard')
        self.params = {'start_date': self.today.isoformat(), 'end_date': self.today.isoformat()}

    def test_normal_page_uses_unfold_and_defaults_to_thirty_days(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'hx-target="#dashboard-results"')
        self.assertContains(response, 'core/reactive.js')
        self.assertEqual(response.context['report_start'], self.today - timedelta(days=29))
        self.assertEqual(response.context['summary_pagination']['page'].paginator.count, 13)
        self.assertNotContains(response, 'window.location.reload')
        self.assertNotContains(response, 'Old stock')

    def test_both_reports_use_the_shared_table_and_keep_panel_targets(self):
        response = self.client.get(self.url)
        for name in ('summary', 'history'):
            table = response.context[f'{name}_table']
            self.assertContains(response, f'id="dashboard-{name}-table"')
            self.assertEqual(table['target'], f'#dashboard-{name}')
            self.assertTrue(all(column['width'].endswith('%') for column in table['headers']))
            self.assertEqual(sum(int(column['width'].rstrip('%')) for column in table['headers']), 100)
        self.assertContains(response, 'ui-data-table-loading', count=2)
        self.assertContains(response, 'data-ui-table-size', count=2)
        self.assertNotContains(response, 'Updating…')
        self.assertNotContains(response, '<form method="get" action="/admin/" class="ui-page-size"')

    def test_anonymous_requests_require_login(self):
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), reverse('admin:login') + '?next=/admin/')
        response = self.client.get(self.url, HTTP_HX_REQUEST='true')
        self.assertIn(reverse('admin:login'), response['HX-Redirect'])
        self.assertNotContains(response, 'Stock movement history')

    def test_nonstaff_and_inactive_accounts_cannot_access_fragments(self):
        for flags in ({'is_staff': False}, {'is_active': False}):
            with self.subTest(flags=flags):
                get_user_model().objects.filter(pk=self.user.pk).update(is_staff=True, is_active=True)
                get_user_model().objects.filter(pk=self.user.pk).update(**flags)
                response = self.client.get(self.url, HTTP_HX_REQUEST='true')
                self.assertIn('HX-Redirect', response)
                self.assertNotContains(response, 'Stock movement history')

    def test_filter_returns_report_fragment_and_applies_category_everywhere(self):
        response = self.client.get(self.url, {**self.params, 'category': self.category.pk}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '<html')
        self.assertContains(response, 'id="dashboard-summary"')
        self.assertContains(response, 'id="dashboard-history"')
        self.assertEqual(response.context['summary_pagination']['page'].paginator.count, 12)
        self.assertEqual(response.context['history_pagination']['page'].paginator.count, 24)
        self.assertEqual(response.context['movement_chart']['datasets'][0]['data'], [24])
        self.assertEqual(response.context['summary_table']['rows'][0][1], '201 sheets')
        self.assertEqual(parse_qs(urlparse(response['HX-Push-Url']).query)['category'], [str(self.category.pk)])
        self.assertIn('HX-Request', response['Vary'])
        self.assertIn('no-cache', response['Cache-Control'])

    def test_history_pagination_only_renders_history_and_preserves_other_page(self):
        response = self.client.get(self.url, {**self.params, 'panel': 'history', 'summary_page': 2, 'history_page': 2}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="dashboard-history"')
        self.assertNotContains(response, 'id="dashboard-summary"')
        self.assertNotContains(response, '<canvas')
        self.assertEqual(response.context['history_pagination']['page'].number, 2)
        self.assertEqual(parse_qs(urlparse(response['HX-Push-Url']).query)['summary_page'], ['2'])
        self.assertNotIn('panel', parse_qs(urlparse(response['HX-Push-Url']).query))

    def test_summary_pagination_only_renders_summary(self):
        response = self.client.get(self.url, {**self.params, 'panel': 'summary', 'summary_page': 2}, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'id="dashboard-summary"')
        self.assertNotContains(response, 'id="dashboard-history"')
        self.assertEqual(response.context['summary_pagination']['page'].number, 2)

    def test_tab_navigation_returns_both_reports_without_redrawing_chart(self):
        response = self.client.get(self.url, {**self.params, 'panel': 'reports', 'report': 'summary'}, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'id="dashboard-reports"')
        self.assertContains(response, 'id="dashboard-summary"')
        self.assertContains(response, 'id="dashboard-history"')
        self.assertNotContains(response, '<canvas')
        self.assertEqual(response.context['active_report'], 'summary')
        self.assertEqual(parse_qs(urlparse(response['HX-Push-Url']).query)['report'], ['summary'])
        self.assertEqual(json.loads(response['HX-Trigger-After-Swap'])['report-selected']['report'], 'summary')

    def test_filters_keep_the_selected_tab_and_reset_pagination(self):
        response = self.client.get(self.url, {**self.params, 'report': 'summary'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.context['active_report'], 'summary')
        self.assertEqual(response.context['filter_form'].cleaned_data['report'], 'summary')
        self.assertEqual(response.context['history_pagination']['page'].number, 1)
        self.assertEqual(response.context['summary_pagination']['page'].number, 1)

    def test_refreshing_selected_report_does_not_duplicate_browser_history(self):
        response = self.client.get(self.url, {**self.params, 'report': 'summary'}, HTTP_HX_REQUEST='true')
        current_url = response['HX-Push-Url']
        response = self.client.get(current_url + '&panel=reports', HTTP_HX_REQUEST='true',
                                   HTTP_HX_CURRENT_URL='http://testserver' + current_url)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('HX-Push-Url', response)

    def test_history_combines_quantity_units_and_action(self):
        self.items[0].withdraw(3, self.user)
        response = self.client.get(self.url, {**self.params, 'panel': 'history'}, HTTP_HX_REQUEST='true')
        headers = [header['label'] for header in response.context['history_table']['headers']]
        self.assertIn('Quantity', headers)
        self.assertNotIn('Action', headers)
        quantity = response.context['history_table']['rows'][0][2]
        self.assertIn('3 sheets', quantity)
        self.assertIn('Withdraw', quantity)
        self.assertLess(quantity.index('3 sheets'), quantity.index('Withdraw'))
        self.assertContains(response, 'ui-quantity-action')
        self.assertContains(response, '2 reams')

    def test_pagination_links_select_the_corresponding_report(self):
        response = self.client.get(self.url, {**self.params, 'report': 'history'})
        for report in ['history', 'summary']:
            url = response.context[f'{report}_pagination']['next_url']
            self.assertEqual(parse_qs(urlparse(url).query)['report'], [report])

    def test_dashboard_omits_descriptions(self):
        response = self.client.get(self.url)
        self.assertNotContains(response, 'Daily counts of recorded deposits and withdrawals.')
        self.assertNotContains(response, 'Quantities moved during the selected period')
        self.assertContains(response, 'role="tablist"')
        self.assertContains(response, 'data-ui-report-tab="summary"')
        self.assertEqual(response.context['active_report'], 'history')

    def test_out_of_range_pages_are_clamped(self):
        response = self.client.get(self.url, {**self.params, 'history_page': 999})
        page = response.context['history_pagination']['page']
        self.assertEqual(page.number, page.paginator.num_pages)
        self.assertEqual(parse_qs(urlparse(response.context['report_url']).query)['history_page'], [str(page.number)])

    def test_each_report_can_show_one_hundred_records(self):
        items = Item.objects.bulk_create([
            Item(name=f'Additional item {number:03}', category=self.category, individual_uom='sheet')
            for number in range(120)
        ])
        StockMovement.objects.bulk_create([
            StockMovement(item=item, user=self.user, movement_type=StockMovement.DEPOSIT, quantity=1)
            for item in items
        ])
        for report in ['summary', 'history']:
            with self.subTest(report=report):
                response = self.client.get(self.url, {
                    **self.params, 'panel': report, f'{report}_size': 100,
                }, HTTP_HX_REQUEST='true')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.context[f'{report}_table']['rows']), 100)
                self.assertEqual(response.context[f'{report}_pagination']['page'].paginator.per_page, 100)
                self.assertContains(response, 'value="100" selected')
                self.assertNotContains(response, '<canvas')

    def test_page_sizes_are_preserved_in_filters_tabs_and_pagination(self):
        response = self.client.get(self.url, {
            **self.params, 'category': self.category.pk, 'summary_size': 10, 'history_size': 25,
            'summary_page': 2, 'history_page': 1,
        })
        self.assertEqual(response.context['filter_form'].cleaned_data['summary_size'], 10)
        self.assertEqual(response.context['filter_form'].cleaned_data['history_size'], 25)
        self.assertEqual(response.context['summary_pagination']['page'].number, 2)
        for key in ['report_url', 'summary_tab_url', 'history_tab_url']:
            params = parse_qs(urlparse(response.context[key]).query)
            self.assertEqual(params['summary_size'], ['10'])
            self.assertEqual(params['history_size'], ['25'])
            self.assertEqual(params['category'], [str(self.category.pk)])
        size_params = dict(response.context['history_pagination']['size_params'])
        self.assertEqual(size_params['summary_page'], '2')
        self.assertEqual(size_params['summary_size'], '10')
        self.assertEqual(size_params['history_page'], '1')
        self.assertNotIn('history_size', size_params)

    def test_unsupported_and_oversized_page_sizes_are_rejected(self):
        for report in ['summary', 'history']:
            for value in [0, -1, 101, 1000, 'all']:
                with self.subTest(report=report, value=value):
                    response = self.client.get(self.url, {f'{report}_size': value}, HTTP_HX_REQUEST='true')
                    self.assertEqual(response.status_code, 422)
                    self.assertNotIn('HX-Push-Url', response)

    def test_this_year_range_and_full_leap_year_are_supported(self):
        for start, end, day_count in [
            (self.today.replace(month=1, day=1), self.today, self.today.timetuple().tm_yday),
            (self.today.replace(year=2024, month=1, day=1), self.today.replace(year=2024, month=12, day=31), 366),
        ]:
            with self.subTest(start=start, end=end):
                response = self.client.get(self.url, {'start_date': start.isoformat(), 'end_date': end.isoformat()})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.context['movement_chart']['labels']), day_count)
                self.assertContains(response, '<option value="year">This year</option>')

    def test_invalid_filters_return_inline_validation_without_changing_session(self):
        invalid = [
            {'start_date': 'broken'},
            {'start_date': ''},
            {'start_date': self.today.isoformat(), 'end_date': (self.today - timedelta(days=1)).isoformat()},
            {'start_date': '2000-01-01', 'end_date': '2020-01-01'},
            {'category': 99999},
            {'history_page': 'bad'},
            {'summary_page': -1},
            {'report': 'unknown'},
        ]
        for params in invalid:
            with self.subTest(params=params):
                response = self.client.get(self.url, {**self.params, **params}, HTTP_HX_REQUEST='true')
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response['HX-Retarget'], '#dashboard-filter-errors')
                self.assertNotIn('HX-Push-Url', response)
                self.assertNotContains(response, '<canvas', status_code=422)
        self.assertNotIn('dashboard_start_date', self.client.session)

    def test_invalid_full_page_displays_filter_errors(self):
        response = self.client.get(self.url, {'start_date': 'invalid'})
        self.assertContains(response, 'Enter a valid date.', status_code=400)

    def test_empty_report_renders_useful_empty_states(self):
        response = self.client.get(self.url, {'start_date': '2001-01-01', 'end_date': '2001-01-02'}, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'No movements found', count=3)
        self.assertNotContains(response, '<canvas')
        self.assertEqual(response.context['summary_pagination']['page'].paginator.count, 0)

    def test_historical_date_range_includes_old_movements(self):
        old = self.today - timedelta(days=90)
        response = self.client.get(self.url, {'start_date': old.isoformat(), 'end_date': old.isoformat()})
        self.assertEqual(response.context['history_pagination']['page'].paginator.count, 1)
        self.assertContains(response, 'Old stock')

    def test_history_restore_and_non_htmx_pagination_return_full_page(self):
        for headers in ({}, {'HTTP_HX_REQUEST': 'true', 'HTTP_HX_HISTORY_RESTORE_REQUEST': 'true'}):
            with self.subTest(headers=headers):
                response = self.client.get(self.url, {**self.params, 'panel': 'summary'}, **headers)
                self.assertContains(response, '<html')
                self.assertContains(response, 'id="dashboard-history"')

    def test_unsafe_filter_text_is_escaped(self):
        response = self.client.get(self.url, {'start_date': '<script>alert(1)</script>'})
        self.assertNotContains(response, '<script>alert(1)</script>', status_code=400)

    def test_post_is_rejected(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_invalid_panel_is_rejected(self):
        response = self.client.get(self.url, {'panel': 'unknown'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 400)


class FixtureDashboardTests(TestCase):
    fixtures = ['fixtures/itemcategory.json', 'fixtures/stockmovementpurpose.json', 'fixtures/item.json']

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(is_staff=True, username='fixture-dashboard', password='test-pass')
        grant_inventory_read(cls.user)
        cls.item = Item.objects.filter(pack_quantity__gt=1, pack_uom__isnull=False).exclude(pack_uom='').first()
        cls.purpose = StockMovementPurpose.objects.filter(is_active=True).first()

    def setUp(self):
        self.client.force_login(self.user)

    def test_fixture_catalogue_renders_before_any_movements(self):
        self.assertTrue(Item.objects.exists())
        self.assertTrue(ItemCategory.objects.exists())
        self.assertIsNotNone(self.purpose)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['history_pagination']['page'].paginator.count, 0)
        self.assertContains(response, 'No movements found', count=3)

    def test_fixture_item_packed_movements_display_correct_units_and_totals(self):
        self.assertIsNotNone(self.item)
        self.item.deposit(2, self.user, is_packed=True, purpose=self.purpose)
        self.item.withdraw(1, self.user, is_packed=True, purpose=self.purpose)
        response = self.client.get(reverse('dashboard'), {'category': self.item.category_id, 'report': 'history'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['history_pagination']['page'].paginator.count, 2)
        self.assertIn(f'1 {self.item.pack_uom}', response.context['history_table']['rows'][0][2])
        self.assertIn('Withdraw', response.context['history_table']['rows'][0][2])
        self.assertEqual(response.context['summary_table']['rows'][0][3].split()[0], str(self.item.pack_quantity))
