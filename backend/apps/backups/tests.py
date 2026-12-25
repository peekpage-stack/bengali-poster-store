"""
Comprehensive tests for the PeekPage Backup & Disaster Recovery backend app.
Uses mocked MongoDB admin auth and mocked subprocess/script execution so no
destructive operations touch live databases.
"""

from datetime import timedelta
import json
from unittest.mock import MagicMock, patch

import bcrypt
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from apps.backups.models import (
    BackupAuditEvent,
    BackupNotification,
    BackupRecord,
    BackupRetentionPolicy,
    BackupScheduleConfig,
    BackupStatus,
    BackupType,
    ComponentStatus,
)
from apps.backups.services import (
    compute_retention_plan,
    execute_backup_job,
    sanitize_backup_text,
    validate_backup_id,
)
from apps.backups.views import (
    BackupCleanupView,
    BackupCreateView,
    BackupDeleteView,
    BackupHistoryView,
    BackupOverviewView,
    BackupRestoreView,
    BackupRetentionView,
    BackupScheduleView,
    BackupStatusView,
    BackupSyncReportView,
    BackupSyncStatusView,
    BackupVerifyView,
)


class BackupSystemTests(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.admin_password = 'SuperSecureAdminPassword!99'
        self.admin_user = {
            '_id': 'mongo-admin-1',
            'username': 'root_admin',
            'password': bcrypt.hashpw(self.admin_password.encode('utf-8'), bcrypt.gensalt(rounds=4)).decode('utf-8'),
            'role': 'superadmin',
            'admin_role': 'super_admin',
        }
        self.admin_role = {'id': 'super_admin', 'name': 'Super Admin', 'permissions': ['backups']}

    def _attach_admin(self, req):
        req.admin_user = self.admin_user
        req.admin_role = self.admin_role
        return req

    def _make_record(self, backup_id, *, days_ago=0, status=BackupStatus.COMPLETED, verified=True, size_bytes=1024, protected=False):
        rec = BackupRecord.objects.create(
            backup_id=backup_id,
            backup_type=BackupType.DAILY if hasattr(BackupType, 'DAILY') else BackupType.SCHEDULED,
            status=status,
            postgresql_status=ComponentStatus.COMPLETED,
            mongodb_status=ComponentStatus.COMPLETED,
            media_status=ComponentStatus.COMPLETED,
            vps_status=ComponentStatus.COMPLETED,
            verification_status=ComponentStatus.VERIFIED if verified else ComponentStatus.PENDING,
            size_bytes=size_bytes,
            is_protected=protected,
            triggered_by='scheduler',
        )
        if days_ago:
            BackupRecord.objects.filter(pk=rec.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
            rec.refresh_from_db()
        return rec

    def test_sanitize_backup_text_redacts_secrets(self):
        raw = 'Failed connecting to mongodb://admin:secretpass@host:27017/db password=mysecret token=abc123'
        cleaned = sanitize_backup_text(raw)
        self.assertNotIn('secretpass', cleaned)
        self.assertNotIn('mysecret', cleaned)
        self.assertNotIn('abc123', cleaned)
        self.assertIn('[REDACTED]', cleaned)

    def test_validate_backup_id_rejects_shell_injection(self):
        self.assertTrue(validate_backup_id('pkp-20261222-020000-manual-a1b2c3'))
        self.assertFalse(validate_backup_id('../etc/passwd'))
        self.assertFalse(validate_backup_id('id; rm -rf /'))
        self.assertFalse(validate_backup_id('id && whoami'))
        self.assertFalse(validate_backup_id('a'))

    def test_create_backup_requires_confirmation_and_prevents_duplicates(self):
        req = self._attach_admin(self.factory.post('/api/admin-portal/backups/create/', {}, format='json'))
        with patch.object(BackupCreateView, 'permission_classes', []):
            resp = BackupCreateView.as_view()(req)
        self.assertEqual(resp.status_code, 400)

        self._make_record('pkp-active-0001', status=BackupStatus.BACKING_UP_POSTGRES, verified=False)
        req2 = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/create/', {'confirmed': True}, format='json')
        )
        with patch.object(BackupCreateView, 'permission_classes', []):
            resp2 = BackupCreateView.as_view()(req2)
        self.assertEqual(resp2.status_code, 409)

    def test_create_backup_queues_and_starts_worker(self):
        req = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/create/', {'confirmed': True, 'backup_type': 'manual'}, format='json')
        )
        with patch.object(BackupCreateView, 'permission_classes', []), \
             patch('apps.backups.views.start_multi_destination_backup', return_value=[]) as mock_start, \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp = BackupCreateView.as_view()(req)

        self.assertEqual(resp.status_code, 202)
        self.assertEqual(resp.data['backup']['status'], BackupStatus.QUEUED)
        mock_start.assert_called_once()
        self.assertEqual(BackupAuditEvent.objects.filter(operation='BACKUP_CREATE_REQUESTED').count(), 1)

    def test_execute_backup_job_never_fakes_success_when_unconfigured(self):
        rec = BackupRecord.objects.create(backup_id='pkp-unconf-0001', status=BackupStatus.QUEUED)
        with patch('apps.backups.services.inspect_vps_config', return_value={'status': 'MISSING', 'valid': False, 'message': 'Config missing'}), \
             patch('apps.backups.services.get_admin_logs_collection'):
            execute_backup_job(rec.pk, BackupType.MANUAL, 'root_admin', 'id-1', '127.0.0.1')

        rec.refresh_from_db()
        self.assertEqual(rec.status, BackupStatus.FAILED)
        self.assertEqual(rec.verification_status, ComponentStatus.NOT_APPLICABLE)
        self.assertIn('Config missing', rec.error_summary)
        self.assertTrue(BackupNotification.objects.filter(level='error', backup_id=rec.backup_id, dedup_key='vps_config_error').exists())

    def test_execute_backup_job_records_verified_manifest_success(self):
        rec = BackupRecord.objects.create(backup_id='pkp-success-0001', status=BackupStatus.QUEUED)
        manifest = {
            'backup_id': rec.backup_id,
            'restic_snapshot_id': 'snap123456',
            'application_version': '1.0.0',
            'git_commit': 'abcdef',
            'total_size_bytes': 4096,
            'checksum_manifest_sha256': 'a' * 64,
            'components': {
                'postgresql': {'status': 'completed'},
                'mongodb': {'status': 'completed'},
                'media': {'status': 'completed', 'file_count': 12},
                'source_code': {'status': 'completed'},
                'configuration': {'status': 'completed'},
            },
            'verification': {'status': 'verified'},
        }
        mock_proc = MagicMock(returncode=0, stdout=json.dumps(manifest), stderr='')
        with patch('apps.backups.services.inspect_vps_config', return_value={'status': 'CONFIGURED', 'valid': True, 'message': 'OK'}), \
             patch('apps.backups.services._check_engine_available', return_value=(True, MagicMock(), '/etc/backup.conf', '')), \
             patch('apps.backups.services.subprocess.run', return_value=mock_proc), \
             patch('apps.backups.services.get_storage_metrics', return_value={'low_space_warning': False, 'available_bytes': 10**11, 'used_percent': 20.0, 'total_bytes': 10**12, 'used_bytes': 2*10**10}), \
             patch('apps.backups.services.get_admin_logs_collection'):
            execute_backup_job(rec.pk, BackupType.MANUAL, 'root_admin', 'id-1', '127.0.0.1')

        rec.refresh_from_db()
        self.assertEqual(rec.status, BackupStatus.COMPLETED)
        self.assertEqual(rec.verification_status, ComponentStatus.VERIFIED)
        self.assertEqual(rec.vps_status, ComponentStatus.COMPLETED)
        self.assertEqual(rec.local_sync_status, ComponentStatus.PENDING)
        self.assertEqual(rec.usb_sync_status, ComponentStatus.PENDING)
        self.assertEqual(rec.media_file_count, 12)

    def test_delete_protects_newest_verified_and_requires_password(self):
        newest = self._make_record('pkp-newest-0001', days_ago=0, verified=True)
        older = self._make_record('pkp-older-0001', days_ago=10, verified=True)

        # Wrong password rejected
        req_bad = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{older.backup_id}/delete/', {
                'confirmed': True,
                'confirm_password': 'wrong-password',
            }, format='json')
        )
        with patch.object(BackupDeleteView, 'permission_classes', []), \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp_bad = BackupDeleteView.as_view()(req_bad, backup_id=older.backup_id)
        self.assertEqual(resp_bad.status_code, 403)

        # Newest verified cannot be deleted even with valid password
        req_newest = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{newest.backup_id}/delete/', {
                'confirmed': True,
                'confirm_password': self.admin_password,
            }, format='json')
        )
        with patch.object(BackupDeleteView, 'permission_classes', []), \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp_newest = BackupDeleteView.as_view()(req_newest, backup_id=newest.backup_id)
        self.assertEqual(resp_newest.status_code, 409)

        # Older verified backup can be soft-deleted with confirmation + password
        req_ok = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{older.backup_id}/delete/', {
                'confirmed': True,
                'confirm_password': self.admin_password,
            }, format='json')
        )
        with patch.object(BackupDeleteView, 'permission_classes', []), \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp_ok = BackupDeleteView.as_view()(req_ok, backup_id=older.backup_id)
        self.assertEqual(resp_ok.status_code, 200)
        older.refresh_from_db()
        self.assertTrue(older.is_deleted)

    def test_retention_policy_dry_run_and_safety_floor(self):
        policy = BackupRetentionPolicy.get_singleton()
        policy.keep_daily_days = 7
        policy.keep_weekly_count = 0
        policy.keep_monthly_count = 0
        policy.min_verified_snapshots = 2
        policy.save()

        self._make_record('pkp-day-0', days_ago=0, verified=True, size_bytes=1000)
        self._make_record('pkp-day-10', days_ago=10, verified=True, size_bytes=2000)
        self._make_record('pkp-day-40', days_ago=40, verified=True, size_bytes=3000)
        self._make_record('pkp-day-50-prot', days_ago=50, verified=True, size_bytes=4000, protected=True)

        plan = compute_retention_plan(policy)
        candidate_ids = [c['backup_id'] for c in plan['candidates']]
        # day-0 & day-10 kept by min_verified=2; day-50 kept by is_protected; only day-40 eligible
        self.assertEqual(candidate_ids, ['pkp-day-40'])
        self.assertEqual(plan['bytes_to_free'], 3000)

        # Dry-run API does not delete anything
        req = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/cleanup/', {'dry_run': True}, format='json')
        )
        with patch.object(BackupCleanupView, 'permission_classes', []):
            resp = BackupCleanupView.as_view()(req)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['dry_run'])
        self.assertEqual(resp.data['to_delete_count'], 1)
        self.assertFalse(BackupRecord.objects.get(backup_id='pkp-day-40').is_deleted)

    def test_restore_requires_verification_phrase_and_reauth(self):
        unverified = self._make_record('pkp-unver-0001', verified=False)
        req = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/restore/', {
                'backup_id': unverified.backup_id,
                'mode': 'production',
                'confirmed': True,
                'confirm_phrase': 'RESTORE_PRODUCTION',
                'confirm_password': self.admin_password,
            }, format='json')
        )
        with patch.object(BackupRestoreView, 'permission_classes', []), \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp = BackupRestoreView.as_view()(req)
        self.assertEqual(resp.status_code, 409)

        verified = self._make_record('pkp-ver-0001', verified=True)
        req_bad_phrase = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/restore/', {
                'backup_id': verified.backup_id,
                'mode': 'production',
                'confirmed': True,
                'confirm_phrase': 'WRONG',
                'confirm_password': self.admin_password,
            }, format='json')
        )
        with patch.object(BackupRestoreView, 'permission_classes', []):
            resp_bad_phrase = BackupRestoreView.as_view()(req_bad_phrase)
        self.assertEqual(resp_bad_phrase.status_code, 400)

    def test_sync_report_fails_closed_without_token_and_updates_status_with_token(self):
        rec = self._make_record('pkp-sync-0001', verified=True)

        # Unconfigured token fails closed
        with patch.dict('os.environ', {}, clear=False):
            req_unauth = self.factory.post('/api/admin-portal/backups/sync-report/', {}, format='json')
            resp_unauth = BackupSyncReportView.as_view()(req_unauth)
        self.assertEqual(resp_unauth.status_code, 403)

        # Valid token updates local and USB status independently
        payload = {
            'local': {'status': 'completed', 'new_snapshots': [rec.backup_id], 'all_snapshots': [rec.backup_id]},
            'usb': {'status': 'disconnected', 'usb_connected': False, 'synced_snapshots': []},
        }
        with patch.dict('os.environ', {'PEEKPAGE_SYNC_REPORT_TOKEN': 'secret-sync-token-123'}):
            req_ok = self.factory.post(
                '/api/admin-portal/backups/sync-report/',
                payload,
                format='json',
                HTTP_X_PEEKPAGE_SYNC_TOKEN='secret-sync-token-123',
            )
            resp_ok = BackupSyncReportView.as_view()(req_ok)

        self.assertEqual(resp_ok.status_code, 200)
        rec.refresh_from_db()
        self.assertEqual(rec.local_sync_status, ComponentStatus.COMPLETED)
        self.assertEqual(rec.usb_sync_status, ComponentStatus.PENDING)
        schedule = BackupScheduleConfig.get_singleton()
        self.assertEqual(schedule.local_sync_status, ComponentStatus.COMPLETED)
        self.assertFalse(schedule.usb_connected)

    def test_overview_history_schedule_and_retention_endpoints(self):
        self._make_record('pkp-ov-0001', verified=True, size_bytes=2048)

        with patch.object(BackupOverviewView, 'permission_classes', []):
            ov = BackupOverviewView.as_view()(self._attach_admin(self.factory.get('/api/admin-portal/backups/')))
        self.assertEqual(ov.status_code, 200)
        self.assertEqual(ov.data['summary']['total_backups'], 1)

        with patch.object(BackupHistoryView, 'permission_classes', []):
            hist = BackupHistoryView.as_view()(
                self._attach_admin(self.factory.get('/api/admin-portal/backups/history/?destination=vps'))
            )
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(hist.data['count'], 1)

        with patch.object(BackupScheduleView, 'permission_classes', []), \
             patch('apps.backups.services.get_admin_logs_collection'):
            sch = BackupScheduleView.as_view()(
                self._attach_admin(
                    self.factory.put('/api/admin-portal/backups/schedule/', {'daily_time': '03:30', 'enabled': True}, format='json')
                )
            )
        self.assertEqual(sch.status_code, 200)
        self.assertEqual(sch.data['daily_time'], '03:30')

        with patch.object(BackupRetentionView, 'permission_classes', []), \
             patch('apps.backups.services.get_admin_logs_collection'):
            ret = BackupRetentionView.as_view()(
                self._attach_admin(
                    self.factory.put('/api/admin-portal/backups/retention/', {'keep_daily_days': 60}, format='json')
                )
            )
        self.assertEqual(ret.status_code, 200)
        self.assertEqual(ret.data['keep_daily_days'], 60)

        with patch.object(BackupSyncStatusView, 'permission_classes', []):
            ss = BackupSyncStatusView.as_view()(self._attach_admin(self.factory.get('/api/admin-portal/backups/sync-status/')))
        self.assertEqual(ss.status_code, 200)

        with patch.object(BackupStatusView, 'permission_classes', []):
            st = BackupStatusView.as_view()(self._attach_admin(self.factory.get('/api/admin-portal/backups/status/')))
        self.assertEqual(st.status_code, 200)

    def test_unauthorized_admin_without_cookie_is_rejected(self):
        # Must NOT bypass permission_classes here
        req = self.factory.get('/api/admin-portal/backups/')
        resp = BackupOverviewView.as_view()(req)
        self.assertEqual(resp.status_code, 403)


    def test_verify_returns_structured_503_when_engine_unavailable(self):
        from apps.backups.models import BackupJob, BackupOperationLog
        rec = self._make_record('pkp-v503-0001', verified=False)
        fake_diag = {
            'platform': 'Windows',
            'engine_ready': False,
            'missing_items': ['Restic is not installed.', 'Config file missing.'],
        }
        req = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/verify/', {'backup_id': rec.backup_id}, format='json')
        )
        with patch.object(BackupVerifyView, 'permission_classes', []), \
             patch('apps.backups.views.diagnose_backup_environment', return_value=fake_diag), \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp = BackupVerifyView.as_view()(req)

        self.assertEqual(resp.status_code, 503)
        self.assertFalse(resp.data['success'])
        self.assertEqual(resp.data['error_code'], 'BACKUP_ENGINE_UNAVAILABLE')
        self.assertTrue(resp.data['job_id'])
        self.assertEqual(BackupJob.objects.filter(job_id=resp.data['job_id']).count(), 1)
        self.assertTrue(BackupOperationLog.objects.filter(backup_id=rec.backup_id, error_code='BACKUP_ENGINE_UNAVAILABLE').exists())

    def test_verify_returns_202_async_job_when_engine_ready(self):
        fake_diag = {'platform': 'Linux', 'engine_ready': True, 'missing_items': []}
        rec = self._make_record('pkp-v202-0001', verified=False)
        req = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/verify/', {'backup_id': rec.backup_id}, format='json')
        )
        with patch.object(BackupVerifyView, 'permission_classes', []), \
             patch('apps.backups.views.diagnose_backup_environment', return_value=fake_diag), \
             patch('apps.backups.services.threading.Thread'):
            resp = BackupVerifyView.as_view()(req)

        self.assertEqual(resp.status_code, 202)
        self.assertTrue(resp.data['success'])
        self.assertEqual(resp.data['status'], 'queued')
        self.assertTrue(resp.data['job_id'])

    def test_classify_backup_error_codes(self):
        from apps.backups.services import classify_backup_error
        self.assertEqual(classify_backup_error('wrong password or no key found')[0], 'INVALID_BACKUP_PASSWORD')
        self.assertEqual(classify_backup_error('repository does not exist')[0], 'REPOSITORY_MISSING')
        self.assertEqual(classify_backup_error('repository is already locked by PID 10')[0], 'REPOSITORY_LOCKED')
        self.assertEqual(classify_backup_error('SHA-256 mismatch detected')[0], 'CHECKSUM_MISMATCH')
        self.assertEqual(classify_backup_error('Snapshot missing from repository')[0], 'SNAPSHOT_MISSING')

    def test_multi_destination_partial_success_and_individual_retry(self):
        from apps.backups.models import BackupJob, BackupJobStatus, BackupJobType
        from apps.backups.services import reconcile_backup_record_status
        from apps.backups.views import BackupRetryView

        rec = self._make_record('pkp-multi-0001', verified=True)
        rec.selected_destinations = ['vps', 'local', 'usb']
        rec.save(update_fields=['selected_destinations'])

        BackupJob.objects.create(job_id='vps-1', backup_record=rec, backup_id=rec.backup_id, job_type=BackupJobType.VPS_BACKUP, destination='vps', status=BackupJobStatus.COMPLETED)
        BackupJob.objects.create(job_id='loc-1', backup_record=rec, backup_id=rec.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.FAILED, error_code='AGENT_OFFLINE')
        BackupJob.objects.create(job_id='usb-1', backup_record=rec, backup_id=rec.backup_id, job_type=BackupJobType.USB_SYNC, destination='usb', status=BackupJobStatus.COMPLETED)

        reconcile_backup_record_status(rec.pk)
        rec.refresh_from_db()
        self.assertEqual(rec.status, BackupStatus.PARTIALLY_COMPLETED)

        # Retry ONLY local without touching VPS or USB
        req = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{rec.backup_id}/retry/', {'destination': 'local'}, format='json')
        )
        with patch.object(BackupRetryView, 'permission_classes', []), \
             patch('apps.backups.services.threading.Thread'):
            resp = BackupRetryView.as_view()(req, backup_id=rec.backup_id)
        self.assertEqual(resp.status_code, 202)
        self.assertEqual(resp.data['job']['destination'], 'local')
        self.assertEqual(resp.data['job']['retry_of_job_id'], 'loc-1')

    def test_create_rejects_empty_destinations_and_path_traversal(self):
        req_empty = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/create/', {'confirmed': True, 'destinations': {'vps': False, 'local': False, 'usb': False}}, format='json')
        )
        with patch.object(BackupCreateView, 'permission_classes', []):
            self.assertEqual(BackupCreateView.as_view()(req_empty).status_code, 400)

        req_trav = self._attach_admin(
            self.factory.post('/api/admin-portal/backups/create/', {'confirmed': True, 'destinations': {'local': True}, 'local_folder_path': 'D:/Backups/../../Windows'}, format='json')
        )
        with patch.object(BackupCreateView, 'permission_classes', []):
            self.assertEqual(BackupCreateView.as_view()(req_trav).status_code, 400)

    def test_agent_report_fails_closed_and_updates_job(self):
        from apps.backups.models import BackupJob, BackupJobStatus, BackupJobType
        from apps.backups.services import clear_windows_agent_session, set_windows_agent_session
        from apps.backups.views import BackupAgentReportView

        clear_windows_agent_session()
        rec = self._make_record('pkp-ag-0001', verified=True)
        job = BackupJob.objects.create(job_id='local-ag-1', backup_record=rec, backup_id=rec.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.RUNNING)

        # Unpaired / missing Bearer token fails closed (403)
        unauth = self.factory.post('/api/admin-portal/backups/agent-report/', {'job_id': job.job_id}, format='json')
        self.assertEqual(BackupAgentReportView.as_view()(unauth).status_code, 403)

        # Valid server-side session Bearer token updates job & destination state
        set_windows_agent_session('srv-session-384bit-xyz', ttl_seconds=600)
        ok_req = self.factory.post(
            '/api/admin-portal/backups/agent-report/',
            {'job_id': job.job_id, 'status': 'completed', 'progress_percent': 100, 'transfer_size_bytes': 2048},
            format='json',
            HTTP_AUTHORIZATION='Bearer srv-session-384bit-xyz',
        )
        resp = BackupAgentReportView.as_view()(ok_req)
        self.assertEqual(resp.status_code, 200)
        job.refresh_from_db()
        rec.refresh_from_db()
        self.assertEqual(job.status, BackupJobStatus.COMPLETED)
        self.assertEqual(rec.local_sync_status, ComponentStatus.COMPLETED)
        self.assertEqual(rec.local_transfer_size_bytes, 2048)

    def test_django_pairing_never_exposes_session_token_to_browser(self):
        from apps.backups.services import clear_windows_agent_session, get_windows_agent_session_token
        from apps.backups.views import BackupAgentDisconnectView, BackupAgentPairView

        clear_windows_agent_session()
        fake_response = MagicMock()
        fake_response.read.return_value = json.dumps({
            'paired': True,
            'session_token': 'super-secret-384bit-session',
            'expires_in_seconds': 7200,
            'agent_address': '127.0.0.1:8765',
            'paired_at': '2026-12-22T18:00:00Z',
        }).encode('utf-8')
        fake_response.__enter__.return_value = fake_response
        fake_response.__exit__.return_value = False

        # Reject non-6-digit format
        bad_req = self._attach_admin(self.factory.post('/api/admin-portal/backups/agent/pair/', {'pairing_token': '12ab56'}, format='json'))
        with patch.object(BackupAgentPairView, 'permission_classes', []):
            self.assertEqual(BackupAgentPairView.as_view()(bad_req).status_code, 400)

        # Valid 6-digit pairing stores session server-side and hides it from JSON response
        ok_req = self._attach_admin(self.factory.post('/api/admin-portal/backups/agent/pair/', {'pairing_token': '004291'}, format='json'))
        with patch.object(BackupAgentPairView, 'permission_classes', []), \
             patch('apps.backups.services.urllib.request.urlopen', return_value=fake_response), \
             patch('apps.backups.services.get_admin_logs_collection'):
            resp = BackupAgentPairView.as_view()(ok_req)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data['connected'])
        self.assertNotIn('session_token', resp.data)
        self.assertNotIn('super-secret-384bit-session', json.dumps(resp.data))
        self.assertEqual(get_windows_agent_session_token(), 'super-secret-384bit-session')

        # Disconnect clears server-side session token
        disc_req = self._attach_admin(self.factory.post('/api/admin-portal/backups/agent/disconnect/', {}, format='json'))
        with patch.object(BackupAgentDisconnectView, 'permission_classes', []), \
             patch('apps.backups.services._call_windows_agent', return_value=(True, 200, {'disconnected': True})), \
             patch('apps.backups.services.get_admin_logs_collection'):
            disc_resp = BackupAgentDisconnectView.as_view()(disc_req)
        self.assertEqual(disc_resp.status_code, 200)
        self.assertEqual(get_windows_agent_session_token(), '')

    def test_operation_logs_export_csv_and_txt(self):
        from apps.backups.models import BackupOperationLog
        from apps.backups.views import BackupOperationLogsExportView

        BackupOperationLog.objects.create(
            backup_id='pkp-log-1',
            destination='usb',
            level='ERROR',
            event_type='USB_SYNC_FAILED',
            message='=CMD|test! Device disconnected',
            error_code='USB_DISCONNECTED',
            result='failure',
        )
        with patch.object(BackupOperationLogsExportView, 'permission_classes', []):
            csv_resp = BackupOperationLogsExportView.as_view()(self._attach_admin(self.factory.get('/api/admin-portal/backups/logs/export/?file_format=csv')))
            txt_resp = BackupOperationLogsExportView.as_view()(self._attach_admin(self.factory.get('/api/admin-portal/backups/logs/export/?file_format=txt')))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("'=CMD|test!", csv_resp.content.decode('utf-8'))
        self.assertEqual(txt_resp.status_code, 200)
        self.assertIn('USB_DISCONNECTED', txt_resp.content.decode('utf-8'))


    def test_vps_config_health_missing_unreadable_invalid_and_valid(self):
        import tempfile
        from pathlib import Path
        from apps.backups.services import inspect_vps_config

        # 1. Missing
        res_missing = inspect_vps_config('/nonexistent/path/backup.conf')
        self.assertEqual(res_missing['status'], 'MISSING')
        self.assertFalse(res_missing['valid'])

        with tempfile.TemporaryDirectory() as td:
            # 2. Empty / invalid
            empty_conf = Path(td) / 'empty.conf'
            empty_conf.write_text('   \n', encoding='utf-8')
            res_empty = inspect_vps_config(str(empty_conf))
            self.assertEqual(res_empty['status'], 'INVALID')
            self.assertTrue(len(res_empty['invalid_keys']) > 0)

            # 3. Partial keys -> INVALID naming missing keys only
            partial_conf = Path(td) / 'partial.conf'
            partial_conf.write_text('RESTIC_REPOSITORY=/var/backups/peekpage/restic-repo\n', encoding='utf-8')
            res_partial = inspect_vps_config(str(partial_conf))
            self.assertEqual(res_partial['status'], 'INVALID')
            self.assertIn('POSTGRES_DB', res_partial['invalid_keys'])

            # 4. Valid -> CONFIGURED (no secrets exposed)
            valid_conf = Path(td) / 'valid.conf'
            valid_conf.write_text(
                '\n'.join([
                    'RESTIC_REPOSITORY=/var/backups/peekpage/restic-repo',
                    'RESTIC_PASSWORD_FILE=/etc/peekpage-backup/restic.pass',
                    'POSTGRES_HOST=127.0.0.1',
                    'POSTGRES_PORT=5432',
                    'POSTGRES_DB=bengali_poster_db',
                    'POSTGRES_USER=peekpage_backup',
                    'MONGO_DB_NAME=admin_portal_db',
                    'PEEKPAGE_MEDIA_DIR=/srv/peekpage/media',
                    'BACKUP_MANIFEST_DIR=/var/backups/peekpage/manifests',
                    'BACKUP_LOG_FILE=/var/backups/peekpage/logs/backup_activity.log',
                    'BACKUP_LOCK_FILE=/var/backups/peekpage/locks/backup.lock',
                ]),
                encoding='utf-8',
            )
            res_valid = inspect_vps_config(str(valid_conf))
            self.assertEqual(res_valid['status'], 'CONFIGURED')
            self.assertTrue(res_valid['valid'])

            # 5. Unreadable (simulated PermissionError)
            with patch('apps.backups.services.Path.read_text', side_effect=PermissionError('denied')):
                res_unr = inspect_vps_config(str(valid_conf))
            self.assertEqual(res_unr['status'], 'UNREADABLE')
            self.assertFalse(res_unr['readable'])

    def test_notification_deduplication_and_auto_resolution(self):
        from apps.backups.services import emit_backup_notification, resolve_backup_notifications

        n1 = emit_backup_notification(
            level='error',
            event_type='vps_config_error',
            dedup_key='vps_config_error',
            title='Backup could not start',
            message='Config missing #1',
            backup_id='pkp-d1',
        )
        n2 = emit_backup_notification(
            level='error',
            event_type='vps_config_error',
            dedup_key='vps_config_error',
            title='Backup could not start',
            message='Config missing #2',
            backup_id='pkp-d2',
        )
        self.assertEqual(n1.pk, n2.pk)
        n1.refresh_from_db()
        self.assertEqual(n1.occurrence_count, 2)
        self.assertEqual(n1.backup_id, 'pkp-d2')
        self.assertFalse(n1.is_resolved)

        # Resolve preserves historical row
        resolved_count = resolve_backup_notifications('vps_config_error')
        self.assertEqual(resolved_count, 1)
        n1.refresh_from_db()
        self.assertTrue(n1.is_resolved)
        self.assertIsNotNone(n1.resolved_at)

    def test_overall_status_matrix_and_verification_not_stuck_pending(self):
        from apps.backups.models import BackupJob, BackupJobStatus, BackupJobType
        from apps.backups.services import reconcile_backup_record_status

        # Case A: VPS failed, Local succeeded, USB succeeded -> PARTIAL_SUCCESS & verification NOT_APPLICABLE
        rec_a = self._make_record('pkp-mat-a', verified=False)
        rec_a.selected_destinations = ['vps', 'local', 'usb']
        rec_a.vps_status = ComponentStatus.FAILED
        rec_a.save()
        BackupJob.objects.create(job_id='a-v', backup_record=rec_a, backup_id=rec_a.backup_id, job_type=BackupJobType.VPS_BACKUP, destination='vps', status=BackupJobStatus.FAILED)
        BackupJob.objects.create(job_id='a-l', backup_record=rec_a, backup_id=rec_a.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.COMPLETED)
        BackupJob.objects.create(job_id='a-u', backup_record=rec_a, backup_id=rec_a.backup_id, job_type=BackupJobType.USB_SYNC, destination='usb', status=BackupJobStatus.COMPLETED)
        reconcile_backup_record_status(rec_a.pk)
        rec_a.refresh_from_db()
        self.assertEqual(rec_a.status, BackupStatus.PARTIALLY_COMPLETED)
        self.assertEqual(rec_a.verification_status, ComponentStatus.NOT_APPLICABLE)

        # Case B: All selected fail -> FAILED
        rec_b = self._make_record('pkp-mat-b', verified=False)
        rec_b.selected_destinations = ['vps', 'local']
        rec_b.vps_status = ComponentStatus.FAILED
        rec_b.save()
        BackupJob.objects.create(job_id='b-v', backup_record=rec_b, backup_id=rec_b.backup_id, job_type=BackupJobType.VPS_BACKUP, destination='vps', status=BackupJobStatus.FAILED)
        BackupJob.objects.create(job_id='b-l', backup_record=rec_b, backup_id=rec_b.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.FAILED)
        reconcile_backup_record_status(rec_b.pk)
        rec_b.refresh_from_db()
        self.assertEqual(rec_b.status, BackupStatus.FAILED)

        # Case C: Still running -> RUNNING (never prematurely FAILED)
        rec_c = self._make_record('pkp-mat-c', verified=False)
        rec_c.selected_destinations = ['vps', 'local']
        rec_c.save()
        BackupJob.objects.create(job_id='c-v', backup_record=rec_c, backup_id=rec_c.backup_id, job_type=BackupJobType.VPS_BACKUP, destination='vps', status=BackupJobStatus.FAILED)
        BackupJob.objects.create(job_id='c-l', backup_record=rec_c, backup_id=rec_c.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.RUNNING)
        reconcile_backup_record_status(rec_c.pk)
        rec_c.refresh_from_db()
        self.assertEqual(rec_c.status, BackupStatus.RUNNING)

        # Case D: Only Local selected & succeeded -> COMPLETED & verification NOT_APPLICABLE
        rec_d = self._make_record('pkp-mat-d', verified=False)
        rec_d.selected_destinations = ['local']
        rec_d.vps_status = ComponentStatus.SKIPPED
        rec_d.save()
        BackupJob.objects.create(job_id='d-l', backup_record=rec_d, backup_id=rec_d.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.COMPLETED)
        reconcile_backup_record_status(rec_d.pk)
        rec_d.refresh_from_db()
        self.assertEqual(rec_d.status, BackupStatus.COMPLETED)
        self.assertEqual(rec_d.verification_status, ComponentStatus.NOT_APPLICABLE)

        # Case E: Retry VPS increments retry_count_vps without touching Local
        from apps.backups.views import BackupRetryView
        rec_a.local_sync_status = ComponentStatus.COMPLETED
        rec_a.save(update_fields=['local_sync_status'])
        req = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{rec_a.backup_id}/retry/', {'destination': 'vps'}, format='json')
        )
        with patch.object(BackupRetryView, 'permission_classes', []), \
             patch('apps.backups.views.is_vps_configured', return_value=True), \
             patch('apps.backups.services.threading.Thread'):
            resp = BackupRetryView.as_view()(req, backup_id=rec_a.backup_id)
        self.assertEqual(resp.status_code, 202)
        rec_a.refresh_from_db()
        self.assertEqual(rec_a.retry_count_vps, 1)
        self.assertEqual(rec_a.vps_status, ComponentStatus.RETRYING)
        self.assertEqual(rec_a.local_sync_status, ComponentStatus.COMPLETED)


    def test_local_development_mode_all_six_scenarios(self):
        from apps.backups.models import BackupJob, BackupJobStatus, BackupJobType
        from apps.backups.services import diagnose_backup_environment, reconcile_backup_record_status
        from apps.backups.views import BackupRetryView

        # Diagnostics reports Local Development Mode without red VPS error when unconfigured
        with patch('apps.backups.services.inspect_vps_config', return_value={'status': 'MISSING', 'valid': False, 'invalid_keys': [], 'message': 'missing'}), \
             patch('apps.backups.services.probe_windows_agent_health', return_value={'online': False, 'connected': False}):
            diag = diagnose_backup_environment()
        self.assertEqual(diag['deployment_mode'], 'local_development')
        self.assertFalse(diag['vps_configured'])
        self.assertEqual(diag['vps_config_status'], 'NOT_CONFIGURED')
        self.assertIn('Not Configured', diag['vps_config_message'])

        # Scenario 1: VPS not deployed (NOT_CONFIGURED), Local & USB both SUCCESS -> Overall COMPLETED
        r1 = self._make_record('pkp-ld-s1', verified=False)
        r1.selected_destinations = ['vps', 'local', 'usb']
        r1.vps_status = ComponentStatus.NOT_CONFIGURED
        r1.save()
        BackupJob.objects.create(job_id='s1-v', backup_record=r1, backup_id=r1.backup_id, job_type=BackupJobType.VPS_BACKUP, destination='vps', status=BackupJobStatus.NOT_CONFIGURED)
        BackupJob.objects.create(job_id='s1-l', backup_record=r1, backup_id=r1.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.COMPLETED)
        BackupJob.objects.create(job_id='s1-u', backup_record=r1, backup_id=r1.backup_id, job_type=BackupJobType.USB_SYNC, destination='usb', status=BackupJobStatus.COMPLETED)
        reconcile_backup_record_status(r1.pk)
        r1.refresh_from_db()
        self.assertEqual(r1.status, BackupStatus.COMPLETED)

        # Scenario 2: VPS NOT_CONFIGURED, Local SUCCESS, USB disconnected (FAILED) -> PARTIAL_SUCCESS
        r2 = self._make_record('pkp-ld-s2', verified=False)
        r2.selected_destinations = ['vps', 'local', 'usb']
        r2.vps_status = ComponentStatus.NOT_CONFIGURED
        r2.save()
        BackupJob.objects.create(job_id='s2-v', backup_record=r2, backup_id=r2.backup_id, job_type=BackupJobType.VPS_BACKUP, destination='vps', status=BackupJobStatus.NOT_CONFIGURED)
        BackupJob.objects.create(job_id='s2-l', backup_record=r2, backup_id=r2.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.COMPLETED)
        BackupJob.objects.create(job_id='s2-u', backup_record=r2, backup_id=r2.backup_id, job_type=BackupJobType.USB_SYNC, destination='usb', status=BackupJobStatus.FAILED, error_code='USB_DISCONNECTED')
        reconcile_backup_record_status(r2.pk)
        r2.refresh_from_db()
        self.assertEqual(r2.status, BackupStatus.PARTIALLY_COMPLETED)

        # Scenario 3: Local FAILED, USB SUCCESS -> PARTIAL_SUCCESS (USB preserved!)
        r3 = self._make_record('pkp-ld-s3', verified=False)
        r3.selected_destinations = ['local', 'usb']
        r3.vps_status = ComponentStatus.NOT_CONFIGURED
        r3.save()
        BackupJob.objects.create(job_id='s3-l', backup_record=r3, backup_id=r3.backup_id, job_type=BackupJobType.LOCAL_SYNC, destination='local', status=BackupJobStatus.FAILED)
        BackupJob.objects.create(job_id='s3-u', backup_record=r3, backup_id=r3.backup_id, job_type=BackupJobType.USB_SYNC, destination='usb', status=BackupJobStatus.COMPLETED)
        reconcile_backup_record_status(r3.pk)
        r3.refresh_from_db()
        self.assertEqual(r3.status, BackupStatus.PARTIALLY_COMPLETED)

        # Scenario 4: VPS not configured blocks VPS retry cleanly (400 VPS_NOT_CONFIGURED)
        req_vps_retry = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{r1.backup_id}/retry/', {'destination': 'vps'}, format='json')
        )
        with patch.object(BackupRetryView, 'permission_classes', []), \
             patch('apps.backups.views.is_vps_configured', return_value=False):
            resp = BackupRetryView.as_view()(req_vps_retry, backup_id=r1.backup_id)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data['error_code'], 'VPS_NOT_CONFIGURED')

        # Scenario 5: VPS config added after deployment -> auto-enables hybrid mode!
        with patch('apps.backups.services.inspect_vps_config', return_value={'status': 'CONFIGURED', 'valid': True, 'invalid_keys': [], 'message': 'ok'}), \
             patch('apps.backups.services.probe_windows_agent_health', return_value={'online': True, 'connected': True}):
            diag_hybrid = diagnose_backup_environment()
        self.assertEqual(diag_hybrid['deployment_mode'], 'hybrid')
        self.assertTrue(diag_hybrid['vps_configured'])
        self.assertEqual(diag_hybrid['vps_config_status'], 'CONFIGURED')

        # Scenario 6: Retrying failed USB does NOT rerun succeeded Local
        r2.local_sync_status = ComponentStatus.COMPLETED
        r2.save(update_fields=['local_sync_status'])
        req_usb_retry = self._attach_admin(
            self.factory.post(f'/api/admin-portal/backups/{r2.backup_id}/retry/', {'destination': 'usb'}, format='json')
        )
        with patch.object(BackupRetryView, 'permission_classes', []), \
             patch('apps.backups.services.threading.Thread'):
            resp_usb = BackupRetryView.as_view()(req_usb_retry, backup_id=r2.backup_id)
        self.assertEqual(resp_usb.status_code, 202)
        r2.refresh_from_db()
        self.assertEqual(r2.usb_sync_status, ComponentStatus.RETRYING)
        self.assertEqual(r2.local_sync_status, ComponentStatus.COMPLETED)
        self.assertEqual(r2.retry_count_usb, 1)
        self.assertEqual(r2.retry_count_local, 0)
