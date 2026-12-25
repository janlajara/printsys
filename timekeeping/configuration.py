"""Validate complete staged schedules and commit configuration changes atomically."""
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Shift, ShiftSchedule, SchedulePeriod, TimeAdjustmentRule, ConfigurationChange


def seconds(value):
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < 172800:
        raise ValidationError('Times must be valid clock values with at most one overnight offset.')
    return value


def validate_groups(groups):
    if not isinstance(groups, list) or not 1 <= len(groups) <= 7:
        raise ValidationError('Configure all seven weekdays in one to seven day groups.')
    seen = set()
    for group in groups:
        if not isinstance(group, dict):
            raise ValidationError('Invalid day group.')
        days = group.get('weekdays', [])
        if not days or any(type(d) is not int or d not in range(7) for d in days) or len(set(days)) != len(days) or seen.intersection(days):
            raise ValidationError('Each weekday must occur exactly once.')
        seen.update(days)
        if not str(group.get('name', '')).strip() or len(str(group['name'])) > 100:
            raise ValidationError('Every day group needs a name of at most 100 characters.')
        periods, rules = group.get('periods', []), group.get('rules', [])
        if not isinstance(periods, list) or not isinstance(rules, list) or len(periods) > 48 or len(rules) > 48:
            raise ValidationError('Invalid periods or rules.')
        if type(group.get('rest_day', False)) is not bool:
            raise ValidationError('Rest day must be a boolean value.')
        if group.get('rest_day'):
            if periods or rules:
                raise ValidationError('Rest day groups cannot contain work periods or rules.')
            continue
        if not periods:
            raise ValidationError('Working days need time periods.')
        ordered = sorted(periods, key=lambda p: seconds(p.get('start_seconds')))
        if ordered[0]['start_seconds'] >= 86400:
            raise ValidationError('A shift must begin on its originating work date.')
        last = None
        for period in ordered:
            a, b = seconds(period.get('start_seconds')), seconds(period.get('end_seconds'))
            if b <= a or b - ordered[0]['start_seconds'] > 86400 or (last is not None and last != a):
                raise ValidationError('Periods must be ordered, contiguous and non-overlapping within 24 hours.')
            if period.get('kind') not in ('work', 'paid', 'unpaid'):
                raise ValidationError('Select Worked, Paid break or Unpaid break.')
            last = b
        if not any(p['kind'] == 'work' for p in periods):
            raise ValidationError('A working day needs at least one Worked period.')
        resolved = []
        for rule in rules:
            op, anchor = rule.get('operation'), rule.get('anchor')
            if op not in ('first_in', 'final_out', 'in', 'out') or anchor not in ('midnight', 'shift_end'):
                raise ValidationError('Invalid adjustment rule operation or anchor.')
            a, b, target = (seconds(rule.get(k)) for k in ('start_seconds', 'end_seconds', 'target_seconds'))
            if b < a:
                raise ValidationError('Adjustment window end must follow its start.')
            offset = last if anchor == 'shift_end' else 0
            a, b, target = a + offset, b + offset, target + offset
            for old_op, x, y, replacement in resolved:
                if op.endswith('in') == old_op.endswith('in') and a <= y and b >= x and target != replacement:
                    raise ValidationError('Conflicting adjustment rules can match the same punch and produce different times.')
            resolved.append((op, a, b, target))
    if seen != set(range(7)):
        raise ValidationError('Assign every weekday, including rest days.')
    return groups


def snapshot(shift):
    return {'name': shift.name, 'effective_from': shift.effective_from.isoformat(), 'grace_seconds': shift.grace_seconds,
            'timezone': shift.timezone, 'archived': shift.archived,
            'groups': [{'name': g.name, 'weekdays': g.weekdays, 'rest_day': g.rest_day,
                        'periods': list(g.periods.values('kind', 'start_seconds', 'end_seconds')),
                        'rules': list(g.rules.values('operation', 'anchor', 'start_seconds', 'end_seconds', 'target_seconds'))}
                       for g in shift.schedules.all()]}


def audit(actor, effective, action, before, after, **relations):
    return ConfigurationChange.objects.create(actor=actor, actor_name=str(actor), effective=effective,
                                               action=action, before=before, after=after, **relations)


@transaction.atomic
def save_shift(instance, cleaned, actor, token):
    if instance.pk:
        shift = Shift.objects.select_for_update().get(pk=instance.pk)
        if shift.archived or shift.edit_token != token:
            raise ValidationError('This shift changed or was archived. Reload before saving.')
        before = snapshot(shift)
    else:
        shift, before = instance, {}
    groups = validate_groups(cleaned['configuration'])
    for name in ('name', 'effective_from', 'grace_seconds', 'timezone'):
        setattr(shift, name, cleaned[name])
    shift.full_clean()
    shift.edit_token += 1
    shift.save()
    shift.schedules.all().delete()
    for i, group in enumerate(groups):
        schedule = ShiftSchedule.objects.create(shift=shift, name=group['name'], weekdays=group['weekdays'], rest_day=bool(group.get('rest_day')), position=i)
        SchedulePeriod.objects.bulk_create([SchedulePeriod(schedule=schedule, **{k: p[k] for k in ('kind', 'start_seconds', 'end_seconds')}) for p in group.get('periods', [])])
        TimeAdjustmentRule.objects.bulk_create([TimeAdjustmentRule(schedule=schedule, **{k: p[k] for k in ('operation', 'anchor', 'start_seconds', 'end_seconds', 'target_seconds')}) for p in group.get('rules', [])])
    audit(actor, shift.effective_from, 'Save shift', before, snapshot(shift), shift=shift)
    return shift
