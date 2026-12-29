from django.contrib import admin

from apps.analytics.models import AnalyticsEvent


@admin.register(AnalyticsEvent)
class AnalyticsEventAdmin(admin.ModelAdmin):
    list_display = ('event_name', 'page_path', 'maison_key', 'source_channel', 'utm_source', 'created_at')
    list_filter = ('event_name', 'source_channel', 'maison_key')
    search_fields = ('page_path', 'event_id', 'session_id', 'utm_source', 'utm_campaign')
    readonly_fields = ('id', 'created_at')
