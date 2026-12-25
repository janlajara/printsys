"""Timekeeping configuration, preserved import evidence and revision-specific inputs."""
from django.conf import settings
from django.db import models
from django.db.models import Q


class Shift(models.Model):
    name = models.CharField(max_length=100, unique=True)
    effective_from = models.DateField()
    grace_seconds = models.PositiveIntegerField(default=0)
    timezone = models.CharField(max_length=64, default='Asia/Manila')
    archived = models.BooleanField(default=False)
    edit_token = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.name


class ShiftSchedule(models.Model):
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE, related_name='schedules')
    name = models.CharField(max_length=100)
    weekdays = models.JSONField(default=list)
    rest_day = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'pk']


class SchedulePeriod(models.Model):
    schedule = models.ForeignKey(ShiftSchedule, on_delete=models.CASCADE, related_name='periods')
    kind = models.CharField(max_length=16, choices=[('work', 'Worked'), ('paid', 'Paid break'), ('unpaid', 'Unpaid break')])
    start_seconds = models.PositiveIntegerField()
    end_seconds = models.PositiveIntegerField()

    class Meta:
        ordering = ['start_seconds', 'pk']
        constraints = [models.CheckConstraint(condition=Q(end_seconds__gt=models.F('start_seconds')), name='tk_period_positive')]


class TimeAdjustmentRule(models.Model):
    schedule = models.ForeignKey(ShiftSchedule, on_delete=models.CASCADE, related_name='rules')
    operation = models.CharField(max_length=12, choices=[('first_in', 'Shift start IN'), ('final_out', 'Final OUT'), ('in', 'Any IN'), ('out', 'Any OUT')])
    anchor = models.CharField(max_length=12, choices=[('midnight', 'Local midnight'), ('shift_end', 'Shift end')])
    start_seconds = models.PositiveIntegerField()
    end_seconds = models.PositiveIntegerField()
    target_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(end_seconds__gte=models.F('start_seconds')), name='tk_rule_window_order')]


class BiometricIdentity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='biometric_identities')
    source = models.SlugField(max_length=100, help_text='Stable device/source key; replacement devices use a different key.')
    identifier = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['source', 'identifier'], name='tk_identity_unique_source')]


class ShiftAssignment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='shift_assignments')
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, related_name='assignments')
    start = models.DateField()
    end = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['-start', '-pk']
        constraints = [models.CheckConstraint(condition=Q(end__isnull=True) | Q(end__gte=models.F('start')), name='tk_assignment_dates'),
                       models.UniqueConstraint(fields=['user'], condition=Q(end__isnull=True), name='tk_one_open_assignment')]


class ConfigurationChange(models.Model):
    shift = models.ForeignKey(Shift, null=True, blank=True, on_delete=models.SET_NULL, related_name='changes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='timekeeping_changes')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    actor_name = models.CharField(max_length=200)
    at = models.DateTimeField(auto_now_add=True)
    effective = models.DateField()
    action = models.CharField(max_length=30)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)

    class Meta:
        ordering = ['-at', '-pk']

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError('Configuration history is immutable.')
        super().save(*args, **kwargs)


class ImmutableRecord:
    """Application-level guard; services never update retained snapshot records."""
    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValueError('Retained evidence and snapshots are immutable.')
        super().save(*args, **kwargs)


class ImportProfile(models.Model):
    name = models.CharField(max_length=100, unique=True)
    settings = models.JSONField(default=dict)
    edit_token = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.name


class AttendanceReport(models.Model):
    start = models.DateField()
    end = models.DateField()
    current_revision = models.ForeignKey('ReportRevision', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(end__gte=models.F('start')), name='tk_report_dates')]
        ordering = ['-start', '-pk']

    def __str__(self):
        return f'{self.start:%d %b %Y} – {self.end:%d %b %Y}'


class ReportRevision(models.Model):
    report = models.ForeignKey(AttendanceReport, on_delete=models.PROTECT, related_name='revisions')
    number = models.PositiveIntegerField()
    state = models.CharField(max_length=12, choices=[('draft','Draft'),('published','Published'),('discarded','Discarded')], default='draft')
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT)
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField(blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    edit_token = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['report','number'], name='tk_report_version'),
                       models.UniqueConstraint(fields=['report'], condition=Q(state='draft'), name='tk_one_draft')]
        ordering = ['-number']

    def __str__(self):
        return f'{self.get_state_display()} v{self.number}'

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk,state='published').exists():
            raise ValueError('Published versions are immutable; create a new draft.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.state=='published':
            raise ValueError('Published versions cannot be deleted.')
        return super().delete(*args, **kwargs)


class ReportScheduleSnapshot(ImmutableRecord, models.Model):
    revision = models.ForeignKey(ReportRevision, on_delete=models.PROTECT, related_name='schedule_snapshots')
    shift = models.ForeignKey(Shift, null=True, on_delete=models.PROTECT)
    fingerprint = models.CharField(max_length=64)
    payload = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['revision','fingerprint'], name='tk_snapshot_per_revision')]


class AttendanceDay(ImmutableRecord, models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    work_date = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','work_date'], name='tk_employee_work_date')]


class ReportDayInput(models.Model):
    revision = models.ForeignKey(ReportRevision, on_delete=models.PROTECT, related_name='days')
    day = models.ForeignKey(AttendanceDay, on_delete=models.PROTECT)
    employee_snapshot = models.JSONField()
    schedule_snapshot = models.ForeignKey(ReportScheduleSnapshot, null=True, on_delete=models.PROTECT)
    allocation_issues = models.JSONField(default=list)
    edit_token = models.PositiveIntegerField(default=0)

    def save(self, *args, **kwargs):
        if self.revision.state=='published' or (self.pk and type(self).objects.filter(pk=self.pk,revision__state='published').exists()):
            raise ValueError('Published day inputs are immutable.')
        super().save(*args, **kwargs)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['revision','day'], name='tk_revision_day')]


class AttendanceImport(models.Model):
    token = models.UUIDField(unique=True, editable=False)
    profile = models.ForeignKey(ImportProfile, null=True, on_delete=models.SET_NULL, related_name='imports')
    format_snapshot = models.JSONField()
    filename = models.CharField(max_length=255)
    original_file = models.BinaryField()
    file_hash = models.CharField(max_length=64, db_index=True)
    dataset_hash = models.CharField(max_length=64, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    committed_at = models.DateTimeField(null=True)
    start = models.DateField()
    end = models.DateField()
    filter_basis = models.CharField(max_length=24, default='originating_work_date')
    status = models.CharField(max_length=12, default='preview', choices=[('preview','Preview'),('committed','Imported')])
    context_fingerprint = models.CharField(max_length=64)
    counts = models.JSONField(default=dict)
    skipped_acknowledged = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if self.pk:
            original=type(self).objects.get(pk=self.pk)
            if original.status=='committed':
                raise ValueError('Committed imports are immutable.')
            fixed=('format_snapshot','filename','original_file','file_hash','dataset_hash','actor_id','start','end','filter_basis','context_fingerprint','token')
            changed=[k for k in fixed if (bytes(getattr(original,k))!=bytes(getattr(self,k)) if k=='original_file' else getattr(original,k)!=getattr(self,k))]
            if changed:
                raise ValueError('Import evidence cannot be changed after preview: '+', '.join(changed))
        super().save(*args, **kwargs)

    class Meta:
        ordering = ['-created_at']


class Punch(models.Model):
    identity = models.ForeignKey(BiometricIdentity, on_delete=models.PROTECT)
    source = models.CharField(max_length=100)
    identifier = models.CharField(max_length=100)
    timestamp = models.DateTimeField(db_index=True)
    direction = models.CharField(max_length=3, null=True, choices=[('in','IN'),('out','OUT')])
    device_event_id = models.CharField(max_length=200, blank=True)
    evidence_key = models.CharField(max_length=64, unique=True)
    first_row = models.OneToOneField('ImportRow', on_delete=models.PROTECT, related_name='first_punch')

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError('Original punches are immutable.')
        super().save(*args, **kwargs)


class ImportRow(models.Model):
    batch = models.ForeignKey(AttendanceImport, on_delete=models.PROTECT, related_name='rows')
    number = models.PositiveIntegerField()
    raw = models.TextField()
    extracted = models.JSONField(default=dict)
    identity = models.ForeignKey(BiometricIdentity, null=True, on_delete=models.PROTECT)
    timestamp = models.DateTimeField(null=True)
    work_date = models.DateField(null=True)
    allocation = models.JSONField(default=dict)
    status = models.CharField(max_length=24)
    issues = models.JSONField(default=list)
    punch = models.ForeignKey(Punch, null=True, on_delete=models.PROTECT, related_name='import_rows')
    duplicate_of = models.ForeignKey('self', null=True, on_delete=models.PROTECT)
    evidence_key = models.CharField(max_length=64, blank=True)

    def save(self, *args, **kwargs):
        if self.pk:
            original=type(self).objects.select_related('batch').get(pk=self.pk)
            if original.batch.status=='committed':
                raise ValueError('Committed import rows are immutable.')
            fixed=('batch_id','number','raw','extracted','timestamp','identity_id','work_date','allocation','evidence_key')
            if any(getattr(original,k)!=getattr(self,k) for k in fixed):
                raise ValueError('Original import rows cannot be changed.')
        super().save(*args, **kwargs)

    class Meta:
        ordering = ['number']
        constraints = [models.UniqueConstraint(fields=['batch','number'], name='tk_batch_row')]


class ReportPunchInput(models.Model):
    day_input = models.ForeignKey(ReportDayInput, on_delete=models.PROTECT, related_name='punches')
    punch = models.ForeignKey(Punch, on_delete=models.PROTECT)
    original = models.JSONField()
    effective_timestamp = models.DateTimeField()
    effective_direction = models.CharField(max_length=3, null=True)
    direction_origin = models.CharField(max_length=12, default='undirected')
    excluded = models.BooleanField(default=False)
    review_flags = models.JSONField(default=list)

    def save(self, *args, **kwargs):
        if self.day_input.revision.state=='published' or (self.pk and type(self).objects.filter(pk=self.pk,day_input__revision__state='published').exists()):
            raise ValueError('Published punch inputs are immutable.')
        super().save(*args, **kwargs)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['day_input','punch'], name='tk_day_punch_input')]


class ImportReportImpact(models.Model):
    batch = models.ForeignKey(AttendanceImport, on_delete=models.PROTECT, related_name='impacts')
    key = models.CharField(max_length=30)
    report = models.ForeignKey(AttendanceReport, null=True, on_delete=models.PROTECT)
    target_revision = models.ForeignKey(ReportRevision, null=True, on_delete=models.PROTECT)
    selected = models.BooleanField(default=False)
    new_start = models.DateField(null=True)
    new_end = models.DateField(null=True)
    outcome = models.CharField(max_length=100)
    added_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    row_numbers = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['batch','key'], name='tk_batch_impact')]


class ImportCommitLock(models.Model):
    """Serialize range creation and import commits, including first-report races."""
    key = models.PositiveSmallIntegerField(primary_key=True, default=1)
