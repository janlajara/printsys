from decimal import Decimal
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from inventory.models import Item,ItemCategory,StockMovement,StockMovementPurpose,Supplier


class ItemDataCardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user=get_user_model().objects.create_superuser(username='card-admin',password='test-pass')
        cls.category=ItemCategory.objects.create(name='Paper')
        cls.item=Item.objects.create(name='Paper',category=cls.category,individual_uom='sheet',pack_uom='ream',pack_quantity=500)
        cls.supplier=Supplier.objects.create(name='Paper supplier')
        cls.purpose=StockMovementPurpose.objects.create(name='Purchase')

    def setUp(self):
        self.client.force_login(self.user)
        self.url=reverse('admin:inventory_item_change',args=[self.item.pk])

    def card(self):
        return self.client.get(self.url).context['ui_sidebar_cards']['general']['related_cards'][0]

    def test_combined_stock_and_empty_price_and_no_cards_on_create(self):
        self.item.deposit(24,self.user,True,purpose=self.purpose)
        self.item.deposit(250,self.user,purpose=self.purpose)
        response=self.client.get(self.url)
        self.assertContains(response,'ui-data-card-combined')
        self.assertContains(response,'id="item-data-cards"',count=1)
        self.assertContains(response,'id="item-latest-price-card"',count=1)
        self.assertNotContains(response,'<p class="ui-data-card-label">Full packs')
        self.assertEqual(self.card()['empty_message'],'No price recorded')
        add=self.client.get(reverse('admin:inventory_item_add'))
        self.assertNotContains(add,'id="item-latest-price-card"')
        self.assertNotContains(add,'id="item-stock-card"')

    def test_latest_active_priced_deposit_has_date_supplier_and_equivalents(self):
        old=self.item.deposit(1,self.user,True,self.supplier,purpose=self.purpose,unit_price=200,timestamp=timezone.now()-timedelta(days=2))
        latest=self.item.deposit(2,self.user,True,self.supplier,purpose=self.purpose,unit_price=250,timestamp=timezone.now()-timedelta(days=1))
        self.item.deposit(1,self.user,purpose=self.purpose)
        card=self.card()
        self.assertEqual(card['stats'][0],{'value':'₱250.00','unit':'/ ream','secondary':'₱0.50 / sheet'})
        self.assertEqual(card['details'][0]['value'],timezone.localtime(latest.timestamp).strftime('%d %b %Y, %I:%M %p'))
        self.assertEqual(card['details'][1]['value'],'Paper supplier')
        self.assertEqual(card['details'][1]['url'],reverse('admin:inventory_supplier_change',args=[self.supplier.pk]))
        StockMovement.all_objects.filter(pk=latest.pk).update(is_deleted=True)
        self.assertEqual(self.card()['stats'][0]['value'],'₱200.00')
        StockMovement.all_objects.filter(pk=old.pk).update(is_deleted=True)
        self.assertEqual(self.card()['empty_message'],'No price recorded')

    def test_individual_price_and_missing_supplier_and_original_pack_conversion(self):
        self.item.deposit(2,self.user,True,purpose=self.purpose,unit_price=250)
        self.item.pack_quantity=1000;self.item.save()
        self.assertEqual(self.card()['stats'][0]['value'],'₱500.00')
        self.assertEqual(self.card()['details'][1]['value'],'Not recorded')
        self.item.pack_uom='';self.item.pack_quantity=1;self.item.save()
        self.assertEqual(self.card()['stats'],[{'value':'₱0.50','unit':'/ sheet'}])
        self.item.deposit(5,self.user,purpose=self.purpose,unit_price=Decimal('0'))
        self.assertEqual(self.card()['stats'][0]['value'],'₱0.00')

    def test_stock_action_response_refreshes_whole_card_stack(self):
        response=self.client.post(reverse('admin:inventory_item_deposit',args=[self.item.pk]),
            {'individual_quantity':5,'price_unit':'individual','unit_price':'.6','purpose':self.purpose.pk,'supplier':self.supplier.pk},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'id="item-data-cards" class="ui-data-card-stack" hx-swap-oob="outerHTML"')
        self.assertContains(response,'id="item-stock-card"')
        self.assertContains(response,'id="item-latest-price-card"')
        self.assertContains(response,'₱300.00')
        self.assertContains(response,'Paper supplier')
