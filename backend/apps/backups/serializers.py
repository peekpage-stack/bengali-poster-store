from rest_framework import serializers

from .models import (
    BackupAuditEvent,
    BackupDestinationConfig,
    BackupJob,
    BackupNotification,
    BackupOperationLog,
    BackupRecord,
    BackupRetentionPolicy,
    BackupScheduleConfig,
)


class BackupRecordSummarySerializer(serializers.ModelSerializer):
    """Secret-free summary representation for history tables and overview."""

    class Meta:
        model = BackupRecord
        fields = [
            'backup_id',
            'backup_type',
            'status',
            'progress_percent',
            'current_step_message',
            'postgresql_status',
            'mongodb_status',
            'media_status',
            'source_status',
            'config_status',
            'vps_status',
            'local_sync_status',
            'usb_sync_status',
            'verification_status',
            'size_bytes',
            'local_transfer_size_bytes',
            'usb_transfer_size_bytes',
            'media_file_count',
            'restic_snapshot_id',
            'application_version',
            'git_commit',
            'manifest_sha256',
            'error_summary',
            'vps_error',
            'local_error',
            'usb_error',
            'verification_message',
            'retry_count_vps',
            'retry_count_local',
            'retry_count_usb',
            'triggered_by',
            'is_protected',
            'verified_at',
            'local_synced_at',
            'usb_synced_at',
            'completed_at',
            'selected_destinations',
            'parent_job_id',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class BackupRecordDetailSerializer(BackupRecordSummarySerializer):
    class Meta(BackupRecordSummarySerializer.Meta):
        fields = BackupRecordSummarySerializer.Meta.fields + ['manifest_data']
        read_only_fields = fields


class BackupRetentionPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupRetentionPolicy
        fields = [
            'keep_daily_days',
            'keep_weekly_count',
            'keep_monthly_count',
            'min_verified_snapshots',
            'auto_cleanup_enabled',
            'prune_local_sync',
            'prune_usb_sync',
            'updated_by',
            'updated_at',
        ]
        read_only_fields = ['updated_by', 'updated_at']


class BackupScheduleConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupScheduleConfig
        fields = [
            'enabled',
            'daily_time',
            'timezone_name',
            'auto_verify',
            'include_source_code',
            'include_config',
            'local_sync_status',
            'usb_connected',
            'usb_status',
            'pending_usb_count',
            'last_local_sync_at',
            'last_usb_sync_at',
            'last_scheduled_run_at',
            'maintenance_mode',
            'maintenance_reason',
            'updated_by',
            'updated_at',
        ]
        read_only_fields = [
            'local_sync_status',
            'usb_connected',
            'usb_status',
            'pending_usb_count',
            'last_local_sync_at',
            'last_usb_sync_at',
            'last_scheduled_run_at',
            'maintenance_mode',
            'maintenance_reason',
            'updated_by',
            'updated_at',
        ]

    def validate_daily_time(self, value):
        parts = str(value or '').split(':')
        if len(parts) != 2:
            raise serializers.ValidationError('daily_time must be in HH:MM (24-hour) format.')
        try:
            hour, minute = int(parts[0]), int(parts[1])
        except ValueError as exc:
            raise serializers.ValidationError('daily_time must be in HH:MM (24-hour) format.') from exc
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise serializers.ValidationError('daily_time must be a valid 24-hour time.')
        return f'{hour:02d}:{minute:02d}'


class BackupNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupNotification
        fields = [
            'id',
            'level',
            'event_type',
            'dedup_key',
            'title',
            'message',
            'backup_id',
            'occurrence_count',
            'first_occurred_at',
            'last_occurred_at',
            'is_resolved',
            'resolved_at',
            'is_read',
            'created_at',
        ]
        read_only_fields = fields


class BackupAuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupAuditEvent
        fields = ['id', 'admin_username', 'operation', 'backup_id', 'result', 'detail', 'ip_address', 'created_at']
        read_only_fields = fields


class BackupJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupJob
        fields = [
            'job_id',
            'backup_id',
            'job_type',
            'destination',
            'status',
            'progress_percent',
            'current_step',
            'steps_state',
            'transfer_size_bytes',
            'backup_size_bytes',
            'error_code',
            'error_message',
            'triggered_by',
            'retry_of_job_id',
            'started_at',
            'finished_at',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class BackupDestinationConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupDestinationConfig
        fields = [
            'vps_enabled',
            'vps_path_display',
            'local_enabled',
            'local_folder_path',
            'local_last_success_at',
            'local_available_bytes',
            'local_retention_days',
            'local_min_snapshots',
            'usb_enabled',
            'usb_drive_label',
            'usb_drive_letter',
            'usb_drive_id',
            'usb_folder_path',
            'usb_last_success_at',
            'usb_available_bytes',
            'usb_retention_days',
            'usb_min_snapshots',
            'agent_url',
            'agent_connected',
            'agent_last_seen_at',
            'updated_by',
            'updated_at',
        ]
        read_only_fields = [
            'local_last_success_at',
            'usb_last_success_at',
            'agent_connected',
            'agent_last_seen_at',
            'updated_by',
            'updated_at',
        ]

    def validate_agent_url(self, value):
        from urllib.parse import urlsplit
        parsed = urlsplit(str(value or '').strip())
        if parsed.scheme not in ('http', 'https') or parsed.hostname not in ('127.0.0.1', 'localhost'):
            raise serializers.ValidationError('Windows backup agent URL must bind to localhost or 127.0.0.1.')
        return str(value).strip().rstrip('/')

    def validate_local_folder_path(self, value):
        val = str(value or '').strip()
        if val and '..' in val.replace('\\', '/').split('/'):
            raise serializers.ValidationError('Path traversal (..) is not permitted.')
        return val

    def validate_usb_folder_path(self, value):
        val = str(value or '').strip()
        if val and '..' in val.replace('\\', '/').split('/'):
            raise serializers.ValidationError('Path traversal (..) is not permitted.')
        return val


class BackupOperationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = BackupOperationLog
        fields = [
            'id',
            'backup_id',
            'job_id',
            'destination',
            'level',
            'event_type',
            'message',
            'admin_username',
            'error_code',
            'result',
            'details',
            'created_at',
        ]
        read_only_fields = fields
