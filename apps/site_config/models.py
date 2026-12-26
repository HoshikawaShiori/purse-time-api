from django.db import models


class SiteSettingsRecord(models.Model):
    key = models.CharField(max_length=32, primary_key=True, default='default')
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'SiteSettings ({self.key})'


class NavigationConfigRecord(models.Model):
    key = models.CharField(max_length=32, primary_key=True, default='default')
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'NavigationConfig ({self.key})'
