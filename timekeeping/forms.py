from django import forms
from core.form_widgets import style_widget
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
            style_widget(f.widget)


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


class DayGroupEditorForm(StyledForm):
    name = forms.CharField(max_length=100)
    days = forms.MultipleChoiceField(label='Days', choices=list(enumerate(('Mon','Tue','Wed','Thu','Fri','Sat','Sun'))), widget=forms.CheckboxSelectMultiple)
    rest = forms.BooleanField(label='Rest days', required=False)


class PeriodEditorForm(StyledForm):
    kind = forms.ChoiceField(label='Status', choices=[('work','Worked'),('paid','Paid break'),('unpaid','Unpaid break')])
    start = forms.TimeField(widget=forms.TimeInput(attrs={'type':'time','step':'1'}))
    start_next = forms.BooleanField(label='Start on next day', required=False)
    end = forms.TimeField(widget=forms.TimeInput(attrs={'type':'time','step':'1'}))
    end_next = forms.BooleanField(label='End on next day', required=False)


class AdjustmentEditorForm(StyledForm):
    operation = forms.ChoiceField(label='Punch', choices=[('first_in','Shift start IN'),('final_out','Final OUT'),('in','Any IN'),('out','Any OUT')])
    anchor = forms.ChoiceField(label='Times relative to', choices=[('midnight','Local midnight'),('shift_end','Shift end')])
    start = forms.TimeField(label='Window start', widget=forms.TimeInput(attrs={'type':'time','step':'1'}))
    start_next = forms.BooleanField(label='Window start +1 day', required=False)
    end = forms.TimeField(label='Window end (inclusive)', widget=forms.TimeInput(attrs={'type':'time','step':'1'}))
    end_next = forms.BooleanField(label='Window end +1 day', required=False)
    target = forms.TimeField(label='Target time or offset', widget=forms.TimeInput(attrs={'type':'time','step':'1'}))
    target_next = forms.BooleanField(label='Target +1 day', required=False)
