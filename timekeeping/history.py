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
