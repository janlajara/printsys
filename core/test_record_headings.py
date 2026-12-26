from core.test_helpers import grant_inventory_read
from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.text import capfirst

from core.models import Role
from inventory.models import Item, ItemCategory, StockMovementPurpose, Supplier


class ModelDetailHeadingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.admin = user_model.objects.create_superuser(username='title-admin', password='test-pass')
        cls.viewer = user_model.objects.create_user(username='title-viewer', password='test-pass')
        grant_inventory_read(cls.viewer)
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
                kind = {'core.user': 'users', 'auth.group': 'groups', 'core.role': 'roles'}.get(opts.label_lower)
                list_url = reverse('access-management-tab', args=[kind]) if kind else reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist')
                self.assertIn(list_url, breadcrumb)
                self.assertNotIn(escape(str(record)), breadcrumb)
                self.assertContains(response, 'core/admin.css')
                header = html.split('class="ui-record-header"', 1)[1].split('id="content-main"', 1)[0]
                save = f'form="{record._meta.model_name}_form" name="_continue" class="ui-button ui-button-primary">Save</button>'
                self.assertIn(save, header)
                self.assertEqual(html.count(save), 1)
                self.assertNotIn('Save and continue editing', html)
                self.assertNotIn('Save and add another', html)
                footer = html.split('id="content-main"', 1)[1]
                self.assertNotIn('>Save</button>', footer)
                if admin.site._registry[type(record)].has_delete_permission(response.wsgi_request, record):
                    self.assertIn(reverse(f'admin:{opts.app_label}_{opts.model_name}_delete', args=[record.pk]), footer)


    def test_all_model_lists_share_title_and_one_add_link_outside_navigation(self):
        for record in self.records:
            opts = record._meta
            with self.subTest(model=opts.label):
                if opts.label_lower in ('core.user', 'auth.group', 'core.role'):
                    kind = {'core.user': 'users', 'auth.group': 'groups', 'core.role': 'roles'}[opts.label_lower]
                    response = self.client.get(reverse('access-management-tab', args=[kind]))
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, '<h1 class="ui-record-title">Access Management</h1>', html=True)
                    self.assertContains(response, 'ui-panel-heading')
                    self.assertContains(response, '>Add</a>')
                    continue
                response = self.client.get(reverse(f'admin:{opts.app_label}_{opts.model_name}_changelist'))
                self.assertEqual(response.status_code, 200)
                title = format_html('<h1 id="model-list-title" class="ui-record-title">{}</h1>', capfirst(opts.verbose_name_plural))
                self.assertContains(response, title, html=True)
                html = response.content.decode()
                nav = html.split('id="header-inner"', 1)[1].split('id="content"', 1)[0]
                self.assertNotIn('addlink', nav)
                heading = html.split('id="model-list-title"', 1)[1].split('id="content-main"', 1)[0]
                if response.context['has_add_permission']:
                    self.assertIn('>Add</a>', heading)
                    self.assertEqual(html.count('ui-button ui-button-primary addlink'), 1)
                else:
                    self.assertNotIn('addlink', html)

    def test_readonly_list_and_reactive_results_do_not_add_duplicate_actions(self):
        self.client.force_login(self.viewer)
        response = self.client.get(reverse('admin:inventory_supplier_changelist'))
        self.assertContains(response, 'id="model-list-title"')
        self.assertNotContains(response, 'addlink')
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:inventory_item_changelist'), {'q': 'Title'}, HTTP_HX_REQUEST='true')
        self.assertNotContains(response, 'id="model-list-title"')
        self.assertNotContains(response, 'addlink')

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

    def test_access_management_list_and_create_breadcrumbs_use_tab_hierarchy(self):
        for kind, model in [('users', get_user_model()), ('groups', Group), ('roles', Role)]:
            opts = model._meta
            for url, add in [(reverse('access-management-tab', args=[kind]), False),
                             (reverse(f'admin:{opts.app_label}_{opts.model_name}_add'), True)]:
                with self.subTest(url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    breadcrumb = response.content.decode().split('aria-label="Breadcrumb"', 1)[1].split('</nav>', 1)[0]
                    self.assertIn('Admin', breadcrumb)
                    self.assertIn('Access Management', breadcrumb)
                    self.assertIn(kind.title(), breadcrumb)
                    self.assertNotIn('Home', breadcrumb)
                    if add:
                        self.assertIn(reverse('access-management-tab', args=[kind]), breadcrumb)
