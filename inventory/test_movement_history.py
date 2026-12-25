from core.test_helpers import grant_inventory_read
import json
from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from inventory.models import Item, ItemCategory, StockMovement, StockMovementPurpose, Supplier, MovementAudit
from inventory.reporting import build_report


class MovementHistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='history-admin',password='test-pass')
        cls.viewer = get_user_model().objects.create_user(is_staff=True, username='history-viewer',password='test-pass')
        grant_inventory_read(cls.viewer)
        cls.category = ItemCategory.objects.create(name='Paper')
        cls.item = Item.objects.create(name='Paper',category=cls.category,individual_uom='sheet',pack_uom='ream',pack_quantity=500)
        cls.other = Item.objects.create(name='Other',category=cls.category,individual_uom='sheet')
        cls.supplier = Supplier.objects.create(name='Paper supplier')
        cls.purpose = StockMovementPurpose.objects.create(name='Purchase')

    def setUp(self):
        self.client.force_login(self.admin)
        self.movement = self.item.deposit(12,self.viewer,True,self.supplier,purpose=self.purpose,unit_price=250)

    def url(self,mode,record=None,item=None):
        return reverse('admin:inventory_item_movement',args=[(item or self.item).pk,(record or self.movement).pk,mode])

    def data(self,**changes):
        values={'timestamp':timezone.localtime(self.movement.timestamp).strftime('%Y-%m-%dT%H:%M:%S'),
                'movement_type':'DEPOSIT','quantity':13,'unit_price':'250','supplier':self.supplier.pk,
                'purpose':self.purpose.pk,'remarks':'Verified delivery','reason':'Delivery note checked','revision':0}
        values.update(changes)
        return values

    def test_correction_has_exact_snapshots_author_reason_stock_impact(self):
        response=self.client.post(self.url('edit'),self.data(),HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.assertIn('ui-stock-updated',json.loads(response['HX-Trigger-After-Swap']))
        self.movement.refresh_from_db()
        self.assertEqual(self.item.current_quantity,6500)
        self.assertEqual(self.movement.user,self.viewer)
        self.assertEqual(self.movement.pack_quantity,500)
        event=self.movement.audit_events.get(kind='corrected')
        self.assertEqual(event.before['quantity'],12)
        self.assertEqual(event.after['quantity'],13)
        self.assertEqual(event.actor,self.admin)
        self.assertEqual(event.reason,'Delivery note checked')
        self.assertEqual((event.stock_before,event.stock_after),(6000,6500))
        detail=self.client.get(self.url('view'),HTTP_HX_REQUEST='true')
        self.assertContains(detail,'Change history (2)')
        self.assertContains(detail,'Delivery note checked')
        self.assertContains(detail,'Before')
        self.assertNotContains(detail,'Newest change first')
        fallback=self.client.get(self.url('view'))
        self.assertNotContains(fallback,'hx-target="#ui-modal-body"')

    def test_deletion_retains_audit_excludes_all_balances_and_supplier_totals(self):
        self.item.deposit(1,self.admin,purpose=self.purpose)
        response=self.client.post(self.url('delete'),{'revision':0,'reason':'Duplicate delivery'},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.assertFalse(StockMovement.objects.filter(pk=self.movement.pk).exists())
        deleted=StockMovement.all_objects.get(pk=self.movement.pk)
        self.assertTrue(deleted.is_deleted)
        self.assertEqual(self.item.current_quantity,1)
        self.assertFalse(self.supplier.items_summary().exists())
        self.assertFalse(self.item.suppliers_summary().exists())
        event=deleted.audit_events.get(kind='deleted')
        self.assertEqual(event.before['quantity'],12)
        self.assertFalse(event.before['is_deleted'])
        self.assertTrue(event.after['is_deleted'])
        self.assertEqual((event.stock_before,event.stock_after),(6001,1))
        detail=self.client.get(self.url('view'),HTTP_HX_REQUEST='true')
        self.assertContains(detail,'Values retained at deletion')
        self.assertContains(detail,'Duplicate delivery')
        self.assertNotContains(detail,'>Edit movement</a>')
        url=reverse('admin:inventory_item_stock_history',args=[self.item.pk])
        self.assertEqual(self.client.get(url,HTTP_HX_REQUEST='true').context['table']['page'].paginator.count,1)
        self.assertEqual(self.client.get(url,{'history_status':'deleted'},HTTP_HX_REQUEST='true').context['table']['page'].paginator.count,1)
        # Dashboard joins must explicitly exclude retained deleted rows as well.
        from inventory.forms import DashboardFilterForm
        today=timezone.localdate()
        form=DashboardFilterForm({'start_date':today-timedelta(days=1),'end_date':today})
        self.assertTrue(form.is_valid())
        report=build_report(form.cleaned_data)
        self.assertEqual(next(row for row in report['register'] if row['id']==self.item.pk)['stock'],['1 sheet'])
        self.assertEqual(next(row for row in report['balances'] if row['id']==self.item.pk)['transactions'],1)
        self.assertEqual(report['suppliers'],[])
        self.assertEqual(StockMovement.get_summary(today-timedelta(days=1),today).get(item__id=self.item.pk)['net_quantity'],1)

    def test_delete_withdrawal_restores_balance_and_repeated_delete_does_not_double_apply(self):
        withdrawal=self.item.withdraw(250,self.viewer,purpose=self.purpose)
        response=self.client.post(self.url('delete',withdrawal),{'revision':0,'reason':'Duplicate withdrawal'},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.item.current_quantity,6000)
        again=self.client.post(self.url('delete',withdrawal),{'revision':0,'reason':'Again'},HTTP_HX_REQUEST='true')
        self.assertEqual(again.status_code,422)
        self.assertEqual(self.item.current_quantity,6000)
        self.assertEqual(withdrawal.audit_events.filter(kind='deleted').count(),1)

    def test_non_admin_can_view_but_cannot_change_or_delete_and_item_scope_is_enforced(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.url('view'),HTTP_HX_REQUEST='true').status_code,200)
        for mode in ('edit','delete'):
            self.assertEqual(self.client.get(self.url(mode),HTTP_HX_REQUEST='true').status_code,403)
            self.assertEqual(self.client.post(self.url(mode),self.data(),HTTP_HX_REQUEST='true').status_code,403)
        self.assertEqual(self.client.get(self.url('view',item=self.other),HTTP_HX_REQUEST='true').status_code,404)
        fragment=self.client.get(reverse('admin:inventory_item_stock_history',args=[self.item.pk]),HTTP_HX_REQUEST='true')
        self.assertContains(fragment,f'title="View movement {self.movement.pk}"')
        self.assertEqual(fragment.context['table']['headers'][0]['label'],'ID')
        self.assertNotContains(fragment,'>Actions</th>')
        self.assertContains(fragment,'hx-target="#ui-modal-body"')
        self.assertNotContains(fragment,'Edit movement')

    def test_validation_stale_revision_and_negative_stock_make_no_audit_changes(self):
        self.item.withdraw(5990,self.viewer,purpose=self.purpose)
        for data in (self.data(quantity=0),self.data(unit_price='-1'),self.data(reason=''),self.data(revision=99),self.data(quantity=1)):
            response=self.client.post(self.url('edit'),data,HTTP_HX_REQUEST='true')
            self.assertEqual(response.status_code,422)
            self.assertEqual(self.item.current_quantity,10)
        response=self.client.post(self.url('delete'),{'revision':0,'reason':'Invalid removal'},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,422)
        self.assertEqual(self.movement.audit_events.count(),1)
        self.movement.refresh_from_db();self.assertEqual(self.movement.quantity,12)

    def test_price_precision_original_units_and_identity_fields_are_protected(self):
        response=self.client.post(self.url('edit'),self.data(unit_price='.0012345678',quantity=12,user=self.admin.pk,pack_quantity=2,is_packed='',is_deleted='on'),HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.movement.refresh_from_db()
        self.assertEqual(self.movement.unit_price,Decimal('.0012345678'))
        self.assertEqual(self.movement.pack_quantity,500)
        self.assertEqual(self.movement.user,self.viewer)
        self.assertFalse(self.movement.is_deleted)
        self.assertContains(self.client.get(self.url('view'),HTTP_HX_REQUEST='true'),'₱0.0012345678')

    def test_creation_dates_and_audit_snapshots_survive_related_record_deletion(self):
        event=self.movement.audit_events.get(kind='created')
        self.assertEqual(event.after['recorded_by'],'history-viewer')
        self.supplier.delete();self.viewer.delete()
        event.refresh_from_db()
        self.assertEqual(event.after['supplier'],'Paper supplier')
        self.assertEqual(event.actor_name,'history-viewer')
        event.reason='Tampered'
        with self.assertRaises(ValidationError):event.save()

    def test_csrf_and_post_only_mutation(self):
        csrf=Client(enforce_csrf_checks=True);csrf.force_login(self.admin)
        self.assertEqual(csrf.post(self.url('edit'),self.data(),HTTP_HX_REQUEST='true').status_code,403)
        self.assertEqual(self.client.put(self.url('edit'),HTTP_HX_REQUEST='true').status_code,405)
        self.assertEqual(self.client.post(self.url('view'),HTTP_HX_REQUEST='true').status_code,405)
        self.assertEqual(self.movement.audit_events.count(),1)

    def test_filters_sorting_page_size_and_background_refresh_preserve_state(self):
        url=reverse('admin:inventory_item_stock_history',args=[self.item.pk])
        for index in range(12):
            self.item.deposit(1,self.admin,remarks=f'Batch {index}',purpose=self.purpose)
        response=self.client.get(url,{'history_q':'Batch','history_sort':'quantity','history_page_size':'10','history_page':'2'},HTTP_HX_REQUEST='true')
        self.assertEqual(response.context['table']['page'].number,2)
        self.assertEqual(response.context['table']['page'].paginator.count,12)
        self.assertContains(response,'history_q=Batch')
        refresh=self.client.get(url,HTTP_HX_REQUEST='true',HTTP_HX_TRIGGER='item-stock-history')
        self.assertNotIn('HX-Push-Url',refresh)
        self.assertEqual(self.client.get(url,{'history_type':'WITHDRAW'},HTTP_HX_REQUEST='true').context['table']['page'].paginator.count,0)

    def test_unchanged_timestamp_retains_precision_and_legacy_records_get_a_before_snapshot(self):
        before=self.movement.timestamp
        self.client.post(self.url('edit'),self.data(),HTTP_HX_REQUEST='true')
        self.movement.refresh_from_db()
        self.assertEqual(self.movement.timestamp,before)
        # Legacy imports and pre-migration rows have no creation event. The first
        # correction still snapshots their original values without inventing history.
        StockMovement.objects.bulk_create([StockMovement(item=self.item,movement_type='DEPOSIT',quantity=2)])
        legacy=StockMovement.objects.order_by('-pk').first()
        values=self.data(quantity=3,unit_price='',supplier='',purpose='',timestamp=timezone.localtime(legacy.timestamp).strftime('%Y-%m-%dT%H:%M:%S'))
        self.assertFalse(legacy.audit_events.exists())
        response=self.client.post(self.url('edit',legacy),values,HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.assertEqual(legacy.audit_events.get().before['quantity'],2)
