"""The curated application access contract. Role grants are additive, never denies."""
from dataclasses import dataclass
from django.contrib.auth.models import Permission
from django.db.models import Q


@dataclass(frozen=True)
class Area:
    key: str
    label: str
    read: tuple
    write: tuple = ()


AREAS = (
    Area('items', 'Items', ('inventory.view_item',), ('inventory.add_item', 'inventory.change_item')),
    Area('stock_actions', 'Items — Deposit and Withdraw', ('core.view_stock_actions',), ('core.change_stock_actions',)),
    Area('stock_history', 'Stock History', ('inventory.view_stockmovement',), ('inventory.change_stockmovement',)),
    Area('suppliers', 'Suppliers', ('inventory.view_supplier',), ('inventory.add_supplier', 'inventory.change_supplier')),
    Area('inventory_settings', 'Inventory settings', ('core.view_inventory_settings',), ('core.change_inventory_settings',)),
    Area('users', 'Users', ('core.view_user',), ('core.add_user', 'core.change_user')),
    Area('groups', 'Groups', ('auth.view_group',), ('auth.add_group', 'auth.change_group')),
    Area('roles', 'Roles', ('core.view_role',)),
)
AREA_MAP = {area.key: area for area in AREAS}
MODEL_AREAS = {'inventory.item': 'items', 'inventory.supplier': 'suppliers',
               'inventory.stockmovement': 'stock_history', 'inventory.itemcategory': 'inventory_settings',
               'inventory.stockmovementpurpose': 'inventory_settings', 'core.user': 'users',
               'auth.group': 'groups', 'core.role': 'roles'}
LEVELS = ((0, 'No access'), (1, 'Read'), (2, 'Read and write'))
ALLOWED = {p for area in AREAS for p in area.read + area.write}


def permission_names(queryset):
    return {f'{app}.{code}' for app, code in queryset.values_list('content_type__app_label', 'codename')}


def effective_roles(user):
    from core.models import Role
    if not user.pk:
        return Role.objects.none()
    return Role.objects.filter(Q(users=user) | Q(group_profiles__group__user=user)).distinct()


def grants(user):
    if not user.is_authenticated or not user.is_active or not user.pk:
        return set()
    if user.is_superuser:
        return permission_names(Permission.objects.all())
    # Do not use Django's process/instance permission caches: removal must take
    # effect even when the caller holds the same User instance across requests.
    perms = Permission.objects.filter(Q(user=user) | Q(group__user=user) |
        Q(roles__users=user) | Q(roles__group_profiles__group__user=user)).distinct()
    return permission_names(perms) & ALLOWED


def level_from_permissions(permissions, area):
    if all(p in permissions for p in area.read + area.write) and area.write:
        return 2
    return 1 if all(p in permissions for p in area.read) else 0


def access_level(user, key):
    if not user.is_authenticated or not user.is_active:
        return 0
    if user.is_superuser:
        return 2
    permissions = user.get_all_permissions()
    area = AREA_MAP[key]
    value = level_from_permissions(permissions, area)
    if key in ('stock_actions', 'stock_history') and not all(p in permissions for p in AREA_MAP['items'].read):
        return 0
    return value


def allowed(user, key, write=False):
    return access_level(user, key) >= (2 if write else 1)


def protected_account(user):
    from copy import copy
    active = copy(user)
    active.is_active = True
    return user.is_superuser or allowed(active, 'users', write=True)


def role_permissions(levels):
    names = set()
    for area in AREAS:
        level = int(levels.get(area.key, 0))
        if level:
            names.update(area.read)
        if level == 2:
            names.update(area.write)
    query = Q(pk__in=[])
    for name in names:
        app, code = name.split('.', 1)
        query |= Q(content_type__app_label=app, codename=code)
    return Permission.objects.filter(query)


def effective_access(user):
    roles = [(role, {f'{p.content_type.app_label}.{p.codename}' for p in role.permissions.all()})
             for role in effective_roles(user).prefetch_related('permissions__content_type')]
    return access_rows(user.get_all_permissions(), roles, active=user.is_active, superuser=user.is_superuser)


def access_rows(permissions, roles, *, active=True, superuser=False):
    result = []
    for area in AREAS:
        value = (2 if superuser else level_from_permissions(permissions, area)) if active else 0
        if area.key in ('stock_actions', 'stock_history') and not superuser and not all(
                p in permissions for p in AREA_MAP['items'].read):
            value = 0
        if not value:
            continue
        result.append({'label': area.label, 'level': dict(LEVELS)[value],
                       'sources': ', '.join(sorted({role.name for role, grants in roles
                           if level_from_permissions(grants, area)})) or ('Superuser' if superuser else '—')})
    return result


def role_access_rows(roles):
    role_grants = [(role, {f'{p.content_type.app_label}.{p.codename}' for p in role.permissions.all()})
                   for role in roles.prefetch_related('permissions__content_type')]
    permissions = set().union(*(grants for _, grants in role_grants))
    return access_rows(permissions, role_grants)
