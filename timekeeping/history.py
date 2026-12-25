"""Adapt immutable participation snapshots to the shared change-history renderer."""
from datetime import date
from .models import Shift


def participation_history(user):
    records = list(user.timekeeping_changes.all())
    ids = {a['shift'] for event in records for snap in (event.before, event.after)
           for a in snap.get('assignments', []) if 'shift' in a}
    shifts = dict(Shift.objects.filter(pk__in=ids).values_list('pk', 'name'))

    def day(value):
        if not value:
            return '—'
        try:
            return date.fromisoformat(value).strftime('%d %b %Y')
        except ValueError:
            return str(value)

    def display(snapshot):
        if not snapshot:
            return {}
        return {'Is active': 'Yes' if snapshot.get('active') else 'No',
                'Effective from': day(snapshot.get('start')),
                'Effective until (if inactive)': day(snapshot.get('end')),
                'Biometric mappings': '\n'.join(f"{x['source']}: {x['identifier']}" for x in snapshot.get('identities', [])) or '—',
                'Shift assignments': '\n'.join(f"{shifts.get(a['shift'], 'Shift #' + str(a['shift']))}: {day(a['start'])} – {day(a.get('end')) if a.get('end') else 'present'}" for a in snapshot.get('assignments', [])) or '—'}

    events = []
    for event in records:
        before, after = display(event.before), display(event.after)
        events.append({'kind': event.action, 'actor': event.actor_name, 'when': event.at,
                       'effective': event.effective, 'reason': '', 'impact': None,
                       'changes': [{'field': key, 'before': before.get(key, '—'), 'after': value}
                                   for key, value in after.items() if before.get(key) != value]})
    return events


def shift_history(shift):
    """Present retained schedule snapshots through the common audit timeline."""
    weekdays=('Mon','Tue','Wed','Thu','Fri','Sat','Sun')
    kinds={'work':'Worked','paid':'Paid break','unpaid':'Unpaid break'}
    operations={'first_in':'Shift start IN','final_out':'Final OUT','in':'Any IN','out':'Any OUT'}

    def clock(seconds):
        days,seconds=divmod(seconds,86400)
        hours,seconds=divmod(seconds,3600)
        minutes,seconds=divmod(seconds,60)
        return f'{hours:02}:{minutes:02}:{seconds:02}'+(f' (+{days} day)' if days else '')

    def display(payload):
        if not payload:return {}
        values={'Name':payload.get('name','—'),'Effective from':payload.get('effective_from','—'),
                'Grace period':f"{payload.get('grace_seconds',0)} seconds",'Timezone':payload.get('timezone','—'),
                'Archived':'Yes' if payload.get('archived') else 'No'}
        for group in payload.get('groups',[]):
            label='Schedule · '+', '.join(weekdays[d] for d in sorted(group['weekdays']))
            lines=[group['name']]
            if group.get('rest_day'):lines.append('Rest day')
            for period in group.get('periods',[]):
                lines.append(f"{kinds[period['kind']]}: {clock(period['start_seconds'])}–{clock(period['end_seconds'])}")
            for rule in group.get('rules',[]):
                anchor='After shift end' if rule['anchor']=='shift_end' else 'Local time'
                lines.append(f"{operations[rule['operation']]} · {anchor}: {clock(rule['start_seconds'])}–{clock(rule['end_seconds'])} → {clock(rule['target_seconds'])}")
            values[label]='\n'.join(lines)
        return values

    events=[]
    for event in shift.changes.all():
        before,after=display(event.before),display(event.after)
        events.append({'kind':event.action,'actor':event.actor_name,'when':event.at,'effective':event.effective,'impact':None,'reason':'',
                       'changes':[{'field':key,'before':before.get(key,'—'),'after':after.get(key,'—')}
                                  for key in dict.fromkeys([*before,*after]) if before.get(key)!=after.get(key)]})
    return events
