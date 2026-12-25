from django import forms
from django.test import SimpleTestCase
from unfold.widgets import UnfoldAdminSelectWidget
from core.form_widgets import style_widget
from timekeeping.forms import StyledForm


class DropdownConventionTests(SimpleTestCase):
    def test_timekeeping_preserves_standard_widget_and_bound_choice_validation(self):
        class ExampleForm(StyledForm):
            event = forms.ChoiceField(choices=[('in','IN'),('out','OUT')], widget=UnfoldAdminSelectWidget(
                attrs={'class':'appearance-none existing-widget', 'aria-describedby':'event-help'}))
        form=ExampleForm({'event':'out'})
        self.assertTrue(form.is_valid())
        self.assertIsInstance(form.fields['event'].widget,UnfoldAdminSelectWidget)
        self.assertIn('appearance-none',form.fields['event'].widget.attrs['class'].split())
        self.assertIn('existing-widget',form.fields['event'].widget.attrs['class'].split())
        self.assertIn('ui-input',form.fields['event'].widget.attrs['class'].split())
        self.assertIn('aria-describedby="event-help"',str(form['event']))
        self.assertIn('value="out" selected',str(form['event']))
        self.assertFalse(ExampleForm({'event':'unknown'}).is_valid())

    def test_styling_retains_listbox_and_autocomplete_contracts(self):
        for widget in [forms.SelectMultiple(choices=[('a','A')]),
                       forms.Select(attrs={'class':'admin-autocomplete select2-hidden-accessible','data-ajax--url':'/lookup/'})]:
            original_type=type(widget)
            original_attrs=dict(widget.attrs)
            style_widget(widget)
            self.assertIs(type(widget),original_type)
            for key,value in original_attrs.items():
                if key=='class':
                    self.assertTrue(set(value.split()).issubset(widget.attrs['class'].split()))
                else:
                    self.assertEqual(widget.attrs[key],value)
        self.assertTrue(forms.SelectMultiple.allow_multiple_selected)
