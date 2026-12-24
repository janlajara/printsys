import json

from unfold.admin import ModelAdmin
from unfold.mixins import (
    BaseModelAdminMixin,
)
from unfold.widgets import (
    INPUT_CLASSES, UnfoldAdminPasswordInput, UnfoldAdminSelectMultipleWidget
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
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from .models import Role
from django.contrib.auth import get_user_model
User = get_user_model()


# Customize the default AdminSite instance
app_name = settings.APP_NAME
#admin.site.site_header = f"{app_name}"
#admin.site.site_title = f"{app_name}"
admin.site.index_title = f"Welcome to {app_name}"


class BaseAdmin(ModelAdmin):

    def has_view_permission(self, request, obj=None):
        return request.user.is_active


class CustomAdminPasswordChangeForm(AdminPasswordChangeForm):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget = UnfoldAdminPasswordInput()
        self.fields["password2"].widget = UnfoldAdminPasswordInput()


class UserCreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2", "roles")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget = UnfoldAdminPasswordInput()
        self.fields["password2"].widget = UnfoldAdminPasswordInput()


class UserForm(UserChangeForm):
    password = forms.CharField(disabled=True, widget=UnfoldAdminPasswordInput)

    class Meta:
        model = User
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            change_password_url = reverse(
                'admin:auth_user_password_change',
                kwargs={"id": self.instance.pk},
            )
            self.fields["password"].help_text = modal_link(change_password_url, 'Change password', css_class='ui-button')
            self.fields['password'].widget.attrs.update({"placeholder": "******************"})


class PeopleListMixin(ReactiveAdminTableMixin):
    def changelist_view(self, request, extra_context=None):
        if request.user.is_superuser:
            request.ui_navigation_tabs = [
                {'label': 'Users', 'url': reverse('admin:core_user_changelist'), 'active': self.opts.model_name == 'user'},
                {'label': 'Roles', 'url': reverse('admin:core_role_changelist'), 'active': self.opts.model_name == 'role'},
            ]
        return super().changelist_view(request, extra_context)


@admin.register(User)
class UserAdmin(DetailFormMixin, PeopleListMixin, BaseModelAdminMixin, BaseUserAdmin):
    form = UserForm
    add_form = UserCreateForm
    change_password_form = CustomAdminPasswordChangeForm
    filter_horizontal = ('roles',)
    ui_fieldset_tabs = True
    ui_general_label = 'Account settings'
    ui_narrow_form_sections = ('account-settings', 'personal-info')
    reactive_column_widths = (22, 30, 18, 18, 12)
    ui_wide_fields = ('password', 'roles')
    ui_save_inline_tabs = True
    change_form_template = 'components/forms/change_form.html'
    add_form_template = 'components/forms/change_form.html'
    change_user_password_template = 'components/forms/password_page.html'

    class Media:
        css = {'all': ('core/reactive.css',)}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js', 'core/modal.js')

    def get_urls(self):
        urls = super().get_urls()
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
                inline.verbose_name_plural = 'Microsoft SSO'
                inline.template = 'components/forms/stacked_inline.html'
        return inlines

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        context['ui_password_modal'] = bool(obj and self.has_change_permission(request, obj))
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

    add_fieldsets = (
        (
            None,
            {
                "fields": ("username", "email", "password1", "password2", "roles"),
            },
        ),
    )

    def get_fieldsets(self, request, obj=None):
        if not obj:
            return self.add_fieldsets
        fieldsets = (
            ("Account settings", {"classes": ["tab"], "fields": ["username", "email", "password", "roles", "is_active", "is_superuser"]}),
            ("Personal info", {"classes": ["tab"], "fields": ("first_name", "last_name")}),
        )
        return fieldsets


class RoleForm(forms.ModelForm):
    class Meta:
        model = Role
        fields = ['name', 'description', 'permissions']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['permissions'].widget.attrs['size'] = 100


@admin.register(Role)
class RoleAdmin(PeopleListMixin, BaseAdmin):
    form = RoleForm
    reactive_column_widths = (35, 65)

    class Media:
        css = {'all': ('core/reactive.css',)}
        js = ('core/reactive.js', 'core/admin_table.js', 'core/tabs.js')
    list_display = ['name', 'description']
    filter_horizontal = ('permissions',)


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
