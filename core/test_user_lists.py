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
        url = reverse('admin:core_user_changelist')
        response = self.client.get(url, {'q': 'operator', 'page_size': 10, 'p': 2}, HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '<html')
        self.assertContains(response, 'id="user-list-table"')
        self.assertEqual(len(response.context['reactive_table']['rows']), 2)
        self.assertEqual(response.context['cl'].result_count, 12)
        user = response.context['cl'].result_list[0]
        self.assertContains(response, reverse('admin:core_user_change', args=[user.pk]))
        self.assertIn('q=operator', response['HX-Push-Url'])

    def test_users_and_roles_navigation_preserves_active_page_and_native_permissions(self):
        for model in ('user', 'role'):
            response = self.client.get(reverse(f'admin:core_{model}_changelist'))
            self.assertContains(response, f'href="{reverse(f"admin:core_{model}_changelist")}" aria-current="page"')
            self.assertContains(response, f'id="{model}-list-table"')
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse('admin:core_user_changelist')).status_code, 403)
