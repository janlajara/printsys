"""Curated access forms and the reusable relationship widget."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.urls import reverse
from core.access import AREAS, LEVELS, permission_names, level_from_permissions, role_permissions
from core.models import Role, GroupProfile


class RelationshipPicker(forms.SelectMultiple):
    template_name = 'components/forms/relationship_picker.html'

    def __init__(self, collection, mode='chips', attrs=None):
        super().__init__(attrs)
        self.collection, self.mode = collection, mode

    def get_context(self, name, value, attrs):
        choices = self.choices
        # Render a bounded initial choice set; remote search supplies the rest.
        # The no-JS link explicitly opts into the full native selector.
        queryset = getattr(choices, 'queryset', None)
        limited = bool(queryset is not None and not getattr(self, 'full_choices', False) and queryset.count() > 50)
        if limited:
            selected = set()
            for pk in value or []:
                try:
                    selected.add(str(queryset.model._meta.pk.to_python(pk)))
                except (ValidationError, ValueError, TypeError):
                    # Invalid submitted IDs belong to the form's errors, not a
                    # widget-rendering exception on the validation response.
                    continue
            initial = list(queryset.filter(pk__in=selected))
            seen = {str(record.pk) for record in initial}
            initial.extend(record for record in queryset[:25] if str(record.pk) not in seen)
            self.choices = [(record.pk, str(record)) for record in initial]
        try:
            context = super().get_context(name, value, attrs)
        finally:
            self.choices = choices
        context['widget']['limited'] = limited
        context['widget'].update(mode=self.mode, collection=self.collection, field_trigger=self.mode == 'chips',
            search_url=reverse('admin:core_relationship_search', args=[self.collection]))
        return context

    class Media:
        css = {'all': ('core/access.css',)}
        js = ('core/relationship_picker.js',)


def configure_relationship_pickers(form, *, full_choices=False):
    """Configure the final form, keeping assignment widgets free of admin add links."""
    for field in form.base_fields.values():
        widget = field.widget
        while hasattr(widget, 'widget'):
            widget = widget.widget
        if isinstance(widget, RelationshipPicker):
            widget.full_choices = full_choices
            field.widget = widget
    return form


class RoleForm(forms.ModelForm):
    class Meta:
        model = Role
        fields = ['name', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        permissions = permission_names(self.instance.permissions.all()) if self.instance.pk else set()
        for area in AREAS:
            name = 'access_' + area.key
            self.fields[name].initial = level_from_permissions(permissions, area)
            widget = self.fields[name].widget
            widget.attrs['class'] = (widget.attrs.get('class', '') + ' ui-input').strip()

    def clean(self):
        data = super().clean()
        if any(data.get('access_' + key, 0) for key in ('stock_actions', 'stock_history')) and not data.get('access_items'):
            self.add_error('access_items', 'Stock actions and Stock History require Items read.')
        if self.is_bound and 'permissions' in self.data:
            raise ValidationError('Use the permission matrix to assign access.')
        return data

    def _save_m2m(self):
        super()._save_m2m()
        self.instance.permissions.set(role_permissions({a.key: self.cleaned_data['access_' + a.key] for a in AREAS}))


for area in AREAS:
    RoleForm.base_fields['access_' + area.key] = RoleForm.declared_fields['access_' + area.key] = forms.TypedChoiceField(
        label=area.label, choices=LEVELS if area.write else LEVELS[:2], coerce=int, initial=0)


class GroupForm(forms.ModelForm):
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}))
    members = forms.ModelMultipleChoiceField(queryset=get_user_model().objects.all(), required=False,
                                            widget=RelationshipPicker('users'))
    roles = forms.ModelMultipleChoiceField(queryset=Role.objects.all(), required=False, label='Assigned roles',
                                          widget=RelationshipPicker('roles'))

    class Meta:
        model = Group
        fields = ['name', 'description', 'members', 'roles']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            profile = GroupProfile.objects.filter(group=self.instance).first()
            if 'description' in self.fields:
                self.fields['description'].initial = profile.description if profile else ''
            if 'members' in self.fields:
                self.fields['members'].initial = self.instance.user_set.all()
            if 'roles' in self.fields:
                self.fields['roles'].initial = profile.roles.all() if profile else []

    def _save_m2m(self):
        super()._save_m2m()
        profile, _ = GroupProfile.objects.get_or_create(group=self.instance)
        profile.description = self.cleaned_data.get('description', profile.description)
        profile.save()
        if 'members' in self.fields and 'members' in self.cleaned_data:
            self.instance.user_set.set(self.cleaned_data['members'])
        if 'roles' in self.fields and 'roles' in self.cleaned_data:
            profile.roles.set(self.cleaned_data['roles'])
