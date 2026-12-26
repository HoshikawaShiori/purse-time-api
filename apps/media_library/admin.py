from django.contrib import admin

from apps.media_library.models import MediaAsset


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = ['id', 'alt', 'kind', 'storage_provider', 'size_bytes', 'created_at']
    list_filter = ['kind', 'storage_provider']
    search_fields = ['alt', 'file_name', 'url']
