from django.contrib.auth.models import AbstractUser, Permission, Group
from django.db import models


class Role(models.Model):
    """
    A Role groups permissions together.
    """
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    permissions = models.ManyToManyField(
        Permission,
        related_name="roles",
        blank=True,
        help_text="Permissions granted to users with this role."
    )

    class Meta:
        permissions = [
            ('view_stock_actions', 'Can view stock action information'),
            ('change_stock_actions', 'Can deposit and withdraw stock'),
            ('view_inventory_settings', 'Can view inventory settings'),
            ('change_inventory_settings', 'Can edit inventory settings'),
        ]

    def __str__(self):
        return self.name
    

class User(AbstractUser):
    roles = models.ManyToManyField(
        Role,
        related_name="users",
        blank=True,
        help_text="Roles assigned to this user."
    )

    def __str__(self):
        return self.get_full_name() or self.username
    
    @property
    def role_names(self):
        return [role.name for role in self.roles.all()]

    def get_all_permissions(self, obj=None):
        from core.access import grants
        if obj is not None or not self.is_active:
            return set()
        cache = getattr(self, '_access_request_cache', None)
        if cache is None:
            return grants(self)
        if 'permissions' not in cache:
            cache['permissions'] = grants(self)
        return set(cache['permissions'])

    def has_perm(self, perm, obj=None):
        if not self.is_active or obj is not None:
            return False
        return self.is_superuser or perm in self.get_all_permissions()

    def has_module_perms(self, app_label):
        return self.is_active and (self.is_superuser or any(
            p.startswith(app_label + '.') for p in self.get_all_permissions()))

    # Participation is independent of authentication and admin access.
    timekeeping_enabled = models.BooleanField(default=False)
    timekeeping_start = models.DateField(null=True, blank=True)
    timekeeping_end = models.DateField(null=True, blank=True)
    timekeeping_edit_token = models.PositiveIntegerField(default=0)



class GroupProfile(models.Model):
    group = models.OneToOneField(Group, on_delete=models.CASCADE, related_name='profile')
    description = models.TextField(blank=True)
    roles = models.ManyToManyField(Role, blank=True, related_name='group_profiles')

    def __str__(self):
        return self.group.name


class AccessAudit(models.Model):
    """Retain access changes, including assignment diffs after target deletion."""
    actor = models.ForeignKey('User', null=True, on_delete=models.SET_NULL)
    actor_name = models.CharField(max_length=150)
    target = models.CharField(max_length=200)
    action = models.CharField(max_length=30)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
