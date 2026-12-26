from django.contrib import admin

from apps.catalog.models import Product, ProductViewEvent


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'slug', 'maison', 'year', 'featured', 'order']
    list_filter = ['featured', 'maison_key', 'silhouette', 'hardware_type']
    search_fields = ['full_name', 'title', 'slug', 'material']
    ordering = ['-featured', 'order']


@admin.register(ProductViewEvent)
class ProductViewEventAdmin(admin.ModelAdmin):
    list_display = ['product', 'viewed_at']
    list_filter = ['viewed_at']
