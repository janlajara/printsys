from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from .models import BiometricIdentity, Shift, ShiftAssignment
from .configuration import audit


def employee_snapshot(user):
    return {'active': user.timekeeping_enabled, 'start': str(user.timekeeping_start or ''), 'end': str(user.timekeeping_end or ''),
            'identities': list(user.biometric_identities.values('source', 'identifier')),
            'assignments': [{'shift': a.shift_id, 'start': str(a.start), 'end': str(a.end or '')} for a in user.shift_assignments.all()]}


@transaction.atomic
def save_employee(data, actor):
    user = get_user_model().objects.select_for_update().get(pk=data['user'].pk)
    if user.timekeeping_edit_token != data['edit_token']:
        raise ValidationError('This employee changed. Reload before saving.')
    shift = Shift.objects.select_for_update().get(pk=data['shift'].pk)
    current = user.shift_assignments.filter(end__isnull=True).first()
    if shift.archived and (not current or current.shift_id != shift.pk):
        raise ValidationError('Archived shifts cannot receive new assignments.')
    before = employee_snapshot(user)
    # Keep past mappings; changing a device mapping must not rewrite original evidence.
    identity = BiometricIdentity.objects.filter(source=data['source'], identifier=data['identifier']).first()
    if identity and identity.user_id != user.pk:
        raise ValidationError('This device identifier belongs to another user.')
    BiometricIdentity.objects.get_or_create(user=user, source=data['source'], identifier=data['identifier'])
    if not current or current.shift_id != shift.pk:
        if current:
            if data['effective'] <= current.start:
                raise ValidationError('A changed assignment must start after the existing assignment. Historical assignments are retained.')
            current.end = data['effective'] - timedelta(days=1)
            current.save(update_fields=['end'])
        if user.shift_assignments.filter(start__gte=data['effective']).exists():
            raise ValidationError('This effective date conflicts with assignment history.')
        ShiftAssignment.objects.create(user=user, shift=shift, start=data['effective'])
    user.timekeeping_start = user.timekeeping_start or data['effective']
    user.timekeeping_enabled = data['active']
    user.timekeeping_end = data['end'] if not data['active'] else None
    user.timekeeping_edit_token += 1
    user.save(update_fields=['timekeeping_start', 'timekeeping_enabled', 'timekeeping_end', 'timekeeping_edit_token'])
    audit(actor, data['effective'], 'Save participation', before, employee_snapshot(user), user=user)
    return user
