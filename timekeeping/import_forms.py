from django import forms
from django.core.exceptions import ValidationError
from .forms import StyledForm
from .models import ImportProfile
from .parsing import DEFAULT_SETTINGS, DELIMITERS, ENCODINGS, QUOTE_CHARACTERS, validate_settings


class ImportProfileForm(StyledForm):
    name = forms.CharField(max_length=100)
    source = forms.SlugField(max_length=100, label='Source', help_text='Stable device key; replacement devices use a new key.')
    delimiter = forms.ChoiceField(choices=[(k,k.title()) for k in DELIMITERS])
    encoding = forms.ChoiceField(choices=[(k,k) for k in ENCODINGS])
    quote_character = forms.ChoiceField(choices=[('double','Double quote'),('single','Single quote'),('none','No quoting')])
    header_rows = forms.IntegerField(min_value=0,max_value=100)
    identifier_column = forms.IntegerField(min_value=1,max_value=100,label='Employee identifier column')
    timestamp_mode = forms.ChoiceField(choices=[('combined','Combined date and time'),('split','Separate date and time columns')])
    timestamp_column = forms.IntegerField(min_value=1,max_value=100,required=False)
    date_column = forms.IntegerField(min_value=1,max_value=100,required=False)
    time_column = forms.IntegerField(min_value=1,max_value=100,required=False)
    timestamp_pattern = forms.CharField(max_length=100)
    date_pattern = forms.CharField(max_length=100)
    time_pattern = forms.CharField(max_length=100)
    timezone = forms.CharField(max_length=64)
    direction_mode = forms.ChoiceField(choices=[('undirected','Timestamp only (infer during review)'),('column','Device supplies IN / OUT')])
    direction_column = forms.IntegerField(min_value=1,max_value=100,required=False)
    in_values = forms.CharField(max_length=200)
    out_values = forms.CharField(max_length=200)
    event_id_column = forms.IntegerField(min_value=1,max_value=100,required=False,label='Unique device event ID column (optional)',help_text='Use only if each physical swipe has its own stable device event ID.')
    edit_token = forms.IntegerField(min_value=0,initial=0,widget=forms.HiddenInput)
    test_file = forms.FileField(required=False,label='Sample file')

    def clean(self):
        data=super().clean()
        if not self.errors:
            try:
                data['settings']=validate_settings(data)
            except ValidationError as exc:
                self.add_error(None,exc)
        return data


class UploadForm(StyledForm):
    profile = forms.ModelChoiceField(queryset=ImportProfile.objects.order_by('name'),label='Format')
    file = forms.FileField(label='Attendance log file')
    start = forms.DateField(widget=forms.DateInput(attrs={'type':'date'}),label='Start work date')
    end = forms.DateField(widget=forms.DateInput(attrs={'type':'date'}),label='End work date')

    def clean(self):
        data=super().clean()
        if data.get('start') and data.get('end') and data['end']<data['start']:
            self.add_error('end','End date must be on or after start date.')
        if data.get('start') and data.get('end') and (data['end']-data['start']).days>366:
            self.add_error('end','Select at most 367 work dates per import.')
        return data
