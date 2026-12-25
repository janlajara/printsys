from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from core.models import Role


class UserListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(username='list-admin', password='test-pass')
        cls.viewer = get_user_model().objects.create_user(username='list-viewer', is_staff=True, password='test-pass')
        for number in range(12):
            get_user_model().objects.create_user(username=f'operator{number:02}', email=f'operator{number:02}@example.com')
        Role.objects.create(name='Operator', description='Inventory operations')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_users_search_pagination_and_record_links_use_table_fragments(self):
        url = reverse('access-management-tab', args=['users'])
        response = self.client.get(url, {'q': 'operator', 'page_size': 10, 'p': 2}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '<html')
        self.assertContains(response, 'id="user-list-table"')
        self.assertEqual(len(response.context['reactive_table']['rows']), 2)
        self.assertEqual(response.context['cl'].result_count, 12)
        user = response.context['cl'].result_list[0]
        self.assertContains(response, reverse('admin:core_user_change', args=[user.pk]))
        self.assertIn('q=operator', response['HX-Push-Url'])

    def test_access_management_tabs_share_one_sidebar_entry(self):
        routes = [('core_user', 'user'), ('auth_group', 'group'), ('core_role', 'role')]
        for route, model in routes:
            response = self.client.get(reverse('access-management-tab', args=[{'user':'users','group':'groups','role':'roles'}[model]]))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, f'id="{model}-list-table"')
            self.assertContains(response, 'aria-label="Access Management"')
            self.assertContains(response, 'ui-access-narrow')
            self.assertFalse(getattr(response.wsgi_request, 'ui_navigation_tabs', None))
            navigation = response.context['sidebar_navigation']
            admin_group = navigation[-1]
            self.assertEqual([item['title'] for item in admin_group['items']], ['Access Management'])
            self.assertEqual([item['title'] for item in admin_group['items'] if item['active']],
                             ['Access Management'])
            self.assertIn('ui-navigation-group-label', str(navigation[1]['title']))
            self.assertIn('ui-navigation-group-label', str(admin_group['title']))
        from django.conf import settings
        self.assertFalse(any(set(tab.get('models', ())) & {'core.user', 'auth.group', 'core.role'}
                             for tab in settings.UNFOLD['TABS']))
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse('access-management-tab', args=['users'])).status_code, 403)

    def test_tabs_are_permission_filtered_and_legacy_lists_redirect(self):
        from core.access import role_permissions
        role = Role.objects.create(name='User directory reader')
        role.permissions.set(role_permissions({'users': 1}))
        self.viewer.roles.add(role)
        self.client.force_login(self.viewer)
        response = self.client.get(reverse('access-management-tab', args=['users']))
        self.assertEqual([tab['label'] for tab in response.context['access_tabs']], ['Users'])
        self.assertNotContains(response, 'class="ui-button ui-button-primary"')
        for kind in ('groups', 'roles'):
            self.assertEqual(self.client.get(reverse('access-management-tab', args=[kind])).status_code, 403)
        self.assertRedirects(self.client.get(reverse('admin:core_user_changelist')),
                             reverse('access-management-tab', args=['users']))
        self.assertRedirects(self.client.get(reverse('access-management')),
                             reverse('access-management-tab', args=['users']))
