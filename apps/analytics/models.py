import uuid

from django.db import models


class AnalyticsEvent(models.Model):
    """First-party storefront event & pixel log (GA4 & CRM schema compatible)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_name = models.CharField(max_length=64, db_index=True)
    event_id = models.CharField(max_length=80, blank=True, default='', db_index=True)
    session_id = models.CharField(max_length=80, blank=True, default='', db_index=True)
    page_path = models.CharField(max_length=300, blank=True, default='', db_index=True)
    page_title = models.CharField(max_length=255, blank=True, default='')
    referrer = models.CharField(max_length=500, blank=True, default='')
    utm_source = models.CharField(max_length=120, blank=True, default='', db_index=True)
    utm_medium = models.CharField(max_length=120, blank=True, default='')
    utm_campaign = models.CharField(max_length=120, blank=True, default='')
    product = models.ForeignKey(
        'catalog.Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='analytics_events',
    )
    maison_key = models.CharField(max_length=80, blank=True, default='', db_index=True)
    source_channel = models.CharField(max_length=32, default='event')
    properties = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_name', 'created_at']),
            models.Index(fields=['session_id', 'created_at']),
            models.Index(fields=['page_path', 'created_at']),
        ]

    def __str__(self):
        return f'{self.event_name} ({self.page_path or self.maison_key or self.id})'
