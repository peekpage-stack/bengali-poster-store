from django.contrib import admin

from .models import (
    BackupAuditEvent,
    BackupNotification,
    BackupRecord,
    BackupRetentionPolicy,
    BackupScheduleConfig,
)


@admin.register(BackupRecord)
class BackupRecordAdmin(admin.ModelAdmin):
    list_display = (
        'backup_id',
        'backup_type',
        'status',
        'verification_status',
        'vps_status',
        'local_sync_status',
        'usb_sync_status',
        'created_at',
    )
    list_filter = ('status', 'backup_type', 'verification_status', 'is_deleted')
    search_fields = ('backup_id', 'restic_snapshot_id', 'triggered_by')
    readonly_fields = ('created_at', 'updated_at', 'manifest_sha256', 'restic_snapshot_id')


admin.site.register(BackupRetentionPolicy)
admin.site.register(BackupScheduleConfig)
admin.site.register(BackupNotification)


@admin.register(BackupAuditEvent)
class BackupAuditEventAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'admin_username', 'operation', 'backup_id', 'result')
    list_filter = ('result', 'operation')
    search_fields = ('admin_username', 'backup_id', 'detail')
    readonly_fields = ('created_at',)
