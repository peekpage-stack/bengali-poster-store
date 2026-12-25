"""
Backup & Disaster Recovery API Views
------------------------------------
All management endpoints require MongoDB administrator authentication AND the
`backups` permission (automatically granted to `super_admin`).
Sensitive operations (restore, delete, retention execute) additionally require
explicit confirmation and admin password re-verification.
"""

from __future__ import annotations

import csv
import hmac
import os
from datetime import datetime, timezone
from io import StringIO

from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone as dj_timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_auth.permissions import IsMongoDBAdminAuthenticated
from utils.security_validation import sanitize_csv_cell
from .models import (
    ACTIVE_BACKUP_STATUSES,
    BackupAuditEvent,
    BackupDestinationConfig,
    BackupDestinationType,
    BackupJob,
    BackupJobStatus,
    BackupJobType,
    BackupNotification,
    BackupOperationLog,
    BackupRecord,
    BackupRetentionPolicy,
    BackupScheduleConfig,
    BackupStatus,
    BackupType,
    ComponentStatus,
)
from .serializers import (
    BackupAuditEventSerializer,
    BackupDestinationConfigSerializer,
    BackupJobSerializer,
    BackupNotificationSerializer,
    BackupOperationLogSerializer,
    BackupRecordDetailSerializer,
    BackupRecordSummarySerializer,
    BackupRetentionPolicySerializer,
    BackupScheduleConfigSerializer,
)
from .services import (
    _call_windows_agent,
    check_backup_rate_limit,
    compute_retention_plan,
    diagnose_backup_environment,
    disconnect_windows_agent,
    emit_backup_notification,
    execute_restore_job,
    generate_backup_id,
    generate_job_id,
    get_client_ip,
    get_next_scheduled_run,
    get_storage_metrics,
    is_vps_configured,
    log_backup_audit,
    log_operation,
    pair_windows_agent,
    probe_windows_agent_health,
    reconcile_backup_record_status,
    sanitize_backup_text,
    start_destination_retry,
    start_multi_destination_backup,
    start_verify_job,
    validate_backup_id,
    validate_safe_folder_path,
    validate_windows_agent_bearer,
    verify_admin_password,
)


def _admin_meta(request):
    admin = getattr(request, 'admin_user', {}) or {}
    return (
        str(admin.get('username') or 'admin'),
        str(admin.get('_id') or ''),
        get_client_ip(request),
    )


def _require_reauth(request, operation: str, backup_id: str = ''):
    username, admin_id, ip = _admin_meta(request)
    password = request.data.get('confirm_password', '')
    if not verify_admin_password(getattr(request, 'admin_user', None), password):
        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation=f'{operation}_AUTH_FAILED',
            backup_id=backup_id,
            result='failure',
            detail='Administrator password re-verification failed.',
            ip_address=ip,
        )
        return Response(
            {'detail': 'Additional administrator password verification failed.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


@method_decorator(never_cache, name='dispatch')
class BackupOverviewView(APIView):
    """GET /api/admin-portal/backups/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        active_records = BackupRecord.objects.filter(is_deleted=False)
        latest_success = (
            active_records.filter(status__in=(BackupStatus.COMPLETED, BackupStatus.PARTIALLY_COMPLETED))
            .order_by('-created_at')
            .first()
        )
        latest_failed = active_records.filter(status=BackupStatus.FAILED).order_by('-created_at').first()
        latest_any = active_records.order_by('-created_at').first()
        active_job = active_records.filter(status__in=ACTIVE_BACKUP_STATUSES).order_by('-created_at').first()
        total_storage_used = active_records.exclude(status=BackupStatus.FAILED).aggregate(
            total=Sum('size_bytes')
        )['total'] or 0

        schedule = BackupScheduleConfig.get_singleton()
        retention = BackupRetentionPolicy.get_singleton()
        dest_cfg = BackupDestinationConfig.get_singleton()
        storage = get_storage_metrics()
        diagnostics = diagnose_backup_environment()

        recent = active_records.order_by('-created_at')[:5]
        recent_jobs = BackupJob.objects.order_by('-created_at')[:12]
        notifications = BackupNotification.objects.order_by('-created_at')[:10]
        unread_notifications = BackupNotification.objects.filter(is_read=False).count()

        return Response({
            'summary': {
                'total_backups': active_records.count(),
                'verified_backups': active_records.filter(verification_status=ComponentStatus.VERIFIED).count(),
                'failed_backups': active_records.filter(status=BackupStatus.FAILED).count(),
                'partial_backups': active_records.filter(status=BackupStatus.PARTIALLY_COMPLETED).count(),
                'backup_storage_used_bytes': int(total_storage_used),
                'latest_successful_backup': BackupRecordSummarySerializer(latest_success).data if latest_success else None,
                'latest_failed_backup': BackupRecordSummarySerializer(latest_failed).data if latest_failed else None,
                'last_backup_date': latest_any.created_at.isoformat() if latest_any else None,
                'next_scheduled_backup': get_next_scheduled_run(schedule) if schedule.enabled else None,
                'maintenance_mode': schedule.maintenance_mode,
                'maintenance_reason': schedule.maintenance_reason,
            },
            'storage': storage,
            'diagnostics': diagnostics,
            'destinations': BackupDestinationConfigSerializer(dest_cfg).data,
            'sync': {
                'local_sync_status': schedule.local_sync_status,
                'last_local_sync_at': schedule.last_local_sync_at.isoformat() if schedule.last_local_sync_at else None,
                'usb_connected': schedule.usb_connected,
                'usb_status': schedule.usb_status,
                'pending_usb_count': schedule.pending_usb_count,
                'last_usb_sync_at': schedule.last_usb_sync_at.isoformat() if schedule.last_usb_sync_at else None,
            },
            'active_job': BackupRecordSummarySerializer(active_job).data if active_job else None,
            'recent_jobs': BackupJobSerializer(recent_jobs, many=True).data,
            'schedule': BackupScheduleConfigSerializer(schedule).data,
            'retention': BackupRetentionPolicySerializer(retention).data,
            'recent_backups': BackupRecordSummarySerializer(recent, many=True).data,
            'notifications': BackupNotificationSerializer(notifications, many=True).data,
            'unread_notifications': unread_notifications,
        })


class BackupCreateView(APIView):
    """POST /api/admin-portal/backups/create/ — Supports independent multi-destination selection."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        username, admin_id, ip = _admin_meta(request)

        allowed, retry_after = check_backup_rate_limit('create', username, max_requests=5, window_seconds=300)
        if not allowed:
            return Response(
                {'detail': 'Too many backup requests. Please wait before starting another backup.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(retry_after)},
            )

        if request.data.get('confirmed') is not True:
            return Response(
                {'detail': 'Explicit confirmation is required to start a new backup.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Parse selected destinations (defaults to VPS for backwards compatibility)
        raw_destinations = request.data.get('destinations')
        selected_destinations = []
        if isinstance(raw_destinations, dict):
            for key in ('vps', 'local', 'usb'):
                if raw_destinations.get(key) is True:
                    selected_destinations.append(key)
        elif isinstance(raw_destinations, list):
            for item in raw_destinations:
                norm = str(item or '').strip().lower()
                if norm in ('vps', 'local', 'usb') and norm not in selected_destinations:
                    selected_destinations.append(norm)
        else:
            selected_destinations = ['vps']

        if not selected_destinations:
            return Response(
                {
                    'success': False,
                    'error_code': 'NO_DESTINATION_SELECTED',
                    'detail': 'Select at least one backup destination (VPS, Local Computer, or USB Pendrive).',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Save optional validated folder preferences without failing unrelated destinations
        dest_cfg = BackupDestinationConfig.get_singleton()
        local_folder = request.data.get('local_folder_path')
        if local_folder:
            ok, msg = validate_safe_folder_path(local_folder)
            if not ok:
                return Response({'detail': msg, 'error_code': 'INVALID_LOCAL_PATH'}, status=status.HTTP_400_BAD_REQUEST)
            dest_cfg.local_folder_path = msg
        usb_folder = request.data.get('usb_folder_path')
        if usb_folder:
            ok, msg = validate_safe_folder_path(usb_folder)
            if not ok:
                return Response({'detail': msg, 'error_code': 'INVALID_USB_PATH'}, status=status.HTTP_400_BAD_REQUEST)
            dest_cfg.usb_folder_path = msg
        dest_cfg.save()

        # Prevent duplicate simultaneous VPS backup jobs
        if 'vps' in selected_destinations:
            existing = BackupRecord.objects.filter(
                is_deleted=False,
                status__in=ACTIVE_BACKUP_STATUSES,
            ).first()
            if existing:
                return Response(
                    {
                        'success': False,
                        'error_code': 'BACKUP_IN_PROGRESS',
                        'detail': f'Backup job "{existing.backup_id}" is already in progress.',
                        'active_job': BackupRecordSummarySerializer(existing).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        backup_type = str(request.data.get('backup_type', BackupType.MANUAL)).strip().lower()
        if backup_type not in (BackupType.MANUAL, BackupType.SCHEDULED, BackupType.PRE_RESTORE):
            backup_type = BackupType.MANUAL

        vps_ready_config = is_vps_configured()
        backup_id = generate_backup_id(backup_type)
        parent_job_id = generate_job_id('batch')
        initial_vps_status = (
            ComponentStatus.NOT_CONFIGURED
            if not vps_ready_config
            else (ComponentStatus.PENDING if 'vps' in selected_destinations else ComponentStatus.SKIPPED)
        )
        record = BackupRecord.objects.create(
            backup_id=backup_id,
            backup_type=backup_type,
            status=BackupStatus.QUEUED,
            progress_percent=0,
            current_step_message=f'Backup queued for: {", ".join(d.upper() for d in selected_destinations)}.',
            triggered_by=username,
            selected_destinations=selected_destinations,
            parent_job_id=parent_job_id,
            vps_status=initial_vps_status,
            local_sync_status=ComponentStatus.PENDING if 'local' in selected_destinations else ComponentStatus.SKIPPED,
            usb_sync_status=ComponentStatus.PENDING if 'usb' in selected_destinations else ComponentStatus.SKIPPED,
        )

        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_CREATE_REQUESTED',
            backup_id=backup_id,
            result='success',
            detail=f'Backup queued (type={backup_type}, destinations={selected_destinations}).',
            ip_address=ip,
        )

        jobs = start_multi_destination_backup(
            record,
            selected_destinations,
            admin_username=username,
            admin_id=admin_id,
            ip_address=ip,
        )

        return Response(
            {
                'success': True,
                'message': 'Selected backup jobs started independently.',
                'job_id': parent_job_id,
                'backup': BackupRecordSummarySerializer(record).data,
                'jobs': BackupJobSerializer(jobs, many=True).data,
            },
            status=status.HTTP_202_ACCEPTED,
        )


@method_decorator(never_cache, name='dispatch')
class BackupStatusView(APIView):
    """GET /api/admin-portal/backups/status/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        active_job = (
            BackupRecord.objects.filter(is_deleted=False, status__in=ACTIVE_BACKUP_STATUSES)
            .order_by('-created_at')
            .first()
        )
        latest = BackupRecord.objects.filter(is_deleted=False).order_by('-created_at').first()
        schedule = BackupScheduleConfig.get_singleton()
        return Response({
            'running': active_job is not None,
            'active_job': BackupRecordSummarySerializer(active_job).data if active_job else None,
            'latest_job': BackupRecordSummarySerializer(latest).data if latest else None,
            'maintenance_mode': schedule.maintenance_mode,
            'storage': get_storage_metrics(),
        })


@method_decorator(never_cache, name='dispatch')
class BackupHistoryView(APIView):
    """GET /api/admin-portal/backups/history/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = BackupRecord.objects.filter(is_deleted=False)

        status_filter = request.query_params.get('status', '').strip().lower()
        type_filter = request.query_params.get('backup_type', '').strip().lower()
        dest_filter = request.query_params.get('destination', '').strip().lower()
        date_from = request.query_params.get('date_from', '').strip()
        date_to = request.query_params.get('date_to', '').strip()
        search = request.query_params.get('search', '').strip()

        if status_filter and status_filter != 'all':
            qs = qs.filter(status=status_filter)
        if type_filter and type_filter != 'all':
            qs = qs.filter(backup_type=type_filter)
        if dest_filter == 'vps':
            qs = qs.filter(vps_status=ComponentStatus.COMPLETED)
        elif dest_filter == 'local':
            qs = qs.filter(local_sync_status=ComponentStatus.COMPLETED)
        elif dest_filter == 'usb':
            qs = qs.filter(usb_sync_status=ComponentStatus.COMPLETED)
        if search:
            qs = qs.filter(backup_id__icontains=search)

        if date_from:
            try:
                qs = qs.filter(created_at__date__gte=datetime.strptime(date_from, '%Y-%m-%d').date())
            except ValueError:
                return Response({'detail': 'date_from must be YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)
        if date_to:
            try:
                qs = qs.filter(created_at__date__lte=datetime.strptime(date_to, '%Y-%m-%d').date())
            except ValueError:
                return Response({'detail': 'date_to must be YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            page = max(1, int(request.query_params.get('page', '1')))
            page_size = min(100, max(1, int(request.query_params.get('page_size', '20'))))
        except ValueError:
            return Response({'detail': 'Invalid pagination values.'}, status=status.HTTP_400_BAD_REQUEST)

        total = qs.count()
        offset = (page - 1) * page_size
        items = qs.order_by('-created_at')[offset:offset + page_size]
        total_pages = max(1, (total + page_size - 1) // page_size)

        return Response({
            'results': BackupRecordSummarySerializer(items, many=True).data,
            'count': total,
            'page': page,
            'page_size': page_size,
            'total_pages': total_pages,
        })


@method_decorator(never_cache, name='dispatch')
class BackupDetailView(APIView):
    """GET /api/admin-portal/backups/<backup_id>/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, backup_id: str):
        if not validate_backup_id(backup_id):
            return Response({'detail': 'Invalid backup ID format.'}, status=status.HTTP_400_BAD_REQUEST)
        record = BackupRecord.objects.filter(backup_id=backup_id, is_deleted=False).first()
        if not record:
            return Response({'detail': 'Backup not found.'}, status=status.HTTP_404_NOT_FOUND)
        audit_events = BackupAuditEvent.objects.filter(backup_id=backup_id).order_by('-created_at')[:30]
        return Response({
            'backup': BackupRecordDetailSerializer(record).data,
            'audit_events': BackupAuditEventSerializer(audit_events, many=True).data,
        })


class BackupVerifyView(APIView):
    """
    POST /api/admin-portal/backups/verify/
    Upgraded with structured error responses, diagnostics, and async HTTP 202
    background job execution when the verification engine is available.
    """
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        username, admin_id, ip = _admin_meta(request)
        backup_id = str(request.data.get('backup_id', '')).strip()
        if not validate_backup_id(backup_id):
            return Response(
                {
                    'success': False,
                    'status': 'failed',
                    'message': 'A valid backup_id is required.',
                    'error_code': 'INVALID_BACKUP_ID',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed, retry_after = check_backup_rate_limit('verify', username, max_requests=10, window_seconds=300)
        if not allowed:
            return Response(
                {
                    'success': False,
                    'status': 'failed',
                    'message': 'Verification rate limit reached. Try again later.',
                    'error_code': 'RATE_LIMITED',
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(retry_after)},
            )

        record = BackupRecord.objects.filter(backup_id=backup_id, is_deleted=False).first()
        if not record:
            return Response(
                {
                    'success': False,
                    'status': 'failed',
                    'message': 'Backup record not found.',
                    'error_code': 'BACKUP_NOT_FOUND',
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # Prevent duplicate verification jobs on the same backup
        active_verify = BackupJob.objects.filter(
            backup_record=record,
            job_type=BackupJobType.VERIFY,
            status__in=(BackupJobStatus.QUEUED, BackupJobStatus.RUNNING),
        ).first()
        if active_verify:
            return Response(
                {
                    'success': False,
                    'status': 'running',
                    'message': 'A verification job is already running for this backup.',
                    'error_code': 'VERIFICATION_ALREADY_RUNNING',
                    'job_id': active_verify.job_id,
                },
                status=status.HTTP_409_CONFLICT,
            )

        diag = diagnose_backup_environment()
        if not diag['engine_ready']:
            # Honest 503 with structured diagnostics & logged failure job (never fakes success)
            fail_msg = diag.get('vps_config_message') or ' '.join(diag['missing_items'][:3])
            record.verification_status = ComponentStatus.FAILED
            record.verification_message = fail_msg
            record.save(update_fields=['verification_status', 'verification_message', 'updated_at'])
            fail_job = BackupJob.objects.create(
                job_id=generate_job_id('verify'),
                backup_record=record,
                backup_id=record.backup_id,
                job_type=BackupJobType.VERIFY,
                destination=BackupDestinationType.VPS,
                status=BackupJobStatus.UNAVAILABLE,
                progress_percent=None,
                error_code='BACKUP_ENGINE_UNAVAILABLE',
                error_message=fail_msg,
                current_step='Verification prerequisites missing.',
                triggered_by=username,
                started_at=dj_timezone.now(),
                finished_at=dj_timezone.now(),
            )
            emit_backup_notification(
                level='error',
                event_type='vps_config_error',
                dedup_key='vps_config_error',
                title='VPS backup configuration issue',
                message=fail_msg,
                backup_id=record.backup_id,
                actor=username,
            )
            log_operation(
                event_type='BACKUP_VERIFY_UNAVAILABLE',
                message=' '.join(diag['missing_items']),
                destination=BackupDestinationType.VPS,
                level='ERROR',
                backup_id=record.backup_id,
                job_id=fail_job.job_id,
                admin_username=username,
                error_code='BACKUP_ENGINE_UNAVAILABLE',
                result='failure',
                details={'missing_count': len(diag['missing_items']), 'platform': diag['platform']},
            )
            log_backup_audit(
                admin_username=username,
                admin_id=admin_id,
                operation='BACKUP_VERIFIED',
                backup_id=backup_id,
                result='failure',
                detail='BACKUP_ENGINE_UNAVAILABLE: ' + ' '.join(diag['missing_items'][:2]),
                ip_address=ip,
            )
            return Response(
                {
                    'success': False,
                    'verified': False,
                    'status': 'unavailable',
                    'message': (
                        'Backup verification service is unavailable on this host. '
                        + ' '.join(diag['missing_items'][:3])
                    ),
                    'error_code': 'BACKUP_ENGINE_UNAVAILABLE',
                    'job_id': fail_job.job_id,
                    'diagnostics': diag,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        full = bool(request.data.get('full', False))
        job = start_verify_job(
            record,
            full=full,
            admin_username=username,
            admin_id=admin_id,
            ip_address=ip,
        )
        return Response(
            {
                'success': True,
                'verified': None,
                'status': 'queued',
                'message': 'Backup verification job accepted and running in the background.',
                'job_id': job.job_id,
                'job': BackupJobSerializer(job).data,
                'backup': BackupRecordSummarySerializer(record).data,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class BackupRestoreView(APIView):
    """POST /api/admin-portal/backups/restore/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        username, admin_id, ip = _admin_meta(request)

        allowed, retry_after = check_backup_rate_limit('restore', username, max_requests=3, window_seconds=600)
        if not allowed:
            return Response(
                {'detail': 'Restore rate limit reached. Wait before retrying.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(retry_after)},
            )

        backup_id = str(request.data.get('backup_id', '')).strip()
        if not validate_backup_id(backup_id):
            return Response({'detail': 'A valid backup_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        if request.data.get('confirmed') is not True:
            return Response(
                {'detail': 'Explicit confirmation is required before restoration.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        mode = str(request.data.get('mode', 'isolated')).strip().lower()
        if mode not in ('isolated', 'production'):
            return Response({'detail': 'mode must be isolated or production.'}, status=status.HTTP_400_BAD_REQUEST)

        if mode == 'production' and request.data.get('confirm_phrase') != 'RESTORE_PRODUCTION':
            return Response(
                {'detail': 'Type RESTORE_PRODUCTION to confirm production disaster recovery.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reauth_error = _require_reauth(request, 'BACKUP_RESTORE', backup_id=backup_id)
        if reauth_error:
            return reauth_error

        record = BackupRecord.objects.filter(backup_id=backup_id, is_deleted=False).first()
        if not record:
            return Response({'detail': 'Backup not found.'}, status=status.HTTP_404_NOT_FOUND)

        if record.verification_status != ComponentStatus.VERIFIED:
            return Response(
                {'detail': 'Only verified backups can be restored automatically. Run Verify Backup first.'},
                status=status.HTTP_409_CONFLICT,
            )

        busy = BackupRecord.objects.filter(is_deleted=False, status__in=ACTIVE_BACKUP_STATUSES).first()
        if busy:
            return Response(
                {'detail': f'Cannot restore while "{busy.backup_id}" is active ({busy.status}).'},
                status=status.HTTP_409_CONFLICT,
            )

        ok, result = execute_restore_job(
            record,
            mode=mode,
            admin_username=username,
            admin_id=admin_id,
            ip_address=ip,
            target_pg_db=str(request.data.get('target_pg_db', '')).strip(),
            target_mongo_db=str(request.data.get('target_mongo_db', '')).strip(),
            target_media_dir=str(request.data.get('target_media_dir', '')).strip(),
        )
        return Response(
            {
                'restored': ok,
                'result': result,
                'backup': BackupRecordSummarySerializer(record).data,
            },
            status=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE if result.get('status') == 'unavailable' else status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


class BackupDeleteView(APIView):
    """POST / DELETE /api/admin-portal/backups/<backup_id>/delete/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, backup_id: str):
        return self._handle_delete(request, backup_id)

    def delete(self, request, backup_id: str):
        return self._handle_delete(request, backup_id)

    def _handle_delete(self, request, backup_id: str):
        import uuid
        from apps.undo.models import UNDO_WINDOW_SECONDS, UndoAction

        username, admin_id, ip = _admin_meta(request)
        if not validate_backup_id(backup_id):
            return Response({'detail': 'Invalid backup ID format.'}, status=status.HTTP_400_BAD_REQUEST)

        if request.data.get('confirmed') is not True:
            return Response({'detail': 'Explicit confirmation is required to delete a backup log.'}, status=status.HTTP_400_BAD_REQUEST)

        # Backup history log deletion no longer requires additional password re-verification.
        # Normal MongoDB admin authentication, `backups` RBAC permission, and CSRF remain enforced.
        # Permanent artifact cleanup (/cleanup/) and disaster recovery restore (/restore/) keep password re-auth.
        record = BackupRecord.objects.filter(backup_id=backup_id, is_deleted=False).first()
        if not record:
            return Response({'detail': 'Backup log not found.'}, status=status.HTTP_404_NOT_FOUND)

        if record.status in ACTIVE_BACKUP_STATUSES:
            return Response({'detail': 'Cannot delete a backup that is currently running or restoring.'}, status=status.HTTP_409_CONFLICT)

        if record.is_protected:
            return Response({'detail': 'This snapshot is marked as protected and cannot be deleted.'}, status=status.HTTP_409_CONFLICT)

        verified_qs = BackupRecord.objects.filter(
            is_deleted=False,
            verification_status=ComponentStatus.VERIFIED,
        ).order_by('-created_at')
        newest_verified = verified_qs.first()
        if newest_verified and newest_verified.backup_id == record.backup_id:
            return Response(
                {'detail': 'Safety block: the newest verified backup cannot be deleted.'},
                status=status.HTTP_409_CONFLICT,
            )

        remaining_recovery = BackupRecord.objects.filter(
            is_deleted=False,
            status__in=(BackupStatus.COMPLETED, BackupStatus.PARTIALLY_COMPLETED),
        ).count()
        if record.status in (BackupStatus.COMPLETED, BackupStatus.PARTIALLY_COMPLETED) and remaining_recovery <= 1:
            return Response(
                {'detail': 'Safety block: cannot delete the only remaining recovery copy.'},
                status=status.HTTP_409_CONFLICT,
            )

        previous_status = record.status
        now = dj_timezone.now()
        record.is_deleted = True
        record.status = BackupStatus.DELETED
        record.deleted_at = now
        record.deleted_by = username
        record.save(update_fields=['is_deleted', 'status', 'deleted_at', 'deleted_by', 'updated_at'])

        undo_action_id = str(uuid.uuid4())
        message = f'Backup log {backup_id} deleted successfully.'
        UndoAction.objects.create(
            action_id=undo_action_id,
            action_type='BACKUP_DELETE',
            admin_username=username,
            admin_id=admin_id,
            affected_record_id=backup_id,
            affected_record_type='BackupRecord',
            description=message,
            previous_state={
                'status': previous_status,
                'is_deleted': False,
            },
            restoration_data={'status': BackupStatus.DELETED},
            expiry_at=now + dj_timezone.timedelta(seconds=UNDO_WINDOW_SECONDS),
        )

        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_DELETED',
            backup_id=backup_id,
            result='success',
            detail=f'Backup log marked deleted (size={record.size_bytes} bytes). Actual backup files and Restic snapshots untouched.',
            ip_address=ip,
        )
        return Response({
            'message': message,
            'backup_id': backup_id,
            'undo': {
                'action_id': undo_action_id,
                'expires_in_seconds': UNDO_WINDOW_SECONDS,
            },
        })


class BackupRetentionView(APIView):
    """GET / PUT /api/admin-portal/backups/retention/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        policy = BackupRetentionPolicy.get_singleton()
        return Response(BackupRetentionPolicySerializer(policy).data)

    def put(self, request):
        username, admin_id, ip = _admin_meta(request)
        policy = BackupRetentionPolicy.get_singleton()
        serializer = BackupRetentionPolicySerializer(policy, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(updated_by=username)
        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_RETENTION_UPDATED',
            result='success',
            detail=(
                f'daily={policy.keep_daily_days}d, weekly={policy.keep_weekly_count}, '
                f'monthly={policy.keep_monthly_count}, min_verified={policy.min_verified_snapshots}'
            ),
            ip_address=ip,
        )
        return Response(BackupRetentionPolicySerializer(policy).data)


class BackupCleanupView(APIView):
    """POST /api/admin-portal/backups/cleanup/ — dry-run preview by default."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        username, admin_id, ip = _admin_meta(request)
        dry_run = request.data.get('dry_run', True) is not False
        policy = BackupRetentionPolicy.get_singleton()
        plan = compute_retention_plan(policy)

        public_plan = {k: v for k, v in plan.items() if k != 'candidate_objects'}
        public_plan['dry_run'] = dry_run

        if dry_run:
            return Response(public_plan)

        if request.data.get('confirmed') is not True:
            return Response(
                {'detail': 'Explicit confirmation is required to execute retention cleanup.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reauth_error = _require_reauth(request, 'BACKUP_CLEANUP')
        if reauth_error:
            return reauth_error

        deleted_ids = []
        now = dj_timezone.now()
        for rec in plan['candidate_objects']:
            if rec.is_protected or rec.status in ACTIVE_BACKUP_STATUSES:
                continue
            rec.is_deleted = True
            rec.status = BackupStatus.DELETED
            rec.deleted_at = now
            rec.deleted_by = username
            rec.save(update_fields=['is_deleted', 'status', 'deleted_at', 'deleted_by', 'updated_at'])
            deleted_ids.append(rec.backup_id)

        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_RETENTION_CLEANUP',
            result='success',
            detail=f'Retention cleanup removed {len(deleted_ids)} snapshot(s), freeing ~{plan["bytes_to_free"]} bytes.',
            ip_address=ip,
        )
        emit_backup_notification(
            level='info',
            event_type='retention_completed',
            title='Retention cleanup completed',
            message=f'Removed {len(deleted_ids)} expired snapshot(s) while preserving protected recovery copies.',
            actor=username,
        )
        public_plan['deleted_ids'] = deleted_ids
        public_plan['deleted_count'] = len(deleted_ids)
        return Response(public_plan)


@method_decorator(never_cache, name='dispatch')
class BackupSyncStatusView(APIView):
    """GET /api/admin-portal/backups/sync-status/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        schedule = BackupScheduleConfig.get_singleton()
        active_records = BackupRecord.objects.filter(
            is_deleted=False,
            vps_status=ComponentStatus.COMPLETED,
        )
        pending_local = active_records.exclude(local_sync_status=ComponentStatus.COMPLETED).count()
        pending_usb = active_records.exclude(usb_sync_status=ComponentStatus.COMPLETED).count()

        return Response({
            'vps': {
                'status': 'healthy' if not get_storage_metrics()['low_space_warning'] else 'warning',
                'storage': get_storage_metrics(),
            },
            'local': {
                'status': schedule.local_sync_status,
                'last_synced_at': schedule.last_local_sync_at.isoformat() if schedule.last_local_sync_at else None,
                'pending_count': pending_local,
            },
            'usb': {
                'connected': schedule.usb_connected,
                'status': schedule.usb_status,
                'last_synced_at': schedule.last_usb_sync_at.isoformat() if schedule.last_usb_sync_at else None,
                'pending_count': pending_usb,
            },
        })


class BackupSyncReportView(APIView):
    """
    POST /api/admin-portal/backups/sync-report/
    Dedicated token-authenticated status callback from the pull-based local sync
    client (`backup/local-sync/sync_client.py`). Fails closed if token env var
    is unconfigured.
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        expected_token = os.getenv('PEEKPAGE_SYNC_REPORT_TOKEN', '').strip()
        supplied_token = str(request.headers.get('X-PeekPage-Sync-Token', '')).strip()
        if not expected_token or not supplied_token or not hmac.compare_digest(expected_token, supplied_token):
            return Response({'detail': 'Unauthorized sync client.'}, status=status.HTTP_403_FORBIDDEN)

        local_data = request.data.get('local') or {}
        usb_data = request.data.get('usb') or {}
        now = dj_timezone.now()
        schedule = BackupScheduleConfig.get_singleton()

        local_status = str(local_data.get('status', '')).lower()
        if local_status in ('completed', 'failed', 'pending'):
            schedule.local_sync_status = local_status
            if local_status == 'completed':
                schedule.last_local_sync_at = now
                synced_ids = local_data.get('all_snapshots') or local_data.get('new_snapshots') or []
                for bid in synced_ids:
                    if validate_backup_id(str(bid)):
                        BackupRecord.objects.filter(backup_id=str(bid), is_deleted=False).update(
                            local_sync_status=ComponentStatus.COMPLETED,
                            local_synced_at=now,
                        )

        usb_status = str(usb_data.get('status', '')).lower()
        schedule.usb_connected = bool(usb_data.get('usb_connected', False))
        if usb_status in ('completed', 'failed', 'pending', 'disconnected'):
            schedule.usb_status = usb_status
            if usb_status == 'completed':
                schedule.last_usb_sync_at = now
                for bid in (usb_data.get('synced_snapshots') or []):
                    if validate_backup_id(str(bid)):
                        BackupRecord.objects.filter(backup_id=str(bid), is_deleted=False).update(
                            usb_sync_status=ComponentStatus.COMPLETED,
                            usb_synced_at=now,
                        )
            elif usb_status == 'disconnected':
                emit_backup_notification(
                    level='warning',
                    event_type='usb_disconnected',
                    title='USB backup drive disconnected',
                    message='Local backups remain safe; USB synchronization is queued until the drive reconnects.',
                )

        schedule.pending_usb_count = BackupRecord.objects.filter(
            is_deleted=False,
            vps_status=ComponentStatus.COMPLETED,
        ).exclude(usb_sync_status=ComponentStatus.COMPLETED).count()
        schedule.save()

        return Response({'ok': True, 'received_at': datetime.now(timezone.utc).isoformat()})


class BackupScheduleView(APIView):
    """GET / PUT /api/admin-portal/backups/schedule/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        schedule = BackupScheduleConfig.get_singleton()
        data = BackupScheduleConfigSerializer(schedule).data
        data['next_scheduled_run'] = get_next_scheduled_run(schedule) if schedule.enabled else None
        return Response(data)

    def put(self, request):
        username, admin_id, ip = _admin_meta(request)
        schedule = BackupScheduleConfig.get_singleton()
        serializer = BackupScheduleConfigSerializer(schedule, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(updated_by=username)
        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_SCHEDULE_UPDATED',
            result='success',
            detail=f'enabled={schedule.enabled}, daily_time={schedule.daily_time} {schedule.timezone_name}',
            ip_address=ip,
        )
        data = BackupScheduleConfigSerializer(schedule).data
        data['next_scheduled_run'] = get_next_scheduled_run(schedule) if schedule.enabled else None
        return Response(data)


class BackupNotificationsView(APIView):
    """GET notifications / POST mark read."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        items = BackupNotification.objects.order_by('-created_at')[:50]
        return Response({
            'results': BackupNotificationSerializer(items, many=True).data,
            'unread_count': BackupNotification.objects.filter(is_read=False).count(),
        })

    def post(self, request):
        notif_id = request.data.get('id')
        if notif_id:
            BackupNotification.objects.filter(pk=notif_id).update(is_read=True)
        else:
            BackupNotification.objects.filter(is_read=False).update(is_read=True)
        return Response({'unread_count': BackupNotification.objects.filter(is_read=False).count()})


# ==============================================================================
# NEW UPGRADED ENDPOINTS: Diagnostics, Jobs, Destinations, Retry, Logs, Agent Report
# ==============================================================================


@method_decorator(never_cache, name='dispatch')
class BackupDiagnosticsView(APIView):
    """GET /api/admin-portal/backups/diagnostics/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        return Response(diagnose_backup_environment())


@method_decorator(never_cache, name='dispatch')
class BackupJobsListView(APIView):
    """GET /api/admin-portal/backups/jobs/?backup_id=...&destination=..."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        qs = BackupJob.objects.all()
        backup_id = request.query_params.get('backup_id', '').strip()
        destination = request.query_params.get('destination', '').strip().lower()
        status_filter = request.query_params.get('status', '').strip().lower()
        if backup_id:
            qs = qs.filter(backup_id=backup_id)
        if destination in ('vps', 'local', 'usb', 'system'):
            qs = qs.filter(destination=destination)
        if status_filter and status_filter != 'all':
            qs = qs.filter(status=status_filter)
        return Response({'results': BackupJobSerializer(qs.order_by('-created_at')[:50], many=True).data})


@method_decorator(never_cache, name='dispatch')
class BackupJobDetailView(APIView):
    """GET /api/admin-portal/backups/jobs/<job_id>/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request, job_id: str):
        if not validate_backup_id(job_id):
            return Response({'detail': 'Invalid job ID format.'}, status=status.HTTP_400_BAD_REQUEST)
        job = BackupJob.objects.filter(job_id=job_id).first()
        if not job:
            return Response({'detail': 'Job not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(BackupJobSerializer(job).data)


class BackupDestinationsView(APIView):
    """GET / PUT /api/admin-portal/backups/destinations/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        cfg = BackupDestinationConfig.get_singleton()
        return Response(BackupDestinationConfigSerializer(cfg).data)

    def put(self, request):
        username, admin_id, ip = _admin_meta(request)
        cfg = BackupDestinationConfig.get_singleton()
        serializer = BackupDestinationConfigSerializer(cfg, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(updated_by=username)
        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_DESTINATIONS_UPDATED',
            result='success',
            detail=f'vps={cfg.vps_enabled}, local={cfg.local_enabled}, usb={cfg.usb_enabled}',
            ip_address=ip,
        )
        return Response(BackupDestinationConfigSerializer(cfg).data)


class BackupRetryView(APIView):
    """POST /api/admin-portal/backups/<backup_id>/retry/ — Retries a single destination."""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request, backup_id: str):
        username, admin_id, ip = _admin_meta(request)
        if not validate_backup_id(backup_id):
            return Response({'detail': 'Invalid backup ID format.'}, status=status.HTTP_400_BAD_REQUEST)

        destination = str(request.data.get('destination', '')).strip().lower()
        if destination not in ('vps', 'local', 'usb'):
            return Response(
                {'detail': 'destination must be one of: vps, local, usb.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if destination == 'vps' and not is_vps_configured():
            return Response(
                {
                    'success': False,
                    'error_code': 'VPS_NOT_CONFIGURED',
                    'detail': 'Not Configured – VPS Not Deployed. Configure /etc/peekpage-backup/backup.conf on your Ubuntu VPS to enable VPS retries.',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        record = BackupRecord.objects.filter(backup_id=backup_id, is_deleted=False).first()
        if not record:
            return Response({'detail': 'Backup not found.'}, status=status.HTTP_404_NOT_FOUND)

        active = BackupJob.objects.filter(
            backup_record=record,
            destination=destination,
            status__in=(BackupJobStatus.QUEUED, BackupJobStatus.RUNNING),
        ).first()
        if active:
            return Response(
                {'detail': f'A {destination.upper()} job is already running for this backup.', 'job_id': active.job_id},
                status=status.HTTP_409_CONFLICT,
            )

        job = start_destination_retry(
            record,
            destination,
            admin_username=username,
            admin_id=admin_id,
            ip_address=ip,
        )
        return Response(
            {
                'success': True,
                'message': f'Retry started for {destination.upper()} destination only.',
                'job_id': job.job_id,
                'job': BackupJobSerializer(job).data,
            },
            status=status.HTTP_202_ACCEPTED,
        )


def _filtered_operation_logs(request):
    qs = BackupOperationLog.objects.all()
    backup_id = request.query_params.get('backup_id', '').strip()
    destination = request.query_params.get('destination', '').strip().lower()
    result_filter = request.query_params.get('result', '').strip().lower()
    search = request.query_params.get('search', '').strip()
    date_from = request.query_params.get('date_from', '').strip()
    date_to = request.query_params.get('date_to', '').strip()

    if backup_id:
        qs = qs.filter(backup_id__icontains=backup_id)
    if destination and destination != 'all':
        qs = qs.filter(destination=destination)
    if result_filter and result_filter != 'all':
        qs = qs.filter(result=result_filter)
    if search:
        qs = qs.filter(message__icontains=search)
    if date_from:
        qs = qs.filter(created_at__date__gte=datetime.strptime(date_from, '%Y-%m-%d').date())
    if date_to:
        qs = qs.filter(created_at__date__lte=datetime.strptime(date_to, '%Y-%m-%d').date())
    return qs


@method_decorator(never_cache, name='dispatch')
class BackupOperationLogsView(APIView):
    """GET /api/admin-portal/backups/logs/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        try:
            qs = _filtered_operation_logs(request)
            page = max(1, int(request.query_params.get('page', '1')))
            page_size = min(100, max(1, int(request.query_params.get('page_size', '30'))))
        except ValueError:
            return Response({'detail': 'Invalid filter or pagination parameters.'}, status=status.HTTP_400_BAD_REQUEST)

        total = qs.count()
        offset = (page - 1) * page_size
        items = qs.order_by('-created_at')[offset:offset + page_size]
        return Response({
            'results': BackupOperationLogSerializer(items, many=True).data,
            'count': total,
            'page': page,
            'page_size': page_size,
            'total_pages': max(1, (total + page_size - 1) // page_size),
        })


class BackupOperationLogsExportView(APIView):
    """GET /api/admin-portal/backups/logs/export/?format=csv|txt"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        export_fmt = (
            request.query_params.get('file_format')
            or request.query_params.get('export_format')
            or request.query_params.get('format')
            or 'csv'
        ).strip().lower()
        try:
            rows = list(_filtered_operation_logs(request).order_by('-created_at')[:1000])
        except ValueError:
            return Response({'detail': 'Invalid date filter.'}, status=status.HTTP_400_BAD_REQUEST)

        if export_fmt == 'txt':
            lines = [
                f'[{r.created_at.isoformat()}] [{r.level}] [{r.destination.upper()}] '
                f'[backup={r.backup_id or "-"}] [job={r.job_id or "-"}] '
                f'[{r.result}] {r.error_code + " - " if r.error_code else ""}{r.message}'
                for r in rows
            ]
            resp = HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')
            resp['Content-Disposition'] = 'attachment; filename="peekpage_backup_logs.txt"'
            return resp

        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(['Timestamp', 'Level', 'Destination', 'Backup ID', 'Job ID', 'Event', 'Result', 'Error Code', 'Admin', 'Message'])
        for r in rows:
            writer.writerow([
                sanitize_csv_cell(r.created_at.isoformat()),
                sanitize_csv_cell(r.level),
                sanitize_csv_cell(r.destination),
                sanitize_csv_cell(r.backup_id),
                sanitize_csv_cell(r.job_id),
                sanitize_csv_cell(r.event_type),
                sanitize_csv_cell(r.result),
                sanitize_csv_cell(r.error_code),
                sanitize_csv_cell(r.admin_username),
                sanitize_csv_cell(r.message),
            ])
        resp = HttpResponse(output.getvalue(), content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = 'attachment; filename="peekpage_backup_logs.csv"'
        return resp


class BackupAgentReportView(APIView):
    """
    POST /api/admin-portal/backups/agent-report/
    Validates the temporary high-entropy Bearer session token established via
    6-digit pairing (NO permanent token in `.env`). Fails closed (403).
    """
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        auth_header = str(request.headers.get('Authorization', '')).strip()
        if not validate_windows_agent_bearer(auth_header):
            return Response({'detail': 'Unauthorized or expired backup agent session.'}, status=status.HTTP_403_FORBIDDEN)

        now = dj_timezone.now()
        dest_cfg = BackupDestinationConfig.get_singleton()
        dest_cfg.agent_connected = True
        dest_cfg.agent_last_seen_at = now
        if 'local_available_bytes' in request.data and request.data['local_available_bytes'] is not None:
            dest_cfg.local_available_bytes = int(request.data['local_available_bytes'])
        if 'usb_available_bytes' in request.data and request.data['usb_available_bytes'] is not None:
            dest_cfg.usb_available_bytes = int(request.data['usb_available_bytes'])
        dest_cfg.save()

        job_id = str(request.data.get('job_id', '')).strip()
        if job_id and validate_backup_id(job_id):
            job = BackupJob.objects.filter(job_id=job_id).first()
            if job:
                new_status = str(request.data.get('status', '')).lower()
                if new_status in BackupJobStatus.values:
                    job.status = new_status
                if 'progress_percent' in request.data:
                    pct = request.data.get('progress_percent')
                    job.progress_percent = int(pct) if pct is not None else None
                if request.data.get('transfer_size_bytes') is not None:
                    job.transfer_size_bytes = int(request.data['transfer_size_bytes'])
                if request.data.get('current_step'):
                    job.current_step = sanitize_backup_text(request.data['current_step'], max_length=255)
                if request.data.get('error_code'):
                    job.error_code = sanitize_backup_text(request.data['error_code'], max_length=64)
                if request.data.get('error_message'):
                    job.error_message = sanitize_backup_text(request.data['error_message'], max_length=500)
                if new_status in (BackupJobStatus.COMPLETED, BackupJobStatus.FAILED, BackupJobStatus.CANCELLED):
                    job.finished_at = now
                job.save()

                if job.backup_record_id:
                    rec = job.backup_record
                    if job.destination == 'local':
                        rec.local_sync_status = ComponentStatus.COMPLETED if new_status == 'completed' else (
                            ComponentStatus.FAILED if new_status == 'failed' else ComponentStatus.RUNNING
                        )
                        if job.transfer_size_bytes is not None:
                            rec.local_transfer_size_bytes = job.transfer_size_bytes
                        if new_status == 'failed' and job.error_message:
                            rec.local_error = job.error_message
                        elif new_status == 'completed':
                            rec.local_error = ''
                            rec.local_synced_at = now
                            dest_cfg.local_last_success_at = now
                            dest_cfg.save(update_fields=['local_last_success_at', 'updated_at'])
                        rec.save(update_fields=['local_sync_status', 'local_transfer_size_bytes', 'local_error', 'local_synced_at', 'updated_at'])
                    elif job.destination == 'usb':
                        rec.usb_sync_status = ComponentStatus.COMPLETED if new_status == 'completed' else (
                            ComponentStatus.FAILED if new_status == 'failed' else ComponentStatus.RUNNING
                        )
                        if job.transfer_size_bytes is not None:
                            rec.usb_transfer_size_bytes = job.transfer_size_bytes
                        if new_status == 'failed' and job.error_message:
                            rec.usb_error = job.error_message
                        elif new_status == 'completed':
                            rec.usb_error = ''
                            rec.usb_synced_at = now
                            dest_cfg.usb_last_success_at = now
                            dest_cfg.save(update_fields=['usb_last_success_at', 'updated_at'])
                        rec.save(update_fields=['usb_sync_status', 'usb_transfer_size_bytes', 'usb_error', 'usb_synced_at', 'updated_at'])
                    reconcile_backup_record_status(rec.pk)

                log_operation(
                    event_type=f'AGENT_JOB_{job.status.upper()}',
                    message=job.current_step or f'Agent reported status {job.status}',
                    destination=job.destination,
                    level='ERROR' if job.status == BackupJobStatus.FAILED else 'INFO',
                    backup_id=job.backup_id,
                    job_id=job.job_id,
                    admin_username='windows-agent',
                    error_code=job.error_code,
                    result='success' if job.status == BackupJobStatus.COMPLETED else (
                        'failure' if job.status == BackupJobStatus.FAILED else 'info'
                    ),
                )

        return Response({'ok': True, 'received_at': now.isoformat()})


# ==============================================================================
# TEMPORARY 6-DIGIT PAIRING & AUTHENTICATED WINDOWS AGENT PROXY VIEWS
# Browser NEVER receives or stores the agent session credential!
# ==============================================================================


class BackupAgentStatusView(APIView):
    """GET /api/admin-portal/backups/agent/status/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        health = probe_windows_agent_health()
        if health.get('connected'):
            ok, _code, live = _call_windows_agent('/api/status', method='GET', timeout=5)
            if ok:
                health['local_folder'] = live.get('local_folder', '')
                health['local_access'] = live.get('local_access')
                health['selected_usb'] = live.get('selected_usb')
                health['usb_drives_count'] = live.get('usb_drives_count', 0)
        return Response(health)


class BackupAgentPairView(APIView):
    """POST /api/admin-portal/backups/agent/pair/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        username, admin_id, ip = _admin_meta(request)
        allowed, retry_after = check_backup_rate_limit('agent_pair', username, max_requests=10, window_seconds=300)
        if not allowed:
            return Response(
                {
                    'success': False,
                    'error_code': 'PAIRING_RATE_LIMITED',
                    'detail': 'Too many pairing attempts. Please wait a minute and try again.',
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={'Retry-After': str(retry_after)},
            )

        pairing_token = str(request.data.get('pairing_token', '')).strip()
        ok, code, payload = pair_windows_agent(pairing_token, admin_username=username)

        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_AGENT_PAIRED' if ok else 'BACKUP_AGENT_PAIR_FAILED',
            result='success' if ok else 'failure',
            detail=payload.get('message') or payload.get('detail') or '',
            ip_address=ip,
        )
        return Response(payload, status=code)


class BackupAgentDisconnectView(APIView):
    """POST /api/admin-portal/backups/agent/disconnect/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        username, admin_id, ip = _admin_meta(request)
        result = disconnect_windows_agent()
        log_backup_audit(
            admin_username=username,
            admin_id=admin_id,
            operation='BACKUP_AGENT_DISCONNECTED',
            result='success',
            detail='Administrator disconnected Windows Backup Agent and invalidated session.',
            ip_address=ip,
        )
        return Response(result)


class BackupAgentFolderSelectView(APIView):
    """POST /api/admin-portal/backups/agent/folder/select/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        ok, code, data = _call_windows_agent('/api/folder/select', {}, method='POST', timeout=120)
        if not ok:
            return Response({'success': False, **data}, status=code)
        if data.get('selected') and data.get('path'):
            dest_cfg = BackupDestinationConfig.get_singleton()
            dest_cfg.local_folder_path = data['path']
            dest_cfg.local_available_bytes = data.get('free_bytes')
            dest_cfg.local_enabled = True
            dest_cfg.save()
        return Response(data, status=status.HTTP_200_OK)


class BackupAgentFolderTestView(APIView):
    """POST /api/admin-portal/backups/agent/folder/test/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        raw_path = str(request.data.get('path', '')).strip()
        if raw_path:
            safe_ok, safe_msg = validate_safe_folder_path(raw_path)
            if not safe_ok:
                return Response({'accessible': False, 'error_code': 'INVALID_PATH', 'message': safe_msg}, status=status.HTTP_400_BAD_REQUEST)
        ok, code, data = _call_windows_agent(
            '/api/folder/test',
            {'path': raw_path, 'create_if_missing': bool(request.data.get('create_if_missing', False))},
            method='POST',
            timeout=15,
        )
        if not ok:
            return Response({'accessible': False, **data}, status=code)
        return Response(data, status=status.HTTP_200_OK)


class BackupAgentUsbDrivesView(APIView):
    """GET /api/admin-portal/backups/agent/usb/drives/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def get(self, request):
        ok, code, data = _call_windows_agent('/api/usb/drives', method='GET', timeout=10)
        if not ok:
            return Response({'drives': [], 'count': 0, **data}, status=code)
        return Response(data, status=status.HTTP_200_OK)


class BackupAgentUsbSelectView(APIView):
    """POST /api/admin-portal/backups/agent/usb/select/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        payload = {
            'drive_letter': str(request.data.get('drive_letter', '')).strip(),
            'drive_id': str(request.data.get('drive_id', '')).strip(),
            'label': str(request.data.get('label', '')).strip(),
            'folder_name': str(request.data.get('folder_name', 'PeekPage_Backups')).strip(),
            'register_marker': bool(request.data.get('register_marker', True)),
        }
        ok, code, data = _call_windows_agent('/api/usb/select', payload, method='POST', timeout=15)
        if not ok:
            return Response({'selected': False, **data}, status=code)
        if data.get('selected'):
            dest_cfg = BackupDestinationConfig.get_singleton()
            drive = data.get('drive') or {}
            access = data.get('access') or {}
            dest_cfg.usb_drive_letter = drive.get('drive_letter', '')
            dest_cfg.usb_drive_id = drive.get('drive_id', '')
            dest_cfg.usb_drive_label = drive.get('label', '')
            dest_cfg.usb_folder_path = access.get('path', '')
            dest_cfg.usb_available_bytes = access.get('free_bytes')
            dest_cfg.usb_enabled = True
            dest_cfg.save()
        return Response(data, status=status.HTTP_200_OK)


class BackupAgentUsbTestView(APIView):
    """POST /api/admin-portal/backups/agent/usb/test/"""
    authentication_classes = []
    permission_classes = [IsMongoDBAdminAuthenticated]

    def post(self, request):
        ok, code, data = _call_windows_agent('/api/usb/test', {}, method='POST', timeout=15)
        if not ok:
            return Response({'accessible': False, 'connected': False, **data}, status=code)
        return Response(data, status=status.HTTP_200_OK)
