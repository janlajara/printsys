from core.test_helpers import grant_inventory_read
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.models import Supplier


class SupplierDetailComponentsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='supplier-editor', password='test-pass')
        cls.viewer = get_user_model().objects.create_user(is_staff=True, username='supplier-viewer', password='test-pass')
        grant_inventory_read(cls.viewer)
        cls.supplier = Supplier.objects.create(name='Paper supplier', email='orders@example.com', notes='Existing notes')

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse('admin:inventory_supplier_change', args=[self.supplier.pk])

    def test_detail_uses_shared_tabs_fields_and_native_actions_without_add_link(self):
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, 'components/navigation/tabs.html')
        self.assertTemplateUsed(response, 'components/forms/admin_fieldset.html')
        self.assertTemplateUsed(response, 'components/forms/admin_actions.html')
        self.assertTemplateUsed(response, 'components/forms/admin_submit_line.html')
        self.assertTemplateNotUsed(response, 'components/forms/admin_object_tools.html')
        self.assertContains(response, 'name="_continue" class="ui-button ui-button-primary">Save</button>')
        self.assertContains(response, 'class="ui-button ui-button-danger ui-delete-action"')
        self.assertContains(response, 'data-ui-tabs')
        self.assertContains(response, 'id="supplier-general-panel"')
        self.assertContains(response, 'aria-controls="inventory-item-group"')
        self.assertContains(response, 'id="inventory-item-group" role="tabpanel"')
        self.assertContains(response, 'core/tabs.js')
        self.assertContains(response, 'ui-form-surface ui-form-two-column')
        for name in ('name', 'contact_person', 'email', 'phone', 'address', 'notes'):
            self.assertContains(response, f'name="{name}"')
        self.assertNotContains(response, reverse('admin:inventory_supplier_add'))
        self.assertNotContains(response, reverse('admin:inventory_supplier_history', args=[self.supplier.pk]))
        self.assertNotContains(response, 'Save and continue editing')
        self.assertNotContains(response, 'Save and add another')
        self.assertContains(response, 'id="supplier-items-table"')
        self.assertContains(response, 'class="ui-form-actions" x-show="activeTab === \'general\'"')
        self.assertEqual(response.context['inline_admin_formsets'][0].formset.total_form_count(), 0)

    def test_save_retains_native_admin_validation_and_redirects(self):
        # Unchanged inline has management fields only and no editable forms.
        detail = self.client.get(self.url)
        data = {
            'name': 'Updated supplier', 'email': 'new@example.com', 'notes': 'Updated notes',
            '_continue': 'Save',
        }
        for inline in detail.context['inline_admin_formsets']:
            data.update({f'{inline.formset.prefix}-{key}': value
                         for key, value in inline.formset.management_form.initial.items()})
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302, response.context and (
            response.context['adminform'].form.errors,
            [(inline.formset.errors, inline.formset.non_form_errors())
             for inline in response.context['inline_admin_formsets']],
        ))
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.name, 'Updated supplier')
        self.assertEqual(self.supplier.notes, 'Updated notes')
        self.assertEqual(response['Location'], self.url)

    def test_invalid_form_returns_general_panel_with_field_errors(self):
        for url in (self.url, reverse('admin:inventory_supplier_add')):
            response = self.client.post(url, {'name': '', 'email': 'invalid'})
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'ui-form-errors')
            self.assertContains(response, 'ui-form-surface ui-form-two-column')
            self.assertContains(response, 'data-force-first="true"')
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.name, 'Paper supplier')

    def test_create_saves_and_opens_new_record_for_editing(self):
        response = self.client.post(reverse('admin:inventory_supplier_add'), {
            'name': 'New supplier', 'email': 'new@example.com', 'notes': 'Created notes',
            '_continue': 'Save',
        })
        supplier = Supplier.objects.get(name='New supplier')
        self.assertRedirects(response, reverse('admin:inventory_supplier_change', args=[supplier.pk]))
        self.assertEqual(supplier.notes, 'Created notes')

    def test_view_only_detail_has_readonly_values_and_no_edit_permissions(self):
        self.client.force_login(self.viewer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'ui-form-surface')
        self.assertContains(response, 'Paper supplier')
        self.assertNotContains(response, 'name="name"')
        self.assertNotContains(response, 'name="_save"')
        self.assertNotContains(response, 'name="_continue"')
        self.assertNotContains(response, reverse('admin:inventory_supplier_delete', args=[self.supplier.pk]))

    def test_add_form_and_popup_keep_native_workflows(self):
        response = self.client.get(reverse('admin:inventory_supplier_add'))
        self.assertContains(response, 'ui-form-surface ui-form-two-column')
        self.assertContains(response, 'name="_continue" class="ui-button ui-button-primary">Save</button>', count=1)
        self.assertNotContains(response, 'Save and add another')
        self.assertNotContains(response, 'Save and continue editing')
        self.assertNotContains(response, 'id="inventory-item-group"')
        response = self.client.get(self.url, {'_popup': 1})
        self.assertContains(response, 'name="_popup"')
        self.assertContains(response, 'name="_save" class="ui-button ui-button-primary">Save</button>')
        self.assertNotContains(response, 'data-ui-tabs')
        self.assertContains(response, 'ui-form-surface')
