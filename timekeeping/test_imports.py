import copy
from datetime import date, datetime, timezone
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, SimpleTestCase
from django.urls import reverse
from .configuration import save_shift, snapshot
from .participation import save_employee
from .parsing import DEFAULT_SETTINGS, PRESETS, parse_file, validate_settings
from .importing import preview_import, commit_import, ImportContext, new_report, grouped_rows
from .models import (ImportProfile, AttendanceImport, ImportRow, Punch, Shift, AttendanceReport,
    ReportRevision, ReportDayInput, ReportPunchInput, ImportReportImpact)
from .tests import regular


class ParsingTests(SimpleTestCase):
    def test_two_layouts_preserve_identifier_undirected_seconds_and_utc(self):
        a=parse_file(b'000000017\t2025-09-16 07:01:30\n',DEFAULT_SETTINGS)[0]
        b=parse_file(b'id,date,time\n000000017,2025-09-16,07:01:30\n',PRESETS['csv'])[1]
        self.assertEqual(a['timestamp'],datetime(2025,9,15,23,1,30,tzinfo=timezone.utc))
        self.assertEqual(a['extracted'],b['extracted'])
        self.assertEqual(a['extracted']['identifier'],'000000017')
        self.assertIsNone(a['extracted']['direction'])

    def test_actual_glog_shape_and_extra_header_columns(self):
        sample=b'No\t\tMchn\tEnNo\t\tName\t\tDateTime\r\n1\t1\t000000017\t Padded name \t2025/09/16  07:01\r\n'
        rows=parse_file(sample,PRESETS['biometric'])
        self.assertEqual(rows[0]['status'],'header')
        self.assertEqual(rows[1]['status'],'parsed')
        self.assertEqual(rows[1]['raw'],sample.decode().splitlines(keepends=True)[1])
        self.assertEqual(rows[1]['extracted']['identifier'],'000000017')

    def test_quoted_multiline_raw_and_physical_row_numbers(self):
        rows=parse_file(b'000000017,2025-09-16 07:00:00,"note\nmore"\n000000017,2025-09-16 18:00:00,end\n',{**DEFAULT_SETTINGS,'delimiter':'comma'})
        self.assertEqual([r['number'] for r in rows],[1,3])
        self.assertIn('note\nmore',rows[0]['raw'])

    def test_invalid_rows_keep_raw_and_do_not_invent_missing_values(self):
        rows=parse_file(b'000000017\tbad\n\nmissing-column\n',DEFAULT_SETTINGS)
        self.assertEqual([r['status'] for r in rows],['invalid','blank','invalid'])
        self.assertEqual(rows[0]['raw'],'000000017\tbad\n')
        self.assertIsNone(rows[0]['timestamp'])

    def test_dst_ambiguity_and_nonexistent_times_are_rejected(self):
        settings={**DEFAULT_SETTINGS,'timezone':'America/New_York'}
        for value in ('2025-11-02 01:30:00','2025-03-09 02:30:00'):
            row=parse_file(f'17\t{value}\n'.encode(),settings)[0]
            self.assertEqual(row['status'],'invalid')
            self.assertIn('Ambiguous or nonexistent',row['issues'][0])

    def test_direction_is_extracted_only_when_explicitly_configured(self):
        config={**DEFAULT_SETTINGS,'direction_mode':'column','direction_column':3}
        rows=parse_file(b'17\t2025-09-16 07:00:00\tIN\n17\t2025-09-16 18:00:00\tunknown',config)
        self.assertEqual(rows[0]['extracted']['direction'],'in')
        self.assertEqual(rows[1]['status'],'invalid')
        with self.assertRaises(ValidationError): validate_settings({**config,'out_values':'IN'})

    def test_limits_encoding_and_incomplete_configuration(self):
        for settings in ({**DEFAULT_SETTINGS,'identifier_column':0},{**DEFAULT_SETTINGS,'timestamp_pattern':'%H:%M'},{**DEFAULT_SETTINGS,'timezone':'bad'}):
            with self.assertRaises(ValidationError):validate_settings(settings)
        with self.assertRaises(ValidationError):parse_file(b'\xff',DEFAULT_SETTINGS)
        with patch('timekeeping.parsing.MAX_ROWS',1):
            with self.assertRaises(ValidationError):parse_file(b'a\tx\nb\ty',DEFAULT_SETTINGS)


    def test_configurable_quoting_and_embedded_non_newline_control_preserve_rows(self):
        settings={**DEFAULT_SETTINGS,'delimiter':'comma','quote_character':'single'}
        rows=parse_file(b"'000000017','2025-09-16 07:00:00','name, quoted'\n",settings)
        self.assertEqual(rows[0]['extracted']['identifier'],'000000017')
        self.assertEqual(rows[0]['status'],'parsed')
        raw=b'000000017,2025-09-16 07:00:00,"name\x0bmore"\n000000017,2025-09-16 18:00:00,end\n'
        rows=parse_file(raw,{**DEFAULT_SETTINGS,'delimiter':'comma'})
        self.assertEqual([r['number'] for r in rows],[1,2])
        self.assertEqual(''.join(r['raw'] for r in rows).encode(),raw)


class ImportTests(TestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('admin','admin@example.test','password')
        self.worker=get_user_model().objects.create_user('employee')
        self.shift=save_shift(Shift(),{'name':'Regular','effective_from':date(2025,9,1),'grace_seconds':0,'timezone':'Asia/Manila','configuration':regular()},self.admin,0)
        save_employee({'user':self.worker,'source':'main-device','identifier':'000000017','shift':self.shift,'effective':date(2025,9,1),'active':True,'end':None,'edit_token':0},self.admin)
        self.profile=ImportProfile.objects.create(name='TSV',settings=DEFAULT_SETTINGS)
        self.client.force_login(self.admin)

    def preview(self,text='000000017\t2025-09-16 07:01:30\n000000017\t2025-09-16 18:00:00\n',start=date(2025,9,16),end=date(2025,9,16)):
        return preview_import(self.profile,text.encode(),'test.txt',start,end,self.admin)

    def make_report(self,start,end,published=False):
        report,revision=new_report(start,end,self.admin,ImportContext('main-device'))
        if published:
            revision.state='published';revision.save(update_fields=['state'])
        return report,revision

    def test_logs_only_retains_every_row_and_does_not_create_a_report(self):
        text='header\n000000017\t2025-09-16 07:01:30\nunknown\t2025-09-16 09:00:00\n000000017\tbad\n000000017\t2025-09-17 07:00:00\n'
        batch=self.preview(text)
        with self.assertRaises(ValidationError):commit_import(batch.pk,self.admin,[])
        self.assertFalse(Punch.objects.exists())
        commit_import(batch.pk,self.admin,[],acknowledge=True)
        batch.refresh_from_db()
        self.assertEqual(bytes(batch.original_file),text.encode())
        self.assertEqual(batch.rows.count(),5)
        self.assertEqual(Punch.objects.count(),1)
        self.assertFalse(AttendanceReport.objects.exists())
        self.assertEqual(batch.status,'committed')

    def test_repeated_same_minute_swipes_survive_and_remain_undirected(self):
        batch=self.preview('000000017\t2025-09-16 07:01:00\n000000017\t2025-09-16 07:01:00\n')
        self.assertEqual(batch.counts['valid'],2)
        commit_import(batch.pk,self.admin,['new'],new_start=batch.start,new_end=batch.end)
        self.assertEqual(Punch.objects.count(),2)
        self.assertEqual(ReportPunchInput.objects.count(),2)
        self.assertTrue(all(p.review_flags for p in ReportPunchInput.objects.all()))
        self.assertFalse(Punch.objects.exclude(direction=None).exists())

    def test_new_range_captures_all_dates_and_no_punch_dates(self):
        batch=self.preview()
        commit_import(batch.pk,self.admin,['new'],new_start=date(2025,9,15),new_end=date(2025,9,19))
        self.assertEqual(ReportDayInput.objects.count(),5)
        self.assertEqual(ReportPunchInput.objects.count(),2)
        self.assertTrue(all(day.schedule_snapshot for day in ReportDayInput.objects.all()))
        commit_import(batch.pk,self.admin,['new'],new_start=batch.start,new_end=batch.end)
        self.assertEqual(AttendanceReport.objects.count(),1)
        self.assertEqual(Punch.objects.count(),2)

    def test_exact_repeat_is_duplicate_even_if_effective_input_was_changed(self):
        batch=self.preview()
        commit_import(batch.pk,self.admin,['new'],new_start=batch.start,new_end=batch.end)
        item=ReportPunchInput.objects.first();item.excluded=True;item.effective_timestamp=datetime(2025,9,16,0,0,tzinfo=timezone.utc);item.save()
        repeated=self.preview()
        self.assertEqual(repeated.counts['duplicates'],2)
        commit_import(repeated.pk,self.admin,[])
        self.assertEqual(Punch.objects.count(),2)
        self.assertEqual(ReportRevision.objects.count(),1)

    def test_partial_cross_file_overlap_is_unresolved_not_merged(self):
        first=self.preview();commit_import(first.pk,self.admin,[])
        second=self.preview('000000017\t2025-09-16 07:01:30\n000000017\t2025-09-16 18:01:00\n')
        self.assertEqual(second.counts['unresolved'],1)
        self.assertEqual(second.counts['valid'],1)
        commit_import(second.pk,self.admin,[],acknowledge=True)
        self.assertEqual(Punch.objects.count(),3)
        self.assertEqual(second.rows.first().status,'unresolved')

    def test_stable_device_event_id_supports_cross_file_repeat(self):
        self.profile.settings={**DEFAULT_SETTINGS,'event_id_column':3};self.profile.save()
        first=self.preview('000000017\t2025-09-16 07:00:00\tdevice-101\n');commit_import(first.pk,self.admin,[])
        second=self.preview('000000017\t2025-09-16 07:00:00\tdevice-101\n000000017\t2025-09-16 18:00:00\tdevice-102\n')
        self.assertEqual(second.counts['duplicates'],1)
        self.assertEqual(second.counts['valid'],1)

    def test_new_report_range_rejects_missing_reversed_noncovering_and_overlap_atomically(self):
        self.make_report(date(2025,9,15),date(2025,9,15))
        batch=self.preview()
        for start,end in ((None,None),(date(2025,9,17),date(2025,9,16)),(date(2025,9,17),date(2025,9,17)),(date(2025,9,15),date(2025,9,16))):
            with self.assertRaises(ValidationError):commit_import(batch.pk,self.admin,['new'],new_start=start,new_end=end)
        self.assertFalse(Punch.objects.exists())
        self.assertEqual(AttendanceReport.objects.count(),1)

    def test_mixed_draft_published_and_new_selected_impacts(self):
        draft,draft_version=self.make_report(date(2025,9,15),date(2025,9,15))
        published,published_version=self.make_report(date(2025,9,16),date(2025,9,16),True)
        batch=self.preview('000000017\t2025-09-15 07:00:00\n000000017\t2025-09-16 07:00:00\n000000017\t2025-09-17 07:00:00\n',date(2025,9,15),date(2025,9,17))
        self.assertEqual({g['key'] for g in grouped_rows(batch)},{f'report-{draft.pk}',f'report-{published.pk}','new'})
        commit_import(batch.pk,self.admin,[f'report-{draft.pk}',f'report-{published.pk}','new'],new_start=date(2025,9,17),new_end=date(2025,9,17))
        draft.refresh_from_db();published.refresh_from_db()
        self.assertEqual(draft.current_revision_id,draft_version.pk)
        self.assertEqual(published.current_revision.number,2)
        self.assertEqual(published.current_revision.state,'draft')
        self.assertEqual(published_version.days.get().punches.count(),0)
        self.assertEqual(ImportReportImpact.objects.filter(batch=batch,selected=True).count(),3)
        self.assertEqual(ReportPunchInput.objects.count(),3)

    def test_unchecked_report_stays_unchanged_and_active_draft_reused(self):
        report,revision=self.make_report(date(2025,9,16),date(2025,9,16),True)
        first=self.preview();commit_import(first.pk,self.admin,[])
        report.refresh_from_db();self.assertEqual(report.current_revision_id,revision.pk)
        second=self.preview('000000017\t2025-09-16 08:00:00\n');commit_import(second.pk,self.admin,[f'report-{report.pk}'])
        report.refresh_from_db();draft_id=report.current_revision_id
        third=self.preview('000000017\t2025-09-16 09:00:00\n');commit_import(third.pk,self.admin,[f'report-{report.pk}'])
        report.refresh_from_db();self.assertEqual(report.current_revision_id,draft_id)
        self.assertEqual(report.revisions.count(),2)
        self.assertEqual(report.current_revision.days.get().punches.count(),2)

    def test_settings_and_report_state_changes_invalidate_preview(self):
        batch=self.preview()
        self.worker.refresh_from_db();self.worker.timekeeping_edit_token+=1;self.worker.save()
        with self.assertRaisesMessage(ValidationError,'changed after Preview'):commit_import(batch.pk,self.admin,[])
        batch=self.preview();self.make_report(date(2025,9,16),date(2025,9,16))
        with self.assertRaisesMessage(ValidationError,'changed after Preview'):commit_import(batch.pk,self.admin,[])
        self.assertFalse(Punch.objects.exists())

    def test_competing_previews_cannot_double_credit(self):
        one=self.preview();two=self.preview()
        commit_import(one.pk,self.admin,[])
        commit_import(two.pk,self.admin,[])
        self.assertEqual(Punch.objects.count(),2)
        two.refresh_from_db();self.assertEqual(two.counts['duplicates'],2)

    def test_batch_snapshot_survives_profile_edit_and_deletion(self):
        batch=self.preview();saved=copy.deepcopy(batch.format_snapshot)
        self.profile.settings={**DEFAULT_SETTINGS,'timezone':'UTC'};self.profile.save()
        commit_import(batch.pk,self.admin,[])
        self.profile.delete();batch.refresh_from_db()
        self.assertIsNone(batch.profile_id)
        self.assertEqual(batch.format_snapshot,saved)
        self.assertEqual(batch.rows.count(),2)

    def test_overnight_work_date_filter_retains_next_day_out(self):
        config=[{'name':'Night','weekdays':list(range(7)),'rest_day':False,
                 'periods':[{'kind':'work','start_seconds':79200,'end_seconds':108000}],'rules':[]}]
        save_shift(self.shift,{'name':'Regular','effective_from':date(2025,9,1),'grace_seconds':0,'timezone':'Asia/Manila','configuration':config},self.admin,1)
        batch=self.preview('000000017\t2025-09-16 22:00:00\n000000017\t2025-09-17 06:00:00\n000000017\t2025-09-17 22:00:00\n')
        self.assertEqual(list(batch.rows.values_list('work_date',flat=True)),[date(2025,9,16),date(2025,9,16),date(2025,9,17)])
        self.assertEqual(batch.counts['valid'],2);self.assertEqual(batch.counts['outside'],1)

    def test_report_schedule_snapshot_survives_live_schedule_edit_and_reopen(self):
        report,revision=self.make_report(date(2025,9,16),date(2025,9,16),True)
        old=copy.deepcopy(revision.days.get().schedule_snapshot.payload)
        changed=regular();changed[0]['periods'][-1]['end_seconds']=61200
        save_shift(self.shift,{'name':'Changed','effective_from':date(2025,9,1),'grace_seconds':0,'timezone':'Asia/Manila','configuration':changed},self.admin,1)
        batch=self.preview('000000017\t2025-09-16 18:30:00\n')
        commit_import(batch.pk,self.admin,[f'report-{report.pk}'])
        report.refresh_from_db()
        self.assertEqual(report.current_revision.days.get().schedule_snapshot.payload,old)
        self.assertEqual(revision.days.get().schedule_snapshot.payload,old)

    def test_test_parsing_does_not_match_create_evidence_or_process_reports(self):
        payload={'name':'Test',**DEFAULT_SETTINGS,'edit_token':0,'operation':'test','test_file':SimpleUploadedFile('sample.txt',b'unknown\t2025-09-16 07:00:00\n')}
        response=self.client.post(reverse('timekeeping:format-add'),{k:v for k,v in payload.items() if v is not None})
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'unknown')
        self.assertNotContains(response,'<th>Validation</th>')
        self.assertNotContains(response,'<th>Report</th>')
        self.assertFalse(AttendanceImport.objects.exists());self.assertFalse(ImportProfile.objects.filter(name='Test').exists())

    def test_upload_preview_commit_and_report_routes(self):
        response=self.client.post(reverse('timekeeping:imports'),{'profile':self.profile.pk,'file':SimpleUploadedFile('sample.txt',b'000000017\t2025-09-16 07:00:00\n'),'start':'2025-09-16','end':'2025-09-16'})
        self.assertEqual(response.status_code,302)
        page=self.client.get(response.url)
        self.assertContains(page,'Import preview')
        self.assertNotContains(page,'<td>NONE</td>')
        self.assertContains(page,'data-ui-row-select')
        self.assertContains(page,'Start date *')
        self.assertTemplateUsed(page,'components/reactive/accordion_table.html')
        batch=AttendanceImport.objects.get()
        result=self.client.post(reverse('timekeeping:imports'),{'operation':'import','batch':batch.token,'selected':['new'],'new_start':'2025-09-16','new_end':'2025-09-16'})
        self.assertEqual(result.status_code,302)
        self.assertContains(self.client.get(result.url),'Import result')
        self.assertEqual(self.client.get(reverse('timekeeping:reports')).status_code,200)
        self.assertContains(self.client.get(reverse('timekeeping:report',args=[AttendanceReport.objects.get().pk])),'Draft v1')
        self.assertEqual(self.client.get(reverse('timekeeping:formats')).status_code,200)

    def test_import_permissions_csrf_and_batch_ownership(self):
        from django.test import Client
        csrf=Client(enforce_csrf_checks=True);csrf.force_login(self.admin)
        self.assertEqual(csrf.post(reverse('timekeeping:imports'),{}).status_code,403)
        batch=self.preview();other=get_user_model().objects.create_superuser('other','other@example.test','password')
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('timekeeping:imports')+'?batch='+str(batch.token)).status_code,404)
        self.worker.is_staff=True;self.worker.save();self.client.force_login(self.worker)
        for name in ('imports','formats','format-add','reports'):
            self.assertEqual(self.client.get(reverse('timekeeping:'+name)).status_code,403)

    def test_committed_evidence_and_published_inputs_reject_model_edits(self):
        batch=self.preview();commit_import(batch.pk,self.admin,['new'],new_start=batch.start,new_end=batch.end)
        batch.refresh_from_db();batch.filename='changed.txt'
        with self.assertRaises(ValueError):batch.save()
        row=batch.rows.first();row.raw='changed'
        with self.assertRaises(ValueError):row.save()
        punch=Punch.objects.first();punch.identifier='changed'
        with self.assertRaises(ValueError):punch.save()
        revision=AttendanceReport.objects.get().current_revision
        revision.state='published';revision.save()
        with self.assertRaises(ValueError):revision.save()
        item=ReportPunchInput.objects.first();item.excluded=True
        with self.assertRaises(ValueError):item.save()
        captured=revision.days.first().schedule_snapshot
        with self.assertRaises(ValueError):captured.save()

    def test_changed_timestamp_presentation_does_not_merge_separate_physical_swipes(self):
        # strptime accepts variable whitespace; normalized multiplicity still counts.
        batch=self.preview('000000017\t2025-09-16 07:01:00\n000000017\t2025-09-16  07:01:00\n')
        commit_import(batch.pk,self.admin,[])
        self.assertEqual(Punch.objects.count(),2)
        repeated=self.preview('000000017\t2025-09-16  07:01:00\n000000017\t2025-09-16 07:01:00\n')
        self.assertEqual(repeated.counts['duplicates'],2)

    def test_malformed_batch_and_version_links_return_404(self):
        self.assertEqual(self.client.get(reverse('timekeeping:imports')+'?batch=invalid').status_code,404)
        report,_=self.make_report(date(2025,9,16),date(2025,9,16))
        self.assertEqual(self.client.get(reverse('timekeeping:report',args=[report.pk])+'?version=invalid').status_code,404)

    def test_format_save_stale_edit_and_used_delete_confirmation(self):
        payload={k:v for k,v in DEFAULT_SETTINGS.items() if v is not None}
        payload.update(name='Created format',edit_token=0)
        saved=self.client.post(reverse('timekeeping:format-add'),payload)
        self.assertEqual(saved.status_code,302)
        detail=self.client.get(saved.url)
        self.assertContains(detail,'href="'+reverse('timekeeping:formats')+'"')
        profile=ImportProfile.objects.get(name='Created format')
        stale=self.client.post(reverse('timekeeping:format-edit',args=[profile.pk]),payload)
        self.assertEqual(stale.status_code,422)
        batch=self.preview();commit_import(batch.pk,self.admin,[])
        confirmation=self.client.get(reverse('timekeeping:format-remove',args=[self.profile.pk]),HTTP_HX_REQUEST='true')
        self.assertContains(confirmation,'Delete format')
        removed=self.client.post(reverse('timekeeping:format-remove',args=[self.profile.pk]))
        self.assertEqual(removed.status_code,302)
        batch.refresh_from_db();self.assertIsNone(batch.profile_id)
        self.assertEqual(batch.rows.count(),2)


from django.test import TransactionTestCase


class ImportConcurrencyTests(TransactionTestCase):
    setUp=ImportTests.setUp
    preview=ImportTests.preview

    def parallel(self,batches,selected,new_start=None,new_end=None):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections, close_old_connections
        barrier=Barrier(2)
        actor_id=self.admin.pk
        def apply(batch):
            close_old_connections()
            try:
                actor=get_user_model().objects.get(pk=actor_id)
                with connections['default'].cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                barrier.wait(timeout=5)
                try:
                    commit_import(batch.pk,actor,selected,new_start=new_start,new_end=new_end)
                    return 'committed'
                except ValidationError:
                    return 'repreview'
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(apply,batches,timeout=15))

    def test_simultaneous_repeat_imports_create_one_set_of_canonical_punches(self):
        batches=[self.preview(),self.preview()]
        self.assertEqual(self.parallel(batches,[]),['committed','committed'])
        self.assertEqual(Punch.objects.count(),2)
        self.assertEqual(AttendanceImport.objects.filter(status='committed').count(),2)
        self.assertEqual(sum(b.counts['duplicates'] for b in AttendanceImport.objects.all()),2)

    def test_simultaneous_new_overlapping_ranges_fail_safely(self):
        batches=[self.preview('000000017\t2025-09-16 07:00:00\n'),self.preview('000000017\t2025-09-16 08:00:00\n')]
        result=self.parallel(batches,['new'],date(2025,9,15),date(2025,9,17))
        self.assertCountEqual(result,['committed','repreview'])
        self.assertEqual(AttendanceReport.objects.count(),1)
        self.assertEqual(Punch.objects.count(),1)
