from datetime import timedelta

from django import forms
from django.utils import timezone

from inventory.models import ItemCategory, StockMovementPurpose


class InventorySettingsForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            style = 'ui-checkbox' if isinstance(field.widget, forms.CheckboxInput) else 'ui-input'
            field.widget.attrs['class'] = (field.widget.attrs.get('class', '') + ' ' + style).strip()
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs['rows'] = 3


class ItemCategorySettingsForm(InventorySettingsForm):
    class Meta:
        model = ItemCategory
        fields = ('name', 'description', 'attributes')
        help_texts = {'attributes': 'Comma-separated attribute names, for example Brand, Size.'}


class StockPurposeSettingsForm(InventorySettingsForm):
    class Meta:
        model = StockMovementPurpose
        fields = ('name', 'description', 'is_active')
        labels = {'is_active': 'Active'}


class DashboardFilterForm(forms.Form):
    mode = forms.ChoiceField(choices=[('dashboard', 'Dashboard'), ('export', 'Export')], required=False,
                             widget=forms.HiddenInput(attrs={'x-bind:value': 'requestedMode'}))
    export_page = forms.IntegerField(min_value=1, required=False)
    start_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date", "class": "ui-input"}))
    end_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date", "class": "ui-input"}))
    category = forms.ModelChoiceField(
        queryset=ItemCategory.objects.order_by("name"), required=False,
        empty_label="All categories", widget=forms.Select(attrs={"class": "ui-input"}),
    )
    summary_page = forms.IntegerField(min_value=1, required=False)
    history_page = forms.IntegerField(min_value=1, required=False)
    summary_size = forms.TypedChoiceField(
        choices=[(size, size) for size in (6, 10, 25, 50, 100)], coerce=int,
        required=False, empty_value=6, widget=forms.HiddenInput(attrs={"x-bind:value": "summarySize"}),
    )
    history_size = forms.TypedChoiceField(
        choices=[(size, size) for size in (8, 10, 25, 50, 100)], coerce=int,
        required=False, empty_value=8, widget=forms.HiddenInput(attrs={"x-bind:value": "historySize"}),
    )
    report = forms.ChoiceField(
        choices=[("history", "Movement history"), ("summary", "Stock summary")],
        required=False, widget=forms.HiddenInput(attrs={"x-bind:value": "activeReport"}),
    )

    def __init__(self, data=None, **kwargs):
        today = timezone.localdate()
        data = data.copy() if data is not None else {}
        data.setdefault("start_date", (today - timedelta(days=29)).isoformat())
        data.setdefault("end_date", today.isoformat())
        data.setdefault("report", "history")
        data.setdefault('mode', 'dashboard')
        data.setdefault("summary_size", 6)
        data.setdefault("history_size", 8)
        super().__init__(data=data, **kwargs)
        self.fields["start_date"].widget.attrs.update({"x-model": "start", "x-ref": "start"})
        self.fields["end_date"].widget.attrs.update({"x-model": "end", "x-ref": "end"})

    def clean(self):
        data = super().clean()
        start, end = data.get("start_date"), data.get("end_date")
        if start and end:
            if start > end:
                raise forms.ValidationError("End date must be on or after start date.")
            if (end - start).days >= 366:
                raise forms.ValidationError("Choose a date range of 366 days or less.")
        return data
