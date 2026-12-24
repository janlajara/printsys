"""Shared presentation for native Django admin create/change forms."""

from django.utils.text import capfirst, slugify
from urllib.parse import urlsplit


def configure_detail_form(request, context, tabs, error_key=None):
    context['show_save_and_add_another'] = False
    context['show_save_and_continue'] = False
    context['ui_save_continues'] = not context.get('is_popup')
    context['ui_detail_tabs'] = tabs
    context['ui_force_general'] = bool(context.get('errors'))
    request.ui_detail_tabs = tabs
    request.ui_force_general = context['ui_force_general']
    request.ui_error_tab = error_key


class DetailFormMixin:
    """Keep native forms/permissions; opt into shared fields, tabs and actions."""
    change_form_template = 'components/forms/change_form.html'
    ui_fieldset_tabs = False
    ui_wide_fields = ()
    ui_summary_fields = ()
    ui_save_inline_tabs = False
    ui_general_label = 'General'
    ui_narrow_form_sections = ()
    ui_title_actions = False
    ui_action_variants = {}
    ui_form_layout = 'two-column'

    def render_change_form(self, request, context, add=False, change=False, form_url='', obj=None):
        fieldsets = list(context['adminform'])
        summary = []
        body = []
        for fieldset in fieldsets:
            if all(name in self.ui_summary_fields for name in fieldset.fields):
                summary.extend(field for line in fieldset for field in line)
            else:
                body.append(fieldset)
        sections = []
        if self.ui_fieldset_tabs:
            for fieldset in body:
                key = slugify(fieldset.name) if fieldset.name else 'general'
                sections.append({'key': key, 'label': fieldset.name or self.ui_general_label,
                                 'panel_id': f'{self.opts.model_name}-{key}-panel', 'fieldsets': [fieldset]})
        else:
            sections.append({'key': 'general', 'label': 'General',
                             'panel_id': f'{self.opts.model_name}-general-panel', 'fieldsets': body,
                             'summary': summary})
        context['ui_form_panel_keys'] = [section['key'] for section in sections]
        for inline in context.get('inline_admin_formsets', ()):
            # Inline instances are request-local. This also puts third-party
            # stacked inlines into the same accessible tab structure.
            inline.opts.tab = True
            key = slugify(inline.formset.prefix)
            sections.append({'key': key, 'label': capfirst(inline.opts.verbose_name_plural),
                             'panel_id': f'{key}-panel', 'inline': inline})
        if self.ui_save_inline_tabs:
            context['ui_form_panel_keys'] = [section['key'] for section in sections]
        else:
            context['ui_form_panel_keys'].extend(section['key'] for section in sections if section.get('inline')
                and (section['inline'].has_change_permission or section['inline'].has_add_permission)
                and section['inline'].formset.total_form_count())
        error_key = next((section['key'] for section in sections
                          if any(line.errors() for fieldset in section.get('fieldsets', ()) for line in fieldset)), None)
        if not error_key:
            error_key = next((section['key'] for section in sections if section.get('inline') and (
                section['inline'].formset.non_form_errors() or any(section['inline'].formset.errors))), None)
        for section in sections:
            section['narrow'] = bool(change and not context.get('is_popup') and section['key'] in self.ui_narrow_form_sections)
            section['sidebar_card'] = context.get('ui_sidebar_cards', {}).get(section['key'])
        context['ui_form_sections'] = sections
        context['ui_form_layout'] = self.ui_form_layout
        context['ui_wide_fields'] = self.ui_wide_fields
        context['ui_show_create_title'] = add
        configure_detail_form(request, context, sections, error_key)
        response = super().render_change_form(request, context, add, change, form_url, obj)
        rendered_context = response.context_data
        title_actions = bool(self.ui_title_actions and change and not context.get('is_popup'))
        rendered_context['ui_title_actions'] = title_actions
        request.ui_title_actions = title_actions
        rendered_context['actions_detail'] = [
            {**action, 'ui_variant': self.ui_action_variants.get(
                urlsplit(action['path']).path.rstrip('/').rsplit('/', 1)[-1], '')}
            for action in rendered_context.get('actions_detail', ())
        ]
        return response
