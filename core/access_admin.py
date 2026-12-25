"""Shared authorization and audited access administration."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from core.access import allowed, MODEL_AREAS
from core.models import Role, GroupProfile, AccessAudit
from core.ui import reactive_admin_view
from django.views.decorators.http import require_GET


def labels(queryset):
    return ', '.join(str(value) for value in queryset) or '—'


def snapshot(obj):
    if not obj or not obj.pk:
        return {}
    if isinstance(obj, Role):
        return {'name': obj.name, 'description': obj.description,
                'permissions': list(obj.permissions.order_by('pk').values_list('pk', flat=True))}
    if isinstance(obj, Group):
        profile = GroupProfile.objects.filter(group=obj).first()
        return {'name': obj.name, 'description': profile.description if profile else '',
                'roles': list(profile.roles.order_by('pk').values_list('pk', flat=True)) if profile else [],
                'members': list(obj.user_set.order_by('pk').values_list('pk', flat=True))}
    return {'username': obj.username, 'is_active': obj.is_active, 'is_superuser': obj.is_superuser,
            'roles': list(obj.roles.order_by('pk').values_list('pk', flat=True)),
            'groups': list(obj.groups.order_by('pk').values_list('pk', flat=True))}


def audit(request, obj, action, before, after):
    AccessAudit.objects.create(actor=request.user, actor_name=str(request.user),
        target=f'{obj._meta.label}:{obj.pk}:{obj}'[:200], action=action, before=before, after=after)


class AreaAdminMixin:
    actions = None

    def access_area(self):
        return MODEL_AREAS.get(self.opts.label_lower)

    def has_view_permission(self, request, obj=None):
        area = self.access_area()
        return allowed(request.user, area) if area else request.user.is_active and request.user.is_superuser

    def has_module_permission(self, request):
        return self.has_view_permission(request)

    def has_add_permission(self, request):
        area = self.access_area()
        return allowed(request.user, area, True) if area else request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return self.has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser


class AccessAuditMixin:
    def save_model(self, request, obj, form, change):
        old = self.model.objects.filter(pk=obj.pk).first() if change else None
        request._access_before = snapshot(old)
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        audit(request, form.instance, 'changed' if change else 'created',
              getattr(request, '_access_before', {}), snapshot(form.instance))

    def delete_model(self, request, obj):
        before = snapshot(obj)
        audit(request, obj, 'deleted', before, {})
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        raise PermissionDenied('Bulk deletion of access records is not supported.')


class AccessDeleteMixin:
    """Keep native full-page deletion and enhance it with the shared dialog."""
    def get_urls(self):
        urls = super().get_urls()
        for pattern in urls:
            if pattern.name == f'{self.opts.app_label}_{self.opts.model_name}_delete':
                pattern.callback = reactive_admin_view(pattern.callback)
        return urls

    def delete_view(self, request, object_id, extra_context=None):
        if request.headers.get('HX-Request') != 'true':
            return super().delete_view(request, object_id, extra_context)
        obj = get_object_or_404(self.model, pk=object_id)
        if not self.has_delete_permission(request, obj):
            raise PermissionDenied
        if request.method not in ('GET', 'POST'):
            from django.http import HttpResponseNotAllowed
            return HttpResponseNotAllowed(['GET', 'POST'])
        if request.method == 'POST':
            with transaction.atomic():
                self.log_deletions(request, [obj])
                self.delete_model(request, obj)
            response = HttpResponse(status=204)
            response['HX-Redirect'] = reverse(f'admin:{self.opts.app_label}_{self.opts.model_name}_changelist')
            from django.contrib import messages
            messages.success(request, f'{self.opts.verbose_name.capitalize()} deleted.')
            return response
        effect = ('Members lose roles inherited through this group. User accounts and role definitions remain.'
                  if isinstance(obj, Group) else 'This role is removed from all users and groups. Other role grants remain.')
        return render(request, 'components/access/delete.html', {'object': obj,
            'title': f'Delete {self.opts.verbose_name}', 'effect': effect, 'action_url': request.path,
            'cancel_url': reverse(f'admin:{self.opts.app_label}_{self.opts.model_name}_change', args=[obj.pk])})


@require_GET
def relationship_search(request, collection):
    if not request.user.is_active or not request.user.is_superuser:
        raise PermissionDenied
    from django.db.models import Q
    models = {'users': get_user_model(), 'groups': Group, 'roles': Role}
    if collection not in models:
        from django.http import Http404
        raise Http404
    records = models[collection].objects.all().order_by('pk')
    query = request.GET.get('q', '')[:150]
    if collection == 'users':
        records = records.filter(Q(username__icontains=query) | Q(first_name__icontains=query) |
                                 Q(last_name__icontains=query) | Q(email__icontains=query))
    else:
        records = records.filter(name__icontains=query)
    try:
        page = max(1, min(100000, int(request.GET.get('page', 1))))
    except ValueError:
        page = 1
    records = list(records[(page - 1) * 25:page * 25 + 1])
    return JsonResponse({'results': [{'id': str(r.pk), 'label': str(r),
                         'detail': r.email if collection == 'users' else ''} for r in records[:25]],
                         'more': len(records) > 25})


@require_GET
def user_access_preview(request):
    """Calculate unsaved assignments without writing or granting any access."""
    if not request.user.is_active or not request.user.is_superuser:
        raise PermissionDenied
    from django import forms
    from django.contrib.auth.models import Permission
    from django.db.models import Q
    from core.access import access_rows, permission_names

    class PreviewForm(forms.Form):
        groups = forms.ModelMultipleChoiceField(Group.objects.all(), required=False)
        roles = forms.ModelMultipleChoiceField(Role.objects.all(), required=False)
        user = forms.ModelChoiceField(get_user_model().objects.all(), required=False)
        active = forms.BooleanField(required=False)
        superuser = forms.BooleanField(required=False)

    form = PreviewForm(request.GET)
    if not form.is_valid():
        return JsonResponse({'error': 'The selected assignments could not be previewed.'}, status=400)
    data = form.cleaned_data
    groups = data['groups'].prefetch_related('profile__roles')
    roles = Role.objects.filter(Q(pk__in=data['roles']) | Q(group_profiles__group__in=groups)).distinct().prefetch_related('permissions__content_type')
    role_grants = [(role, {f'{p.content_type.app_label}.{p.codename}' for p in role.permissions.all()}) for role in roles]
    permissions = permission_names(Permission.objects.filter(
        Q(roles__in=roles) | Q(group__in=groups) | Q(user=data['user'])).distinct()) if data['user'] else permission_names(Permission.objects.filter(Q(roles__in=roles) | Q(group__in=groups)).distinct())
    inherited = [{'role': role.name, 'group': group.name} for group in groups
                 for role in (group.profile.roles.all() if hasattr(group, 'profile') else [])]
    return JsonResponse({'rows': access_rows(permissions, role_grants, active=data['active'], superuser=data['superuser']),
                         'inherited': inherited})
