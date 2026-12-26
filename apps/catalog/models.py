import uuid

from django.db import models


def generate_product_id() -> str:
    return f'prod-{uuid.uuid4().hex[:10]}'


class Product(models.Model):
    id = models.CharField(
        max_length=100,
        primary_key=True,
        default=generate_product_id,
    )
    slug = models.SlugField(max_length=160, unique=True, db_index=True)
    meta_title = models.CharField(max_length=255, blank=True, default='')
    meta_description = models.TextField(blank=True, default='')
    order = models.PositiveIntegerField(default=0, db_index=True)
    featured = models.BooleanField(default=False, db_index=True)
    maison_key = models.CharField(max_length=80, db_index=True)
    maison = models.CharField(max_length=120)
    title = models.CharField(max_length=180)
    full_name = models.CharField(max_length=240)
    origin = models.CharField(max_length=120, blank=True, default='')
    year = models.PositiveIntegerField(default=2024, db_index=True)
    silhouette = models.CharField(max_length=80, db_index=True, blank=True, default='')
    hardware_type = models.CharField(max_length=80, db_index=True, blank=True, default='')
    material = models.CharField(max_length=200, blank=True, default='')
    hardware = models.CharField(max_length=200, blank=True, default='')
    spec = models.CharField(max_length=255, blank=True, default='')
    condition = models.CharField(max_length=255, blank=True, default='')
    image = models.CharField(max_length=1000, blank=True, default='')
    alt = models.CharField(max_length=255, blank=True, default='')
    description = models.JSONField(default=list, blank=True)
    gallery = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-featured', 'order', 'title']
        indexes = [
            models.Index(fields=['featured', 'order']),
            models.Index(fields=['maison_key', 'silhouette', 'hardware_type']),
        ]

    def __str__(self):
        return f'{self.full_name} ({self.slug})'


class ProductViewEvent(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='view_events',
    )
    viewed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-viewed_at']
