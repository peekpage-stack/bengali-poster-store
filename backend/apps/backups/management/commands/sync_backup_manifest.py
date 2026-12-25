"""
Ingests a secret-free backup manifest JSON produced by `create_backup.sh`
(for scheduled systemd/cron backups) into the Django BackupRecord catalog.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.backups.models import (
    BackupRecord,
    BackupScheduleConfig,
    BackupStatus,
    BackupType,
    ComponentStatus,
)
from apps.backups.services import emit_backup_notification, log_backup_audit, validate_backup_id


class Command(BaseCommand):
    help = 'Sync a backup manifest JSON file into the BackupRecord database table.'

    def add_arguments(self, parser):
        parser.add_argument('manifest_path', type=str)

    def handle(self, *args, **options):
        path = Path(options['manifest_path'])
        if not path.is_file():
            raise CommandError(f'Manifest file not found: {path}')

        try:
            manifest = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f'Unable to read manifest JSON: {exc}') from exc

        backup_id = str(manifest.get('backup_id', '')).strip()
        if not validate_backup_id(backup_id):
            raise CommandError('Manifest contains an invalid backup_id.')

        components = manifest.get('components', {})
        verification = manifest.get('verification', {})
        verified = verification.get('status') == 'verified'
        backup_type = str(manifest.get('backup_type', BackupType.SCHEDULED))
        if backup_type not in (BackupType.MANUAL, BackupType.SCHEDULED, BackupType.PRE_RESTORE):
            backup_type = BackupType.SCHEDULED

        record, _created = BackupRecord.objects.update_or_create(
            backup_id=backup_id,
            defaults={
                'backup_type': backup_type,
                'status': BackupStatus.COMPLETED if verified else BackupStatus.PARTIALLY_COMPLETED,
                'progress_percent': 100,
                'current_step_message': 'Synced from scheduled backup manifest.',
                'postgresql_status': components.get('postgresql', {}).get('status', ComponentStatus.COMPLETED),
                'mongodb_status': components.get('mongodb', {}).get('status', ComponentStatus.COMPLETED),
                'media_status': components.get('media', {}).get('status', ComponentStatus.COMPLETED),
                'source_status': components.get('source_code', {}).get('status', ComponentStatus.SKIPPED),
                'config_status': components.get('configuration', {}).get('status', ComponentStatus.SKIPPED),
                'vps_status': ComponentStatus.COMPLETED,
                'verification_status': ComponentStatus.VERIFIED if verified else ComponentStatus.PENDING,
                'size_bytes': int(manifest.get('total_size_bytes', 0)),
                'media_file_count': int(components.get('media', {}).get('file_count', 0)),
                'restic_snapshot_id': str(manifest.get('restic_snapshot_id', '')),
                'application_version': str(manifest.get('application_version', '')),
                'git_commit': str(manifest.get('git_commit', '')),
                'manifest_sha256': str(manifest.get('checksum_manifest_sha256', '')),
                'manifest_data': manifest,
                'triggered_by': 'scheduler',
                'verified_at': timezone.now() if verified else None,
                'completed_at': timezone.now(),
            },
        )

        schedule = BackupScheduleConfig.get_singleton()
        schedule.last_scheduled_run_at = timezone.now()
        schedule.save(update_fields=['last_scheduled_run_at', 'updated_at'])

        log_backup_audit(
            admin_username='scheduler',
            operation='BACKUP_MANIFEST_SYNCED',
            backup_id=record.backup_id,
            result='success',
            detail=f'Scheduled backup manifest synced (verified={verified}).',
        )
        emit_backup_notification(
            level='success' if verified else 'warning',
            event_type='backup_completed' if verified else 'verification_failed',
            title='Scheduled backup completed' if verified else 'Scheduled backup unverified',
            message=f'Snapshot {record.backup_id} recorded from scheduled job.',
            backup_id=record.backup_id,
            actor='scheduler',
        )
        self.stdout.write(self.style.SUCCESS(f'Synced backup manifest: {record.backup_id}'))
