"""One access-management screen backed by the existing authorized admin lists."""
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_GET

from core.access import allowed
from core.models import Role
from core.ui import reactive_admin_view


def access_breadcrumbs(kind, *, record_page=False, add=False):
    parts = [
        {'title': 'Admin'},
        {'title': 'Access Management', 'link': reverse('access-management')},
        {'title': kind.title()},
    ]
    if record_page:
        parts[-1]['link'] = reverse('access-management-tab', args=[kind])
    if add:
        parts.append({'title': 'Add ' + {'users': 'user', 'groups': 'group', 'roles': 'role'}[kind]})
    return parts


def access_management_active(request):
    return request.path.startswith(('/admin/access-management/', '/admin/core/user/',
                                    '/admin/auth/group/', '/admin/core/role/'))


class AccessManagementAdminMixin:
    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        from core.access import MODEL_AREAS
        kind = MODEL_AREAS[self.opts.label_lower]
        context['ui_breadcrumbs'] = access_breadcrumbs(kind, record_page=True, add=add)
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_actions(self, request):
        if getattr(request, 'ui_access_management', False):
            return {}
        return super().get_actions(request)

    def changelist_view(self, request, extra_context=None):
        if not getattr(request, 'ui_access_management', False):
            from core.access import MODEL_AREAS
            kind = MODEL_AREAS[self.model._meta.label_lower]
            if not allowed(request.user, kind):
                raise PermissionDenied
            url = reverse('access-management-tab', args=[kind])
            if request.GET:
                url += '?' + request.GET.urlencode()
            return redirect(url)
        return super().changelist_view(request, extra_context=extra_context)


@reactive_admin_view
@require_GET
def access_management(request, kind=None):
    models = {'users': get_user_model(), 'groups': Group, 'roles': Role}
    visible = [key for key in models if allowed(request.user, key)]
    if not visible:
        raise PermissionDenied
    if kind is None:
        return redirect('access-management-tab', kind=visible[0])
    if kind not in models:
        raise Http404
    if kind not in visible:
        raise PermissionDenied
    model_admin = admin.site._registry[models[kind]]
    request.ui_access_management = True
    response = model_admin.changelist_view(request, extra_context={
        'title': 'Access Management',
        'ui_breadcrumbs': access_breadcrumbs(kind),
        'access_tabs': [{'label': key.title(), 'url': reverse('access-management-tab', args=[key]),
                         'active': key == kind} for key in visible],
        'access_label': kind.title(),
        'access_add_url': reverse(f'admin:{models[kind]._meta.app_label}_{models[kind]._meta.model_name}_add'),
    })
    if hasattr(response, 'context_data') and not (
            request.headers.get('HX-Request') == 'true' and
            request.headers.get('HX-History-Restore-Request') != 'true'):
        response.template_name = 'components/access/management_list.html'
    if hasattr(response, 'context_data') and 'reactive_table' in response.context_data:
        response.context_data['reactive_table']['embedded'] = True
    return response
