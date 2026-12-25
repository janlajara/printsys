from core.test_helpers import grant_inventory_read
import re
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from inventory.forms import DashboardFilterForm
from inventory.models import Item, ItemCategory, StockMovement, StockMovementPurpose, Supplier
from inventory.reporting import build_report, category_chart, quantity_parts


class DashboardExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(is_staff=True, username='export-test', password='test-pass')
        grant_inventory_read(cls.user)
        cls.start = timezone.localdate() - timedelta(days=30)
        cls.end = timezone.localdate() - timedelta(days=2)
        cls.paper = ItemCategory.objects.create(name='Paper')
        cls.ink = ItemCategory.objects.create(name='Ink')
        cls.supplier = Supplier.objects.create(name='Paper supply')
        cls.purchase = StockMovementPurpose.objects.create(name='Purchase Order')
        cls.item = Item.objects.create(name='Bond paper A4', category=cls.paper, individual_uom='sheet',
                                      pack_uom='ream', pack_quantity=500)
        cls.other = Item.objects.create(name='Ink cyan', category=cls.ink, individual_uom='bottle',
                                       pack_uom='box', pack_quantity=6)
        cls.items = [Item.objects.create(name=f'Catalogue item {n:03}', category=cls.paper,
                                        individual_uom='piece') for n in range(55)]
        cls.move(cls.item, 'DEPOSIT', 2, cls.start - timedelta(days=1), is_packed=True, pack_quantity=500)
        cls.move(cls.item, 'DEPOSIT', 3, cls.start, is_packed=True, pack_quantity=500,
                 supplier=cls.supplier, unit_price=Decimal('250'))
        cls.move(cls.item, 'WITHDRAW', 625, cls.end)
        cls.move(cls.item, 'DEPOSIT', 125, cls.end + timedelta(days=1))
        cls.move(cls.other, 'DEPOSIT', 13, cls.start)

    @classmethod
    def move(cls, item, kind, quantity, day, **kwargs):
        kwargs.setdefault('purpose', cls.purchase)
        return StockMovement.objects.create(item=item, user=cls.user, movement_type=kind, quantity=quantity,
            timestamp=timezone.make_aware(datetime.combine(day, time(12))), **kwargs)

    def setUp(self):
        self.client.force_login(self.user)
        self.params = {'start_date': self.start.isoformat(), 'end_date': self.end.isoformat(), 'mode': 'export'}

    def report(self, **params):
        form = DashboardFilterForm({**self.params, **params})
        self.assertTrue(form.is_valid(), form.errors)
        return build_report(form.cleaned_data)

    def test_historical_balances_current_stock_and_pack_prices(self):
        report = self.report(category=self.paper.pk)
        row = next(row for row in report['balances'] if row['id'] == self.item.pk)
        self.assertEqual(row['opening'], ['2 reams'])
        self.assertEqual(row['incoming'], ['3 reams'])
        self.assertEqual(row['outgoing'], ['1 ream', '125 sheets'])
        self.assertEqual(row['closing'], ['3 reams', '375 sheets'])
        self.assertEqual(row['stock'], ['4 reams'])
        self.assertEqual(row['transactions'], 2)
        self.assertEqual(report['suppliers'][0]['value'], Decimal('750'))
        self.assertNotIn(self.other.pk, [r['id'] for r in report['balances']])
        self.assertIn(self.other.pk, [r['id'] for r in report['register']])
        self.assertEqual(len(report['register']), 57)

    def test_reconciliation_excludes_inactive_items_but_keeps_net_zero_activity(self):
        self.move(self.items[0], 'DEPOSIT', 5, self.start - timedelta(days=1))
        self.move(self.items[1], 'DEPOSIT', 5, self.end + timedelta(days=1))
        self.move(self.items[2], 'DEPOSIT', 10, self.start)
        self.move(self.items[2], 'WITHDRAW', 10, self.end)
        report = self.report()
        ids = [row['id'] for row in report['balances']]
        self.assertNotIn(self.items[0].pk, ids)
        self.assertNotIn(self.items[1].pk, ids)
        self.assertNotIn(self.items[3].pk, ids)
        self.assertIn(self.items[2].pk, ids)
        self.assertEqual(len(report['register']), 57)

    def test_summary_lists_only_available_entries_up_to_ten(self):
        report = self.report()
        self.assertEqual(len(report['top_items']), 2)
        self.assertEqual(len(report['suppliers']), 1)

    def test_top_ten_rank_by_count_and_suppliers_by_recorded_value(self):
        for n in range(12):
            supplier = Supplier.objects.create(name=f'Supplier {n}')
            self.move(self.items[n], 'DEPOSIT', 1, self.start, supplier=supplier, unit_price=1000 + n)
            for _ in range(n):
                self.move(self.items[n], 'DEPOSIT', 1, self.start)
        report = self.report()
        self.assertEqual(len(report['top_items']), 10)
        self.assertEqual([r['transactions'] for r in report['top_items']], list(range(12, 2, -1)))
        self.assertEqual(len(report['suppliers']), 10)
        self.assertEqual(report['suppliers'][0]['value'], Decimal('1011'))

    def test_missing_prices_are_not_fabricated_and_zero_prices_are_valid(self):
        self.move(self.other, 'DEPOSIT', 2, self.start, supplier=self.supplier)
        self.move(self.other, 'DEPOSIT', 2, self.start, supplier=self.supplier, unit_price=0)
        report = self.report()
        self.assertEqual(report['missing_prices'], 1)
        self.assertEqual(report['suppliers'][0]['value'], Decimal('750'))

    def test_supplier_totals_exclude_non_purchase_and_unclassified_deposits(self):
        for name in ['Initial Value', 'Correction', 'Return', 'Purchase Return', 'Others']:
            purpose = StockMovementPurpose.objects.create(name=name)
            self.move(self.other, 'DEPOSIT', 10, self.start, supplier=self.supplier,
                      unit_price=Decimal('123.45'), purpose=purpose)
            self.move(self.other, 'DEPOSIT', 1, self.start, supplier=self.supplier, purpose=purpose)
        self.move(self.other, 'DEPOSIT', 10, self.start, supplier=self.supplier,
                  unit_price=Decimal('123.45'), purpose=None)
        report = self.report()
        self.assertEqual(report['suppliers'][0]['value'], Decimal('750'))
        self.assertEqual(report['missing_prices'], 0)

    def test_purchase_alias_case_and_inactive_historical_purpose_are_supported(self):
        purchase = StockMovementPurpose.objects.create(name='pUrChAsE', is_active=False)
        self.move(self.other, 'DEPOSIT', 2, self.start, supplier=self.supplier,
                  unit_price=Decimal('12.34'), purpose=purchase)
        StockMovementPurpose.objects.filter(pk=self.purchase.pk).update(is_active=False)
        self.assertEqual(self.report()['suppliers'][0]['value'], Decimal('774.68'))

    def test_supplier_purchase_values_respect_dates_and_category(self):
        self.move(self.other, 'DEPOSIT', 2, self.start, supplier=self.supplier, unit_price=Decimal('10.25'))
        self.move(self.item, 'DEPOSIT', 2, self.start - timedelta(days=1),
                  supplier=self.supplier, unit_price=Decimal('999'))
        self.move(self.item, 'DEPOSIT', 2, self.end + timedelta(days=1),
                  supplier=self.supplier, unit_price=Decimal('999'))
        self.assertEqual(self.report()['suppliers'][0]['value'], Decimal('770.50'))
        self.assertEqual(self.report(category=self.paper.pk)['suppliers'][0]['value'], Decimal('750'))

    def test_preview_paginates_across_sections_and_ignores_dashboard_page_sizes(self):
        response = self.client.get(reverse('dashboard'), {**self.params, 'summary_size': 6, 'history_size': 8}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        report = response.context['inventory_report']
        self.assertEqual(len(report['balances']), 2)
        self.assertGreater(len(report['pages']), 2)
        seen = []
        for n, page in enumerate(report['pages'], 1):
            response = self.client.get(reverse('dashboard'), {**self.params, 'export_page': n}, HTTP_HX_REQUEST='true')
            self.assertEqual(response.context['export_number'], n)
            self.assertContains(response, f'Page {n} of {len(report["pages"])}')
            if page['kind'] == 'stock':
                seen.extend(r['id'] for r in page['left'] + page['right'])
        self.assertEqual(len(seen), 57)
        self.assertEqual(len(set(seen)), 57)
        self.assertNotContains(response, 'name="section"')
        response = self.client.get(reverse('dashboard'), {**self.params, 'export_page': 999})
        self.assertEqual(response.context['export_number'], len(report['pages']))

    def test_download_contains_every_page_and_is_not_cached(self):
        response = self.client.get(reverse('dashboard-pdf'), {**self.params, 'export_page': 999, 'summary_size': 6})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertIn('no-store', response['Cache-Control'])
        body = b''.join(response.streaming_content)
        self.assertTrue(body.startswith(b'%PDF-'))
        count = int(re.search(rb'/Count\s+(\d+)', body).group(1))
        self.assertEqual(count, len(self.report()['pages']))

    def test_authentication_and_validation_protect_preview_and_pdf(self):
        for url in [reverse('dashboard'), reverse('dashboard-pdf')]:
            response = self.client.get(url, {**self.params, 'start_date': 'bad'})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post(reverse('dashboard-pdf')).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('dashboard-pdf')).status_code, 302)
        response = self.client.get(reverse('dashboard'), self.params, HTTP_HX_REQUEST='true')
        self.assertIn('HX-Redirect', response)

    def test_export_mode_and_validation_do_not_mix_dashboard_fragments(self):
        response = self.client.get(reverse('dashboard'), self.params)
        self.assertContains(response, 'aria-pressed="true"')
        self.assertContains(response, 'Download PDF')
        self.assertNotContains(response, 'Daily stock movements')
        response = self.client.get(reverse('dashboard'), {**self.params, 'start_date': 'bad'}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 422)
        self.assertNotIn('HX-Push-Url', response)
        response = self.client.get(reverse('dashboard'), {**self.params, 'mode': 'dashboard'}, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'Daily stock movements')
        self.assertNotContains(response, 'Download PDF')

    def test_zero_stock_no_activity_and_html_are_preserved_safely(self):
        self.items[0].name = '<script>alert(1)</script>'
        self.items[0].save()
        report = self.report()
        row = next(r for r in report['register'] if r['id'] == self.items[0].pk)
        self.assertEqual(row['stock'], ['0 pieces'])
        self.assertTrue(row['zero'])
        for n in range(1, len(report['pages']) + 1):
            response = self.client.get(reverse('dashboard'), {**self.params, 'export_page': n}, HTTP_HX_REQUEST='true')
            self.assertNotContains(response, '<script>alert(1)</script>')

    def test_quantity_conversions_handle_loose_zero_and_negative_balances(self):
        self.assertEqual(quantity_parts(1625, self.item), ['3 reams', '125 sheets'])
        self.assertEqual(quantity_parts(125, self.item), ['125 sheets'])
        self.assertEqual(quantity_parts(0, self.item), ['0 sheets'])
        self.assertEqual(quantity_parts(-625, self.item), ['-(1 ream + 125 sheets)'])

    def test_display_names_are_sorted_within_categories(self):
        a = Item.objects.create(name='Same name', attributes={'size': 'Z'}, category=self.paper, individual_uom='sheet')
        b = Item.objects.create(name='Same name', attributes={'size': 'A'}, category=self.paper, individual_uom='sheet')
        self.move(a, 'DEPOSIT', 1, self.start)
        self.move(b, 'DEPOSIT', 1, self.start)
        report = self.report()
        for key in ['balances', 'register']:
            ids = [r['id'] for r in report[key]]
            self.assertLess(ids.index(b.pk), ids.index(a.pk))

    def test_chart_preserves_counts_when_categories_are_grouped(self):
        chart = category_chart({f'Category {n}': n + 1 for n in range(20)})
        self.assertEqual(len(chart), 6)
        self.assertEqual(sum(r['count'] for r in chart), 210)
        self.assertEqual(category_chart({}), [])

    @override_settings(TIME_ZONE='Asia/Manila')
    def test_period_boundaries_use_local_dates(self):
        # UTC 16:00 on the preceding day is midnight in Manila.
        at_start = timezone.make_aware(datetime.combine(self.start, time.min))
        StockMovement.objects.create(item=self.other, user=self.user, movement_type='DEPOSIT', quantity=2, timestamp=at_start)
        report = self.report()
        row = next(r for r in report['balances'] if r['id'] == self.other.pk)
        self.assertEqual(row['incoming'], ['2 boxes', '3 bottles'])

    def test_long_names_have_measured_pagination(self):
        baseline = len(self.report()['pages'])
        for item in self.items:
            item.name = ('Long inventory description ' * 8) + str(item.pk)
        Item.objects.bulk_update(self.items, ['name'])
        report = self.report()
        self.assertGreater(len(report['pages']), baseline)
        self.assertEqual(sum(len(page['rows']) for page in report['pages'] if page['kind'] == 'balances'), 2)

    def test_tables_fill_available_height_without_fixed_row_caps(self):
        from io import BytesIO
        from reportlab.pdfgen.canvas import Canvas
        from inventory.report_pdf import BALANCE_WIDTHS, STOCK_WIDTHS, BODY_HEIGHT, chunks, draw_table

        rows = [{'name': f'Item {n:03}', 'category': 'Paper', 'stock': ['1 ream'],
                 'opening': ['1 ream'], 'incoming': ['1 ream'], 'outgoing': ['0 sheets'],
                 'closing': ['2 reams']} for n in range(100)]
        for kind, widths, headers, old_limit in [
            ('balances', BALANCE_WIDTHS, ['Item', 'Opening', 'In', 'Out', 'Closing'], 18),
            ('stock', STOCK_WIDTHS, ['Item', 'Stock'], 20),
        ]:
            with self.subTest(kind=kind):
                pages = list(chunks(rows, kind))
                self.assertGreater(len(pages[0]), old_limit)
                self.assertEqual([row for page in pages for row in page], rows)
                pdf = Canvas(BytesIO())
                for n, page in enumerate(pages):
                    bottom = draw_table(pdf, headers, page, widths, 0, BODY_HEIGHT, grouped=True)
                    self.assertGreaterEqual(bottom, 0)
                    if n + 1 < len(pages):
                        overflow = draw_table(pdf, headers, page + pages[n + 1][:1], widths, 0,
                                              BODY_HEIGHT, grouped=True)
                        self.assertLess(overflow, 0)

    def test_wrapped_rows_and_repeated_category_headers_fit(self):
        from io import BytesIO
        from reportlab.pdfgen.canvas import Canvas
        from inventory.report_pdf import BALANCE_WIDTHS, STOCK_WIDTHS, BODY_HEIGHT, chunks, draw_table

        rows = [{'name': ('Wrapped inventory name ' * 6) + str(n),
                 'category': ('Category ' * 12) + str(n // 4), 'stock': ['2 reams', '125 sheets'],
                 'opening': ['2 reams', '125 sheets'], 'incoming': ['1 ream'],
                 'outgoing': ['125 sheets'], 'closing': ['3 reams']} for n in range(75)]
        for kind, widths, headers in [
            ('balances', BALANCE_WIDTHS, ['Item', 'Opening', 'In', 'Out', 'Closing']),
            ('stock', STOCK_WIDTHS, ['Item', 'Stock']),
        ]:
            with self.subTest(kind=kind):
                pages = list(chunks(rows, kind))
                self.assertEqual([row for page in pages for row in page], rows)
                pdf = Canvas(BytesIO())
                for page in pages:
                    self.assertGreaterEqual(draw_table(pdf, headers, page, widths, 0, BODY_HEIGHT,
                                                       grouped=True), -0.001)
