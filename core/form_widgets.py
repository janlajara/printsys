"""Apply the app input styles without replacing native or Unfold widgets.

Single selects inherit the shared dropdown/chevron rules in core/admin.css.
Autocomplete and relationship widgets retain their own rendering and behavior.
"""
from django import forms


def style_widget(widget):
    style = 'ui-checkbox' if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)) else 'ui-input'
    classes = widget.attrs.get('class', '').split()
    widget.attrs['class'] = ' '.join(dict.fromkeys([*classes, style]))
    return widget
