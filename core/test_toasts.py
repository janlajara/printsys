import json

from django.contrib.auth import get_user_model
from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse
from inventory.models import Item, ItemCategory, StockMovementPurpose


class ToastTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser(username='toast-admin', password='test-pass')
        cls.category = ItemCategory.objects.create(name='Paper')
        cls.item = Item.objects.create(name='Paper', category=cls.category, individual_uom='sheet')
        cls.purpose = StockMovementPurpose.objects.create(name='Purchase')

    def setUp(self):
        self.client.force_login(self.user)

    def test_success_is_toast_seed_and_errors_remain_inline(self):
        html = render_to_string('components/notifications/messages.html', {
            'messages': [Message(constants.SUCCESS, '<b>Saved</b>'), Message(constants.ERROR, 'Try again')],
            'DEFAULT_MESSAGE_LEVELS': {'SUCCESS': constants.SUCCESS, 'ERROR': constants.ERROR},
        })
        self.assertIn('hidden data-ui-toast-message>Saved</span>', html)
        self.assertNotIn('<b>', html)
        self.assertIn('Try again', html)
        self.assertEqual(html.count('data-ui-toast-message'), 1)

    def test_model_add_and_delete_messages_are_consumed_once(self):
        add = reverse('admin:inventory_supplier_add')
        response = self.client.post(add, {'name': 'Toast supplier', '_continue': 'Save'}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-ui-toast-message', count=1)
        self.assertContains(response, 'id="ui-toast-region"', count=1)
        self.assertContains(response, 'core/toasts.js', count=1)
        from inventory.models import Supplier
        supplier = Supplier.objects.get(name='Toast supplier')
        response = self.client.post(reverse('admin:inventory_supplier_delete', args=[supplier.pk]), {'post': 'yes'}, follow=True)
        self.assertContains(response, 'data-ui-toast-message', count=1)
        self.assertNotContains(self.client.get(response.redirect_chain[-1][0]), 'data-ui-toast-message')

    def test_stock_success_triggers_toast_and_refreshes_card_without_inline_notice(self):
        for action, expected in [('deposit', 'Stock deposited'), ('withdraw', 'Stock withdrawn')]:
            response = self.client.post(reverse('admin:inventory_item_'+action, args=[self.item.pk]),
                {'individual_quantity': 1, 'purpose': self.purpose.pk}, HTTP_HX_REQUEST='true')
            self.assertEqual(response.status_code, 200)
            trigger = json.loads(response['HX-Trigger-After-Swap'])
            self.assertEqual(trigger['ui-toast']['title'], expected)
            self.assertIn('ui-modal-saved', trigger)
            self.assertContains(response, 'hx-swap-oob="outerHTML"')
            self.assertNotContains(response, 'item-stock-status')
        invalid = self.client.post(reverse('admin:inventory_item_withdraw', args=[self.item.pk]),
                                  {'individual_quantity': 1, 'purpose': self.purpose.pk}, HTTP_HX_REQUEST='true')
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn('HX-Trigger-After-Swap', invalid)
