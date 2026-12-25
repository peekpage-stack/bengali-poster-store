"""
Backup & Disaster Recovery Services
-----------------------------------
Provides secret-free logging, admin password re-verification, safe retention
calculations, rate limiting, storage inspection, and controlled execution of
backup/verify/restore scripts without exposing arbitrary shell execution.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import re
import secrets
import shutil
import subprocess
import threading
import hmac
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import bcrypt
from django.conf import settings
from django.core.cache import cache
from django.db import close_old_connections, connection
from django.utils import timezone as dj_timezone

from apps.admin_auth.mongo import get_admin_logs_collection
from apps.notifications.models import Notification, NotificationType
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

LOGGER = logging.getLogger(__name__)
IST_TZ = ZoneInfo('Asia/Kolkata')
BACKUP_ID_RE = re.compile(r'^[A-Za-z0-9._-]{4,80}$')
SECRET_SCRUB_PATTERNS = [
    re.compile(r'(mongodb(?:\+srv)?://)[^\s@]+@', re.IGNORECASE),
    re.compile(r'(postgres(?:ql)?://)[^\s@]+@', re.IGNORECASE),
    re.compile(r'(?i)(password|passwd|secret|token|api[_-]?key|signing[_-]?key)\s*[:=]\s*\S+'),
]


def sanitize_backup_text(text: str, max_length: int = 1000) -> str:
    """Scrubs potential secrets/credentials from log and error messages."""
    cleaned = str(text or '')
    for pattern in SECRET_SCRUB_PATTERNS:
        cleaned = pattern.sub(lambda m: f'{m.group(1)}[REDACTED]' if m.lastindex else '[REDACTED]', cleaned)
    return cleaned.strip()[:max_length]


def generate_backup_id(backup_type: str = BackupType.MANUAL) -> str:
    now_ist = datetime.now(IST_TZ)
    suffix = secrets.token_hex(3)
    safe_type = re.sub(r'[^a-z_]', '', str(backup_type).lower()) or 'manual'
    return f'pkp-{now_ist.strftime("%Y%m%d-%H%M%S")}-{safe_type}-{suffix}'


def validate_backup_id(backup_id: str) -> bool:
    return bool(isinstance(backup_id, str) and BACKUP_ID_RE.fullmatch(backup_id))


def verify_admin_password(admin_user: dict | None, supplied_password: str) -> bool:
    """Re-verifies the authenticated admin's bcrypt password stored in MongoDB."""
    if not admin_user or not isinstance(supplied_password, str) or not supplied_password:
        return False
    password_hash = admin_user.get('password')
    if not isinstance(password_hash, str) or not password_hash:
        return False
    try:
        return bcrypt.checkpw(supplied_password.encode('utf-8'), password_hash.encode('utf-8'))
    except ValueError:
        return False


def get_client_ip(request) -> str:
    try:
        from utils.rate_limiting.config import ClientIdentityResolver
        return str(ClientIdentityResolver.get_trusted_client_ip(request) or '')
    except Exception:
        return str(request.META.get('REMOTE_ADDR', '') or '')


def check_backup_rate_limit(scope: str, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
    """Cache-backed sliding counter rate limiter for sensitive backup endpoints."""
    cache_key = f'backup_rl:{scope}:{key}'
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window_seconds)
        count = 1
    if count > max_requests:
        return False, window_seconds
    return True, 0


def log_backup_audit(
    *,
    admin_username: str,
    operation: str,
    result: str = 'success',
    backup_id: str = '',
    detail: str = '',
    admin_id: str = '',
    ip_address: str = '',
) -> None:
    """Records sensitive backup actions in PostgreSQL and MongoDB audit logs."""
    safe_detail = sanitize_backup_text(detail, max_length=600)
    try:
        BackupAuditEvent.objects.create(
            admin_username=admin_username or 'system',
            admin_id=str(admin_id or ''),
            operation=operation,
            backup_id=backup_id or '',
            result='success' if result == 'success' else 'failure',
            detail=safe_detail,
            ip_address=ip_address or '',
        )
    except Exception as exc:
        LOGGER.error('Failed to persist BackupAuditEvent: %s', type(exc).__name__)

    try:
        get_admin_logs_collection().insert_one({
            'admin': admin_username or 'system',
            'admin_id': str(admin_id or ''),
            'action': operation,
            'record_id': backup_id or '',
            'description': safe_detail or operation.replace('_', ' ').title(),
            'ip_address': ip_address or '',
            'result': 'success' if result == 'success' else 'failure',
            'success': result == 'success',
            'timestamp': datetime.now(timezone.utc),
        })
    except Exception as exc:
        LOGGER.warning('MongoDB audit mirror skipped for %s: %s', operation, type(exc).__name__)


def emit_backup_notification(
    *,
    level: str,
    event_type: str,
    title: str,
    message: str,
    backup_id: str = '',
    actor: str = 'system',
    dedup_key: str = '',
) -> BackupNotification:
    """
    Creates or deduplicates a secret-free BackupNotification.
    If an unresolved notification with the same `dedup_key` already exists,
    updates its occurrence count, last_occurred_at, message, and backup_id
    instead of flooding the Admin Panel with identical alerts.
    """
    safe_msg = sanitize_backup_text(message, max_length=500)
    resolved_level = level if level in ('info', 'success', 'warning', 'error') else 'info'
    effective_key = dedup_key.strip()[:128] if dedup_key else ''

    if effective_key:
        existing = (
            BackupNotification.objects.filter(dedup_key=effective_key, is_resolved=False)
            .order_by('-last_occurred_at')
            .first()
        )
        if existing:
            existing.occurrence_count = int(existing.occurrence_count or 1) + 1
            existing.message = safe_msg
            existing.title = title[:200]
            existing.level = resolved_level
            existing.backup_id = backup_id or existing.backup_id
            existing.is_read = False
            existing.last_occurred_at = dj_timezone.now()
            existing.save(update_fields=[
                'occurrence_count',
                'message',
                'title',
                'level',
                'backup_id',
                'is_read',
                'last_occurred_at',
            ])
            return existing

    notif = BackupNotification.objects.create(
        level=resolved_level,
        event_type=event_type,
        dedup_key=effective_key,
        title=title[:200],
        message=safe_msg,
        backup_id=backup_id or '',
    )
    try:
        Notification.objects.create(
            notification_type=(
                NotificationType.SYSTEM_ERROR
                if resolved_level == 'error'
                else NotificationType.USER_ACTION
            ),
            title=f'Backup: {title}'[:255],
            message=safe_msg,
            actor=actor or 'system',
            metadata={'backup_id': backup_id, 'event_type': event_type, 'level': resolved_level, 'dedup_key': effective_key},
        )
    except Exception as exc:
        LOGGER.warning('Could not mirror backup notification: %s', type(exc).__name__)
    return notif


def resolve_backup_notifications(dedup_key: str) -> int:
    """Marks matching unresolved backup notifications as resolved while preserving history."""
    if not dedup_key:
        return 0
    return BackupNotification.objects.filter(
        dedup_key=dedup_key,
        is_resolved=False,
    ).update(is_resolved=True, resolved_at=dj_timezone.now())


def get_next_scheduled_run(schedule: BackupScheduleConfig) -> str:
    """Computes the next daily backup timestamp in the configured timezone."""
    try:
        tz = ZoneInfo(schedule.timezone_name or 'Asia/Kolkata')
    except Exception:
        tz = IST_TZ
    try:
        hour_str, minute_str = (schedule.daily_time or '02:00').split(':', 1)
        hour, minute = int(hour_str), int(minute_str)
    except ValueError:
        hour, minute = 2, 0

    now = datetime.now(tz)
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate.isoformat()


def get_storage_metrics() -> dict[str, Any]:
    """Returns numeric storage telemetry without exposing sensitive filesystem paths."""
    probe_dir = os.getenv('PEEKPAGE_BACKUP_BASE_DIR', '')
    if not probe_dir or not os.path.isdir(probe_dir):
        probe_dir = str(settings.BASE_DIR)

    try:
        usage = shutil.disk_usage(probe_dir)
        used_percent = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0
    except OSError:
        return {
            'total_bytes': 0,
            'used_bytes': 0,
            'available_bytes': 0,
            'used_percent': 0.0,
            'low_space_warning': False,
        }

    available_gb = usage.free / (1024 ** 3)
    low_space = used_percent >= 85.0 or available_gb < 5.0
    return {
        'total_bytes': usage.total,
        'used_bytes': usage.used,
        'available_bytes': usage.free,
        'used_percent': used_percent,
        'low_space_warning': low_space,
    }


def compute_retention_plan(policy: BackupRetentionPolicy) -> dict[str, Any]:
    """
    Calculates which backups would be removed under `policy`.
    Hard safety rules:
    - Never deletes the newest verified backup.
    - Never deletes the only remaining recovery copy.
    - Never deletes a backup currently being restored or active.
    - Never deletes a backup marked `is_protected`.
    - Always keeps at least `min_verified_snapshots` verified snapshots.
    """
    now = dj_timezone.now()
    all_records = list(
        BackupRecord.objects.filter(is_deleted=False)
        .exclude(status=BackupStatus.FAILED)
        .order_by('-created_at')
    )
    verified_records = [r for r in all_records if r.verification_status == ComponentStatus.VERIFIED]
    newest_verified_id = verified_records[0].backup_id if verified_records else None
    min_keep = max(1, int(policy.min_verified_snapshots))
    daily_cutoff = now - timedelta(days=int(policy.keep_daily_days))

    protected_ids: set[str] = set()
    warnings: list[str] = []

    if newest_verified_id:
        protected_ids.add(newest_verified_id)

    for rec in verified_records[:min_keep]:
        protected_ids.add(rec.backup_id)

    if len(verified_records) <= min_keep:
        warnings.append(
            f'Only {len(verified_records)} verified snapshot(s) exist (minimum required: {min_keep}). '
            'No verified backups will be deleted.'
        )

    # Keep weekly buckets (one latest per ISO week) and monthly buckets (one latest per YYYY-MM)
    weekly_kept_keys: set[tuple[int, int]] = set()
    monthly_kept_keys: set[tuple[int, int]] = set()

    for rec in all_records:
        if rec.is_protected or rec.status in ACTIVE_BACKUP_STATUSES:
            protected_ids.add(rec.backup_id)
            continue
        ts = rec.created_at.astimezone(IST_TZ)
        if rec.created_at >= daily_cutoff:
            protected_ids.add(rec.backup_id)
            continue
        week_key = (ts.isocalendar()[0], ts.isocalendar()[1])
        if len(weekly_kept_keys) < policy.keep_weekly_count and week_key not in weekly_kept_keys:
            weekly_kept_keys.add(week_key)
            protected_ids.add(rec.backup_id)
            continue
        month_key = (ts.year, ts.month)
        if len(monthly_kept_keys) < policy.keep_monthly_count and month_key not in monthly_kept_keys:
            monthly_kept_keys.add(month_key)
            protected_ids.add(rec.backup_id)

    candidates = [r for r in all_records if r.backup_id not in protected_ids]

    # Final hard safeguard: never allow deletion of the only remaining recovery copy
    if all_records and len(candidates) >= len(all_records):
        protected_ids.add(all_records[0].backup_id)
        candidates = [r for r in all_records if r.backup_id not in protected_ids]
        warnings.append('Safeguard engaged: newest remaining recovery snapshot preserved.')

    bytes_to_free = sum(int(r.size_bytes or 0) for r in candidates)
    return {
        'total_evaluated': len(all_records),
        'total_verified': len(verified_records),
        'kept_count': len(all_records) - len(candidates),
        'to_delete_count': len(candidates),
        'bytes_to_free': bytes_to_free,
        'prune_local_sync': bool(policy.prune_local_sync),
        'prune_usb_sync': bool(policy.prune_usb_sync),
        'warnings': warnings,
        'candidates': [
            {
                'backup_id': r.backup_id,
                'backup_type': r.backup_type,
                'created_at': r.created_at.isoformat(),
                'size_bytes': r.size_bytes,
                'verification_status': r.verification_status,
            }
            for r in candidates
        ],
        'candidate_objects': candidates,
    }


def _resolve_backup_scripts_dir() -> Path:
    configured = os.getenv('PEEKPAGE_BACKUP_SCRIPTS_DIR', '').strip()
    if configured:
        return Path(configured)
    return Path(settings.BASE_DIR).parent / 'backup' / 'scripts'


def _resolve_backup_config_file() -> str:
    return os.getenv('PEEKPAGE_BACKUP_CONFIG', '/etc/peekpage-backup/backup.conf').strip()


def _check_engine_available(script_name: str) -> tuple[bool, Path | None, str, str]:
    """
    Validates that the configured shell script, bash executable, and protected
    backup config exist before attempting execution. Never fakes success.
    """
    scripts_dir = _resolve_backup_scripts_dir()
    script_path = scripts_dir / script_name
    config_file = _resolve_backup_config_file()
    bash_bin = shutil.which('bash')

    if not script_path.is_file():
        return False, None, config_file, f'Backup script "{script_name}" was not found.'
    if not bash_bin:
        return False, None, config_file, 'Bash shell is not available on this host. Production backups run on Ubuntu VPS.'
    if not os.path.isfile(config_file) or not os.access(config_file, os.R_OK):
        return (
            False,
            None,
            config_file,
            'Protected VPS backup configuration file is not installed or unreadable. '
            'Configure /etc/peekpage-backup/backup.conf on the Ubuntu VPS before running live backups.',
        )
    return True, script_path, config_file, ''


def execute_backup_job(record_id: int, backup_type: str, admin_username: str, admin_id: str, ip_address: str) -> None:
    """
    Runs the backup engine in a background worker thread with strict
    `shell=False` invocation and step-by-step DB status updates.
    """
    close_old_connections()
    try:
        record = BackupRecord.objects.get(pk=record_id)
    except BackupRecord.DoesNotExist:
        return

    try:
        record.status = BackupStatus.PREPARING
        record.progress_percent = 10
        record.current_step_message = 'Checking backup repository, encryption configuration, and disk space.'
        record.save(update_fields=['status', 'progress_percent', 'current_step_message', 'updated_at'])

        storage = get_storage_metrics()
        if storage['low_space_warning']:
            emit_backup_notification(
                level='warning',
                event_type='storage_low',
                title='VPS storage is running low',
                message=f'Available storage is at {round(storage["available_bytes"] / (1024**3), 1)} GB ({storage["used_percent"]}% used).',
                backup_id=record.backup_id,
                actor=admin_username,
            )

        cfg_health = inspect_vps_config()
        if cfg_health['status'] in ('MISSING', 'UNREADABLE', 'INVALID'):
            error_msg = cfg_health['message']
            record.status = BackupStatus.FAILED
            record.progress_percent = 0
            record.current_step_message = f'VPS configuration {cfg_health["status"]}.'
            record.error_summary = sanitize_backup_text(error_msg)
            record.vps_error = sanitize_backup_text(error_msg)
            record.vps_status = ComponentStatus.FAILED
            record.verification_status = ComponentStatus.NOT_APPLICABLE
            record.verification_message = 'Not applicable: VPS snapshot was not created.'
            record.save()
            log_backup_audit(
                admin_username=admin_username,
                admin_id=admin_id,
                operation='BACKUP_CREATE_FAILED',
                backup_id=record.backup_id,
                result='failure',
                detail=f'[{cfg_health["status"]}] {error_msg}',
                ip_address=ip_address,
            )
            emit_backup_notification(
                level='error',
                event_type='vps_config_error',
                dedup_key='vps_config_error',
                title='Backup could not start',
                message=error_msg,
                backup_id=record.backup_id,
                actor=admin_username,
            )
            return

        ok, script_path, config_file, error_msg = _check_engine_available('create_backup.sh')
        if not ok or script_path is None:
            record.status = BackupStatus.FAILED
            record.progress_percent = 0
            record.current_step_message = 'Backup engine prerequisites are not configured.'
            record.error_summary = sanitize_backup_text(error_msg)
            record.vps_error = sanitize_backup_text(error_msg)
            record.vps_status = ComponentStatus.FAILED
            record.verification_status = ComponentStatus.NOT_APPLICABLE
            record.verification_message = 'Not applicable: VPS snapshot was not created.'
            record.save()
            log_backup_audit(
                admin_username=admin_username,
                admin_id=admin_id,
                operation='BACKUP_CREATE_FAILED',
                backup_id=record.backup_id,
                result='failure',
                detail=error_msg,
                ip_address=ip_address,
            )
            emit_backup_notification(
                level='error',
                event_type='vps_config_error',
                dedup_key='vps_config_error',
                title='Backup could not start',
                message=error_msg,
                backup_id=record.backup_id,
                actor=admin_username,
            )
            return

        bash_bin = shutil.which('bash') or 'bash'
        cmd = [
            bash_bin,
            str(script_path),
            '--config',
            config_file,
            '--type',
            backup_type,
            '--backup-id',
            record.backup_id,
        ]
        record.status = BackupStatus.BACKING_UP_POSTGRES
        record.progress_percent = 25
        record.current_step_message = 'Running encrypted incremental backup pipeline (PostgreSQL, MongoDB, media, config).'
        record.postgresql_status = ComponentStatus.IN_PROGRESS
        record.mongodb_status = ComponentStatus.IN_PROGRESS
        record.media_status = ComponentStatus.IN_PROGRESS
        record.vps_status = ComponentStatus.IN_PROGRESS
        record.save()

        completed = subprocess.run(
            cmd,
            shell=False,
            capture_output=True,
            text=True,
            timeout=3600,
            check=False,
        )

        if completed.returncode != 0:
            err = sanitize_backup_text(completed.stderr or 'Backup script exited with an error.')
            record.status = BackupStatus.FAILED
            record.progress_percent = 0
            record.postgresql_status = ComponentStatus.FAILED if 'PostgreSQL' in err else record.postgresql_status
            record.mongodb_status = ComponentStatus.FAILED if 'MongoDB' in err else record.mongodb_status
            record.vps_status = ComponentStatus.FAILED
            record.verification_status = ComponentStatus.FAILED
            record.error_summary = err
            record.current_step_message = 'Backup failed. See sanitized error summary.'
            record.save()
            log_backup_audit(
                admin_username=admin_username,
                admin_id=admin_id,
                operation='BACKUP_CREATE_FAILED',
                backup_id=record.backup_id,
                result='failure',
                detail=err,
                ip_address=ip_address,
            )
            emit_backup_notification(
                level='error',
                event_type='backup_failed',
                title='Backup failed',
                message=err,
                backup_id=record.backup_id,
                actor=admin_username,
            )
            return

        manifest = json.loads(completed.stdout)
        components = manifest.get('components', {})
        verification = manifest.get('verification', {})
        verified = verification.get('status') == 'verified'

        record.postgresql_status = components.get('postgresql', {}).get('status', ComponentStatus.COMPLETED)
        record.mongodb_status = components.get('mongodb', {}).get('status', ComponentStatus.COMPLETED)
        record.media_status = components.get('media', {}).get('status', ComponentStatus.COMPLETED)
        record.source_status = components.get('source_code', {}).get('status', ComponentStatus.SKIPPED)
        record.config_status = components.get('configuration', {}).get('status', ComponentStatus.SKIPPED)
        record.vps_status = ComponentStatus.COMPLETED
        record.local_sync_status = ComponentStatus.PENDING
        record.usb_sync_status = ComponentStatus.PENDING
        record.verification_status = ComponentStatus.VERIFIED if verified else ComponentStatus.FAILED
        record.size_bytes = int(manifest.get('total_size_bytes', 0))
        record.media_file_count = int(components.get('media', {}).get('file_count', 0))
        record.restic_snapshot_id = str(manifest.get('restic_snapshot_id', ''))
        record.application_version = str(manifest.get('application_version', ''))
        record.git_commit = str(manifest.get('git_commit', ''))
        record.manifest_sha256 = str(manifest.get('checksum_manifest_sha256', ''))
        record.manifest_data = manifest
        record.vps_error = ''
        record.verification_message = (
            'Backup snapshot integrity verified.'
            if verified
            else 'Snapshot created, but integrity verification did not pass.'
        )
        record.verified_at = dj_timezone.now() if verified else None
        record.completed_at = dj_timezone.now()
        record.progress_percent = 100
        record.status = BackupStatus.COMPLETED if verified else BackupStatus.PARTIALLY_COMPLETED
        record.current_step_message = (
            'Backup completed and verified on VPS.'
            if verified
            else 'Backup created on VPS but verification did not complete.'
        )
        record.save()
        resolve_backup_notifications('vps_config_error')

        schedule = BackupScheduleConfig.get_singleton()
        schedule.pending_usb_count = BackupRecord.objects.filter(
            is_deleted=False,
            vps_status=ComponentStatus.COMPLETED,
        ).exclude(usb_sync_status=ComponentStatus.COMPLETED).count()
        if backup_type == BackupType.SCHEDULED:
            schedule.last_scheduled_run_at = dj_timezone.now()
        schedule.save()

        log_backup_audit(
            admin_username=admin_username,
            admin_id=admin_id,
            operation='BACKUP_CREATED',
            backup_id=record.backup_id,
            result='success' if verified else 'failure',
            detail=f'Snapshot created (type={backup_type}, verified={verified}, size={record.size_bytes} bytes).',
            ip_address=ip_address,
        )
        emit_backup_notification(
            level='success' if verified else 'warning',
            event_type='backup_completed' if verified else 'verification_failed',
            title='Backup completed successfully' if verified else 'Backup verification incomplete',
            message=f'Snapshot {record.backup_id} saved on VPS. Local synchronization pending.',
            backup_id=record.backup_id,
            actor=admin_username,
        )
    except Exception as exc:
        err = sanitize_backup_text(f'{type(exc).__name__}: {exc}')
        record.status = BackupStatus.FAILED
        record.progress_percent = 0
        record.error_summary = err
        record.current_step_message = 'Unexpected error while running backup.'
        record.save()
        log_backup_audit(
            admin_username=admin_username,
            admin_id=admin_id,
            operation='BACKUP_CREATE_FAILED',
            backup_id=record.backup_id,
            result='failure',
            detail=err,
            ip_address=ip_address,
        )
        emit_backup_notification(
            level='error',
            event_type='backup_failed',
            title='Backup failed unexpectedly',
            message=err,
            backup_id=record.backup_id,
            actor=admin_username,
        )
    finally:
        close_old_connections()


def start_backup_thread(record: BackupRecord, admin_username: str, admin_id: str, ip_address: str) -> None:
    worker = threading.Thread(
        target=execute_backup_job,
        args=(record.pk, record.backup_type, admin_username, admin_id, ip_address),
        daemon=True,
        name=f'peekpage-backup-{record.backup_id}',
    )
    worker.start()


def verify_backup_record(record: BackupRecord, *, full: bool = False) -> tuple[bool, dict[str, Any]]:
    """Verifies repository integrity and checksums for `record`."""
    ok, script_path, config_file, error_msg = _check_engine_available('verify_backup.sh')
    if not ok or script_path is None:
        return False, {'status': 'unavailable', 'error': error_msg}

    bash_bin = shutil.which('bash') or 'bash'
    cmd = [bash_bin, str(script_path), '--config', config_file, '--backup-id', record.backup_id]
    if full:
        cmd.append('--full')

    completed = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=1800, check=False)
    if completed.returncode != 0:
        err = sanitize_backup_text(completed.stderr or 'Verification failed.')
        record.verification_status = ComponentStatus.FAILED
        record.error_summary = err
        record.save(update_fields=['verification_status', 'error_summary', 'updated_at'])
        return False, {'status': 'failed', 'error': err}

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        result = {'status': 'failed', 'error': 'Invalid verification response.'}

    is_verified = result.get('status') == 'verified'
    record.verification_status = ComponentStatus.VERIFIED if is_verified else ComponentStatus.FAILED
    if is_verified:
        record.verified_at = dj_timezone.now()
    record.save(update_fields=['verification_status', 'verified_at', 'updated_at'])
    return is_verified, result


def run_post_restore_health_checks() -> dict[str, bool]:
    """Runs non-destructive database connectivity checks after a restore."""
    checks = {'postgresql': False, 'tables_present': False}
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
            checks['postgresql'] = True
            cursor.execute(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_name IN ('products_poster', 'orders_order', 'accounts_user')"
            )
            checks['tables_present'] = cursor.fetchone()[0] >= 3
    except Exception:
        pass
    return checks


def execute_restore_job(
    record: BackupRecord,
    *,
    mode: str,
    admin_username: str,
    admin_id: str,
    ip_address: str,
    target_pg_db: str = '',
    target_mongo_db: str = '',
    target_media_dir: str = '',
) -> tuple[bool, dict[str, Any]]:
    """
    Executes controlled restoration via `restore_backup.sh` with `shell=False`.
    Always validates prerequisites and refuses unsafe calls.
    """
    if mode not in ('isolated', 'production'):
        return False, {'error': 'Restore mode must be isolated or production.'}

    ok, script_path, config_file, error_msg = _check_engine_available('restore_backup.sh')
    if not ok or script_path is None:
        return False, {'status': 'unavailable', 'error': error_msg}

    storage = get_storage_metrics()
    if storage['low_space_warning']:
        return False, {'status': 'failed', 'error': 'Insufficient VPS disk space to stage restore safely.'}

    bash_bin = shutil.which('bash') or 'bash'
    cmd = [
        bash_bin,
        str(script_path),
        '--config', config_file,
        '--backup-id', record.backup_id,
        '--mode', mode,
    ]
    if mode == 'production':
        cmd.extend(['--confirm-production', 'RESTORE_PRODUCTION'])
    else:
        if not target_pg_db or not target_mongo_db or not target_media_dir:
            return False, {'error': 'Isolated restore requires distinct target DBs and media directory.'}
        cmd.extend([
            '--target-pg-db', target_pg_db,
            '--target-mongo-db', target_mongo_db,
            '--target-media-dir', target_media_dir,
        ])

    schedule = BackupScheduleConfig.get_singleton()
    prev_status = record.status
    record.status = BackupStatus.RESTORING
    record.current_step_message = f'Restore in progress ({mode} mode).'
    record.save(update_fields=['status', 'current_step_message', 'updated_at'])

    if mode == 'production':
        schedule.maintenance_mode = True
        schedule.maintenance_reason = f'Disaster recovery restore in progress ({record.backup_id}).'
        schedule.save(update_fields=['maintenance_mode', 'maintenance_reason', 'updated_at'])

    try:
        completed = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=3600, check=False)
        if completed.returncode != 0:
            err = sanitize_backup_text(completed.stderr or 'Restore script failed.')
            record.status = prev_status
            record.error_summary = err
            record.current_step_message = 'Restore failed. Pre-restore safety snapshot preserved.'
            record.save(update_fields=['status', 'error_summary', 'current_step_message', 'updated_at'])
            log_backup_audit(
                admin_username=admin_username,
                admin_id=admin_id,
                operation='BACKUP_RESTORE_FAILED',
                backup_id=record.backup_id,
                result='failure',
                detail=f'mode={mode}: {err}',
                ip_address=ip_address,
            )
            emit_backup_notification(
                level='error',
                event_type='restore_failed',
                title='Restore failed',
                message=f'Restore of {record.backup_id} failed; pre-restore snapshot preserved. {err}',
                backup_id=record.backup_id,
                actor=admin_username,
            )
            return False, {'status': 'failed', 'error': err}

        result = json.loads(completed.stdout) if completed.stdout.strip() else {'status': 'completed'}
        health_checks = run_post_restore_health_checks()
        result['health_checks'] = health_checks

        record.status = prev_status
        record.current_step_message = f'Last restore drill/action succeeded ({mode} mode).'
        record.save(update_fields=['status', 'current_step_message', 'updated_at'])

        if mode == 'production' and all(health_checks.values()):
            schedule.maintenance_mode = False
            schedule.maintenance_reason = ''
            schedule.save(update_fields=['maintenance_mode', 'maintenance_reason', 'updated_at'])

        log_backup_audit(
            admin_username=admin_username,
            admin_id=admin_id,
            operation='BACKUP_RESTORED',
            backup_id=record.backup_id,
            result='success',
            detail=f'Restore completed (mode={mode}).',
            ip_address=ip_address,
        )
        emit_backup_notification(
            level='success',
            event_type='restore_completed',
            title='Restore completed successfully',
            message=f'Snapshot {record.backup_id} restored cleanly ({mode} mode).',
            backup_id=record.backup_id,
            actor=admin_username,
        )
        return True, result
    except Exception as exc:
        err = sanitize_backup_text(f'{type(exc).__name__}: {exc}')
        record.status = prev_status
        record.error_summary = err
        record.save(update_fields=['status', 'error_summary', 'updated_at'])
        return False, {'status': 'failed', 'error': err}



# ==============================================================================
# UPGRADED SERVICES: Diagnostics, Structured Verification, Independent Jobs,
# Operation Logging, Local/USB Agent Dispatch & Retry
# ==============================================================================


def generate_job_id(prefix: str = 'job') -> str:
    now_ist = datetime.now(IST_TZ)
    return f'{prefix}-{now_ist.strftime("%Y%m%d-%H%M%S")}-{secrets.token_hex(3)}'


def _is_localhost_url(url: str) -> bool:
    try:
        parsed = urlsplit(str(url or '').strip())
        return parsed.scheme in ('http', 'https') and parsed.hostname in ('127.0.0.1', 'localhost')
    except ValueError:
        return False


def validate_safe_folder_path(raw_path: str) -> tuple[bool, str]:
    """Rejects path traversal and unsafe control characters."""
    value = str(raw_path or '').strip()
    if not value:
        return False, 'Path cannot be empty.'
    if '\x00' in value or '\n' in value or '\r' in value:
        return False, 'Path contains invalid characters.'
    normalized = value.replace('\\', '/')
    if '..' in normalized.split('/'):
        return False, 'Path traversal segments (..) are not allowed.'
    return True, value


def _get_operation_log_file() -> Path | None:
    """Writes secret-free operational logs to /var/log/peekpage-backup/ (or configured dir)."""
    configured_dir = os.getenv('PEEKPAGE_BACKUP_LOG_DIR', '').strip()
    candidates = [
        Path(configured_dir) if configured_dir else None,
        Path('/var/log/peekpage-backup') if platform.system() != 'Windows' else None,
        Path(settings.BASE_DIR).parent / 'backup' / 'logs',
    ]
    for folder in candidates:
        if folder is None:
            continue
        try:
            folder.mkdir(parents=True, exist_ok=True)
            log_file = folder / 'backup_operations.log'
            return log_file
        except OSError:
            continue
    return None


def log_operation(
    *,
    event_type: str,
    message: str,
    destination: str = BackupDestinationType.SYSTEM,
    level: str = 'INFO',
    backup_id: str = '',
    job_id: str = '',
    admin_username: str = 'system',
    error_code: str = '',
    result: str = 'info',
    details: dict[str, Any] | None = None,
) -> BackupOperationLog | None:
    """Records append-only, secret-scrubbed backup operation log in DB and file."""
    safe_message = sanitize_backup_text(message, max_length=1200)
    safe_details = {}
    if isinstance(details, dict):
        for k, v in details.items():
            if any(secret_word in str(k).lower() for secret_word in ('password', 'secret', 'token', 'key', 'uri')):
                safe_details[k] = '[REDACTED]'
            else:
                safe_details[k] = sanitize_backup_text(str(v), max_length=300) if isinstance(v, str) else v

    entry = None
    try:
        entry = BackupOperationLog.objects.create(
            backup_id=backup_id or '',
            job_id=job_id or '',
            destination=destination if destination in ('vps', 'local', 'usb', 'system') else 'system',
            level=level if level in ('INFO', 'WARNING', 'ERROR') else 'INFO',
            event_type=event_type[:64],
            message=safe_message,
            admin_username=admin_username or 'system',
            error_code=error_code[:64] if error_code else '',
            result=result[:24],
            details=safe_details,
        )
    except Exception as exc:
        LOGGER.error('Failed to persist BackupOperationLog: %s', type(exc).__name__)

    log_file = _get_operation_log_file()
    if log_file is not None:
        try:
            ts = datetime.now(IST_TZ).strftime('%Y-%m-%d %H:%M:%S')
            parts = [f'[{ts}]', f'[{level}]', f'[{destination.upper()}]']
            if backup_id:
                parts.append(f'[backup={backup_id}]')
            if job_id:
                parts.append(f'[job={job_id}]')
            if error_code:
                parts.append(f'[code={error_code}]')
            parts.append(safe_message)
            with log_file.open('a', encoding='utf-8') as fh:
                fh.write(' '.join(parts) + '\n')
        except OSError:
            pass
    return entry


def _is_usable_bash(bash_bin: str | None) -> bool:
    if not bash_bin:
        return False
    # Windows System32\bash.exe is typically the WSL launcher stub, not a configured Linux VPS shell
    if platform.system() == 'Windows' and 'system32\\bash.exe' in bash_bin.lower():
        return False
    return True


AGENT_SESSION_CACHE_KEY = 'peekpage:windows_agent:session_token'
AGENT_SESSION_META_KEY = 'peekpage:windows_agent:session_meta'
PAIRING_TOKEN_RE = re.compile(r'^[0-9]{6}$')


def get_windows_agent_session_token() -> str:
    return str(cache.get(AGENT_SESSION_CACHE_KEY) or '').strip()


def set_windows_agent_session(session_token: str, *, ttl_seconds: int = 7200, meta: dict[str, Any] | None = None) -> None:
    cache.set(AGENT_SESSION_CACHE_KEY, session_token, timeout=max(60, int(ttl_seconds)))
    cache.set(AGENT_SESSION_META_KEY, meta or {}, timeout=max(60, int(ttl_seconds)))


def clear_windows_agent_session() -> None:
    cache.delete(AGENT_SESSION_CACHE_KEY)
    cache.delete(AGENT_SESSION_META_KEY)


def validate_windows_agent_bearer(auth_header: str) -> bool:
    """Validates `Authorization: Bearer <session_token>` from the paired Windows Agent."""
    expected = get_windows_agent_session_token()
    if not expected:
        return False
    scheme, _, supplied = str(auth_header or '').partition(' ')
    if scheme.lower() != 'bearer' or not supplied.strip():
        return False
    return hmac.compare_digest(expected, supplied.strip())


def pair_windows_agent(pairing_token: str, admin_username: str = 'admin') -> tuple[bool, int, dict[str, Any]]:
    """
    Submits a temporary 6-digit pairing token to the localhost Windows Backup Agent.
    Stores the returned 384-bit session credential strictly server-side in Django cache
    and NEVER returns it to the browser.
    """
    candidate = str(pairing_token or '').strip()
    if not PAIRING_TOKEN_RE.fullmatch(candidate):
        return False, 400, {
            'success': False,
            'error_code': 'INVALID_TOKEN_FORMAT',
            'detail': 'Pairing token must be exactly 6 numeric digits.',
        }

    dest_cfg = BackupDestinationConfig.get_singleton()
    base_url = (dest_cfg.agent_url or 'http://127.0.0.1:8765').rstrip('/')
    if not _is_localhost_url(base_url):
        return False, 400, {
            'success': False,
            'error_code': 'INVALID_AGENT_URL',
            'detail': 'Agent URL must point to localhost.',
        }

    req = urllib.request.Request(
        f'{base_url}/api/pair',
        data=json.dumps({'pairing_token': candidate, 'admin_username': admin_username}).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read().decode('utf-8'))
        except Exception:
            err_body = {}
        return False, exc.code, {
            'success': False,
            'error_code': err_body.get('error_code', 'PAIRING_FAILED'),
            'detail': err_body.get('detail', f'Agent rejected pairing request (HTTP {exc.code}).'),
            **({'attempts_remaining': err_body['attempts_remaining']} if 'attempts_remaining' in err_body else {}),
            **({'retry_after_seconds': err_body['retry_after_seconds']} if 'retry_after_seconds' in err_body else {}),
        }
    except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError):
        return False, 503, {
            'success': False,
            'error_code': 'AGENT_OFFLINE',
            'detail': 'Windows Backup Agent is not running. Please double-click install_and_start.bat and keep its terminal window open.',
        }

    session_token = str(data.get('session_token') or '').strip()
    if not data.get('paired') or not session_token:
        return False, 500, {
            'success': False,
            'error_code': 'PAIRING_INVALID_RESPONSE',
            'detail': 'Windows Backup Agent returned an invalid pairing response.',
        }

    ttl = int(data.get('expires_in_seconds') or 7200)
    agent_address = str(data.get('agent_address') or base_url.replace('http://', '').replace('https://', ''))
    set_windows_agent_session(
        session_token,
        ttl_seconds=ttl,
        meta={
            'agent_address': agent_address,
            'paired_admin': admin_username,
            'paired_at': data.get('paired_at', ''),
        },
    )
    dest_cfg.agent_connected = True
    dest_cfg.agent_last_seen_at = dj_timezone.now()
    dest_cfg.save(update_fields=['agent_connected', 'agent_last_seen_at', 'updated_at'])

    # Return safe status ONLY — NEVER expose session_token or pairing_token to browser!
    return True, 200, {
        'success': True,
        'connected': True,
        'connection_status': 'CONNECTED',
        'agent_address': agent_address,
        'expires_in_seconds': ttl,
        'paired_admin': admin_username,
        'message': 'Windows Backup Agent authenticated successfully.',
    }


def disconnect_windows_agent() -> dict[str, Any]:
    """Revokes the active session on both the Windows Agent and Django server cache."""
    if get_windows_agent_session_token():
        _call_windows_agent('/api/disconnect', {}, method='POST', timeout=3)
    clear_windows_agent_session()
    try:
        dest_cfg = BackupDestinationConfig.get_singleton()
        dest_cfg.agent_connected = False
        dest_cfg.save(update_fields=['agent_connected', 'updated_at'])
    except Exception:
        pass
    return {
        'success': True,
        'connected': False,
        'connection_status': 'DISCONNECTED',
        'message': 'Windows Backup Agent disconnected and session invalidated.',
    }


def probe_windows_agent_health() -> dict[str, Any]:
    """
    Performs a safe, short-timeout localhost probe to the Windows 11 Backup Agent.
    Never exposes tokens or allows arbitrary URLs. Clears stale server-side session
    if the agent restarted or disconnected.
    """
    try:
        dest_cfg = BackupDestinationConfig.get_singleton()
        base_url = (dest_cfg.agent_url or 'http://127.0.0.1:8765').rstrip('/')
    except Exception:
        base_url = 'http://127.0.0.1:8765'

    if not _is_localhost_url(base_url):
        clear_windows_agent_session()
        return {
            'online': False,
            'connected': False,
            'connection_status': 'DISCONNECTED',
            'url': 'http://127.0.0.1:8765',
            'agent_address': '127.0.0.1:8765',
            'message': 'Configured agent URL is invalid (must point to localhost).',
        }

    try:
        with urllib.request.urlopen(f'{base_url}/health', timeout=1.5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            agent_status = str(data.get('connection_status') or 'WAITING_FOR_PAIRING')
            has_server_session = bool(get_windows_agent_session_token())
            is_connected = agent_status == 'CONNECTED' and has_server_session
            if agent_status != 'CONNECTED' and has_server_session:
                # Agent restarted or expired session; wipe stale server-side credential
                clear_windows_agent_session()
            return {
                'online': resp.status == 200 and data.get('service') == 'peekpage-windows-agent',
                'connected': is_connected,
                'connection_status': 'CONNECTED' if is_connected else agent_status,
                'url': base_url,
                'agent_address': f"{data.get('host', '127.0.0.1')}:{data.get('port', 8765)}",
                'pairing_expires_in_seconds': int(data.get('pairing_expires_in_seconds', 0)),
                'lockout_seconds_remaining': int(data.get('lockout_seconds_remaining', 0)),
                'session_expires_in_seconds': int(data.get('session_expires_in_seconds', 0)) if is_connected else 0,
                'attempts_remaining': int(data.get('attempts_remaining', 0)),
                'django_reachable': bool(data.get('django_reachable', False)),
                'message': (
                    'Windows Backup Agent is connected and authenticated.'
                    if is_connected
                    else 'Enter the 6-digit pairing token from the Windows Backup Agent terminal to connect.'
                ),
            }
    except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError, ValueError):
        clear_windows_agent_session()
        return {
            'online': False,
            'connected': False,
            'connection_status': 'DISCONNECTED',
            'url': base_url,
            'agent_address': base_url.replace('http://', '').replace('https://', ''),
            'pairing_expires_in_seconds': 0,
            'lockout_seconds_remaining': 0,
            'session_expires_in_seconds': 0,
            'message': (
                'Windows Backup Agent is not running. Please double-click '
                'install_and_start.bat and keep its terminal window open.'
            ),
        }


REQUIRED_VPS_CONFIG_KEYS = (
    'RESTIC_REPOSITORY',
    'RESTIC_PASSWORD_FILE',
    'POSTGRES_HOST',
    'POSTGRES_PORT',
    'POSTGRES_DB',
    'POSTGRES_USER',
    'MONGO_DB_NAME',
    'PEEKPAGE_MEDIA_DIR',
    'BACKUP_MANIFEST_DIR',
    'BACKUP_LOG_FILE',
    'BACKUP_LOCK_FILE',
)


def inspect_vps_config(config_file: str | None = None) -> dict[str, Any]:
    """
    Validates `/etc/peekpage-backup/backup.conf` without EVER exposing secret
    values or file contents. Returns precise status:
    MISSING | UNREADABLE | INVALID | CONFIGURED | READY
    """
    target = config_file or _resolve_backup_config_file()
    if not os.path.exists(target):
        return {
            'status': 'MISSING',
            'readable': False,
            'valid': False,
            'invalid_keys': [],
            'message': 'VPS backup configuration is not installed. Please configure the protected VPS backup service before starting VPS backups.',
            'parsed_meta': {},
        }
    if not os.path.isfile(target):
        return {
            'status': 'INVALID',
            'readable': False,
            'valid': False,
            'invalid_keys': [],
            'message': 'VPS backup configuration path is not a regular file.',
            'parsed_meta': {},
        }
    try:
        raw_text = Path(target).read_text(encoding='utf-8')
    except PermissionError:
        return {
            'status': 'UNREADABLE',
            'readable': False,
            'valid': False,
            'invalid_keys': [],
            'message': 'VPS backup configuration exists but cannot be read by the backup service. Check its ownership and file permissions.',
            'parsed_meta': {},
        }
    except OSError:
        return {
            'status': 'UNREADABLE',
            'readable': False,
            'valid': False,
            'invalid_keys': [],
            'message': 'VPS backup configuration exists but cannot be read by the backup service. Check its ownership and file permissions.',
            'parsed_meta': {},
        }

    if not raw_text.strip():
        return {
            'status': 'INVALID',
            'readable': True,
            'valid': False,
            'invalid_keys': list(REQUIRED_VPS_CONFIG_KEYS),
            'message': 'VPS backup configuration file is empty.',
            'parsed_meta': {},
        }

    parsed: dict[str, str] = {}
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith('#') or '=' not in stripped:
            continue
        key, val = stripped.split('=', 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        parsed[key] = val

    missing_or_empty = [k for k in REQUIRED_VPS_CONFIG_KEYS if not parsed.get(k, '').strip()]
    if missing_or_empty:
        return {
            'status': 'INVALID',
            'readable': True,
            'valid': False,
            'invalid_keys': missing_or_empty,
            'message': f'VPS backup configuration is invalid. Missing required keys: {", ".join(missing_or_empty)}.',
            'parsed_meta': {},
        }

    # Return ONLY non-secret path metadata internally (never exposed via API)
    return {
        'status': 'CONFIGURED',
        'readable': True,
        'valid': True,
        'invalid_keys': [],
        'message': 'VPS backup configuration syntax and required keys validated.',
        'parsed_meta': {
            'repo_path': parsed.get('RESTIC_REPOSITORY', ''),
            'password_file': parsed.get('RESTIC_PASSWORD_FILE', ''),
            'lock_file': parsed.get('BACKUP_LOCK_FILE', ''),
        },
    }


def is_vps_configured() -> bool:
    """
    Returns True ONLY when the protected VPS backup configuration file exists,
    is readable, and passes required-key validation. Automatically enables VPS
    backups after production deployment without code changes.
    """
    return bool(inspect_vps_config().get('valid', False))


def _import_backup_platform_modules():
    """Loads shared OS detection and native Windows verifier from `<project>/backup/`."""
    import sys
    backup_root = Path(settings.BASE_DIR).parent / 'backup'
    if str(backup_root) not in sys.path:
        sys.path.insert(0, str(backup_root))
    from common.platform_detect import detect_os_info, inspect_backup_tools
    from platforms.windows.verifier import verify_backup_windows
    return detect_os_info, inspect_backup_tools, verify_backup_windows


def diagnose_backup_environment() -> dict[str, Any]:
    """
    OS-aware, secret-free diagnostic inspection of backup tooling and health.
    - On Windows 10/11: NEVER requires Linux Bash/WSL; reports native Windows
      tool health (`restic.exe`, `pg_dump.exe`, `pg_restore.exe`) separately
      from Ubuntu VPS backup service status.
    - On Ubuntu/Linux VPS: preserves the existing Bash + `/etc/peekpage-backup/`
      production diagnostics unchanged.
    """
    detect_os_info, inspect_backup_tools, _ = _import_backup_platform_modules()
    os_info = detect_os_info()
    is_windows = os_info['system'] == 'Windows'
    tools = inspect_backup_tools()

    scripts_dir = _resolve_backup_scripts_dir()
    config_file = _resolve_backup_config_file()
    restic_available = bool(tools['restic']['installed'])
    pg_dump_available = bool(tools['pg_dump']['installed'])
    pg_restore_available = bool(tools['pg_restore']['installed'])
    pg_compatible = bool(tools['pg_restore']['compatible_with_pg_dump'])
    mongodump_available = bool(tools['mongodump']['installed'])
    windows_agent = probe_windows_agent_health()

    missing_items: list[str] = []
    if is_windows:
        # Native Windows mode: DO NOT require Linux Bash or treat missing /etc/peekpage-backup as a Windows error!
        if not restic_available:
            if tools['restic'].get('status') == 'BROKEN':
                missing_items.append(f"Restic executable was found but failed validation: {tools['restic'].get('error', '')}")
            else:
                missing_items.append(f"Restic is not installed. Run: {tools['restic']['install_command']}")
        if not pg_dump_available:
            missing_items.append(f"PostgreSQL pg_dump.exe is not installed. Install from: {tools['pg_dump']['install_url']}")
        if not pg_restore_available:
            missing_items.append(f"PostgreSQL pg_restore.exe is not installed. Install from: {tools['pg_restore']['install_url']}")
        elif pg_dump_available and not pg_compatible:
            missing_items.append('pg_dump and pg_restore major versions do not match.')

        # Check real VPS configuration separately (automatically enables once deployed!)
        vps_cfg_health = inspect_vps_config(config_file)
        vps_configured = bool(vps_cfg_health.get('valid', False))
        if not vps_configured:
            # Do not keep red VPS-missing alerts during intentional Local Development Mode
            resolve_backup_notifications('vps_config_error')

        windows_verification_ready = restic_available and pg_dump_available and pg_restore_available and pg_compatible
        return {
            'platform': os_info['display_name'],
            'mode': 'windows_native',
            'deployment_mode': 'hybrid' if vps_configured else 'local_development',
            'vps_configured': vps_configured,
            'bash_required': False,
            'bash_usable': False,
            'engine_ready': windows_verification_ready,
            'windows_verification_ready': windows_verification_ready,
            'vps_config_status': 'CONFIGURED' if vps_configured else 'NOT_CONFIGURED',
            'vps_config_message': (
                'VPS backup configuration detected and validated.'
                if vps_configured
                else 'Not Configured – VPS Not Deployed'
            ),
            'vps_config_invalid_keys': [] if not vps_configured else vps_cfg_health.get('invalid_keys', []),
            'scripts_present': True,
            'restic_available': restic_available,
            'pg_dump_available': pg_dump_available,
            'pg_restore_available': pg_restore_available,
            'pg_compatible': pg_compatible,
            'mongodump_available': mongodump_available,
            'config_configured': vps_configured,
            'repository_initialized': True,
            'password_file_configured': True,
            'lock_file_present': False,
            'tools': {
                'restic': tools['restic'],
                'pg_dump': tools['pg_dump'],
                'pg_restore': tools['pg_restore'],
                'mongodump': tools['mongodump'],
            },
            'windows_agent': windows_agent,
            'missing_items': missing_items,
        }

    # Linux / Ubuntu VPS production mode (preserved completely intact)
    cfg_health = inspect_vps_config(config_file)
    bash_bin = shutil.which('bash')
    bash_usable = _is_usable_bash(bash_bin)
    config_exists = cfg_health['valid']
    scripts_present = all(
        (scripts_dir / name).is_file()
        for name in ('create_backup.sh', 'verify_backup.sh', 'restore_backup.sh')
    )

    repo_exists = False
    password_file_ok = False
    lock_present = False
    if cfg_health['valid']:
        meta = cfg_health['parsed_meta']
        if meta.get('repo_path'):
            repo_exists = os.path.isfile(os.path.join(meta['repo_path'], 'config'))
        if meta.get('password_file'):
            password_file_ok = os.path.isfile(meta['password_file']) and os.access(meta['password_file'], os.R_OK)
        if meta.get('lock_file'):
            lock_present = os.path.isfile(meta['lock_file']) and os.path.getsize(meta['lock_file']) > 0
        if repo_exists and password_file_ok and restic_available and bash_usable:
            resolve_backup_notifications('vps_config_error')

    if not scripts_present:
        missing_items.append('Backup management scripts are missing.')
    if not bash_usable:
        missing_items.append('A Linux Bash shell is not available on this Linux host.')
    if not restic_available:
        missing_items.append('Restic is not installed or not found in PATH.')
    if not pg_dump_available:
        missing_items.append('PostgreSQL client tools (pg_dump/pg_restore) are not installed.')
    if not mongodump_available:
        missing_items.append('MongoDB Database Tools (mongodump/mongorestore) are not installed.')
    if cfg_health['status'] in ('MISSING', 'UNREADABLE', 'INVALID'):
        missing_items.append(cfg_health['message'])
    elif not repo_exists:
        missing_items.append('Encrypted Restic backup repository is not initialized yet.')
    if cfg_health['valid'] and not password_file_ok:
        missing_items.append('Restic password file is missing or unreadable.')

    engine_ready = all([scripts_present, bash_usable, restic_available, config_exists, repo_exists, password_file_ok])
    vps_config_status = 'READY' if engine_ready else cfg_health['status']
    vps_config_message = (
        'VPS backup configuration verified. VPS backup service is ready.'
        if engine_ready
        else cfg_health['message']
    )
    return {
        'platform': os_info['display_name'],
        'mode': 'linux_vps',
        'bash_required': True,
        'engine_ready': engine_ready,
        'windows_verification_ready': False,
        'vps_config_status': vps_config_status,
        'vps_config_message': vps_config_message,
        'vps_config_invalid_keys': cfg_health['invalid_keys'],
        'scripts_present': scripts_present,
        'bash_usable': bash_usable,
        'restic_available': restic_available,
        'pg_dump_available': pg_dump_available,
        'pg_restore_available': pg_restore_available,
        'pg_compatible': pg_compatible,
        'mongodump_available': mongodump_available,
        'config_configured': config_exists,
        'repository_initialized': repo_exists,
        'password_file_configured': password_file_ok,
        'lock_file_present': lock_present,
        'tools': {
            'restic': tools['restic'],
            'pg_dump': tools['pg_dump'],
            'pg_restore': tools['pg_restore'],
            'mongodump': tools['mongodump'],
        },
        'windows_agent': windows_agent,
        'missing_items': missing_items,
    }


def classify_backup_error(stderr_text: str) -> tuple[str, int, str]:
    """
    Maps raw subprocess error output to a safe structured `(error_code, http_status, message)`.
    """
    lower = str(stderr_text or '').lower()
    if 'wrong password' in lower or 'no key found' in lower or 'password' in lower and 'incorrect' in lower:
        return (
            'INVALID_BACKUP_PASSWORD',
            422,
            'The configured backup encryption password was rejected by the repository.',
        )
    if 'repository does not exist' in lower or 'no config file' in lower or 'is there a repository at' in lower:
        return (
            'REPOSITORY_MISSING',
            422,
            'Backup repository was not found or has not been initialized yet.',
        )
    if 'already locked' in lower or 'lock busy' in lower or 'unable to create lock' in lower:
        return (
            'REPOSITORY_LOCKED',
            409,
            'Another backup or restore operation currently holds the repository lock.',
        )
    if 'snapshot' in lower and ('missing' in lower or 'not found' in lower):
        return (
            'SNAPSHOT_MISSING',
            404,
            'The requested snapshot could not be found inside the backup repository.',
        )
    if 'sha-256 mismatch' in lower or 'checksum mismatch' in lower or 'damaged' in lower or 'corrupt' in lower:
        return (
            'CHECKSUM_MISMATCH',
            422,
            'Backup integrity check detected a checksum or data mismatch.',
        )
    if 'manifest not found' in lower:
        return (
            'MANIFEST_MISSING',
            404,
            'Backup manifest metadata file was not found.',
        )
    if 'required tool not installed' in lower or 'command not found' in lower:
        return (
            'BACKUP_TOOL_MISSING',
            503,
            'A required backup tool (restic, pg_dump, or mongodump) is unavailable on the server.',
        )
    if 'config file not readable' in lower or 'permission denied' in lower:
        return (
            'BACKUP_CONFIG_INACCESSIBLE',
            503,
            'Backup configuration or repository permissions prevent access.',
        )
    return (
        'BACKUP_VERIFICATION_FAILED',
        422,
        'Backup verification could not be completed.',
    )


def verify_backup_with_diagnostics(record: BackupRecord, *, full: bool = False) -> tuple[bool, int, dict[str, Any]]:
    """
    OS-aware backup verification (native Windows on Windows 10/11 — NO Bash/WSL;
    existing `verify_backup.sh` on Ubuntu/Linux VPS). Never fakes success.
    """
    diag = diagnose_backup_environment()
    if diag.get('mode') == 'windows_native':
        _detect, _inspect, verify_backup_windows = _import_backup_platform_modules()
        dest_cfg = BackupDestinationConfig.get_singleton()
        local_repo = os.getenv('PEEKPAGE_LOCAL_RESTIC_REPO', '').strip()
        if not local_repo and dest_cfg.local_folder_path:
            local_repo = str(Path(dest_cfg.local_folder_path) / 'restic-repo')
        pw_file = os.getenv('PEEKPAGE_LOCAL_RESTIC_PASSWORD_FILE', '').strip()
        ok, http_code, payload = verify_backup_windows(
            repository=local_repo,
            password_file=pw_file,
            snapshot_id=record.restic_snapshot_id,
            full=full,
        )
        record.verification_status = ComponentStatus.VERIFIED if ok else ComponentStatus.FAILED
        record.verification_message = payload.get('message', '')
        if ok:
            record.verified_at = dj_timezone.now()
        record.save(update_fields=['verification_status', 'verification_message', 'verified_at', 'updated_at'])
        payload['diagnostics'] = diag
        return ok, http_code, payload

    if not diag['engine_ready']:
        message = (
            'Backup verification service is not fully configured on this host: '
            + ' '.join(diag['missing_items'][:3])
        )
        return False, 503, {
            'success': False,
            'status': 'unavailable',
            'error_code': 'BACKUP_ENGINE_UNAVAILABLE',
            'message': message,
            'diagnostics': diag,
        }

    ok, script_path, config_file, error_msg = _check_engine_available('verify_backup.sh')
    if not ok or script_path is None:
        return False, 503, {
            'success': False,
            'status': 'unavailable',
            'error_code': 'BACKUP_ENGINE_UNAVAILABLE',
            'message': sanitize_backup_text(error_msg),
            'diagnostics': diag,
        }

    bash_bin = shutil.which('bash') or 'bash'
    cmd = [bash_bin, str(script_path), '--config', config_file, '--backup-id', record.backup_id]
    if full:
        cmd.append('--full')

    try:
        completed = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=1800, check=False)
    except subprocess.TimeoutExpired:
        return False, 504, {
            'success': False,
            'status': 'failed',
            'error_code': 'VERIFICATION_TIMEOUT',
            'message': 'Backup verification timed out before completing.',
            'diagnostics': diag,
        }
    except OSError as exc:
        LOGGER.error('Verification subprocess launch failed: %s', type(exc).__name__)
        return False, 503, {
            'success': False,
            'status': 'unavailable',
            'error_code': 'BACKUP_ENGINE_UNAVAILABLE',
            'message': 'Could not start the backup verification process.',
            'diagnostics': diag,
        }

    if completed.returncode != 0:
        err_code, http_status, friendly_msg = classify_backup_error(completed.stderr)
        raw_safe = sanitize_backup_text(completed.stderr)
        LOGGER.error('Backup verification failed [%s] for %s: %s', err_code, record.backup_id, raw_safe)
        record.verification_status = ComponentStatus.FAILED
        record.error_summary = raw_safe or friendly_msg
        record.save(update_fields=['verification_status', 'error_summary', 'updated_at'])
        return False, http_status, {
            'success': False,
            'status': 'failed',
            'error_code': err_code,
            'message': friendly_msg,
            'diagnostics': diag,
        }

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return False, 500, {
            'success': False,
            'status': 'failed',
            'error_code': 'INVALID_VERIFICATION_OUTPUT',
            'message': 'Verification engine returned unreadable output.',
            'diagnostics': diag,
        }

    is_verified = result.get('status') == 'verified'
    record.verification_status = ComponentStatus.VERIFIED if is_verified else ComponentStatus.FAILED
    if is_verified:
        record.verified_at = dj_timezone.now()
    record.save(update_fields=['verification_status', 'verified_at', 'updated_at'])

    return is_verified, (200 if is_verified else 422), {
        'success': is_verified,
        'status': 'verified' if is_verified else 'failed',
        'error_code': '' if is_verified else 'BACKUP_VERIFICATION_FAILED',
        'message': (
            f'Backup {record.backup_id} passed integrity verification.'
            if is_verified
            else 'Backup verification reported integrity issues.'
        ),
        'result': result,
        'diagnostics': diag,
    }


def _run_verify_job_thread(job_pk: int, record_pk: int, full: bool, admin_username: str, admin_id: str, ip_address: str) -> None:
    close_old_connections()
    try:
        job = BackupJob.objects.get(pk=job_pk)
        record = BackupRecord.objects.get(pk=record_pk)
    except (BackupJob.DoesNotExist, BackupRecord.DoesNotExist):
        return

    job.status = BackupJobStatus.RUNNING
    job.started_at = dj_timezone.now()
    job.current_step = 'Checking repository integrity and component checksums...'
    job.save(update_fields=['status', 'started_at', 'current_step', 'updated_at'])

    ok, _http_code, payload = verify_backup_with_diagnostics(record, full=full)

    job.status = BackupJobStatus.COMPLETED if ok else (
        BackupJobStatus.UNAVAILABLE if payload.get('status') == 'unavailable' else BackupJobStatus.FAILED
    )
    job.progress_percent = 100 if ok else None
    job.error_code = payload.get('error_code', '')
    job.error_message = '' if ok else payload.get('message', '')
    job.current_step = payload.get('message', '')
    job.finished_at = dj_timezone.now()
    job.save()

    log_operation(
        event_type='BACKUP_VERIFY_COMPLETED' if ok else 'BACKUP_VERIFY_FAILED',
        message=payload.get('message', ''),
        destination=BackupDestinationType.VPS,
        level='INFO' if ok else 'ERROR',
        backup_id=record.backup_id,
        job_id=job.job_id,
        admin_username=admin_username,
        error_code=job.error_code,
        result='success' if ok else 'failure',
    )
    log_backup_audit(
        admin_username=admin_username,
        admin_id=admin_id,
        operation='BACKUP_VERIFIED',
        backup_id=record.backup_id,
        result='success' if ok else 'failure',
        detail=payload.get('message', ''),
        ip_address=ip_address,
    )
    if not ok:
        emit_backup_notification(
            level='error',
            event_type='verification_failed',
            title='Backup verification failed',
            message=payload.get('message', ''),
            backup_id=record.backup_id,
            actor=admin_username,
        )
    close_old_connections()


def start_verify_job(
    record: BackupRecord,
    *,
    full: bool,
    admin_username: str,
    admin_id: str,
    ip_address: str,
) -> BackupJob:
    job = BackupJob.objects.create(
        job_id=generate_job_id('verify'),
        backup_record=record,
        backup_id=record.backup_id,
        job_type=BackupJobType.VERIFY,
        destination=BackupDestinationType.VPS,
        status=BackupJobStatus.QUEUED,
        progress_percent=None,
        current_step='Verification job queued.',
        triggered_by=admin_username,
    )
    thread = threading.Thread(
        target=_run_verify_job_thread,
        args=(job.pk, record.pk, full, admin_username, admin_id, ip_address),
        daemon=True,
        name=f'peekpage-{job.job_id}',
    )
    thread.start()
    return job


def _call_windows_agent(
    endpoint: str,
    payload: dict[str, Any] | None = None,
    *,
    method: str = 'POST',
    timeout: int = 8,
) -> tuple[bool, int, dict[str, Any]]:
    """
    Calls the authenticated localhost-only Windows 11 backup agent using the
    server-side Bearer session credential created during 6-digit pairing.
    Fails closed cleanly when unpaired, expired, or offline.
    """
    dest_cfg = BackupDestinationConfig.get_singleton()
    base_url = (dest_cfg.agent_url or 'http://127.0.0.1:8765').rstrip('/')
    if not _is_localhost_url(base_url):
        return False, 400, {'error_code': 'INVALID_AGENT_URL', 'message': 'Agent URL must point to localhost.'}

    session_token = get_windows_agent_session_token()
    if not session_token:
        return False, 403, {
            'error_code': 'AGENT_PAIRING_REQUIRED',
            'message': 'Windows Backup Agent is not paired. Enter the 6-digit pairing token from the agent terminal in the Admin Panel.',
        }

    headers = {'Authorization': f'Bearer {session_token}'}
    body_bytes = None
    if method.upper() != 'GET':
        headers['Content-Type'] = 'application/json'
        body_bytes = json.dumps(payload or {}).encode('utf-8')

    req = urllib.request.Request(
        f'{base_url}{endpoint}',
        data=body_bytes,
        headers=headers,
        method=method.upper(),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return True, resp.status, data
    except urllib.error.HTTPError as exc:
        try:
            err_data = json.loads(exc.read().decode('utf-8'))
        except Exception:
            err_data = {}
        if exc.code in (401, 403):
            clear_windows_agent_session()
            return False, 403, {
                'error_code': err_data.get('error_code', 'AGENT_PAIRING_REQUIRED'),
                'message': err_data.get('detail', 'Windows Backup Agent session expired. Re-pair with the 6-digit token.'),
            }
        return False, exc.code, {
            'error_code': err_data.get('error_code', 'AGENT_REQUEST_REJECTED'),
            'message': err_data.get('detail', f'Windows agent returned HTTP {exc.code}.'),
        }
    except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError):
        return False, 503, {
            'error_code': 'AGENT_OFFLINE',
            'message': 'Windows 11 Backup Agent is offline or unreachable. Double-click install_and_start.bat and keep its terminal open.',
        }


def reconcile_backup_record_status(record_pk: int) -> None:
    """
    Computes honest aggregate overall status and verification status strictly
    from actual per-destination job results:
    - Any selected destination still running/queued -> RUNNING
    - All selected skipped -> SKIPPED
    - All selected pending -> PENDING
    - All selected succeeded -> COMPLETED (SUCCESS)
    - Mix of succeeded + failed/pending/unavailable -> PARTIALLY_COMPLETED (PARTIAL_SUCCESS)
    - All selected failed/unavailable -> FAILED
    """
    try:
        record = BackupRecord.objects.get(pk=record_pk)
    except BackupRecord.DoesNotExist:
        return

    selected = list(record.selected_destinations or [])
    if not selected:
        return

    latest_by_dest: dict[str, BackupJob] = {}
    for dest in selected:
        job = (
            BackupJob.objects.filter(backup_record=record, destination=dest)
            .exclude(job_type=BackupJobType.VERIFY)
            .order_by('-created_at')
            .first()
        )
        if job:
            latest_by_dest[dest] = job

    statuses = [j.status for j in latest_by_dest.values()]
    if not statuses:
        record.status = BackupStatus.PENDING
        record.save(update_fields=['status', 'updated_at'])
        return

    if any(s in (BackupJobStatus.QUEUED, BackupJobStatus.RUNNING) for s in statuses):
        record.status = BackupStatus.RUNNING
        record.current_step_message = 'Backup running across selected destination(s)...'
        record.save(update_fields=['status', 'current_step_message', 'updated_at'])
        return

    if all(s == BackupJobStatus.CANCELLED for s in statuses):
        record.status = BackupStatus.CANCELLED
        record.progress_percent = 0
        record.current_step_message = 'Selected backup operations were cancelled.'
    elif all(s in (BackupJobStatus.SKIPPED, BackupJobStatus.NOT_CONFIGURED) for s in statuses):
        record.status = BackupStatus.SKIPPED
        record.progress_percent = 0
        record.current_step_message = 'No active configured destinations ran for this backup.'
    elif all(s == BackupJobStatus.PENDING for s in statuses):
        record.status = BackupStatus.PENDING
        record.progress_percent = 0
        record.current_step_message = 'Waiting for destination agent or service to start.'
    else:
        # Exclude intentionally SKIPPED or NOT_CONFIGURED destinations from denominator!
        active_statuses = [s for s in statuses if s not in (BackupJobStatus.SKIPPED, BackupJobStatus.NOT_CONFIGURED)]
        if not active_statuses:
            record.status = BackupStatus.SKIPPED
            record.progress_percent = 0
            record.current_step_message = 'No active destinations ran for this backup.'
        else:
            completed_count = sum(1 for s in active_statuses if s == BackupJobStatus.COMPLETED)
            if completed_count == len(active_statuses):
                record.status = BackupStatus.COMPLETED
                record.progress_percent = 100
                record.current_step_message = 'All active backup destinations completed successfully.'
                record.completed_at = dj_timezone.now()
            elif completed_count > 0:
                record.status = BackupStatus.PARTIALLY_COMPLETED
                record.progress_percent = int((completed_count / len(active_statuses)) * 100)
                record.current_step_message = (
                    f'PARTIAL SUCCESS: {completed_count}/{len(active_statuses)} active destinations completed. '
                    'Retry failed or pending destinations individually.'
                )
                record.completed_at = dj_timezone.now()
            else:
                record.status = BackupStatus.FAILED
                record.progress_percent = 0
                record.current_step_message = 'All active backup destinations failed or are unavailable.'

    # Update verification state honestly (never leaves stuck PENDING after finished run)
    if record.verification_status == ComponentStatus.PENDING:
        if 'vps' in selected and record.vps_status == ComponentStatus.FAILED:
            record.verification_status = ComponentStatus.NOT_APPLICABLE
            record.verification_message = 'Not applicable: VPS snapshot failed before creation.'
        elif 'vps' not in selected or record.vps_status in (ComponentStatus.NOT_CONFIGURED, ComponentStatus.SKIPPED):
            record.verification_status = ComponentStatus.NOT_APPLICABLE
            record.verification_message = 'Not applicable: no VPS snapshot was requested (local development mode).'

    record.save()


def _run_vps_destination_job(job_pk: int, record_pk: int, backup_type: str, admin_username: str, admin_id: str, ip_address: str) -> bool:
    close_old_connections()
    try:
        job = BackupJob.objects.get(pk=job_pk)
        record = BackupRecord.objects.get(pk=record_pk)
    except (BackupJob.DoesNotExist, BackupRecord.DoesNotExist):
        return False

    job.status = BackupJobStatus.RUNNING
    job.started_at = dj_timezone.now()
    job.current_step = 'Checking VPS backup prerequisites...'
    job.steps_state = {
        'postgresql': 'pending',
        'mongodb': 'pending',
        'media': 'pending',
        'encryption': 'pending',
        'verification': 'pending',
    }
    job.save()

    log_operation(
        event_type='VPS_BACKUP_STARTED',
        message=f'VPS backup job {job.job_id} started.',
        destination=BackupDestinationType.VPS,
        backup_id=record.backup_id,
        job_id=job.job_id,
        admin_username=admin_username,
    )

    execute_backup_job(record.pk, backup_type, admin_username, admin_id, ip_address)
    record.refresh_from_db()

    vps_ok = record.vps_status == ComponentStatus.COMPLETED
    job.status = BackupJobStatus.COMPLETED if vps_ok else BackupJobStatus.FAILED
    job.progress_percent = 100 if vps_ok else None
    job.backup_size_bytes = record.size_bytes if vps_ok else None
    job.steps_state = {
        'postgresql': record.postgresql_status,
        'mongodb': record.mongodb_status,
        'media': record.media_status,
        'encryption': 'completed' if vps_ok else 'failed',
        'verification': record.verification_status,
    }
    job.error_code = '' if vps_ok else 'VPS_BACKUP_FAILED'
    job.error_message = '' if vps_ok else record.error_summary
    job.current_step = (
        'VPS backup snapshot completed and verified.'
        if vps_ok
        else (record.error_summary or 'VPS backup failed.')
    )
    job.finished_at = dj_timezone.now()
    job.save()

    log_operation(
        event_type='VPS_BACKUP_COMPLETED' if vps_ok else 'VPS_BACKUP_FAILED',
        message=job.current_step,
        destination=BackupDestinationType.VPS,
        level='INFO' if vps_ok else 'ERROR',
        backup_id=record.backup_id,
        job_id=job.job_id,
        admin_username=admin_username,
        error_code=job.error_code,
        result='success' if vps_ok else 'failure',
    )
    reconcile_backup_record_status(record.pk)
    close_old_connections()
    return vps_ok


def _run_remote_destination_job(
    job_pk: int,
    record_pk: int,
    destination: str,
    admin_username: str,
) -> None:
    """
    Independently dispatches Local Computer or USB sync to the authenticated
    Windows 11 Backup Agent. If offline or disconnected, marks the destination
    `pending`/`failed` cleanly WITHOUT cancelling any other destination.
    """
    close_old_connections()
    try:
        job = BackupJob.objects.get(pk=job_pk)
        record = BackupRecord.objects.get(pk=record_pk)
    except (BackupJob.DoesNotExist, BackupRecord.DoesNotExist):
        return

    dest_cfg = BackupDestinationConfig.get_singleton()
    job.status = BackupJobStatus.RUNNING
    job.started_at = dj_timezone.now()
    job.current_step = f'Contacting Windows 11 Backup Agent for {destination.upper()} sync...'
    job.save()

    if destination == 'local':
        endpoint = '/api/sync/local'
        payload = {
            'backup_id': record.backup_id,
            'snapshot_id': record.restic_snapshot_id,
            'job_id': job.job_id,
            'destination_folder': dest_cfg.local_folder_path,
        }
    else:
        endpoint = '/api/sync/usb'
        payload = {
            'backup_id': record.backup_id,
            'snapshot_id': record.restic_snapshot_id,
            'job_id': job.job_id,
            'usb_drive_id': dest_cfg.usb_drive_id,
            'usb_drive_letter': dest_cfg.usb_drive_letter,
            'destination_folder': dest_cfg.usb_folder_path,
        }

    ok, _code, response = _call_windows_agent(endpoint, payload)
    if not ok:
        err_code = response.get('error_code', 'AGENT_OFFLINE')
        err_msg = response.get('message', f'{destination.upper()} sync queued until Windows agent connects.')
        job.status = BackupJobStatus.PENDING if err_code in ('AGENT_OFFLINE', 'AGENT_PAIRING_REQUIRED') else BackupJobStatus.FAILED
        job.progress_percent = None
        job.error_code = err_code
        job.error_message = err_msg
        job.current_step = err_msg
        job.finished_at = dj_timezone.now()
        job.save()

        if destination == 'local':
            record.local_sync_status = ComponentStatus.PENDING if job.status == BackupJobStatus.PENDING else ComponentStatus.FAILED
            record.local_error = sanitize_backup_text(err_msg)
            record.save(update_fields=['local_sync_status', 'local_error', 'updated_at'])
        else:
            record.usb_sync_status = ComponentStatus.PENDING if job.status == BackupJobStatus.PENDING else ComponentStatus.FAILED
            record.usb_error = sanitize_backup_text(err_msg)
            record.save(update_fields=['usb_sync_status', 'usb_error', 'updated_at'])

        log_operation(
            event_type=f'{destination.upper()}_SYNC_PENDING' if job.status == BackupJobStatus.PENDING else f'{destination.upper()}_SYNC_FAILED',
            message=err_msg,
            destination=destination,
            level='WARNING' if job.status == BackupJobStatus.PENDING else 'ERROR',
            backup_id=record.backup_id,
            job_id=job.job_id,
            admin_username=admin_username,
            error_code=err_code,
            result='pending' if job.status == BackupJobStatus.PENDING else 'failure',
        )
    else:
        job.status = BackupJobStatus.RUNNING
        job.current_step = f'{destination.upper()} synchronization accepted by Windows 11 Backup Agent.'
        job.save()
        log_operation(
            event_type=f'{destination.upper()}_SYNC_DISPATCHED',
            message=job.current_step,
            destination=destination,
            backup_id=record.backup_id,
            job_id=job.job_id,
            admin_username=admin_username,
            result='running',
        )

    reconcile_backup_record_status(record.pk)
    close_old_connections()


def start_multi_destination_backup(
    record: BackupRecord,
    destinations: list[str],
    *,
    admin_username: str,
    admin_id: str,
    ip_address: str,
) -> list[BackupJob]:
    """
    Creates independent BackupJob rows for each selected destination.
    Source consistency rule: when VPS is selected alongside Local/USB,
    VPS creates & verifies the logical snapshot first, then Local and USB
    each run in their own independent worker threads using that snapshot.
    If VPS fails, Local/USB still record their own independent status without
    cancelling each other or dumping live databases inconsistently.
    """
    created_jobs: list[BackupJob] = []
    vps_job = None
    remote_jobs: list[tuple[str, BackupJob]] = []

    if 'vps' in destinations:
        if not is_vps_configured():
            # Pre-deployment Local Development Mode: mark VPS NOT_CONFIGURED, never fail Local/USB!
            record.vps_status = ComponentStatus.NOT_CONFIGURED
            record.vps_error = ''
            record.save(update_fields=['vps_status', 'vps_error', 'updated_at'])
            log_operation(
                event_type='VPS_NOT_CONFIGURED',
                message='VPS destination marked NOT_CONFIGURED (Ubuntu VPS not deployed yet). Local/USB destinations will proceed independently.',
                destination=BackupDestinationType.VPS,
                level='INFO',
                backup_id=record.backup_id,
                admin_username=admin_username,
                result='skipped',
            )
            vps_job = None
        else:
            vps_job = BackupJob.objects.create(
                job_id=generate_job_id('vps'),
                backup_record=record,
                backup_id=record.backup_id,
                job_type=BackupJobType.VPS_BACKUP,
                destination=BackupDestinationType.VPS,
                status=BackupJobStatus.QUEUED,
                progress_percent=None,
                current_step='Queued for VPS backup.',
                triggered_by=admin_username,
            )
            created_jobs.append(vps_job)

    for dest in ('local', 'usb'):
        if dest in destinations:
            j = BackupJob.objects.create(
                job_id=generate_job_id(dest),
                backup_record=record,
                backup_id=record.backup_id,
                job_type=BackupJobType.LOCAL_SYNC if dest == 'local' else BackupJobType.USB_SYNC,
                destination=dest,
                status=BackupJobStatus.QUEUED,
                progress_percent=None,
                current_step=f'Waiting for snapshot before {dest.upper()} sync.' if vps_job else f'Queued for {dest.upper()} sync.',
                triggered_by=admin_username,
            )
            created_jobs.append(j)
            remote_jobs.append((dest, j))

    log_operation(
        event_type='BACKUP_JOB_STARTED',
        message=f'Backup job started for destinations: {", ".join(d.upper() for d in destinations)}.',
        destination=BackupDestinationType.SYSTEM,
        backup_id=record.backup_id,
        job_id=record.parent_job_id or (created_jobs[0].job_id if created_jobs else ''),
        admin_username=admin_username,
        details={'selected_destinations': destinations},
    )

    def _orchestrate():
        close_old_connections()
        if vps_job is not None:
            _run_vps_destination_job(vps_job.pk, record.pk, record.backup_type, admin_username, admin_id, ip_address)
        # Launch Local and USB completely independently in parallel threads
        threads = []
        for dest, rjob in remote_jobs:
            t = threading.Thread(
                target=_run_remote_destination_job,
                args=(rjob.pk, record.pk, dest, admin_username),
                daemon=True,
                name=f'peekpage-{rjob.job_id}',
            )
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        reconcile_backup_record_status(record.pk)
        close_old_connections()

    threading.Thread(target=_orchestrate, daemon=True, name=f'peekpage-orch-{record.backup_id}').start()
    return created_jobs


def start_destination_retry(
    record: BackupRecord,
    destination: str,
    *,
    admin_username: str,
    admin_id: str,
    ip_address: str,
) -> BackupJob:
    """Retries ONLY the specified destination without rerunning other successful ones."""
    prev_job = (
        BackupJob.objects.filter(backup_record=record, destination=destination)
        .exclude(job_type=BackupJobType.VERIFY)
        .order_by('-created_at')
        .first()
    )
    job = BackupJob.objects.create(
        job_id=generate_job_id(f'retry-{destination}'),
        backup_record=record,
        backup_id=record.backup_id,
        job_type=(
            BackupJobType.VPS_BACKUP if destination == 'vps'
            else BackupJobType.LOCAL_SYNC if destination == 'local'
            else BackupJobType.USB_SYNC
        ),
        destination=destination,
        status=BackupJobStatus.QUEUED,
        progress_percent=None,
        current_step=f'Retry queued for {destination.upper()}.',
        triggered_by=admin_username,
        retry_of_job_id=prev_job.job_id if prev_job else '',
    )
    if destination == 'vps':
        record.vps_status = ComponentStatus.RETRYING
        record.retry_count_vps = int(record.retry_count_vps or 0) + 1
        record.save(update_fields=['vps_status', 'retry_count_vps', 'updated_at'])
    elif destination == 'local':
        record.local_sync_status = ComponentStatus.RETRYING
        record.retry_count_local = int(record.retry_count_local or 0) + 1
        record.save(update_fields=['local_sync_status', 'retry_count_local', 'updated_at'])
    else:
        record.usb_sync_status = ComponentStatus.RETRYING
        record.retry_count_usb = int(record.retry_count_usb or 0) + 1
        record.save(update_fields=['usb_sync_status', 'retry_count_usb', 'updated_at'])
    log_operation(
        event_type=f'{destination.upper()}_RETRY_REQUESTED',
        message=f'Retry requested for {destination.upper()} on snapshot {record.backup_id}.',
        destination=destination,
        backup_id=record.backup_id,
        job_id=job.job_id,
        admin_username=admin_username,
    )
    if destination == 'vps':
        threading.Thread(
            target=_run_vps_destination_job,
            args=(job.pk, record.pk, record.backup_type, admin_username, admin_id, ip_address),
            daemon=True,
        ).start()
    else:
        threading.Thread(
            target=_run_remote_destination_job,
            args=(job.pk, record.pk, destination, admin_username),
            daemon=True,
        ).start()
    return job
