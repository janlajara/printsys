import json

from unfold.admin import ModelAdmin
from unfold.mixins import (
    BaseModelAdminMixin,
)
from unfold.widgets import (
    INPUT_CLASSES, UnfoldAdminPasswordInput
)
from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm, AdminPasswordChangeForm
from django.forms.widgets import Input
from core.admin_forms import DetailFormMixin
from core.admin_tables import ReactiveAdminTableMixin
from core.ui import modal_link, reactive_admin_view
from django.http import HttpResponse
from django.urls import reverse, path
from django.utils.cache import patch_vary_headers
from core.access_management import AccessManagementAdminMixin
from .models import Role, GroupProfile
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from core.access import AREAS, LEVELS, allowed, protected_account, effective_access, role_access_rows, permission_names, level_from_permissions
from core.access_forms import RoleForm, GroupForm, RelationshipPicker, configure_relationship_pickers
from core.access_admin import AreaAdminMixin, AccessAuditMixin, AccessDeleteMixin, labels, relationship_search, user_access_preview
from django.contrib.auth import get_user_model
User = get_user_model()


# Customize the default AdminSite instance
app_name = settings.APP_NAME
#admin.site.site_header = f"{app_name}"
#admin.site.site_title = f"{app_name}"
admin.site.index_title = f"Welcome to {app_name}"


class BaseAdmin(AreaAdminMixin, ModelAdmin):
    pass


class CustomAdminPasswordChangeForm(AdminPasswordChangeForm):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget = UnfoldAdminPasswordInput()
        self.fields["password2"].widget = UnfoldAdminPasswordInput()
        if 'roles' in self.fields:
            self.fields['roles'].label = 'Direct roles'


class UserCreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2", "roles", "groups")
        widgets = {"roles": RelationshipPicker("roles"), "groups": RelationshipPicker("groups")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget = UnfoldAdminPasswordInput()
        self.fields["password2"].widget = UnfoldAdminPasswordInput()
        if 'roles' in self.fields:
            self.fields['roles'].label = 'Direct roles'


class UserForm(UserChangeForm):
    password = forms.CharField(disabled=True, required=False, widget=UnfoldAdminPasswordInput)

    class Meta:
        model = User
        fields = "__all__"
        widgets = {"roles": RelationshipPicker("roles"), "groups": RelationshipPicker("groups")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'roles' in self.fields:
            self.fields['roles'].label = 'Direct roles'

        if self.instance.pk:
            self.initial['password'] = ''
            change_password_url = reverse(
                'admin:auth_user_password_change',
                kwargs={"id": self.instance.pk},
            )
            self.fields["password"].help_text = modal_link(change_password_url, 'Change password', css_class='ui-button')
            self.fields['password'].widget.attrs.update({"placeholder": "******************"})


    def clean_password(self):
        return self.instance.password


@admin.register(User)
class UserAdmin(AccessManagementAdminMixin, AccessAuditMixin, AreaAdminMixin, DetailFormMixin, ReactiveAdminTableMixin, BaseModelAdminMixin, BaseUserAdmin):
    form = UserForm
    add_form = UserCreateForm
    change_password_form = CustomAdminPasswordChangeForm
    filter_horizontal = ()
    list_filter = ()
    ui_fieldset_tabs = True
    ui_general_label = 'Account settings'
    ui_narrow_form_sections = ('account-settings',)
    reactive_column_widths = (22, 25, 20, 23, 10)
    list_display = ('__str__', 'email', 'groups_display', 'roles_display', 'is_active')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    actions = None
    ui_wide_fields = ('password', 'roles')
    ui_save_inline_tabs = True
    change_form_template = 'components/forms/change_form.html'
    add_form_template = 'components/forms/change_form.html'
    change_user_password_template = 'components/forms/password_page.html'

    class Media:
        css = {'all': ('core/reactive.css', 'core/access.css')}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js', 'core/modal.js', 'core/relationship_picker.js', 'core/user_access.js')

    def get_urls(self):
        urls = [path('access-preview/', reactive_admin_view(user_access_preview), name='core_user_access_preview'), path('relationships/<str:collection>/', reactive_admin_view(relationship_search), name='core_relationship_search')] + super().get_urls()
        for pattern in urls:
            if pattern.name == 'auth_user_password_change':
                pattern.callback = reactive_admin_view(pattern.callback)
        return urls

    def get_inline_instances(self, request, obj=None):
        if obj is None:
            return []
        inlines = super().get_inline_instances(request, obj)
        for inline in inlines:
            if inline.model._meta.app_label == 'django_microsoft_sso':
                if not request.user.is_superuser:
                    inline.has_add_permission = lambda request, obj=None: False
                    inline.has_change_permission = lambda request, obj=None: False
                    inline.has_delete_permission = lambda request, obj=None: False
                    inline.has_view_permission = lambda request, obj=None: allowed(request.user, 'users')
                    inline.readonly_fields = tuple(f.name for f in inline.model._meta.fields)
                    inline.extra = 0
                inline.verbose_name_plural = 'Microsoft SSO'
                inline.template = 'components/forms/stacked_inline.html'
        return inlines

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context['ui_password_modal'] = bool(obj and self.has_change_permission(request, obj))
        context['ui_user_access'] = True
        saved_user = User.objects.get(pk=obj.pk) if obj and obj.pk else None
        context['ui_access_rows'] = effective_access(saved_user) if saved_user else []
        context['ui_inherited_roles'] = [{'role': role, 'group': group.name}
            for group in saved_user.groups.select_related('profile').prefetch_related('profile__roles')
            for role in (group.profile.roles.all() if hasattr(group, 'profile') else [])] if saved_user else []
        context['ui_access_saved'] = saved_user

        return super().render_change_form(request, context, add, change, form_url, obj)

    def user_change_password(self, request, id, form_url=''):
        response = super().user_change_password(request, id, form_url)
        context = getattr(response, 'context_data', None)
        cancel_url = reverse(f'{self.admin_site.name}:{self.opts.app_label}_{self.opts.model_name}_change', args=[id])
        if context is not None:
            context.update(action_url=request.get_full_path(), cancel_url=cancel_url,
                           partial=request.headers.get('HX-Request') == 'true')
        if request.headers.get('HX-Request') == 'true':
            if response.status_code == 302:
                result = HttpResponse(status=204)
                if response['Location'] == cancel_url:
                    result['HX-Trigger'] = json.dumps({'ui-modal-saved': {'modalId': 'ui-modal'}})
                else:
                    result['HX-Redirect'] = response['Location']
                return result
            response.template_name = 'components/forms/password_editor.html'
            if request.method == 'POST':
                response.status_code = 422
        patch_vary_headers(response, ('HX-Request', 'Cookie'))
        return response

    def has_change_permission(self, request, obj=None):
        return allowed(request.user, 'users', True) and (
            request.user.is_superuser or obj is None or not protected_account(obj))

    def has_delete_permission(self, request, obj=None):
        if not super().has_delete_permission(request, obj):
            return False
        if obj and (obj.pk == request.user.pk or (obj.is_superuser and obj.is_active and
                User.objects.filter(is_superuser=True, is_active=True).count() <= 1)):
            return False
        return True

    def groups_display(self, obj):
        return labels(obj.groups.all())
    groups_display.short_description = 'Groups'

    def roles_display(self, obj):
        return labels(obj.roles.all())
    roles_display.short_description = 'Direct roles'

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            fields.extend(['roles', 'groups'])
        return fields

    def get_fieldsets(self, request, obj=None):
        account = ['username', 'email']
        if obj is None:
            account += ['password1', 'password2']
        elif self.has_change_permission(request, obj):
            account += ['password']
        if obj:
            account += ['is_active']
            if request.user.is_superuser:
                account += ['is_superuser']
        return [
            ('Account settings', {'fields': ['first_name', 'last_name'] + account}),
            ('Access', {'fields': ['groups', 'roles']}),
        ]

    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        class GuardedForm(base):
            def clean(form):
                data = super().clean()
                if obj and obj.is_superuser:
                    # Serialize concurrent attempts to remove administrator access.
                    active = list(User.objects.select_for_update().filter(is_active=True, is_superuser=True).values_list('pk', flat=True))
                    losing = not data.get('is_active', obj.is_active) or not data.get('is_superuser', obj.is_superuser)
                    if losing and (obj.pk == request.user.pk or active == [obj.pk]):
                        raise ValidationError('You cannot remove your own superuser access or the last active superuser.')
                return data
        return configure_relationship_pickers(GuardedForm, full_choices=request.GET.get('picker_full') == '1')

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        if request.method == 'POST' and not request.user.is_superuser:
            if any(key in request.POST for key in ('roles', 'groups', 'user_permissions', 'is_superuser', 'is_staff')):
                raise PermissionDenied('Only superusers may change access assignments.')
        return super().changeform_view(request, object_id, form_url, extra_context)

    def delete_model(self, request, obj):
        list(User.objects.select_for_update().filter(is_active=True, is_superuser=True))
        if not self.has_delete_permission(request, obj):
            raise PermissionDenied
        super().delete_model(request, obj)


@admin.register(Role)
class RoleAdmin(AccessManagementAdminMixin, AccessDeleteMixin, AccessAuditMixin, DetailFormMixin, ReactiveAdminTableMixin, BaseAdmin):
    form = RoleForm
    list_display = ('name', 'description')
    search_fields = ('name', 'description')
    reactive_column_widths = (35, 65)
    change_form_template = 'components/access/role_form.html'

    class Media:
        css = {'all': ('core/reactive.css', 'core/access.css')}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js', 'core/modal.js')

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return self.has_add_permission(request)

    def get_fieldsets(self, request, obj=None):
        result = [(None, {'fields': ('name', 'description')})]
        if self.has_change_permission(request, obj):
            result.append(('Permissions', {'fields': tuple('access_' + a.key for a in AREAS)}))
        return result

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        form = context['adminform'].form
        if self.has_change_permission(request, obj):
            context['ui_permission_fields'] = [(area, form['access_' + area.key]) for area in AREAS]
        else:
            permissions = permission_names(obj.permissions.all()) if obj else set()
            context['ui_permission_rows'] = [{'label': area.label, 'level': dict(LEVELS)[level_from_permissions(permissions, area)]} for area in AREAS]
        return super().render_change_form(request, context, add, change, form_url, obj)


admin.site.unregister(Group)
@admin.register(Group)
class GroupAdmin(AccessManagementAdminMixin, AccessDeleteMixin, AccessAuditMixin, DetailFormMixin, ReactiveAdminTableMixin, BaseAdmin):
    form = GroupForm
    change_form_template = 'components/access/group_form.html'
    list_display = ('name', 'description_display', 'member_count', 'roles_display')
    search_fields = ('name', 'profile__description')
    reactive_column_widths = (25, 35, 15, 25)

    class Media:
        css = {'all': ('core/reactive.css', 'core/access.css')}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js', 'core/modal.js', 'core/relationship_picker.js', 'core/user_access.js')

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        profile = GroupProfile.objects.filter(group=obj).first() if obj and obj.pk else None
        context['ui_access_rows'] = role_access_rows(profile.roles.all()) if profile else []
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if not request.user.is_superuser:
            for name in ('members', 'roles'):
                form.base_fields.pop(name, None)
        return configure_relationship_pickers(form, full_choices=request.GET.get('picker_full') == '1')

    def description_display(self, obj):
        return getattr(getattr(obj, 'profile', None), 'description', '')
    description_display.short_description = 'Description'

    def member_count(self, obj):
        return obj.user_set.count()
    member_count.short_description = 'Members'

    def members_display(self, obj):
        return labels(obj.user_set.all())
    members_display.short_description = 'Members'

    def roles_display(self, obj):
        return labels(obj.profile.roles.all()) if hasattr(obj, 'profile') else '—'
    roles_display.short_description = 'Assigned roles'

    def get_readonly_fields(self, request, obj=None):
        return ('description_display', 'members_display', 'roles_display')

    def get_fieldsets(self, request, obj=None):
        writable = self.has_change_permission(request, obj)
        return [
            ('General', {'fields': ['name', 'description' if writable else 'description_display']}),
            ('Members', {'fields': ['members' if request.user.is_superuser else 'members_display']}),
            ('Assigned roles', {'fields': ['roles' if request.user.is_superuser else 'roles_display']}),
        ]

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        if request.method == 'POST' and not request.user.is_superuser and any(
                key in request.POST for key in ('roles', 'members', 'permissions')):
            raise PermissionDenied('Only superusers may change memberships or roles.')
        return super().changeform_view(request, object_id, form_url, extra_context)


class KeyValueFieldWidget(Input):
    input_type = "text"
    template_name = "forms/widgets/key_value_pair.html"

    def __init__(self, default_keys=[], attrs: dict | None = None) -> None:
        super().__init__(
            attrs={
                **(attrs or {}),
                "class": " ".join(
                    [*INPUT_CLASSES, attrs.get("class", "") if attrs else ""]
                ),
            }
        )
        self.default_keys = default_keys

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        import json
        parsed_value = json.loads(value) if isinstance(value, str) and value else value
        parsed_value = parsed_value if isinstance(parsed_value, dict) else {}
        final_value = {key: parsed_value.get(key, "") or "" for key in self.default_keys}
        context['widget_items'] = final_value.items()
        context['widget_id'] = context['widget']['attrs'].pop('id', 'id_' + name)
        return context
    
    def value_from_datadict(self, data, files, name):
        final_value = {}
        for key, value in data.items():
            if key.startswith(f"kvfield-{name}_"):
                final_value[key.replace(f"kvfield-{name}_", "")] = value
        import json
        return json.dumps(final_value) if final_value else super().value_from_datadict(data, files, name)
