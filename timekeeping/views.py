import json
from functools import wraps
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_GET, require_http_methods
from core.ui import reactive_admin_view, modal_link, paginated_table
from .models import Shift, ConfigurationChange
from .forms import ShiftForm, EmployeeForm, DayGroupEditorForm, PeriodEditorForm, AdjustmentEditorForm
from .configuration import snapshot, save_shift, audit
from .participation import save_employee
from .history import participation_history, shift_history


def configuration_access(view):
    @reactive_admin_view
    @wraps(view)
    def protected(request, *args, **kwargs):
        # Configuration remains restricted until the separate access project lands.
        if not request.user.is_active or not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return protected


def context(request, title, **extra):
    return {**admin.site.each_context(request), 'title': title,
            'ui_breadcrumbs': [{'title': 'Timekeeping'}, {'title': 'Settings'}], **extra}


def url(name, **kw):
    return reverse('timekeeping:'+name, kwargs=kw)


def table_for(request, kind):
    request.GET = request.GET.copy()
    request.GET['section'] = kind
    if kind == 'employees':
        users = get_user_model().objects.filter(timekeeping_start__isnull=False)
        if request.GET.get('inactive') != '1':
            users = users.filter(timekeeping_enabled=True)
        columns = [{'label': 'Employee', 'key': 'name', 'order_by': Lower('username'), 'width': '35%'},
                   {'label': 'Biometric IDs'}, {'label': 'Default shift'}, {'label': 'Timekeeping'}]
        def row(user):
            assignment = user.shift_assignments.select_related('shift').filter(start__lte=timezone.localdate()).order_by('-start').first()
            return [modal_link(url('employee-edit', pk=user.pk), str(user)),
                    ', '.join(f'{x.source}: {x.identifier}' for x in user.biometric_identities.all()) or '—',
                    str(assignment.shift) if assignment and (not assignment.end or assignment.end >= timezone.localdate()) else '—',
                    'Active' if user.timekeeping_enabled else 'Inactive']
        qs, formatter = users, row
    else:
        qs = Shift.objects.all()
        if request.GET.get('archived') != '1':
            qs = qs.filter(archived=False)
        columns = [{'label': 'Shift', 'key': 'name', 'order_by': Lower('name'), 'width': '28%'},
                   {'label': 'Weekly hours', 'numeric': True}, {'label': 'Effective from'}, {'label': 'Status'}]
        def formatter(shift):
            total = sum(len(g.weekdays) * sum(p.end_seconds-p.start_seconds for p in g.periods.all() if p.kind != 'unpaid') for g in shift.schedules.all())
            return [format_html('<a class="ui-table-link" href="{}">{}</a>', url('shift-edit', pk=shift.pk), shift.name),
                    f'{total / 3600:g}', shift.effective_from.strftime('%d %b %Y'), 'Archived' if shift.archived else 'Active']
    table = paginated_table(request, qs, columns, formatter, table_id='timekeeping-'+kind,
                            label=kind.title(), prefix=kind, page_url=url('settings'),
                            fragment_url=url('table', kind=kind), default_sort='name')
    # paginated_table owns query parameters; section is kept explicitly for fallback navigation.
    table['refresh_url'] = url('table', kind=kind)+'?'+request.GET.urlencode()
    table['embedded'] = True
    return table


@configuration_access
@require_GET
def settings_page(request):
    section = 'schedules' if request.GET.get('section') == 'schedules' else 'employees'
    tabs = [{'label': 'Employees', 'url': url('settings'), 'active': section=='employees'},
            {'label': 'Shift schedules', 'url': url('settings')+'?section=schedules', 'active': section=='schedules'}]
    return render(request, 'timekeeping/settings.html', context(request, 'Timekeeping settings', section=section,
                  tabs=tabs, ui_breadcrumbs=[{'title':'Timekeeping'},{'title':'Settings'},{'title':'Shift schedules' if section=='schedules' else 'Employees'}], table=table_for(request, section), inactive=request.GET.get('inactive')=='1',
                  archived=request.GET.get('archived')=='1', add_url=url('shift-add') if section=='schedules' else url('employee-add')))


@configuration_access
@require_GET
def table_fragment(request, kind):
    if kind not in ('employees','schedules'):
        raise PermissionDenied
    response = render(request, 'components/reactive/data_table.html', {'table': table_for(request, kind)})
    response['HX-Push-Url'] = url('settings')+'?'+request.GET.urlencode()+('&section=schedules' if kind=='schedules' and 'section' not in request.GET else '')
    return response


@configuration_access
@require_http_methods(['GET','POST'])
def employee_editor(request, pk=None):
    user = get_object_or_404(get_user_model(), pk=pk) if pk else None
    initial = {'active': True, 'effective': timezone.localdate(), 'source': 'main-device'}
    if user:
        identity = user.biometric_identities.first()
        assignment = user.shift_assignments.first()
        initial.update(user=user.pk, active=user.timekeeping_enabled, effective=assignment.start if assignment else user.timekeeping_start,
                       end=user.timekeeping_end, edit_token=user.timekeeping_edit_token, shift=assignment.shift_id if assignment else None,
                       source=identity.source if identity else '', identifier=identity.identifier if identity else '')
    form = EmployeeForm(request.POST if request.method=='POST' else None, initial=initial, user=user)
    if request.method == 'POST' and form.is_valid():
        try:
            save_employee(form.cleaned_data, request.user)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, exc if isinstance(exc,ValidationError) else 'This identifier changed concurrently. Reload and try again.')
        else:
            if request.headers.get('HX-Request'):
                response=HttpResponse(status=204)
                response['HX-Trigger']=json.dumps({'ui-modal-saved': {'modalId':'ui-modal','tableId':'timekeeping-employees'}, 'ui-toast': {'title':'Saved','message':'Timekeeping participation saved.'}})
                return response
            messages.success(request,'Timekeeping participation saved.')
            return redirect(url('settings'))
    partial = bool(request.headers.get('HX-Request'))
    events = participation_history(user) if user else []
    return render(request, 'timekeeping/editor.html' if partial else 'timekeeping/editor_page.html',
                  context(request, str(user) if user else 'Add employee', form=form, partial=partial,
                          action_url=request.path, cancel_url=url('settings'), employee=user, events=events,
                          employee_tabs=[{'key':'details','label':'Details','panel_id':'employee-details-panel'},
                                         {'key':'changes','label':f'Change history ({len(events)})','panel_id':'employee-changes-panel'}]), status=422 if request.method=='POST' else 200)


@configuration_access
@require_http_methods(['GET','POST'])
def shift_editor(request, pk=None):
    shift = get_object_or_404(Shift, pk=pk) if pk else Shift()
    initial = {'name':'', 'effective_from':timezone.localdate(), 'grace_minutes':0, 'timezone':'Asia/Manila', 'configuration':[], 'edit_token':0}
    if pk:
        initial.update(snapshot(shift), configuration=snapshot(shift)['groups'], edit_token=shift.edit_token, grace_minutes=shift.grace_seconds//60)
    form = ShiftForm(request.POST if request.method=='POST' else None, initial=initial)
    if request.method=='POST':
        if shift.archived:
            raise PermissionDenied
        if form.is_valid():
            try:
                saved = save_shift(shift, form.cleaned_data, request.user, form.cleaned_data['edit_token'])
            except (ValidationError, IntegrityError) as exc:
                form.add_error(None, exc if isinstance(exc,ValidationError) else 'A shift with this name already exists or changed concurrently.')
            else:
                messages.success(request, 'Shift saved.')
                return redirect(url('shift-edit',pk=saved.pk))
    config = request.POST.get('configuration','[]') if request.method=='POST' else initial['configuration']
    if isinstance(config,str):
        try: config=json.loads(config)
        except ValueError: config=[]
    if not isinstance(config, list) or any(not isinstance(g, dict) or not isinstance(g.get('weekdays'), list) or not isinstance(g.get('periods'), list) or not isinstance(g.get('rules'), list) for g in config):
        config = []
    return render(request, 'timekeeping/shift.html', context(request, str(shift) if pk else 'New shift schedule', form=form,
                  shift=shift, config=config, history=shift_history(shift) if pk else [],
                  day_form=DayGroupEditorForm(auto_id='tk-day-%s'), period_form=PeriodEditorForm(auto_id='tk-period-%s'), rule_form=AdjustmentEditorForm(auto_id='tk-rule-%s'),
                  referenced=bool(pk and shift.assignments.exists()), ui_breadcrumbs=[{'title':'Timekeeping'},{'title':'Settings'},{'title':'Shift schedules','link':url('settings')+'?section=schedules'},
                  {'title':str(shift) if pk else 'New shift schedule'}]), status=422 if request.method=='POST' else 200)


@configuration_access
@require_http_methods(['GET','POST'])
def shift_remove(request, pk):
    shift=get_object_or_404(Shift,pk=pk)
    if shift.archived:
        raise PermissionDenied
    if request.method=='POST':
        with transaction.atomic():
            shift=Shift.objects.select_for_update().get(pk=pk)
            if shift.archived:
                raise PermissionDenied
            before=snapshot(shift)
            if shift.assignments.exists():
                shift.archived=True;shift.edit_token+=1;shift.save(update_fields=['archived','edit_token'])
                audit(request.user,timezone.localdate(),'Archive shift',before,snapshot(shift),shift=shift)
            else:
                audit(request.user,timezone.localdate(),'Delete shift',before,{})
                shift.delete()
        messages.success(request,'Shift removed from active schedules; history retained.')
        return redirect(url('settings')+'?section=schedules')
    return render(request,'timekeeping/confirmation.html' if request.headers.get('HX-Request') else 'timekeeping/remove_page.html',context(request,'Archive shift' if shift.assignments.exists() else 'Delete shift',shift=shift,submit_label='Archive' if shift.assignments.exists() else 'Delete'))
