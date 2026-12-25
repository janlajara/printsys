"""Explicit grants for fixtures that exercise authorized inventory presentation."""
from core.access import role_permissions
from core.models import Role


def grant_inventory_read(user):
    role, _ = Role.objects.get_or_create(name='Test inventory reader')
    role.permissions.set(role_permissions({'items': 1, 'stock_history': 1, 'suppliers': 1}))
    user.roles.add(role)
    return user
