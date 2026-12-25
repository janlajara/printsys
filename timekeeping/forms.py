from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Q
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .models import Shift, BiometricIdentity
from .configuration import validate_groups

User = get_user_model()


class StyledForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs['class'] = 'ui-checkbox' if isinstance(f.widget, forms.CheckboxInput) else 'ui-input'


class ShiftForm(StyledForm):
    name = forms.CharField(max_length=100)
    effective_from = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    grace_minutes = forms.IntegerField(min_value=0, initial=0, label='Grace period (minutes)')
    timezone = forms.CharField(initial='Asia/Manila')
    configuration = forms.JSONField(widget=forms.HiddenInput)
    edit_token = forms.IntegerField(widget=forms.HiddenInput, initial=0)

    def clean(self):
        data = super().clean()
        if data.get("grace_minutes") is not None:
            data["grace_seconds"] = data["grace_minutes"] * 60
        return data

    def clean_configuration(self):
        try:
            return validate_groups(self.cleaned_data['configuration'])
        except (TypeError, KeyError, AttributeError):
            raise ValidationError('Invalid schedule configuration.')

    def clean_timezone(self):
        value = self.cleaned_data['timezone']
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValidationError('Select a valid timezone, such as Asia/Manila.')
        return value


class EmployeeForm(StyledForm):
    user = forms.ModelChoiceField(queryset=User.objects.all(), label='Existing user')
    source = forms.SlugField(max_length=100, help_text='Stable device key; use a new key when replacing a device.')
    identifier = forms.CharField(max_length=100, label='Biometric identifier')
    shift = forms.ModelChoiceField(queryset=Shift.objects.filter(archived=False))
    effective = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}), label='Effective from')
    active = forms.BooleanField(required=False, initial=True, label='Is active')
    end = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}), label='Effective until (if inactive)')
    edit_token = forms.IntegerField(widget=forms.HiddenInput, initial=0)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.employee = user
        if user:
            self.fields['user'].queryset = User.objects.filter(pk=user.pk)
            self.fields['user'].disabled = True
            ids = user.shift_assignments.values_list('shift_id', flat=True)
            self.fields['shift'].queryset = Shift.objects.filter(Q(archived=False) | Q(pk__in=ids))
        else:
            self.fields['user'].queryset = User.objects.filter(timekeeping_start__isnull=True)

    def clean(self):
        data = super().clean()
        if not data.get('active') and not data.get('end'):
            self.add_error('end', 'An end date is required when participation is inactive.')
        if data.get('end') and data.get('effective') and data['end'] < data['effective']:
            self.add_error('end', 'End date must be on or after the effective date.')
        if data.get('source') and data.get('identifier') and data.get('user'):
            match = BiometricIdentity.objects.filter(source=data['source'], identifier=data['identifier']).exclude(user=data['user'])
            if match.exists():
                self.add_error('identifier', 'This identifier already belongs to another user on this device.')
        return data
