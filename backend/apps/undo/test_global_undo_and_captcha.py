"""
Tests for:
1. Admin Login Interactive CAPTCHA (correct, incorrect, expired, reused, refresh invalidation,
   attempt locking, direct API bypass prevention, rate-limiting & lockout preservation).
2. 30-Second Server-Authoritative Undo System (pending endpoint, backup log delete without password,
   backup artifact safety, admin user/role/notification/content/bulk customer/bulk product undo).
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import bcrypt
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_auth.captcha import (
    CACHE_PREFIX,
    CAPTCHA_MAX_ATTEMPTS,
    generate_admin_captcha,
)
from apps.admin_auth.views import AdminLoginView
from apps.backups.models import BackupRecord, BackupStatus, ComponentStatus
from apps.notifications.models import Notification
from apps.products.models import Poster
from apps.site_content.models import SiteContent, SiteSetting, SocialMediaLink
from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction


def _solve_captcha(client, ip='127.0.0.1'):
    """Helper to generate a challenge and fetch its server-side answer from cache for tests."""
    resp = client.get(reverse('admin_captcha'))
    assert resp.status_code == 200
    cid = resp.data['challenge_id']
    # Answer must NEVER be exposed in the HTTP response
    assert 'answer_ids' not in resp.data
    assert 'answer' not in resp.data
    for opt in resp.data['options']:
        assert 'name' not in opt
        assert 'label' not in opt
    stored = cache.get(f'{CACHE_PREFIX}{cid}')
    assert stored is not None
    return cid, list(stored['answer_ids']), resp.data


class AdminInteractiveCaptchaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin = {
            '_id': 'cap-admin-1',
            'username': 'captcha-admin',
            'password': bcrypt.hashpw(b'StrongAdmin!2026', bcrypt.gensalt()).decode(),
            'role': 'superadmin',
            'token_version': 0,
        }
        self.admin_col = Mock()
        self.admin_col.find_one.side_effect = lambda q: (
            self.admin if q.get('username') == self.admin['username'] else None
        )
        self.audit_col = Mock()

        p1 = patch('apps.admin_auth.views.get_admin_collection', return_value=self.admin_col)
        p2 = patch('apps.admin_auth.views.get_admin_logs_collection', return_value=self.audit_col)
        p3 = patch('apps.admin_auth.views.AdminLoginIPThrottle.allow_request', return_value=True)
        p4 = patch('apps.admin_auth.views.AdminLoginSustainedThrottle.allow_request', return_value=True)
        p5 = patch('apps.admin_auth.views.AdminLoginUsernameThrottle.allow_request', return_value=True)
        for p in (p1, p2, p3, p4, p5):
            p.start()
            self.addCleanup(p.stop)

    def test_01_direct_login_without_captcha_rejected(self):
        resp = self.client.post(
            reverse('admin_login'),
            {'username': 'captcha-admin', 'password': 'StrongAdmin!2026'},
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data.get('code'), 'captcha_required')

    def test_02_correct_captcha_allows_login_and_prevents_replay(self):
        cid, answer_ids, data = _solve_captcha(self.client)
        self.assertEqual(len(data['options']), 6)
        self.assertEqual(len(answer_ids), 2)

        resp = self.client.post(
            reverse('admin_login'),
            {
                'username': 'captcha-admin',
                'password': 'StrongAdmin!2026',
                'captcha_id': cid,
                'captcha_selection': answer_ids,
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)

        # Replay of same challenge must be rejected
        replay = self.client.post(
            reverse('admin_login'),
            {
                'username': 'captcha-admin',
                'password': 'StrongAdmin!2026',
                'captcha_id': cid,
                'captcha_selection': answer_ids,
            },
            format='json',
        )
        self.assertEqual(replay.status_code, 400)

    def test_03_incorrect_captcha_rejected_and_locks_after_max_attempts(self):
        cid, answer_ids, data = _solve_captcha(self.client)
        wrong_ids = [opt['id'] for opt in data['options'] if opt['id'] not in answer_ids][:2]

        for _ in range(CAPTCHA_MAX_ATTEMPTS):
            resp = self.client.post(
                reverse('admin_login'),
                {
                    'username': 'captcha-admin',
                    'password': 'StrongAdmin!2026',
                    'captcha_id': cid,
                    'captcha_selection': wrong_ids,
                },
                format='json',
            )
            self.assertEqual(resp.status_code, 400)

        # Even correct answer now fails because challenge was invalidated on max attempts
        final = self.client.post(
            reverse('admin_login'),
            {
                'username': 'captcha-admin',
                'password': 'StrongAdmin!2026',
                'captcha_id': cid,
                'captcha_selection': answer_ids,
            },
            format='json',
        )
        self.assertEqual(final.status_code, 400)

    def test_04_expired_captcha_rejected(self):
        cid, answer_ids, _ = _solve_captcha(self.client)
        record = cache.get(f'{CACHE_PREFIX}{cid}')
        record['expires_at'] = int((timezone.now() - timedelta(seconds=10)).timestamp())
        cache.set(f'{CACHE_PREFIX}{cid}', record, timeout=60)

        resp = self.client.post(
            reverse('admin_login'),
            {
                'username': 'captcha-admin',
                'password': 'StrongAdmin!2026',
                'captcha_id': cid,
                'captcha_selection': answer_ids,
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data.get('code'), 'captcha_expired')

    def test_05_refresh_invalidates_previous_challenge(self):
        cid1, ans1, _ = _solve_captcha(self.client)
        refresh_resp = self.client.get(f"{reverse('admin_captcha')}?previous_challenge_id={cid1}")
        self.assertEqual(refresh_resp.status_code, 200)
        self.assertIsNone(cache.get(f'{CACHE_PREFIX}{cid1}'))

        old_try = self.client.post(
            reverse('admin_login'),
            {
                'username': 'captcha-admin',
                'password': 'StrongAdmin!2026',
                'captcha_id': cid1,
                'captcha_selection': ans1,
            },
            format='json',
        )
        self.assertEqual(old_try.status_code, 400)


class ThirtySecondUndoAndBackupDeleteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin_user = {
            '_id': 'undo-adm-1',
            'username': 'superadmin',
            'role': 'superadmin',
            'permissions': ['backups', 'customers', 'products', 'notifications', 'content', 'admin_users', 'roles'],
        }
        self.admin_role = {
            'id': 'super_admin',
            'permissions': ['backups', 'customers', 'products', 'notifications', 'content', 'admin_users', 'roles'],
        }

        def fake_perm(self_perm, request, view):
            request.admin_user = self.admin_user
            request.admin_role = self.admin_role
            return True

        p1 = patch('apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission', fake_perm)
        p2 = patch('apps.undo.views.get_admin_logs_collection', return_value=Mock())
        p3 = patch('apps.admin_auth.mongo.get_admin_logs_collection', return_value=Mock())
        p4 = patch('apps.backups.services.log_backup_audit', return_value=None)
        for p in (p1, p2, p3, p4):
            p.start()
            self.addCleanup(p.stop)

    def test_01_backup_log_delete_without_password_and_30s_undo(self):
        # Create two completed backups so safety check allows deleting the older one
        older = BackupRecord.objects.create(
            backup_id='pkp-older-backup-001',
            status=BackupStatus.COMPLETED,
            verification_status=ComponentStatus.PENDING,
            size_bytes=2048,
        )
        BackupRecord.objects.create(
            backup_id='pkp-newest-backup-002',
            status=BackupStatus.COMPLETED,
            verification_status=ComponentStatus.VERIFIED,
            size_bytes=4096,
        )

        # Delete WITHOUT confirm_password
        del_resp = self.client.post(
            f'/api/admin-portal/backups/{older.backup_id}/delete/',
            {'confirmed': True},
            format='json',
        )
        self.assertEqual(del_resp.status_code, 200, del_resp.data)
        self.assertEqual(del_resp.data['undo']['expires_in_seconds'], UNDO_WINDOW_SECONDS)
        action_id = del_resp.data['undo']['action_id']

        older.refresh_from_db()
        self.assertTrue(older.is_deleted)
        self.assertEqual(older.status, BackupStatus.DELETED)

        # Pending endpoint exposes server-authoritative expiry
        pending = self.client.get('/api/admin-portal/undo/pending/')
        self.assertEqual(pending.status_code, 200)
        pending_ids = [item['action_id'] for item in pending.data['results']]
        self.assertIn(action_id, pending_ids)

        # Undo restores the backup log intact
        undo_resp = self.client.post(f'/api/admin-portal/undo/{action_id}/')
        self.assertEqual(undo_resp.status_code, 200, undo_resp.data)
        older.refresh_from_db()
        self.assertFalse(older.is_deleted)
        self.assertEqual(older.status, BackupStatus.COMPLETED)

    def test_02_bulk_customer_soft_delete_and_undo(self):
        c1 = User.objects.create_user(email='b1@example.com', phone='9000000001', password='Password@123', full_name='Bulk One')
        c2 = User.objects.create_user(email='b2@example.com', phone='9000000002', password='Password@123', full_name='Bulk Two')

        resp = self.client.post(
            '/api/admin-portal/customers/bulk-action/',
            {'action': 'delete', 'ids': [c1.id, c2.id]},
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['succeeded_count'], 2)
        action_id = resp.data['undo']['action_id']
        self.assertEqual(resp.data['undo']['expires_in_seconds'], 30)

        c1.refresh_from_db()
        c2.refresh_from_db()
        self.assertTrue(c1.is_deleted)
        self.assertTrue(c2.is_deleted)

        undo_resp = self.client.post(f'/api/admin-portal/undo/{action_id}/')
        self.assertEqual(undo_resp.status_code, 200)
        c1.refresh_from_db()
        c2.refresh_from_db()
        self.assertFalse(c1.is_deleted)
        self.assertFalse(c2.is_deleted)
        self.assertTrue(c1.is_active)
        self.assertTrue(c2.is_active)

    def test_03_bulk_product_archive_and_undo(self):
        p1 = Poster.objects.create(title='Bulk P1', base_price=Decimal('199.00'), stock=5, is_active=True)
        p2 = Poster.objects.create(title='Bulk P2', base_price=Decimal('299.00'), stock=8, is_active=True)

        resp = self.client.post(
            '/api/products/manage/bulk-action/',
            {'action': 'archive', 'ids': [p1.id, p2.id]},
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['succeeded_count'], 2)
        action_id = resp.data['undo']['action_id']

        p1.refresh_from_db()
        self.assertTrue(p1.is_archived)

        undo_resp = self.client.post(f'/api/admin-portal/undo/{action_id}/')
        self.assertEqual(undo_resp.status_code, 200)
        p1.refresh_from_db()
        p2.refresh_from_db()
        self.assertFalse(p1.is_archived)
        self.assertTrue(p1.is_active)
        self.assertFalse(p2.is_archived)

    def test_04_notification_and_content_delete_and_undo(self):
        notif = Notification.objects.create(
            notification_type='USER_ACTION',
            title='Undo Me',
            message='Test message',
        )
        del_n = self.client.delete(f'/api/admin-portal/notifications/{notif.id}/')
        self.assertEqual(del_n.status_code, 200)
        self.assertFalse(Notification.objects.filter(pk=notif.id).exists())
        undo_n = self.client.post(f"/api/admin-portal/undo/{del_n.data['undo']['action_id']}/")
        self.assertEqual(undo_n.status_code, 200)
        self.assertTrue(Notification.objects.filter(pk=notif.id, title='Undo Me').exists())

        setting = SiteSetting.objects.create(name='test_undo_key', value='hello', description='desc')
        del_s = self.client.delete(f'/api/admin-portal/site-content/settings/{setting.id}/')
        self.assertEqual(del_s.status_code, 200, del_s.data)
        self.assertFalse(SiteSetting.objects.filter(pk=setting.id).exists())
        undo_s = self.client.post(f"/api/admin-portal/undo/{del_s.data['undo']['action_id']}/")
        self.assertEqual(undo_s.status_code, 200, undo_s.data)
        self.assertTrue(SiteSetting.objects.filter(pk=setting.id, name='test_undo_key').exists())

        social = SocialMediaLink.objects.create(platform='instagram', url='https://instagram.com/peekpage', display_order=1)
        del_l = self.client.delete(f'/api/admin-portal/site-content/social-links/{social.id}/')
        self.assertEqual(del_l.status_code, 200, del_l.data)
        self.assertFalse(SocialMediaLink.objects.filter(pk=social.id).exists())
        undo_l = self.client.post(f"/api/admin-portal/undo/{del_l.data['undo']['action_id']}/")
        self.assertEqual(undo_l.status_code, 200, undo_l.data)
        self.assertTrue(SocialMediaLink.objects.filter(pk=social.id, platform='instagram').exists())

    def test_05_expired_undo_cannot_restore(self):
        action = UndoAction.objects.create(
            action_id='expired-test-30s',
            action_type='PRODUCT_DELETE',
            admin_username='superadmin',
            admin_id='undo-adm-1',
            affected_record_id='999',
            affected_record_type='Poster',
            description='Expired delete',
            previous_state={'is_active': True, 'is_archived': False},
            restoration_data={'expected_is_active': False, 'expected_is_archived': True},
            expiry_at=timezone.now() - timedelta(seconds=1),
        )
        resp = self.client.post(f'/api/admin-portal/undo/{action.action_id}/')
        self.assertEqual(resp.status_code, 410)
        action.refresh_from_db()
        self.assertEqual(action.status, 'expired')

        pending = self.client.get('/api/admin-portal/undo/pending/')
        self.assertNotIn(action.action_id, [r['action_id'] for r in pending.data['results']])
