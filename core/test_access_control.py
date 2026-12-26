from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.urls import reverse
from core.access import allowed, effective_access, role_permissions
from core.models import Role, GroupProfile, AccessAudit
from inventory.models import Item, ItemCategory, StockMovementPurpose


class AccessControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='access-admin', password='pass')
        cls.user = get_user_model().objects.create_user(username='access-user', password='pass')
        cls.category = ItemCategory.objects.create(name='Paper')
        cls.item = Item.objects.create(name='Paper', category=cls.category, individual_uom='sheet')
        cls.purpose = StockMovementPurpose.objects.create(name='Purchase')

    def grant(self, user=None, **levels):
        role = Role.objects.create(name=f'role-{Role.objects.count()}')
        role.permissions.set(role_permissions(levels))
        (user or self.user).roles.add(role)
        return role

    def login(self, user=None):
        self.client.force_login(user or self.user)

    def test_no_implicit_inventory_access_and_inactive_user_gets_nothing(self):
        self.login()
        for name in ('admin:inventory_item_changelist', 'admin:inventory_supplier_changelist', 'admin:core_user_changelist', 'admin:auth_group_changelist', 'admin:core_role_changelist', 'dashboard-pdf'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.grant(items=2)
        self.user.is_active = False
        self.assertFalse(self.user.has_perm('inventory.view_item'))
        self.assertFalse(self.user.has_module_perms('inventory'))

    def test_union_and_revocation_without_stale_user_cache(self):
        self.grant(items=1)
        writer = self.grant(self.admin, items=2)
        group = Group.objects.create(name='Warehouse')
        GroupProfile.objects.create(group=group).roles.add(writer)
        self.user.groups.add(group)
        self.assertTrue(allowed(self.user, 'items', True))
        self.user.groups.remove(group)
        self.assertTrue(allowed(self.user, 'items'))
        self.assertFalse(allowed(self.user, 'items', True))
        self.assertTrue(self.user.has_module_perms('inventory'))

    def test_old_delete_and_role_management_permissions_do_not_override_policy(self):
        self.user.user_permissions.add(*Permission.objects.filter(codename__in=['delete_item', 'change_role', 'add_role']))
        self.assertFalse(self.user.has_perm('inventory.delete_item'))
        self.assertFalse(self.user.has_perm('core.change_role'))
        self.grant(items=2, roles=1)
        self.login()
        self.assertEqual(self.client.post(reverse('admin:core_role_add'), {'name': 'Escalation'}).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin:inventory_item_delete', args=[self.item.pk]), {'post': 'yes'}).status_code, 403)

    def test_group_writer_cannot_assign_members_or_roles_or_clear_them(self):
        role = self.grant(groups=2)
        group = Group.objects.create(name='Existing')
        GroupProfile.objects.create(group=group, description='Old').roles.add(role)
        self.user.groups.add(group)
        self.login()
        url = reverse('admin:auth_group_change', args=[group.pk])
        self.assertEqual(self.client.post(url, {'name': 'Renamed', 'description': 'New', '_continue': 'Save'}).status_code, 302)
        group.refresh_from_db()
        self.assertEqual(group.name, 'Renamed')
        self.assertTrue(group.profile.roles.filter(pk=role.pk).exists())
        self.assertTrue(group.user_set.filter(pk=self.user.pk).exists())
        for field in ('roles', 'members', 'permissions'):
            self.assertEqual(self.client.post(url, {'name': 'Attack', field: [self.admin.pk]}).status_code, 403)

    def test_superuser_group_form_saves_profile_and_audits_relationship_diffs(self):
        role = self.grant(items=1)
        self.login(self.admin)
        response = self.client.post(reverse('admin:auth_group_add'), {'name': 'Warehouse', 'description': 'Staff', 'members': [self.user.pk], 'roles': [role.pk], '_continue': 'Save'})
        self.assertEqual(response.status_code, 302)
        group = Group.objects.get(name='Warehouse')
        self.assertEqual(group.profile.description, 'Staff')
        self.assertTrue(group.user_set.filter(pk=self.user.pk).exists())
        self.assertTrue(group.profile.roles.filter(pk=role.pk).exists())
        self.assertEqual(AccessAudit.objects.latest('pk').after['roles'], [role.pk])

    def test_curated_role_matrix_validation_and_read_only_rendering(self):
        self.login(self.admin)
        payload = {'name': 'Operator', 'description': 'Work', **{'access_' + key: 0 for key in ('items','stock_actions','stock_history','suppliers','inventory_settings','users','groups','roles')}, '_continue': 'Save'}
        payload['access_stock_actions'] = 2
        response = self.client.post(reverse('admin:core_role_add'), payload)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'require Items read')
        self.assertFalse(Role.objects.filter(name='Operator').exists())
        payload['access_items'] = 1
        self.assertEqual(self.client.post(reverse('admin:core_role_add'), payload).status_code, 302)
        role = Role.objects.get(name='Operator')
        self.assertTrue(role.permissions.filter(codename='change_stock_actions').exists())
        self.grant(roles=1)
        self.login()
        response = self.client.get(reverse('admin:core_role_change', args=[role.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Permissions')
        self.assertNotContains(response, 'name="access_items"')

    def test_user_writer_cannot_forge_access_or_edit_administrator_credentials(self):
        delegate = get_user_model().objects.create_user(username='delegate')
        self.grant(delegate, users=2)
        self.login(delegate)
        url = reverse('admin:core_user_change', args=[self.user.pk])
        for field in ('roles','groups','is_superuser','is_staff','user_permissions'):
            self.assertEqual(self.client.post(url, {'username': 'attack', field: [self.admin.pk]}).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin:auth_user_password_change', args=[self.admin.pk]), {'password1': 'bad', 'password2': 'bad'}).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin:core_user_change', args=[self.admin.pk]), {'username': 'attack'}).status_code, 403)

    def test_item_write_does_not_grant_stock_actions_and_history_is_separate(self):
        role = self.grant(items=2)
        self.login()
        url = reverse('admin:inventory_item_deposit', args=[self.item.pk])
        self.assertEqual(self.client.post(url, {'individual_quantity': 1, 'purpose': self.purpose.pk}).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:inventory_item_stock_history', args=[self.item.pk]), HTTP_HX_REQUEST='true').status_code, 403)
        role.permissions.set(role_permissions({'items':1, 'stock_actions':1}))
        self.assertEqual(self.client.get(url, HTTP_HX_REQUEST='true').status_code, 200)
        self.assertEqual(self.client.post(url, {'individual_quantity':1,'purpose':self.purpose.pk}).status_code, 403)
        role.permissions.set(role_permissions({'items':1,'stock_actions':2}))
        self.assertEqual(self.client.post(url, {'individual_quantity':1,'purpose':self.purpose.pk}, HTTP_HX_REQUEST='true').status_code, 200)

    def test_effective_sources_only_list_role_names_and_picker_search_is_restricted(self):
        role = self.grant(items=1)
        group = Group.objects.create(name='Secret group')
        GroupProfile.objects.create(group=group).roles.add(role)
        self.user.groups.add(group)
        row = effective_access(self.user)[0]
        self.assertEqual(row['sources'], role.name)
        self.login()
        self.assertEqual(self.client.get(reverse('admin:core_relationship_search', args=['users'])).status_code, 403)
        self.login(self.admin)
        result = self.client.get(reverse('admin:core_relationship_search', args=['users']), {'q':'access-user'}).json()
        self.assertEqual(len(result['results']), 1)
        self.assertNotIn('password', result['results'][0])

    def test_last_superuser_cannot_be_disabled_or_deleted(self):
        self.login(self.admin)
        self.assertEqual(self.client.post(reverse('admin:core_user_delete', args=[self.admin.pk]), {'post':'yes'}).status_code, 403)
        response = self.client.post(reverse('admin:core_user_change', args=[self.admin.pk]), {'username':self.admin.username, 'is_superuser':'on', '_continue':'Save'})
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_permission_revocation_takes_effect_on_next_request(self):
        self.grant(items=1)
        self.login()
        url = reverse('admin:inventory_item_changelist')
        self.assertEqual(self.client.get(url).status_code, 200)
        self.user.roles.clear()
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_settings_read_and_write_exclude_ordinary_deletion(self):
        role = self.grant(inventory_settings=1)
        self.login()
        self.assertEqual(self.client.get(reverse('inventory-settings')).status_code, 200)
        edit = reverse('inventory-settings-edit', kwargs={'kind':'purposes','pk':self.purpose.pk})
        self.assertContains(self.client.get(edit, HTTP_HX_REQUEST='true'), 'Close')
        self.assertEqual(self.client.post(edit, {'name':'Changed'}).status_code, 403)
        role.permissions.set(role_permissions({'inventory_settings':2}))
        self.assertEqual(self.client.post(edit, {'name':'Changed','is_active':'on'}).status_code, 302)
        self.assertEqual(self.client.post(reverse('inventory-settings-delete', kwargs={'kind':'purposes','pk':self.purpose.pk})).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin:inventory_itemcategory_delete', args=[self.category.pk]), {'post':'yes'}).status_code, 403)

    def test_dashboard_fragments_and_pdf_require_history(self):
        self.grant(items=1)
        self.login()
        self.assertEqual(self.client.get(reverse('dashboard'), {'panel':'history'}, HTTP_HX_REQUEST='true').status_code, 403)
        self.assertEqual(self.client.get(reverse('dashboard'), {'mode':'export'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('dashboard-pdf')).status_code, 403)
        self.assertNotContains(self.client.get(reverse('admin:inventory_item_change', args=[self.item.pk])), 'Latest price')

    def test_movement_correction_is_delegable_but_voiding_is_not(self):
        self.grant(items=1, stock_history=2)
        movement = self.item.deposit(10, self.admin, purpose=self.purpose)
        self.login()
        view = reverse('admin:inventory_item_movement', args=[self.item.pk, movement.pk, 'view'])
        self.assertContains(self.client.get(view, HTTP_HX_REQUEST='true'), 'Edit movement')
        edit = reverse('admin:inventory_item_movement', args=[self.item.pk, movement.pk, 'edit'])
        self.assertNotContains(self.client.get(edit, HTTP_HX_REQUEST='true'), '>Delete</a>')
        void = reverse('admin:inventory_item_movement', args=[self.item.pk, movement.pk, 'delete'])
        self.assertEqual(self.client.get(void).status_code, 403)
        self.assertEqual(self.client.post(void, {'revision':0,'reason':'Attack'}).status_code, 403)

    def test_user_access_layout_keeps_hashes_private_and_sources_deduplicated(self):
        role = self.grant(items=1)
        group = Group.objects.create(name='Warehouse')
        GroupProfile.objects.create(group=group).roles.add(role)
        self.user.groups.add(group)
        self.login(self.admin)
        response = self.client.get(reverse('admin:core_user_change', args=[self.user.pk]))
        self.assertContains(response, 'aria-label="Roles"')
        self.assertContains(response, 'aria-label="Effective access"')
        self.assertContains(response, 'ui-effective-access')
        self.assertContains(response, 'Direct roles')
        self.assertNotContains(response, self.user.password)
        self.assertEqual(effective_access(self.user)[0]['sources'], role.name)

    def test_pending_access_preview_merges_grants_and_does_not_save(self):
        role = Role.objects.create(name='Preview reader')
        role.permissions.set(role_permissions({'items': 1}))
        writer = Role.objects.create(name='Preview writer')
        writer.permissions.set(role_permissions({'items': 2, 'suppliers': 1}))
        group = Group.objects.create(name='Preview group')
        GroupProfile.objects.create(group=group).roles.add(role)
        self.login(self.admin)
        url = reverse('admin:core_user_access_preview')
        body = self.client.get(url, {'user': self.user.pk, 'groups': [group.pk],
                                    'roles': [role.pk, writer.pk], 'active': '1'}).json()
        self.assertEqual([row['label'] for row in body['rows']], ['Items', 'Suppliers'])
        self.assertEqual(body['rows'][0]['level'], 'Read and write')
        self.assertEqual(body['rows'][0]['sources'], 'Preview reader, Preview writer')
        self.assertEqual(body['inherited'], [{'role': role.name, 'group': group.name}])
        self.assertFalse(self.user.roles.exists())
        self.assertFalse(self.user.groups.exists())
        self.assertEqual(self.client.get(url, {'active': '1'}).json()['rows'], [])
        self.assertEqual(self.client.get(url, {'roles': [writer.pk]}).json()['rows'], [])
        self.assertEqual(self.client.get(url, {'roles': ['invalid']}).status_code, 400)
        self.assertEqual(len(self.client.get(url, {'active': '1', 'superuser': '1'}).json()['rows']), 8)
        self.login(self.user)
        self.assertEqual(self.client.get(url, {'roles': [writer.pk], 'active': '1'}).status_code, 403)

    def test_effective_access_only_shows_granted_areas(self):
        self.assertEqual(effective_access(self.user), [])
        self.grant(items=1)
        self.assertEqual([row['label'] for row in effective_access(self.user)], ['Items'])
        self.user.is_active = False
        self.assertEqual(effective_access(self.user), [])

    def test_group_detail_reuses_effective_access_for_assigned_roles(self):
        group = Group.objects.create(name='Group permissions')
        profile = GroupProfile.objects.create(group=group)
        reader = Role.objects.create(name='Group reader')
        reader.permissions.set(role_permissions({'items': 1}))
        writer = Role.objects.create(name='Group writer')
        writer.permissions.set(role_permissions({'items': 2, 'suppliers': 1}))
        profile.roles.add(reader, writer)
        self.login(self.admin)
        url = reverse('admin:auth_group_change', args=[group.pk])
        response = self.client.get(url)
        self.assertTemplateUsed(response, 'components/access/effective_access.html')
        rows = response.context['ui_access_rows']
        self.assertEqual([row['label'] for row in rows], ['Items', 'Suppliers'])
        self.assertEqual(rows[0]['level'], 'Read and write')
        self.assertEqual(rows[0]['sources'], 'Group reader, Group writer')
        self.grant(groups=1)
        self.login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'components/access/effective_access.html')
        self.assertNotContains(response, 'data-access-preview=')
        self.assertContains(response, 'Read and write')
        profile.roles.clear()
        self.assertContains(self.client.get(url), 'No permissions assigned')

    def test_access_deletion_uses_modal_and_retains_audit(self):
        group = Group.objects.create(name='Disposable group')
        self.login(self.admin)
        url = reverse('admin:auth_group_delete', args=[group.pk])
        self.assertContains(self.client.get(url, HTTP_HX_REQUEST='true'), 'Confirm delete')
        response = self.client.post(url, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response['HX-Redirect'], reverse('admin:auth_group_changelist'))
        self.assertFalse(Group.objects.filter(pk=group.pk).exists())
        self.assertEqual(AccessAudit.objects.latest('pk').before['name'], 'Disposable group')

    def test_assignment_fields_use_click_select_without_creation_shortcuts(self):
        group = Group.objects.create(name='Assignment field regression')
        self.login(self.admin)
        urls = [
            reverse('admin:core_user_add'),
            reverse('admin:core_user_change', args=[self.user.pk]),
            reverse('admin:auth_group_add'),
            reverse('admin:auth_group_change', args=[group.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'data-field-trigger="true"', count=2)
                self.assertContains(response, '<span aria-hidden="true">+</span>', count=2)
                self.assertNotContains(response, 'class="ui-picker-add" data-picker-open')
                self.assertNotContains(response, 'id="add_id_groups"')
                self.assertNotContains(response, 'id="add_id_roles"')
                self.assertNotContains(response, 'related-widget-wrapper-link add-related')

    def test_legacy_mapping_is_dry_run_by_default_and_idempotent(self):
        from io import StringIO
        from django.core.management import call_command
        output = StringIO()
        call_command('migrate_access', stdout=output)
        self.assertFalse(self.user.roles.exists())
        self.assertIn('Dry run only', output.getvalue())
        call_command('migrate_access', apply=True, stdout=StringIO())
        self.assertTrue(allowed(self.user, 'items'))
        self.assertTrue(allowed(self.user, 'stock_history'))
        new_user = get_user_model().objects.create_user(username='after-migration')
        call_command('migrate_access', apply=True, stdout=StringIO())
        self.assertFalse(new_user.roles.exists())
        self.assertEqual(AccessAudit.objects.filter(target='access-migration', action='completed').count(), 1)

    def test_legacy_mapping_refuses_ambiguous_grants(self):
        from io import StringIO
        from django.core.management import call_command, CommandError
        role = Role.objects.create(name='Partial item editor')
        role.permissions.add(Permission.objects.get(content_type__app_label='inventory', codename='add_item'))
        with self.assertRaises(CommandError):
            call_command('migrate_access', apply=True, stdout=StringIO(), stderr=StringIO())
        self.assertEqual(role.permissions.count(), 1)
        self.assertFalse(AccessAudit.objects.filter(target='access-migration').exists())


class RelationshipWidgetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        get_user_model().objects.bulk_create([
            get_user_model()(username=f'picker-user-{number:03}') for number in range(65)])

    def widget(self):
        from django import forms
        from core.access_forms import RelationshipPicker
        return forms.ModelMultipleChoiceField(queryset=get_user_model().objects.order_by('pk'),
                                             widget=RelationshipPicker('users', 'list')).widget

    def test_large_directory_is_bounded_and_retains_selected_values(self):
        widget = self.widget()
        selected = get_user_model().objects.order_by('pk').last()
        context = widget.get_context('members', [str(selected.pk)], {'id':'members'})
        self.assertTrue(context['widget']['limited'])
        options = [o for _, group, _ in context['widget']['optgroups'] for o in group]
        self.assertLessEqual(len(options), 26)
        self.assertTrue(any(str(o['value']) == str(selected.pk) and o['selected'] for o in options))
        self.assertEqual(widget.choices.queryset.count(), 65)

    def test_invalid_submitted_id_does_not_break_validation_rendering(self):
        context = self.widget().get_context('members', ['not-an-id'], {'id':'members'})
        self.assertTrue(context['widget']['limited'])

    def test_native_fallback_can_explicitly_load_every_choice(self):
        widget = self.widget()
        widget.full_choices = True
        context = widget.get_context('members', [], {'id':'members'})
        self.assertFalse(context['widget']['limited'])
        self.assertEqual(sum(len(group) for _, group, _ in context['widget']['optgroups']), 65)
