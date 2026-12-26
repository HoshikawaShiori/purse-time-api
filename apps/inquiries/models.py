import uuid

from django.db import models
from django.utils import timezone


def generate_inquiry_id() -> str:
    return f'inq-{uuid.uuid4().hex[:10]}'


def generate_reference_id(piece_id: str | None = None) -> str:
    suffix = uuid.uuid4().hex[:4].upper()
    if piece_id:
        clean = ''.join(ch for ch in piece_id.upper() if ch.isalnum())[:8]
        return f'INQ-{clean}-{suffix}'
    return f'INQ-GEN-{suffix}'


class InquiryStatus(models.TextChoices):
    NEW = 'new', 'New'
    REPLIED = 'replied', 'Replied'
    ARCHIVED = 'archived', 'Archived'


class Inquiry(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_inquiry_id)
    reference_id = models.CharField(max_length=64, unique=True, db_index=True)
    product = models.ForeignKey(
        'catalog.Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='inquiries',
    )
    piece_id = models.CharField(max_length=100, blank=True, default='')
    piece_slug = models.CharField(max_length=160, blank=True, default='')
    piece_name = models.CharField(max_length=240, blank=True, default='')
    name = models.CharField(max_length=160)
    email = models.EmailField()
    message = models.TextField(blank=True, default='')
    status = models.CharField(
        max_length=20,
        choices=InquiryStatus.choices,
        default=InquiryStatus.NEW,
        db_index=True,
    )
    notes = models.TextField(blank=True, default='')
    received_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-received_at']

    def save(self, *args, **kwargs):
        if not self.reference_id:
            self.reference_id = generate_reference_id(self.piece_id or None)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.reference_id} — {self.name}'
