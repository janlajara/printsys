"""Review legacy grants, then translate them into visible curated roles."""
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from core.access import AREAS, ALLOWED, permission_names, role_permissions
from core.models import Role, GroupProfile, AccessAudit


class Command(BaseCommand):
    help = 'Dry-run existing access mapping. Use --apply after reviewing the report and taking a backup.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        if AccessAudit.objects.filter(target='access-migration', action='completed').exists():
            self.stdout.write('Access migration already completed; no users or grants changed.')
            return
        changes, problems = [], []

        def convert(names, target):
            result = set(names)
            # Deletion and role management can never be delegated.
            removed = {p for p in result if p.split('.')[-1].startswith('delete_') or p in ('core.add_role','core.change_role')}
            result -= removed
            if removed:
                self.stdout.write(f'{target}: removed superuser-only grants: {", ".join(sorted(removed))}')
            settings_read = {'inventory.view_itemcategory', 'inventory.view_stockmovementpurpose'}
            settings_write = {'inventory.add_itemcategory', 'inventory.change_itemcategory', 'inventory.add_stockmovementpurpose', 'inventory.change_stockmovementpurpose'}
            legacy_settings = result & (settings_read | settings_write)
            if legacy_settings:
                if not (settings_read <= result):
                    problems.append(f'{target}: partial inventory-settings grant needs manual mapping')
                else:
                    result.add('core.view_inventory_settings')
                    if result & settings_write:
                        if settings_write <= result:
                            result.add('core.change_inventory_settings')
                        else:
                            problems.append(f'{target}: partial inventory-settings write needs manual mapping')
                result -= settings_read | settings_write
            unknown = result - ALLOWED
            if unknown:
                problems.append(f'{target}: unmapped grants: {", ".join(sorted(unknown))}')
            levels = {}
            for area in AREAS:
                writes = result.intersection(area.write)
                if writes and not set(area.write) <= result:
                    problems.append(f'{target}: partial {area.label} write needs manual mapping')
                levels[area.key] = 2 if writes else 1 if result.intersection(area.read) else 0
            # Item-change previously authorized both stock actions. Make that
            # existing capability explicit rather than silently withdrawing it.
            if 'inventory.change_item' in names:
                levels['stock_actions'] = 2
            if levels['stock_actions'] or levels['stock_history']:
                levels['items'] = max(1, levels['items'])
            return levels

        for role in Role.objects.all().order_by('pk'):
            levels = convert(permission_names(role.permissions.all()), f'Role {role.pk} ({role.name})')
            changes.append(('role', role, levels))
        for group in Group.objects.all().order_by('pk'):
            levels = convert(permission_names(group.permissions.all()), f'Group {group.pk} ({group.name})')
            if any(levels.values()):
                changes.append(('group', group, levels))
        for user in get_user_model().objects.all().order_by('pk'):
            levels = convert(permission_names(user.user_permissions.all()), f'User {user.pk} ({user.username})')
            if any(levels.values()):
                changes.append(('user', user, levels))
        for kind, obj, levels in changes:
            self.stdout.write(f'{kind} {obj.pk}: ' + ', '.join(f'{a.key}={levels[a.key]}' for a in AREAS if levels[a.key]))
        viewers = get_user_model().objects.filter(is_active=True, is_superuser=False)
        self.stdout.write(f'Existing active ordinary users receiving explicit legacy inventory read: {viewers.count()}')
        self.stdout.write('Baseline covers Items, Suppliers and Stock History; new accounts receive no automatic role.')
        if problems:
            for problem in problems:
                self.stderr.write(problem)
            raise CommandError('Mapping is ambiguous. Resolve the listed grants and rerun; nothing was applied.')
        if not options['apply']:
            self.stdout.write('Dry run only. No assignments or records changed. Review before running --apply.')
            return
        if not get_user_model().objects.filter(is_active=True, is_superuser=True).exists():
            raise CommandError('An active superuser is required before applying the mapping.')
        with transaction.atomic():
            def generated(name):
                role, created = Role.objects.get_or_create(name=name, defaults={'description': 'Generated by migrate_access.'})
                if not created and role.description != 'Generated by migrate_access.':
                    raise CommandError(f'Reserved migration role name already in use: {name}')
                return role
            for kind, obj, levels in changes:
                role = obj if kind == 'role' else generated(f'Legacy {kind} {obj.pk}')
                role.permissions.set(role_permissions(levels))
                if kind == 'group':
                    GroupProfile.objects.get_or_create(group=obj)[0].roles.add(role)
                    obj.permissions.clear()
                elif kind == 'user':
                    obj.roles.add(role)
                    obj.user_permissions.clear()
            baseline = generated('Legacy inventory viewer')
            baseline.permissions.set(role_permissions({'items':1,'suppliers':1,'stock_history':1}))
            for user in viewers:
                user.roles.add(baseline)
            AccessAudit.objects.create(actor=None, actor_name='migrate_access', target='access-migration',
                action='completed', before={}, after={'mapped_records':len(changes),'legacy_viewers':viewers.count()})
        self.stdout.write(self.style.SUCCESS('Access mapping applied. Subsequent runs will make no changes.'))
