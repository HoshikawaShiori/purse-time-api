from django.contrib import admin

from apps.site_config.models import NavigationConfigRecord, SiteSettingsRecord


@admin.register(SiteSettingsRecord)
class SiteSettingsAdmin(admin.ModelAdmin):
    list_display = ['key', 'updated_at']


@admin.register(NavigationConfigRecord)
class NavigationConfigAdmin(admin.ModelAdmin):
    list_display = ['key', 'updated_at']
