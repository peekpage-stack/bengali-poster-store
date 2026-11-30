from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from pymongo.errors import PyMongoError

from apps.undo.models import UndoAction
from apps.undo.views import UndoActionView, UndoConflict


class UndoActionViewTests(TestCase):
    def setUp(self):
        self.view = UndoActionView()
        self.request = SimpleNamespace(
            admin_user={'_id': 'admin-1', 'username': 'admin'},
            admin_role={'id': 'product_manager', 'permissions': ['products']},
        )
        self.action = UndoAction.objects.create(
            action_id='action-1',
            action_type='PRODUCT_DELETE',
            admin_id='admin-1',
            admin_username='admin',
            affected_record_id='poster-1',
            affected_record_type='Poster',
            previous_state={},
            restoration_data={},
            expiry_at=timezone.now() + timezone.timedelta(seconds=5),
        )

    def test_expired_undo_is_marked_expired(self):
        self.action.expiry_at = timezone.now() - timezone.timedelta(seconds=1)
        self.action.save(update_fields=['expiry_at'])

        response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 410)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'expired')

    def test_undo_rejects_another_admin(self):
        self.request.admin_user = {'_id': 'admin-2', 'username': 'other-admin'}

        response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 403)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'pending')

    def test_role_without_action_permission_cannot_undo(self):
        self.action.action_type = 'STOCK_ADJUSTMENT'
        self.action.save(update_fields=['action_type'])

        response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 403)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'pending')

    def test_undo_rejects_duplicate_processing(self):
        self.action.status = 'undone'
        self.action.executed = True
        self.action.save(update_fields=['status', 'executed'])

        response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 409)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'undone')

    def test_successful_undo_is_logged_and_marked_complete(self):
        with patch.object(self.view, '_restore') as restore:
            with patch('apps.undo.views.get_admin_logs_collection') as logs:
                response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 200)
        restore.assert_called_once_with(self.action)
        logs.return_value.insert_one.assert_called_once()
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'undone')
        self.assertTrue(self.action.executed)

    def test_conflicting_restore_is_rejected(self):
        with patch.object(self.view, '_restore', side_effect=UndoConflict('conflict')):
            response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 409)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'conflicted')

    def test_audit_failure_does_not_mark_undo_complete(self):
        with patch.object(self.view, '_restore'):
            with patch(
                'apps.undo.views.get_admin_logs_collection',
                side_effect=PyMongoError('audit unavailable'),
            ):
                response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 503)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'pending')
        self.assertFalse(self.action.executed)

    def test_database_integrity_conflict_is_reported(self):
        with patch.object(self.view, '_restore', side_effect=IntegrityError):
            response = self.view.post(self.request, 'action-1')

        self.assertEqual(response.status_code, 409)
        self.action.refresh_from_db()
        self.assertEqual(self.action.status, 'conflicted')
