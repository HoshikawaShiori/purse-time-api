import uuid

from django.db import models


def generate_media_id() -> str:
    return f'media-{uuid.uuid4().hex[:10]}'


class MediaKind(models.TextChoices):
    IMAGE = 'image', 'Image'
    VIDEO = 'video', 'Video'
    FONT = 'font', 'Font'


class MediaStorageProvider(models.TextChoices):
    LOCAL = 'local-mock', 'Local'
    EXTERNAL = 'external-url', 'External URL'
    CDN = 'cdn', 'CDN'


class MediaAsset(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_media_id)
    url = models.CharField(max_length=1000)
    alt = models.CharField(max_length=300, blank=True, default='')
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    kind = models.CharField(
        max_length=20,
        choices=MediaKind.choices,
        default=MediaKind.IMAGE,
        db_index=True,
    )
    mime_type = models.CharField(max_length=120, blank=True, default='')
    file_name = models.CharField(max_length=255, blank=True, default='')
    size_bytes = models.BigIntegerField(null=True, blank=True)
    storage_provider = models.CharField(
        max_length=32,
        choices=MediaStorageProvider.choices,
        default=MediaStorageProvider.EXTERNAL,
    )
    cdn_key = models.CharField(max_length=500, blank=True, default='')
    poster_url = models.CharField(max_length=1000, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.alt or self.file_name or self.id} ({self.kind})'
