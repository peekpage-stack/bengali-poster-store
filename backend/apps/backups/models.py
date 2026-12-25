"""
Backup & Disaster Recovery Models (PostgreSQL)
----------------------------------------------
Stores metadata, execution status, retention policy, schedule configuration,
notifications, and audit events for PeekPage backups.

Security note:
Never store encryption passwords, recovery keys, database credentials,
SSH private keys, or raw production filesystem paths in these models.
"""

from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.db import models
from django.utils import timezone


backup_id_validator = RegexValidator(
    regex=r'^[A-Za-z0-9._-]{4,80}$',
    message='Backup ID must be 4-80 characters of letters, digits, dots, underscores, or hyphens.',
)


class BackupType(models.TextChoices):
    MANUAL = 'manual', 'Manual'
    SCHEDULED = 'scheduled', 'Scheduled'
    PRE_RESTORE = 'pre_restore', 'Pre-Restore Safety Snapshot'


class BackupStatus(models.TextChoices):
    QUEUED = 'queued', 'Queued'
    PENDING = 'pending', 'Pending'
    RUNNING = 'running', 'Running'
    PREPARING = 'preparing', 'Preparing'
    BACKING_UP_POSTGRES = 'backing_up_postgres', 'Backing up PostgreSQL'
    BACKING_UP_MONGODB = 'backing_up_mongodb', 'Backing up MongoDB'
    BACKING_UP_MEDIA = 'backing_up_media', 'Backing up media'
    ENCRYPTING = 'encrypting', 'Encrypting'
    VERIFYING = 'verifying', 'Verifying'
    SYNCING_VPS = 'syncing_vps', 'Syncing to VPS'
    SYNCING_LOCAL = 'syncing_local', 'Syncing to local computer'
    SYNCING_USB = 'syncing_usb', 'Syncing to USB'
    RESTORING = 'restoring', 'Restoring'
    COMPLETED = 'completed', 'Completed'
    PARTIALLY_COMPLETED = 'partially_completed', 'Partially Completed'
    FAILED = 'failed', 'Failed'
    SKIPPED = 'skipped', 'Skipped'
    CANCELLED = 'cancelled', 'Cancelled'
    DELETED = 'deleted', 'Deleted'


ACTIVE_BACKUP_STATUSES = (
    BackupStatus.QUEUED,
    BackupStatus.RUNNING,
    BackupStatus.PREPARING,
    BackupStatus.BACKING_UP_POSTGRES,
    BackupStatus.BACKING_UP_MONGODB,
    BackupStatus.BACKING_UP_MEDIA,
    BackupStatus.ENCRYPTING,
    BackupStatus.VERIFYING,
    BackupStatus.SYNCING_VPS,
    BackupStatus.SYNCING_LOCAL,
    BackupStatus.SYNCING_USB,
    BackupStatus.RESTORING,
)


class ComponentStatus(models.TextChoices):
    PENDING = 'pending', 'Pending'
    RUNNING = 'running', 'Running'
    IN_PROGRESS = 'in_progress', 'In Progress'
    RETRYING = 'retrying', 'Retrying'
    COMPLETED = 'completed', 'Completed'
    SUCCESS = 'success', 'Success'
    VERIFIED = 'verified', 'Verified'
    DISCONNECTED = 'disconnected', 'Disconnected'
    SKIPPED = 'skipped', 'Skipped'
    NOT_CONFIGURED = 'not_configured', 'Not Configured'
    CANCELLED = 'cancelled', 'Cancelled'
    NOT_APPLICABLE = 'not_applicable', 'Not Applicable'
    FAILED = 'failed', 'Failed'


class BackupRecord(models.Model):
    """Metadata record for each backup snapshot (never holds secrets or archives)."""

    backup_id = models.CharField(
        max_length=80,
        unique=True,
        validators=[backup_id_validator],
        db_index=True,
    )
    backup_type = models.CharField(
        max_length=20,
        choices=BackupType.choices,
        default=BackupType.MANUAL,
        db_index=True,
    )
    status = models.CharField(
        max_length=32,
        choices=BackupStatus.choices,
        default=BackupStatus.QUEUED,
        db_index=True,
    )
    progress_percent = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    current_step_message = models.CharField(max_length=255, blank=True, default='')

    # Component statuses
    postgresql_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    mongodb_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    media_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    source_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    config_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )

    # Independent destination statuses
    vps_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    local_sync_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    usb_sync_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    verification_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )

    # Non-secret metadata
    size_bytes = models.BigIntegerField(default=0)
    local_transfer_size_bytes = models.BigIntegerField(null=True, blank=True)
    usb_transfer_size_bytes = models.BigIntegerField(null=True, blank=True)
    media_file_count = models.PositiveIntegerField(default=0)
    restic_snapshot_id = models.CharField(max_length=128, blank=True, default='')
    application_version = models.CharField(max_length=64, blank=True, default='')
    git_commit = models.CharField(max_length=64, blank=True, default='')
    manifest_sha256 = models.CharField(max_length=64, blank=True, default='')
    manifest_data = models.JSONField(default=dict, blank=True)
    error_summary = models.TextField(blank=True, default='')
    vps_error = models.TextField(blank=True, default='')
    local_error = models.TextField(blank=True, default='')
    usb_error = models.TextField(blank=True, default='')
    verification_message = models.TextField(blank=True, default='')
    retry_count_vps = models.PositiveIntegerField(default=0)
    retry_count_local = models.PositiveIntegerField(default=0)
    retry_count_usb = models.PositiveIntegerField(default=0)
    triggered_by = models.CharField(max_length=150, blank=True, default='system')

    # Protection flags
    is_protected = models.BooleanField(
        default=False,
        help_text='Protected snapshots cannot be removed by retention cleanup.',
    )
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.CharField(max_length=150, blank=True, default='')

    # Timestamps
    verified_at = models.DateTimeField(null=True, blank=True)
    local_synced_at = models.DateTimeField(null=True, blank=True)
    usb_synced_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    selected_destinations = models.JSONField(default=list, blank=True)
    parent_job_id = models.CharField(max_length=80, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'backups_record'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_deleted', 'status', 'created_at']),
            models.Index(fields=['backup_type', 'created_at']),
            models.Index(fields=['verification_status', 'created_at']),
        ]

    def __str__(self):
        return f'{self.backup_id} ({self.status})'


class BackupRetentionPolicy(models.Model):
    """Singleton retention configuration managed from the Admin Panel."""

    keep_daily_days = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(3650)],
    )
    keep_weekly_count = models.PositiveIntegerField(
        default=12,
        validators=[MinValueValidator(0), MaxValueValidator(260)],
    )
    keep_monthly_count = models.PositiveIntegerField(
        default=12,
        validators=[MinValueValidator(0), MaxValueValidator(120)],
    )
    min_verified_snapshots = models.PositiveIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    auto_cleanup_enabled = models.BooleanField(default=False)
    prune_local_sync = models.BooleanField(default=False)
    prune_usb_sync = models.BooleanField(default=False)
    updated_by = models.CharField(max_length=150, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'backups_retention_policy'

    @classmethod
    def get_singleton(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class BackupScheduleConfig(models.Model):
    """Singleton schedule, sync overview, and maintenance mode state."""

    enabled = models.BooleanField(default=True)
    daily_time = models.CharField(max_length=5, default='02:00')
    timezone_name = models.CharField(max_length=64, default='Asia/Kolkata')
    auto_verify = models.BooleanField(default=True)
    include_source_code = models.BooleanField(default=True)
    include_config = models.BooleanField(default=True)

    # Sync telemetry updated by the pull-based local sync client
    local_sync_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.PENDING
    )
    usb_connected = models.BooleanField(default=False)
    usb_status = models.CharField(
        max_length=20, choices=ComponentStatus.choices, default=ComponentStatus.DISCONNECTED
    )
    pending_usb_count = models.PositiveIntegerField(default=0)
    last_local_sync_at = models.DateTimeField(null=True, blank=True)
    last_usb_sync_at = models.DateTimeField(null=True, blank=True)
    last_scheduled_run_at = models.DateTimeField(null=True, blank=True)

    # Maintenance flag for safe restores
    maintenance_mode = models.BooleanField(default=False)
    maintenance_reason = models.CharField(max_length=255, blank=True, default='')

    updated_by = models.CharField(max_length=150, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'backups_schedule_config'

    @classmethod
    def get_singleton(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class BackupNotification(models.Model):
    """Backup-specific notifications with deduplication & resolution tracking."""

    LEVEL_CHOICES = [
        ('info', 'Info'),
        ('success', 'Success'),
        ('warning', 'Warning'),
        ('error', 'Error'),
    ]

    level = models.CharField(max_length=16, choices=LEVEL_CHOICES, default='info')
    event_type = models.CharField(max_length=64, db_index=True)
    dedup_key = models.CharField(max_length=128, blank=True, default='', db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    backup_id = models.CharField(max_length=80, blank=True, default='')
    occurrence_count = models.PositiveIntegerField(default=1)
    first_occurred_at = models.DateTimeField(default=timezone.now)
    last_occurred_at = models.DateTimeField(default=timezone.now)
    is_resolved = models.BooleanField(default=False, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'backups_notification'
        ordering = ['-last_occurred_at', '-created_at']
        indexes = [
            models.Index(fields=['dedup_key', 'is_resolved']),
        ]


class BackupJobType(models.TextChoices):
    VPS_BACKUP = 'vps_backup', 'VPS Backup'
    LOCAL_SYNC = 'local_sync', 'Local Computer Sync'
    USB_SYNC = 'usb_sync', 'USB Pendrive Sync'
    VERIFY = 'verify', 'Backup Verification'
    RESTORE = 'restore', 'Backup Restore'


class BackupJobStatus(models.TextChoices):
    QUEUED = 'queued', 'Queued'
    RUNNING = 'running', 'Running'
    COMPLETED = 'completed', 'Completed'
    PARTIAL_SUCCESS = 'partial_success', 'Partial Success'
    PENDING = 'pending', 'Pending'
    UNAVAILABLE = 'unavailable', 'Unavailable'
    SKIPPED = 'skipped', 'Skipped'
    NOT_CONFIGURED = 'not_configured', 'Not Configured'
    FAILED = 'failed', 'Failed'
    CANCELLED = 'cancelled', 'Cancelled'


class BackupDestinationType(models.TextChoices):
    VPS = 'vps', 'VPS'
    LOCAL = 'local', 'Local Computer'
    USB = 'usb', 'USB Pendrive'
    SYSTEM = 'system', 'System'


class BackupJob(models.Model):
    """Independent per-destination backup, sync, verify, or restore job."""

    job_id = models.CharField(max_length=80, unique=True, db_index=True)
    backup_record = models.ForeignKey(
        BackupRecord,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='jobs',
    )
    backup_id = models.CharField(max_length=80, blank=True, default='', db_index=True)
    job_type = models.CharField(max_length=24, choices=BackupJobType.choices, db_index=True)
    destination = models.CharField(max_length=16, choices=BackupDestinationType.choices, db_index=True)
    status = models.CharField(
        max_length=24,
        choices=BackupJobStatus.choices,
        default=BackupJobStatus.QUEUED,
        db_index=True,
    )
    # Nullable so we never invent fake percentages when the underlying tool cannot measure progress.
    progress_percent = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    current_step = models.CharField(max_length=255, blank=True, default='')
    steps_state = models.JSONField(default=dict, blank=True)
    transfer_size_bytes = models.BigIntegerField(null=True, blank=True)
    backup_size_bytes = models.BigIntegerField(null=True, blank=True)
    error_code = models.CharField(max_length=64, blank=True, default='')
    error_message = models.TextField(blank=True, default='')
    triggered_by = models.CharField(max_length=150, blank=True, default='system')
    retry_of_job_id = models.CharField(max_length=80, blank=True, default='')
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'backups_job'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['backup_id', 'destination', 'created_at']),
            models.Index(fields=['status', 'job_type']),
        ]

    def __str__(self):
        return f'{self.job_id} [{self.destination}:{self.status}]'


class BackupDestinationConfig(models.Model):
    """Singleton non-secret preferences for VPS, Local Windows 11 PC, and USB destinations."""

    vps_enabled = models.BooleanField(default=True)
    vps_path_display = models.CharField(max_length=255, default='/var/backups/peekpage/')

    local_enabled = models.BooleanField(default=False)
    local_folder_path = models.CharField(max_length=500, blank=True, default='')
    local_last_success_at = models.DateTimeField(null=True, blank=True)
    local_available_bytes = models.BigIntegerField(null=True, blank=True)
    local_retention_days = models.PositiveIntegerField(
        default=30, validators=[MinValueValidator(1), MaxValueValidator(3650)]
    )
    local_min_snapshots = models.PositiveIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )

    usb_enabled = models.BooleanField(default=False)
    usb_drive_label = models.CharField(max_length=120, blank=True, default='')
    usb_drive_letter = models.CharField(max_length=16, blank=True, default='')
    usb_drive_id = models.CharField(max_length=128, blank=True, default='')
    usb_folder_path = models.CharField(max_length=500, blank=True, default='')
    usb_last_success_at = models.DateTimeField(null=True, blank=True)
    usb_available_bytes = models.BigIntegerField(null=True, blank=True)
    usb_retention_days = models.PositiveIntegerField(
        default=60, validators=[MinValueValidator(1), MaxValueValidator(3650)]
    )
    usb_min_snapshots = models.PositiveIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )

    # Localhost-only Windows Agent metadata (auth token is NEVER stored here)
    agent_url = models.CharField(max_length=200, default='http://127.0.0.1:8765')
    agent_connected = models.BooleanField(default=False)
    agent_last_seen_at = models.DateTimeField(null=True, blank=True)

    updated_by = models.CharField(max_length=150, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'backups_destination_config'

    @classmethod
    def get_singleton(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class BackupOperationLog(models.Model):
    """Append-only structured backup operation log (never stores secrets)."""

    LEVEL_CHOICES = [
        ('INFO', 'INFO'),
        ('WARNING', 'WARNING'),
        ('ERROR', 'ERROR'),
    ]

    backup_id = models.CharField(max_length=80, blank=True, default='', db_index=True)
    job_id = models.CharField(max_length=80, blank=True, default='', db_index=True)
    destination = models.CharField(
        max_length=16,
        choices=BackupDestinationType.choices,
        default=BackupDestinationType.SYSTEM,
        db_index=True,
    )
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default='INFO')
    event_type = models.CharField(max_length=64, db_index=True)
    message = models.TextField()
    admin_username = models.CharField(max_length=150, blank=True, default='system')
    error_code = models.CharField(max_length=64, blank=True, default='')
    result = models.CharField(max_length=24, blank=True, default='info', db_index=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'backups_operation_log'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['backup_id', 'destination', 'created_at']),
            models.Index(fields=['result', 'created_at']),
        ]

    def __str__(self):
        return f'[{self.created_at}] {self.destination} {self.event_type}'


class BackupAuditEvent(models.Model):
    """Immutable audit log of sensitive backup/restore/retention operations."""

    RESULT_CHOICES = [
        ('success', 'Success'),
        ('failure', 'Failure'),
    ]

    admin_username = models.CharField(max_length=150)
    admin_id = models.CharField(max_length=100, blank=True, default='')
    operation = models.CharField(max_length=64, db_index=True)
    backup_id = models.CharField(max_length=80, blank=True, default='', db_index=True)
    result = models.CharField(max_length=16, choices=RESULT_CHOICES, default='success')
    detail = models.TextField(blank=True, default='')
    ip_address = models.CharField(max_length=64, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'backups_audit_event'
        ordering = ['-created_at']
