import copy
import json
from datetime import date
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from .models import Shift, ShiftAssignment, BiometricIdentity, ConfigurationChange
from .configuration import validate_groups, save_shift, snapshot
from .participation import save_employee


def regular():
    def working(name,days,end):
        return {'name':name,'weekdays':days,'rest_day':False,
                'periods':[{'kind':kind,'start_seconds':a,'end_seconds':b} for kind,a,b in [
                    ('work',25200,32400),('paid',32400,33300),('work',33300,43200),('unpaid',43200,46800),
                    ('work',46800,54000),('paid',54000,54900),('work',54900,end)]],
                'rules':[{'operation':'first_in','anchor':'midnight','start_seconds':18000,'end_seconds':25200,'target_seconds':25200},
                         {'operation':'final_out','anchor':'shift_end','start_seconds':0,'end_seconds':7200,'target_seconds':0}]}
    return [working('Monday–Thursday',[0,1,2,3],64800),working('Friday',[4],57600),{'name':'Rest','weekdays':[5,6],'rest_day':True,'periods':[],'rules':[]}]


class ConfigurationTests(TestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('admin','admin@example.test','password')
        self.worker=get_user_model().objects.create_user('worker',password='password')
        self.data={'name':'Regular','effective_from':date(2025,9,1),'grace_seconds':0,'timezone':'Asia/Manila','configuration':regular()}
        self.shift=save_shift(Shift(),self.data,self.admin,0)
        self.client.force_login(self.admin)

    def test_normal_user_does_not_gain_staff_and_participation_does_not_enable_login(self):
        self.assertFalse(self.worker.is_staff)
        self.worker.is_active=False;self.worker.save()
        data={'user':self.worker,'source':'device-one','identifier':'000000017','shift':self.shift,'effective':date(2025,9,1),'active':True,'end':None,'edit_token':0}
        save_employee(data,self.admin)
        self.worker.refresh_from_db()
        self.assertTrue(self.worker.timekeeping_enabled)
        self.assertFalse(self.worker.is_active)
        self.assertFalse(self.worker.is_staff)
        data.update(active=False,end=date(2025,9,30),edit_token=1)
        save_employee(data,self.admin)
        self.assertEqual(self.worker.shift_assignments.count(),1)
        self.assertEqual(self.worker.biometric_identities.get().identifier,'000000017')

    def test_regular_configuration_has_48_hours_and_immutable_audit_snapshot(self):
        old=copy.deepcopy(snapshot(self.shift))
        total=sum(len(g['weekdays'])*sum(p['end_seconds']-p['start_seconds'] for p in g['periods'] if p['kind']!='unpaid') for g in old['groups'])
        self.assertEqual(total,48*3600)
        self.data['name']='Regular updated';self.data['effective_from']=date(2025,10,1)
        save_shift(self.shift,self.data,self.admin,1)
        self.assertEqual(ConfigurationChange.objects.order_by('pk').first().after,old)
        with self.assertRaises(ValidationError):save_shift(self.shift,self.data,self.admin,1)

    def test_invalid_days_gaps_and_rule_conflicts(self):
        for mutate in [lambda g:g[1]['weekdays'].append(0),lambda g:g[0]['periods'][1].update(start_seconds=32460),
                       lambda g:g[0]['rules'].append({'operation':'in','anchor':'midnight','start_seconds':20000,'end_seconds':25000,'target_seconds':26000})]:
            groups=regular();mutate(groups)
            with self.assertRaises(ValidationError):validate_groups(groups)
        self.assertEqual(len(validate_groups(regular())),3)

    def test_same_identifier_across_devices_and_conflicting_assignment_rollback(self):
        data={'user':self.worker,'source':'old','identifier':'000000017','shift':self.shift,'effective':date(2025,9,1),'active':True,'end':None,'edit_token':0}
        save_employee(data,self.admin)
        other=get_user_model().objects.create_user('other')
        data.update(user=other,source='new',edit_token=0)
        save_employee(data,self.admin)
        self.assertEqual(BiometricIdentity.objects.filter(identifier='000000017').count(),2)
        data.update(source='old',edit_token=1)
        with self.assertRaises(ValidationError):save_employee(data,self.admin)
        self.assertEqual(other.biometric_identities.count(),1)

    def test_views_and_modal_validation(self):
        for route in [reverse('timekeeping:settings'), reverse('timekeeping:settings')+'?section=schedules',reverse('timekeeping:shift-edit',args=[self.shift.pk]),reverse('timekeeping:employee-add')]:
            self.assertEqual(self.client.get(route).status_code,200,route)
        response=self.client.post(reverse('timekeeping:employee-add'),{},HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,422)
        self.assertContains(response,'data-modal-title',status_code=422)
        response=self.client.get(reverse('timekeeping:settings')+'?section=schedules')
        self.assertNotContains(response,'?section=schedules?')
        response=self.client.get(reverse('timekeeping:shift-edit',args=[self.shift.pk]))
        self.assertContains(response,'href="'+reverse('timekeeping:settings')+'?section=schedules"')
        self.assertEqual(response.context['ui_breadcrumbs'][-1]['title'],self.shift.name)
        self.assertEqual(response.context['ui_breadcrumbs'][-2]['link'],reverse('timekeeping:settings')+'?section=schedules')
        self.assertContains(response,'class="tk-shift-content"')
        self.client.force_login(self.worker)
        self.assertIn(self.client.get(reverse('timekeeping:settings')).status_code,[302,403])
        self.assertIn(self.client.post(reverse('timekeeping:shift-edit',args=[self.shift.pk]),{}).status_code,[302,403])

    def test_referenced_shift_archives_and_unused_deletes_with_history(self):
        ShiftAssignment.objects.create(user=self.worker,shift=self.shift,start=date(2025,9,1))
        self.client.post(reverse('timekeeping:shift-remove',args=[self.shift.pk]))
        self.shift.refresh_from_db();self.assertTrue(self.shift.archived)
        self.assertEqual(self.client.post(reverse('timekeeping:shift-edit',args=[self.shift.pk]),{}).status_code,403)
        self.data['name']='Unused';unused=save_shift(Shift(),self.data,self.admin,0)
        self.client.post(reverse('timekeeping:shift-remove',args=[unused.pk]))
        self.assertFalse(Shift.objects.filter(pk=unused.pk).exists())
        self.assertTrue(ConfigurationChange.objects.filter(action='Delete shift',before__name='Unused').exists())

    def test_failed_save_keeps_existing_schedule_and_assignment_history(self):
        prior=snapshot(self.shift);self.data['configuration'][0]['periods'].pop()
        # Last period removal still contiguous, but missing Friday weekday must reject.
        self.data['configuration'][1]['weekdays']=[]
        with self.assertRaises(ValidationError):save_shift(self.shift,self.data,self.admin,1)
        self.shift.refresh_from_db();self.assertEqual(snapshot(self.shift),prior)

    def test_dated_assignment_changes_preserve_prior_default(self):
        data={'user':self.worker,'source':'old','identifier':'000000017','shift':self.shift,'effective':date(2025,9,1),'active':True,'end':None,'edit_token':0}
        save_employee(data,self.admin)
        self.data['name']='Night';other=save_shift(Shift(),self.data,self.admin,0)
        data.update(shift=other,effective=date(2025,10,1),edit_token=1)
        save_employee(data,self.admin)
        old=self.worker.shift_assignments.get(shift=self.shift)
        self.assertEqual(old.end,date(2025,9,30))
        self.assertEqual(self.worker.shift_assignments.get(end__isnull=True).shift,other)

    def test_full_shift_post_and_overnight_configuration(self):
        payload={'name':'Posted','effective_from':'2025-09-01','grace_minutes':0,'timezone':'Asia/Manila','configuration':json.dumps(regular()),'edit_token':0}
        response=self.client.post(reverse('timekeeping:shift-add'),payload)
        self.assertEqual(response.status_code,302)
        self.assertTrue(Shift.objects.filter(name='Posted').exists())
        night=[{'name':'Night','weekdays':list(range(7)),'rest_day':False,'periods':[{'kind':'work','start_seconds':79200,'end_seconds':108000}],'rules':[{'operation':'final_out','anchor':'shift_end','start_seconds':0,'end_seconds':7200,'target_seconds':0}]}]
        self.assertEqual(validate_groups(night),night)

    def test_employee_modal_save_and_csrf(self):
        from django.test import Client
        payload={'user':self.worker.pk,'source':'device-one','identifier':'000000017','shift':self.shift.pk,'effective':'2025-09-01','active':'on','edit_token':0}
        response=self.client.post(reverse('timekeeping:employee-add'),payload,HTTP_HX_REQUEST='true')
        self.assertEqual(response.status_code,204)
        self.assertIn('ui-modal-saved',response['HX-Trigger'])
        self.assertEqual(self.client.get(reverse('timekeeping:employee-edit',args=[self.worker.pk]),HTTP_HX_REQUEST='true').status_code,200)
        csrf=Client(enforce_csrf_checks=True);csrf.force_login(self.admin)
        self.assertEqual(csrf.post(reverse('timekeeping:employee-add'),payload).status_code,403)

    def test_employee_editor_uses_shared_local_tabs_history_and_date_layout(self):
        payload={'user':self.worker.pk,'source':'device-one','identifier':'000000017','shift':self.shift.pk,'effective':'2025-09-01','active':'on','edit_token':0}
        self.client.post(reverse('timekeeping:employee-add'),payload,HTTP_HX_REQUEST='true')
        response=self.client.get(reverse('timekeeping:employee-edit',args=[self.worker.pk]),HTTP_HX_REQUEST='true')
        self.assertTemplateUsed(response,'components/history/change_history.html')
        self.assertContains(response,'data-modal-size="wide"')
        self.assertTemplateUsed(response,'components/navigation/tabs.html')
        self.assertContains(response,"x-data=\"{activeTab: 'details'}\"")
        self.assertContains(response,'id="employee-details-panel" class="tk-employee-details" role="tabpanel"')
        self.assertContains(response,'id="employee-changes-panel" role="tabpanel"')
        self.assertContains(response,"x-on:click.prevent=\"activeTab = 'changes'\"")
        self.assertNotContains(response,'ui-editor-history-collapse')
        self.assertNotContains(response,'ui-editor-history-layout')
        self.assertContains(response,'ui-editor-date-pair')
        self.assertContains(response,'Effective until (if inactive)')
        self.assertContains(response,'Is active')
        self.assertContains(response,'ui-audit-diff')
        self.assertContains(response,'Change history (1)')
        self.assertNotContains(response,'ui-editor-actions')
        self.assertContains(response,'000000017')
        self.assertNotContains(response,'Login access is managed separately.')
        self.assertNotContains(response,'Participation end date')
        self.assertNotContains(response,'Active in timekeeping')

    def test_shift_editor_reuses_fields_local_forms_and_history(self):
        self.data['name']='Updated regular'
        self.data['grace_seconds']=60
        save_shift(self.shift,self.data,self.admin,1)
        response=self.client.get(reverse('timekeeping:shift-edit',args=[self.shift.pk]))
        for template in ('components/forms/editor_field.html','components/forms/local_editor.html',
                         'components/forms/modal_actions.html','components/forms/icon_button.html',
                         'components/forms/choice_group.html','components/history/change_history.html'):
            self.assertTemplateUsed(response,template)
        self.assertContains(response,'>Name *</label>')
        self.assertContains(response,'data-ui-local-errors')
        self.assertContains(response,'ui-history-icon')
        self.assertContains(response,'Before')
        self.assertContains(response,'60 seconds')
        self.assertContains(response,'0 seconds')
        self.assertContains(response,'Paid break: 09:00:00–09:15:00')
        self.assertContains(response,'class="tk-shift-content"')
        invalid=self.client.post(reverse('timekeeping:shift-edit',args=[self.shift.pk]),{})
        self.assertContains(invalid,'role="alert"',status_code=422)

    def test_shift_confirmation_has_one_page_heading_and_no_repeated_modal_heading(self):
        route=reverse('timekeeping:shift-remove',args=[self.shift.pk])
        partial=self.client.get(route,HTTP_HX_REQUEST='true')
        self.assertNotContains(partial,'<h2>')
        page=self.client.get(route)
        self.assertContains(page,'<h1 class="ui-record-title">Delete shift</h1>',count=1)

    def test_shift_history_uses_retained_names_and_escapes_snapshot_text(self):
        self.data['name']='<script>Shift</script>'
        save_shift(self.shift,self.data,self.admin,1)
        response=self.client.get(reverse('timekeeping:shift-edit',args=[self.shift.pk]))
        self.assertContains(response,'&lt;script&gt;Shift&lt;/script&gt;')
        self.assertNotContains(response,'<script>Shift</script>')
        self.assertEqual(response.context['history'][0]['changes'][0],
                         {'field':'Name','before':'Regular','after':'<script>Shift</script>'})
