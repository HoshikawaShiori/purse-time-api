from django.contrib import admin

from apps.cms.models import (
    ElementPreset,
    ElementType,
    GlobalElement,
    Page,
    PageElement,
    PageRevision,
)


@admin.register(ElementType)
class ElementTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'component_key', 'category', 'is_active', 'version']
    list_filter = ['category', 'is_active']
    search_fields = ['name', 'component_key']


@admin.register(ElementPreset)
class ElementPresetAdmin(admin.ModelAdmin):
    list_display = ['name', 'component_key', 'updated_at']
    search_fields = ['name', 'component_key']


@admin.register(GlobalElement)
class GlobalElementAdmin(admin.ModelAdmin):
    list_display = ['name', 'slot', 'component_key', 'is_default_for_slot', 'updated_at']
    list_filter = ['slot', 'is_default_for_slot']
    search_fields = ['name', 'component_key']


class PageElementInline(admin.TabularInline):
    model = PageElement
    extra = 0
    fields = ['position', 'component_key', 'is_enabled', 'global_element']


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'status', 'page_variant', 'updated_at']
    list_filter = ['status', 'page_variant']
    search_fields = ['name', 'slug', 'title']
    inlines = [PageElementInline]


@admin.register(PageRevision)
class PageRevisionAdmin(admin.ModelAdmin):
    list_display = ['page', 'revision_number', 'created_by', 'created_at']
    list_filter = ['created_at']
