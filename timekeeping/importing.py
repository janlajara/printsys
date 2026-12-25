"""Preserved import previews and atomic, explicit revision membership changes.

No attendance pairing/calculation is performed here. Raw undirected swipes remain
undirected, and uncertain cross-file matches never silently become duplicates.
"""
import hashlib
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone
from .configuration import snapshot
from .parsing import digest, parse_file, dataset_fingerprint, validate_settings
from .models import (BiometricIdentity, Shift, AttendanceImport, ImportRow, Punch,
    AttendanceReport, ReportRevision, AttendanceDay, ReportDayInput, ReportPunchInput,
    ReportScheduleSnapshot, ImportReportImpact, ImportCommitLock)


class ImportContext:
    def __init__(self, source):
        self.identities={(i.source,i.identifier):i for i in BiometricIdentity.objects.select_related('user').filter(source=source).order_by('pk')}
        self.users={u.pk:u for u in get_user_model().objects.filter(timekeeping_start__isnull=False).order_by('pk')}
        self.assignments={u.pk:list(u.shift_assignments.select_related('shift').all()) for u in self.users.values()}
        self.shifts={s.pk:s for s in Shift.objects.prefetch_related('schedules__periods','schedules__rules','changes').order_by('pk')}
        self.reports=list(AttendanceReport.objects.filter(deleted=False).select_related('current_revision'))
        self.report_days={(d.day.user_id,d.day.work_date):d for d in ReportDayInput.objects.filter(revision__in=[r.current_revision_id for r in self.reports]).select_related('day','schedule_snapshot')}
        self.cache={}

    def fingerprint(self):
        return digest({
            'identities':[(i.pk,i.user_id,i.source,i.identifier) for i in self.identities.values()],
            'users':[(u.pk,str(u),u.timekeeping_enabled,u.timekeeping_start,u.timekeeping_end,u.timekeeping_edit_token,
                      [(a.pk,a.shift_id,a.start,a.end) for a in self.assignments[u.pk]]) for u in self.users.values()],
            'shifts':[(s.pk,s.edit_token,snapshot(s)) for s in self.shifts.values()],
            'reports':[(r.pk,r.start,r.end,r.current_revision_id,r.current_revision.state if r.current_revision else None,
                        r.current_revision.edit_token if r.current_revision else None) for r in self.reports]})

    def report_for(self, day):
        matches=[r for r in self.reports if r.start<=day<=r.end]
        if len(matches)>1:
            raise ValidationError('Overlapping attendance reports require resolution before importing.')
        return matches[0] if matches else None

    def schedule(self, user_id, day):
        key=(user_id,day)
        if key in self.cache: return self.cache[key]
        captured=self.report_days.get(key)
        if captured:
            result=(captured.schedule_snapshot.payload if captured.schedule_snapshot else None,
                    {'basis':'report_snapshot','day_input':captured.pk,'schedule_snapshot':captured.schedule_snapshot_id})
        else:
            user=self.users.get(user_id)
            assignments=[a for a in self.assignments.get(user_id,[]) if a.start<=day and (a.end is None or a.end>=day)]
            if not user or not user.timekeeping_start or user.timekeeping_start>day or (user.timekeeping_end and user.timekeeping_end<day):
                result=(None,{'basis':'outside_participation'})
            elif len(assignments)!=1:
                result=(None,{'basis':'missing_or_conflicting_assignment'})
            else:
                assignment=assignments[0];shift=self.shifts[assignment.shift_id]
                changes=[c for c in shift.changes.all() if c.effective<=day and c.after and c.action=='Save shift']
                chosen=max(changes,key=lambda c:(c.effective,c.at,c.pk)) if changes else None
                payload=chosen.after if chosen else snapshot(shift) if shift.effective_from<=day else None
                result=(payload,{'basis':'dated_assignment','assignment':assignment.pk,'shift':shift.pk,
                                 'assignment_start':str(assignment.start),'assignment_end':str(assignment.end) if assignment.end else None})
        self.cache[key]=result
        return result

    def allocate(self, identity, timestamp):
        # Evaluate adjacent originating dates, including next-day OUTs and the
        # configured early-IN / late-OUT windows. Never use alternating parity here.
        zone_candidates={ZoneInfo(s.timezone) for s in self.shifts.values()}
        zone_candidates.update(ZoneInfo(d.schedule_snapshot.payload['timezone']) for d in self.report_days.values() if d.schedule_snapshot)
        zone_candidates.add(ZoneInfo('Asia/Manila'))
        possible_dates={timestamp.astimezone(z).date()+timedelta(days=offset) for z in zone_candidates for offset in (-1,0,1)}
        matches=[];rest=[]
        for day in sorted(possible_dates):
            payload,provenance=self.schedule(identity.user_id,day)
            if not payload: continue
            zone=ZoneInfo(payload['timezone'])
            local=timestamp.astimezone(zone)
            group=next((g for g in payload['groups'] if day.weekday() in g['weekdays']),None)
            if not group: continue
            if group['rest_day']:
                if local.date()==day: rest.append((day,payload,provenance))
                continue
            offset=(local.replace(tzinfo=None)-datetime.combine(day,time())).total_seconds()
            periods=group['periods'];start=min(p['start_seconds'] for p in periods);end=max(p['end_seconds'] for p in periods)
            low,high=start,end
            for rule in group['rules']:
                anchor=end if rule['anchor']=='shift_end' else 0
                low=min(low,anchor+rule['start_seconds']);high=max(high,anchor+rule['end_seconds'])
            if low<=offset<=high: matches.append((day,payload,provenance))
        # A previous overnight working shift wins over the following rest calendar day.
        if len(matches)==1:
            day,payload,provenance=matches[0]
            return day,{**provenance,'schedule':payload},[]
        if not matches and len(rest)==1:
            day,payload,provenance=rest[0]
            return day,{**provenance,'schedule':payload},[]
        return None,{'basis':'uncertain_allocation'},['Work date is uncertain; check the assigned shift and punch time.']


def evidence_key(dataset_hash, row, occurrence):
    ex=row['extracted']
    if ex.get('device_event_id'):
        return digest(['device_event',ex['source'],ex['device_event_id']])
    return digest(['complete_export',dataset_hash,{k:v for k,v in ex.items() if k!='local_timestamp'},occurrence])


@transaction.atomic
def preview_import(profile, content, filename, start, end, actor):
    if end<start or (end-start).days>366:
        raise ValidationError('Use an ordered work-date range of at most 367 dates.')
    config=validate_settings(profile.settings)
    rows=parse_file(content,config)
    dataset=dataset_fingerprint(rows,config['source'])
    ctx=ImportContext(config['source'])
    batch=AttendanceImport.objects.create(token=uuid.uuid4(),profile=profile,
        format_snapshot={'name':profile.name,**config},filename=filename[:255],original_file=content,
        file_hash=hashlib.sha256(content).hexdigest(),dataset_hash=dataset,actor=actor,start=start,end=end,
        context_fingerprint=ctx.fingerprint())
    repeated=Counter();minute_groups=Counter()
    for row in rows:
        if row['status']=='parsed':
            ex=row['extracted'];minute_groups[(ex['identifier'],row['timestamp'].replace(second=0,microsecond=0))]+=1
    # A whole-file repeat retains occurrence identity, not timestamp-only uniqueness.
    # Stable per-swipe device IDs can also establish cross-file identity.
    candidates=[]
    timestamps=[r['timestamp'] for r in rows if r['timestamp']]
    event_ids=[r['extracted'].get('device_event_id') for r in rows if r['extracted'].get('device_event_id')]
    retained_query=Punch.objects.filter(source=config['source'])
    retained=list(retained_query.filter(Q(timestamp__gte=min(timestamps),timestamp__lte=max(timestamps)) | Q(device_event_id__in=event_ids)).select_related('first_row')) if timestamps else []
    retained_by_key={p.evidence_key:p for p in retained}
    retained_times={(p.source,p.identifier,p.timestamp) for p in retained}
    device_ids=defaultdict(list)
    for row in rows:
        if row['status']=='parsed' and row['extracted'].get('device_event_id'):
            device_ids[row['extracted']['device_event_id']].append(digest(row['extracted']))
    for row in rows:
        extracted=row['extracted'];status=row['status'];issues=list(row['issues'])
        identity=None;work_date=None;allocation={};punch=None;duplicate_of=None;key=''
        if status=='parsed':
            signature=digest({k:v for k,v in extracted.items() if k!='local_timestamp'});repeated[signature]+=1
            key=evidence_key(dataset,row,repeated[signature])
            identity=ctx.identities.get((extracted['source'],extracted['identifier']))
            if identity is None:
                status='unresolved';issues.append('Unknown employee identifier for this source.')
            else:
                work_date,allocation,allocation_issues=ctx.allocate(identity,row['timestamp'])
                issues.extend(allocation_issues)
                if work_date is None:
                    status='unresolved'
                elif not start<=work_date<=end:
                    status='outside'
                else:
                    existing=retained_by_key.get(key)
                    if existing:
                        if (existing.source,existing.identifier,existing.timestamp,existing.direction)!=(extracted['source'],extracted['identifier'],row['timestamp'],extracted['direction']):
                            status='unresolved';issues.append('Device event ID conflicts with retained evidence.')
                        else:
                            status='duplicate';punch=existing;duplicate_of=existing.first_row
                    elif (extracted['source'],extracted['identifier'],row['timestamp']) in retained_times and not extracted.get('device_event_id'):
                        status='unresolved';issues.append('Possible repeat export; cross-file swipe identity needs review.')
                    else:
                        status='valid'
                    if extracted.get('device_event_id') and len(set(device_ids[extracted['device_event_id']]))>1:
                        status='unresolved';issues.append('Device event ID is reused for different swipes.')
                    if minute_groups[(extracted['identifier'],row['timestamp'].replace(second=0,microsecond=0))]>1:
                        issues.append('Repeated swipes in the same minute; review before pairing.')
        candidates.append(ImportRow(batch=batch,number=row['number'],raw=row['raw'],extracted=extracted,identity=identity,
            timestamp=row['timestamp'],work_date=work_date,allocation=allocation,status=status,issues=issues,punch=punch,
            duplicate_of=duplicate_of,evidence_key=key))
    ImportRow.objects.bulk_create(candidates)
    counts=Counter(r.status for r in candidates)
    batch.counts={'valid':counts['valid'],'duplicates':counts['duplicate'],'unresolved':counts['unresolved']+counts['invalid'],'outside':counts['outside']}
    batch.save(update_fields=['counts'])
    return batch


def grouped_rows(batch):
    ctx=ImportContext(batch.format_snapshot['source'])
    groups={}
    for row in batch.rows.select_related('identity__user','punch').all():
        if row.status in ('header','blank'): continue
        report=ctx.report_for(row.work_date) if row.work_date and batch.start<=row.work_date<=batch.end else None
        key=f'report-{report.pk}' if report else 'new' if row.status in ('valid','duplicate') else 'outside' if row.status=='outside' else 'unresolved'
        if key not in groups:
            groups[key]={'key':key,'report':report,'rows':[],'new_count':0,'duplicates':0}
        groups[key]['rows'].append(row)
        groups[key]['new_count']+=row.status=='valid'
        groups[key]['duplicates']+=row.status=='duplicate'
    return list(groups.values())


def capture_day(revision,user,day,ctx):
    stable,_=AttendanceDay.objects.get_or_create(user=user,work_date=day)
    existing=ReportDayInput.objects.filter(revision=revision,day=stable).first()
    if existing: return existing
    payload,provenance=ctx.schedule(user.pk,day)
    captured=None
    if payload:
        captured,_=ReportScheduleSnapshot.objects.get_or_create(revision=revision,fingerprint=digest([payload,provenance]),
            defaults={'shift_id':provenance.get('shift'),'payload':payload})
    return ReportDayInput.objects.create(revision=revision,day=stable,schedule_snapshot=captured,
        employee_snapshot={'id':user.pk,'name':str(user),'participation_start':str(user.timekeeping_start),'participation_end':str(user.timekeeping_end) if user.timekeeping_end else None,'assignment':provenance},
        allocation_issues=[] if payload else ['No effective assigned shift.'])


def new_report(start,end,actor,ctx):
    report=AttendanceReport.objects.create(start=start,end=end,creator=actor)
    revision=ReportRevision.objects.create(report=report,number=1,creator=actor)
    report.current_revision=revision;report.save(update_fields=['current_revision'])
    # Capture every participating date now, including scheduled no-punch days.
    for user in ctx.users.values():
        for offset in range((end-start).days+1):
            day=start+timedelta(days=offset)
            if user.timekeeping_start<=day and (user.timekeeping_end is None or day<=user.timekeeping_end):
                capture_day(revision,user,day,ctx)
    return report,revision


def editable_revision(report,actor):
    draft=report.revisions.filter(state='draft').first()
    if draft: return draft
    parent=report.current_revision
    if not parent or parent.state!='published':
        raise ValidationError('Report has no current published or draft version. Preview again.')
    number=(report.revisions.aggregate(n=Max('number'))['n'] or 0)+1
    revision=ReportRevision.objects.create(report=report,number=number,parent=parent,creator=actor,reason='New attendance import')
    snapshots={}
    for original in parent.schedule_snapshots.all():
        snapshots[original.pk]=ReportScheduleSnapshot.objects.create(revision=revision,shift=original.shift,fingerprint=original.fingerprint,payload=original.payload)
    for day in parent.days.prefetch_related('punches').all():
        clone=ReportDayInput.objects.create(revision=revision,day=day.day,employee_snapshot=day.employee_snapshot,
            schedule_snapshot=snapshots.get(day.schedule_snapshot_id),allocation_issues=day.allocation_issues,edit_token=day.edit_token)
        ReportPunchInput.objects.bulk_create([ReportPunchInput(day_input=clone,punch=p.punch,original=p.original,
            effective_timestamp=p.effective_timestamp,effective_direction=p.effective_direction,direction_origin=p.direction_origin,
            excluded=p.excluded,review_flags=p.review_flags) for p in day.punches.all()])
    report.current_revision=revision;report.save(update_fields=['current_revision'])
    return revision


@transaction.atomic
def commit_import(batch_id, actor, selected, *, new_start=None, new_end=None, acknowledge=False):
    # All range-creating import paths use this lock; future report lifecycle paths
    # must share it. Lock is a seeded singleton, even when there are no reports.
    ImportCommitLock.objects.get_or_create(key=1)
    ImportCommitLock.objects.select_for_update().get(key=1)
    if not actor.is_active or not actor.is_superuser:
        raise ValidationError('Import requires an active superuser.')
    batch=AttendanceImport.objects.select_for_update().get(pk=batch_id,actor=actor)
    if batch.status=='committed': return batch
    list(get_user_model().objects.select_for_update().filter(timekeeping_start__isnull=False).order_by('pk'))
    list(Shift.objects.select_for_update().order_by('pk'))
    list(AttendanceReport.objects.select_for_update().order_by('pk'))
    ctx=ImportContext(batch.format_snapshot['source'])
    if ctx.fingerprint()!=batch.context_fingerprint:
        raise ValidationError('Settings or reports changed after Preview. Preview the file again before importing.')
    groups=grouped_rows(batch)
    allowed={g['key'] for g in groups if g['new_count'] and (g['report'] or g['key']=='new')}
    if set(selected)-allowed:
        raise ValidationError('A selected report has no new valid punches. Check the import selection.')
    if batch.counts['unresolved'] and not acknowledge:
        raise ValidationError('Acknowledge skipping unresolved rows before importing valid punches.')
    if 'new' in selected:
        if not new_start or not new_end:
            raise ValidationError('Start date and end date are required for the new report.')
        if new_end<new_start or (new_end-new_start).days>366:
            raise ValidationError('Use an ordered report range of at most 367 dates.')
        dates=[r.work_date for g in groups if g['key']=='new' for r in g['rows'] if r.status=='valid']
        if not dates or min(dates)<new_start or max(dates)>new_end:
            raise ValidationError('The new report range must cover every uncovered valid punch work date.')
        if AttendanceReport.objects.filter(deleted=False,start__lte=new_end,end__gte=new_start).exists():
            raise ValidationError('The new report range overlaps an existing report.')
    # Recheck canonical evidence under the commit lock: concurrent previews cannot
    # create duplicate credit or an unnecessary draft/version on retry.
    rows=list(batch.rows.select_related('identity__user'))
    valid_rows=[r for r in rows if r.status=='valid']
    existing_by_key={p.evidence_key:p for p in Punch.objects.filter(evidence_key__in=[r.evidence_key for r in valid_rows])}
    timestamps=[r.timestamp for r in valid_rows]
    retained_times=set(Punch.objects.filter(source=batch.format_snapshot['source'],timestamp__gte=min(timestamps),timestamp__lte=max(timestamps)).values_list('identifier','timestamp')) if timestamps else set()
    pending={};changed_rows=[]
    for row in valid_rows:
        ex=row.extracted
        existing=existing_by_key.get(row.evidence_key)
        if not existing and not ex.get('device_event_id') and (ex['identifier'],row.timestamp) in retained_times:
            raise ValidationError('Other evidence was imported after Preview. Preview again to review matching swipes.')
        if existing:
            row.status='duplicate';row.punch=existing;row.duplicate_of_id=existing.first_row_id
        elif row.evidence_key in pending:
            original,punch=pending[row.evidence_key]
            row.status='duplicate';row.duplicate_of=original
        else:
            punch=Punch(identity=row.identity,source=ex['source'],identifier=ex['identifier'],timestamp=row.timestamp,
                direction=ex['direction'],device_event_id=ex.get('device_event_id',''),evidence_key=row.evidence_key,first_row=row)
            pending[row.evidence_key]=(row,punch)
        changed_rows.append(row)
    Punch.objects.bulk_create([p for _,p in pending.values()],batch_size=500)
    for row in changed_rows:
        if not row.punch_id: row.punch=pending[row.evidence_key][1]
    ImportRow.objects.bulk_update(changed_rows,['status','punch','duplicate_of'],batch_size=500)
    row_map={r.pk:r for r in rows}
    for group in groups:
        members=[row_map[r.pk] for r in group['rows']]
        report=group['report'];revision=None;added=0
        checked=group['key'] in selected
        eligible=[r for r in members if r.punch and r.work_date and r.status in ('valid','duplicate')]
        # A retained logs-only duplicate may be explicitly included later in an
        # existing draft. Published duplicate-only imports never create versions.
        has_new=any(r.status=='valid' for r in members)
        if checked and has_new:
            if group['key']=='new': report,revision=new_report(new_start,new_end,actor,ctx)
            else: revision=editable_revision(report,actor)
            for row in eligible:
                day_input=capture_day(revision,row.identity.user,row.work_date,ctx)
                _,created=ReportPunchInput.objects.get_or_create(day_input=day_input,punch=row.punch,
                    defaults={'original':row.extracted,'effective_timestamp':row.timestamp,'effective_direction':row.extracted['direction'],
                              'direction_origin':'device' if row.extracted['direction'] else 'undirected','review_flags':row.issues})
                added+=created
            if added:
                revision.edit_token+=1;revision.save(update_fields=['edit_token'])
        outcome=f'{revision}' if revision else 'No update' if report else 'Logs only' if group['key']=='new' else 'Skipped' if group['key']=='unresolved' else 'Outside range'
        ImportReportImpact.objects.create(batch=batch,key=group['key'],report=report,target_revision=revision,selected=checked,
            new_start=new_start if group['key']=='new' and checked else None,new_end=new_end if group['key']=='new' and checked else None,
            outcome=outcome,added_count=added,duplicate_count=sum(r.status=='duplicate' for r in members),row_numbers=[r.number for r in members])
    counts=Counter(r.status for r in rows)
    batch.status='committed';batch.committed_at=timezone.now();batch.skipped_acknowledged=acknowledge
    batch.counts={'valid':counts['valid'],'duplicates':counts['duplicate'],'unresolved':counts['unresolved']+counts['invalid'],'outside':counts['outside']}
    batch.save(update_fields=['status','committed_at','skipped_acknowledged','counts'])
    return batch
