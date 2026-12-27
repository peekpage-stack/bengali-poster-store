from django.db import models
from django.utils import timezone


class VisitorSession(models.Model):
    """
    Anonymous browser session tracking for real-time monitoring.
    Deliberately stores ZERO personally identifiable information (no names,
    emails, phones, addresses, passwords, or raw IP addresses).
    """
    DEVICE_CHOICES = [
        ('Desktop', 'Desktop'),
        ('Mobile', 'Mobile'),
        ('Tablet', 'Tablet'),
        ('Bot', 'Bot'),
        ('Unknown', 'Unknown'),
    ]

    session_key = models.CharField(max_length=80, unique=True, db_index=True)
    current_path = models.CharField(max_length=255, default='/')
    entry_path = models.CharField(max_length=255, default='/')
    device_type = models.CharField(max_length=20, choices=DEVICE_CHOICES, default='Unknown')
    browser = models.CharField(max_length=60, default='Unknown')
    os_name = models.CharField(max_length=60, default='Unknown')
    referrer_host = models.CharField(max_length=150, blank=True, default='')
    is_returning = models.BooleanField(default=False)
    page_views_count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(default=timezone.now, db_index=True)
    last_seen_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = 'monitoring_visitor_session'
        ordering = ['-last_seen_at']
        indexes = [
            models.Index(fields=['last_seen_at']),
            models.Index(fields=['started_at', 'last_seen_at']),
        ]

    def __str__(self):
        return f'Session {self.session_key[:12]} ({self.device_type})'


class MonitoringEvent(models.Model):
    """Lightweight anonymous page view and e-commerce funnel events."""
    EVENT_CHOICES = [
        ('page_view', 'Page View'),
        ('product_view', 'Product View'),
        ('collection_view', 'Collection View'),
        ('add_to_cart', 'Add to Cart'),
        ('checkout_start', 'Checkout Started'),
    ]

    session = models.ForeignKey(
        VisitorSession,
        on_delete=models.CASCADE,
        related_name='events',
        null=True,
        blank=True,
    )
    event_type = models.CharField(max_length=30, choices=EVENT_CHOICES, default='page_view', db_index=True)
    path = models.CharField(max_length=255, default='/', db_index=True)
    target_label = models.CharField(max_length=180, blank=True, default='')
    referrer_host = models.CharField(max_length=150, blank=True, default='')
    device_type = models.CharField(max_length=20, default='Unknown')
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = 'monitoring_event'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['path', 'created_at']),
        ]


class ApiRequestMetric(models.Model):
    """Aggregated per-request backend latency & status metrics (no payloads, no auth tokens)."""
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=255, db_index=True)
    status_code = models.PositiveSmallIntegerField(db_index=True)
    duration_ms = models.FloatField(default=0.0)
    is_error = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = 'monitoring_api_metric'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['created_at', 'status_code']),
            models.Index(fields=['created_at', 'is_error']),
        ]
