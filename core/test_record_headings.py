from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape, format_html

from core.models import Role
from inventory.models import Item, ItemCategory, StockMovementPurpose, Supplier


class ModelDetailHeadingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.admin = user_model.objects.create_superuser(username='title-admin', password='test-pass')
        cls.viewer = user_model.objects.create_user(username='title-viewer', password='test-pass')
        user = user_model.objects.create_user(username='title-user', first_name='Ada', last_name='Record')
        linked_user = user_model.objects.create_user(username='title-linked', first_name='SSO', last_name='Record')
        sso_model = apps.get_model('django_microsoft_sso', 'MicrosoftSSOUser')
        sso_user, _ = sso_model.objects.get_or_create(user=linked_user)
        category = ItemCategory.objects.create(name='Title category')
        cls.supplier = Supplier.objects.create(name='Title supplier')
        cls.records = [
            Group.objects.create(name='Title group'),
            Role.objects.create(name='Title role'),
            Item.objects.create(name='Title item', category=category, individual_uom='sheet'),
            cls.supplier, category,
            StockMovementPurpose.objects.create(name='Title purpose'), user, sso_user,
        ]

    def setUp(self):
        self.client.force_login(self.admin)

    def change_url(self, record):
        opts = record._meta
        return reverse(f'admin:{opts.app_label}_{opts.model_name}_change', args=[record.pk])

    def test_every_registered_model_detail_has_a_title_before_tabs_and_short_breadcrumbs(self):
        self.assertEqual({type(record) for record in self.records}, set(admin.site._registry))
        for record in self.records:
            with self.subTest(model=record._meta.label):
                response = self.client.get(self.change_url(record))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'components/forms/record_heading.html')
                title = format_html('<h1 id="model-record-title" class="ui-record-title">{}</h1>', record)
                self.assertContains(response, title, html=True)
                html = response.content.decode()
                self.assertLess(html.index('id="model-record-title"'), html.index('id="content-main"'))
                breadcrumb = html.split('aria-label="Breadcrumb"', 1)[1].split('</nav>', 1)[0]
                opts = record._meta
                self.assertIn(reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist'), breadcrumb)
                self.assertNotIn(escape(str(record)), breadcrumb)
                self.assertContains(response, 'core/admin.css')

    def test_readonly_detail_title_is_escaped(self):
        self.supplier.name = '<script>alert("title")</script> & supplier'
        self.supplier.save()
        self.client.force_login(self.viewer)
        response = self.client.get(self.change_url(self.supplier))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, format_html('<h1 id="model-record-title" class="ui-record-title">{}</h1>', self.supplier), html=True)
        self.assertNotContains(response, '<script>alert("title")</script>')
        self.assertNotContains(response, 'name="_continue"')

    def test_lists_create_dashboard_and_settings_do_not_get_a_record_title(self):
        for url in (reverse('admin:inventory_supplier_add'), reverse('admin:inventory_supplier_changelist'),
                    reverse('dashboard'), reverse('inventory-settings')):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, 'id="model-record-title"')

    def test_history_keeps_its_existing_record_context(self):
        response = self.client.get(reverse('admin:inventory_supplier_history', args=[self.supplier.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="model-record-title"')
        self.assertContains(response, self.change_url(self.supplier))
