"""Phase 2 pages: extraction, upload/preview/commit, and revision input shells."""
from datetime import date
from uuid import UUID
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError
from django.db.models import F, Prefetch
from django.db.models.functions import Lower
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import format_html
from django.views.decorators.http import require_GET, require_http_methods
from core.ui import paginated_table
from .views import configuration_access, context, url
from .models import ImportProfile, AttendanceImport, AttendanceReport, ReportPunchInput
from .import_forms import ImportProfileForm, UploadForm
from .parsing import DEFAULT_SETTINGS, PRESETS, MAX_BYTES, parse_file
from .importing import preview_import, grouped_rows, commit_import


def import_context(request,title,section='upload',**extra):
    tabs=[{'label':'Upload logs','url':url('imports'),'active':section=='upload'},
          {'label':'Import formats','url':url('formats'),'active':section=='formats'}]
    breadcrumbs=extra.pop('ui_breadcrumbs',[{'title':'Timekeeping'},{'title':'Imports'}, {'title':'Upload logs' if section=='upload' else 'Import formats'}])
    return context(request,title,tabs=tabs,ui_breadcrumbs=breadcrumbs,**extra)


def read_upload(upload):
    if upload.size>MAX_BYTES:
        raise ValidationError('Files are limited to 10 MB.')
    content=upload.read(MAX_BYTES+1)
    if len(content)>MAX_BYTES: raise ValidationError('Files are limited to 10 MB.')
    return content


def format_table(request):
    return paginated_table(request,ImportProfile.objects.all(),[
        {'label':'Format','key':'name','order_by':Lower('name')}, {'label':'Source'},{'label':'Timezone'}],
        lambda p:[format_html('<a class="ui-table-link" href="{}">{}</a>',url('format-edit',pk=p.pk),p.name),p.settings.get('source','—'),p.settings.get('timezone','—')],
        table_id='timekeeping-formats',label='Import formats',prefix='formats',page_url=url('formats'),fragment_url=url('formats-table'),default_sort='name')


@configuration_access
@require_GET
def formats(request):
    return render(request,'timekeeping/formats.html',import_context(request,'Imports',section='formats',table=format_table(request)))


@configuration_access
@require_GET
def formats_table(request):
    response=render(request,'components/reactive/data_table.html',{'table':format_table(request)})
    response['HX-Push-Url']=url('formats')+'?'+request.GET.urlencode()
    return response


@configuration_access
@require_http_methods(['GET','POST'])
def format_editor(request,pk=None):
    profile=get_object_or_404(ImportProfile,pk=pk) if pk else None
    preset=PRESETS.get(request.GET.get('preset'),DEFAULT_SETTINGS)
    initial={'name':profile.name if profile else '',**(profile.settings if profile else preset),'edit_token':profile.edit_token if profile else 0}
    form=ImportProfileForm(request.POST if request.method=='POST' else None,request.FILES or None,initial=initial)
    parsed=None;testing=request.POST.get('operation')=='test'
    if request.method=='POST' and form.is_valid():
        if testing:
            if not form.cleaned_data['test_file']: form.add_error('test_file','Choose a sample file to test.')
            else:
                try: parsed=parse_file(read_upload(form.cleaned_data['test_file']),form.cleaned_data['settings'])
                except ValidationError as exc: form.add_error('test_file',exc)
        else:
            try:
                with transaction.atomic():
                    saved=ImportProfile.objects.select_for_update().get(pk=pk) if pk else ImportProfile()
                    if pk and saved.edit_token!=form.cleaned_data['edit_token']:
                        raise ValidationError('This format changed. Reload before saving.')
                    saved.name=form.cleaned_data['name'];saved.settings=form.cleaned_data['settings'];saved.edit_token+=1
                    saved.full_clean();saved.save()
            except (ValidationError,IntegrityError) as exc:
                form.add_error(None,exc if isinstance(exc,ValidationError) else 'A format with this name already exists.')
            else:
                messages.success(request,'Format saved.')
                return redirect(url('format-edit',pk=saved.pk))
    return render(request,'timekeeping/format.html',import_context(request,profile.name if profile else 'New import format',section='formats',
        ui_breadcrumbs=[{'title':'Timekeeping'},{'title':'Imports'},{'title':'Import formats','link':url('formats')},{'title':profile.name if profile else 'New import format'}],form=form,profile=profile,parsed=parsed,testing=testing),
        status=422 if request.method=='POST' and form.errors else 200)


@configuration_access
@require_http_methods(['GET','POST'])
def format_remove(request,pk):
    profile=get_object_or_404(ImportProfile,pk=pk)
    if request.method=='POST':
        with transaction.atomic():
            profile=ImportProfile.objects.select_for_update().get(pk=pk)
            profile.delete()  # live reference is nullable; snapshots and files remain.
        messages.success(request,'Format deleted.')
        return redirect(url('formats'))
    return render(request,'timekeeping/format_confirmation.html' if request.headers.get('HX-Request') else 'timekeeping/format_remove_page.html',
                  import_context(request,'Delete format',section='formats',profile=profile))


def owned_batch(request,token):
    try: token=UUID(str(token))
    except (ValueError,TypeError,AttributeError): raise Http404
    return get_object_or_404(AttendanceImport,token=token,actor=request.user)


def preview_groups(batch,selected=None,new_start='',new_end=''):
    groups=grouped_rows(batch)
    for group in groups:
        key=group['key'];report=group['report'];revision=report.current_revision if report else None
        dates=[r.work_date for r in group['rows'] if r.status=='valid']
        group['minimum_date']=min(dates).isoformat() if dates else ''
        group['maximum_date']=max(dates).isoformat() if dates else ''
        group['enabled']=bool(group['new_count'] and (report or key=='new'))
        group['selected']=(bool(report) and group['enabled']) if selected is None else key in selected
        group['label']=str(report) if report else 'New' if key=='new' else 'Outside range' if key=='outside' else 'Unresolved'
        group['result']=(f'Update Draft v{revision.number}' if revision and revision.state=='draft' else f'Create Draft v{revision.number+1}' if revision else 'New Draft v1') if group['selected'] else 'No update' if report else 'Logs only' if key=='new' else 'Skipped' if key=='unresolved' else 'Outside range'
        group['new_start']=new_start;group['new_end']=new_end
        group['row_template']='timekeeping/import_rows.html'
    return groups


@configuration_access
@require_http_methods(['GET','POST'])
def imports(request):
    form=UploadForm(request.POST if request.method=='POST' else None,request.FILES or None)
    batch=None;groups=[];commit_error=None;selected=None
    if request.method=='GET' and request.GET.get('batch'):
        batch=owned_batch(request,request.GET['batch'])
    if request.method=='POST' and request.POST.get('operation')=='import':
        batch=owned_batch(request,request.POST.get('batch'))
        selected=request.POST.getlist('selected')
        try:
            start=date.fromisoformat(request.POST['new_start']) if request.POST.get('new_start') else None
            end=date.fromisoformat(request.POST['new_end']) if request.POST.get('new_end') else None
            commit_import(batch.pk,request.user,selected,new_start=start,new_end=end,acknowledge=request.POST.get('acknowledge')=='on')
        except (ValidationError,ValueError,IntegrityError) as exc:
            commit_error=' '.join(exc.messages) if isinstance(exc,ValidationError) else 'Check the report dates and preview again if the evidence changed.'
        else:
            messages.success(request,'Import complete.')
            return redirect(url('imports')+'?batch='+str(batch.token))
    elif request.method=='POST' and form.is_valid():
        try:
            batch=preview_import(form.cleaned_data['profile'],read_upload(form.cleaned_data['file']),form.cleaned_data['file'].name,
                                 form.cleaned_data['start'],form.cleaned_data['end'],request.user)
        except ValidationError as exc: form.add_error(None,exc)
        else: return redirect(url('imports')+'?batch='+str(batch.token))
    if batch:
        form=UploadForm(initial={'profile':batch.profile_id,'start':batch.start,'end':batch.end})
        if batch.status=='preview':
            groups=preview_groups(batch,selected,request.POST.get('new_start',''),request.POST.get('new_end',''))
    preview_rows=[]
    for group in groups:
        preview_rows.append({'key':group['key'],'label':group['label'],'expandable':True,
            'enabled':group['enabled'],'selected':group['selected'],
            'cells':[group['new_count'],format_html('<span data-impact-result data-selected-result="{}">{}</span>',
                (f'Update Draft v{group["report"].current_revision.number}' if group['report'] and group['report'].current_revision.state=='draft' else f'Create Draft v{group["report"].current_revision.number+1}' if group['report'] else 'New Draft v1'),group['result'])],
            'detail_template':'timekeeping/import_rows.html','detail':group})
    return render(request,'timekeeping/imports.html',import_context(request,'Imports',form=form,batch=batch,groups=groups,
        preview_columns=[{'label':'Select','width':'5rem'},{'label':'Report','width':'45%'},{'label':'New punches','numeric':True},{'label':'Result'}],
        blocked_ranges=list(AttendanceReport.objects.filter(deleted=False).values('start','end')),
        preview_rows=preview_rows,preview_table_id='import-'+str(batch.token) if batch else 'import-preview',
        commit_error=commit_error,acknowledge=request.POST.get('acknowledge')=='on',recent=AttendanceImport.objects.filter(actor=request.user)[:10]),
        status=422 if commit_error or (request.method=='POST' and form.errors) else 200)


@configuration_access
@require_GET
def reports(request):
    def row(report):
        rev=report.current_revision
        return [format_html('<a class="ui-table-link" href="{}">{}</a>',url('report',pk=report.pk),str(report)),str(rev) if rev else '—']
    table=paginated_table(request,AttendanceReport.objects.filter(deleted=False).select_related('current_revision'),
        [{'label':'Period','key':'start','order_by':F('start')},{'label':'Version'}],row,
        table_id='timekeeping-reports',label='Attendance reports',prefix='reports',page_url=url('reports'),fragment_url=url('reports-table'),default_sort='-start')
    if request.headers.get('HX-Request'):
        response=render(request,'components/reactive/data_table.html',{'table':table})
        response['HX-Push-Url']=url('reports')+'?'+request.GET.urlencode();return response
    return render(request,'timekeeping/reports.html',context(request,'Attendance reports',ui_breadcrumbs=[{'title':'Timekeeping'},{'title':'Attendance reports'}],table=table))


@configuration_access
@require_GET
def report(request,pk):
    report=get_object_or_404(AttendanceReport,pk=pk,deleted=False)
    revision=report.current_revision
    if request.GET.get('version'):
        try: number=int(request.GET['version'])
        except ValueError: raise Http404
        revision=get_object_or_404(report.revisions.exclude(state='discarded'),number=number)
    days=revision.days.select_related('day__user','schedule_snapshot').prefetch_related(Prefetch('punches',queryset=ReportPunchInput.objects.select_related('punch').order_by('effective_timestamp','pk'))).order_by('day__user_id','day__work_date') if revision else []
    employees={}
    for day in days:
        employees.setdefault(day.day.user_id,{'name':day.employee_snapshot['name'],'days':[]})['days'].append(day)
    return render(request,'timekeeping/report_inputs.html',context(request,str(report),report=report,revision=revision,
        versions=report.revisions.exclude(state='discarded'),employees=list(employees.values()),
        ui_breadcrumbs=[{'title':'Timekeeping'},{'title':'Attendance reports','link':url('reports')},{'title':str(report)}]))
