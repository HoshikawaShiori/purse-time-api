import uuid

from django.db import models
from django.db.models import Q, UniqueConstraint


def _gen_id(prefix: str) -> str:
    return f'{prefix}-{uuid.uuid4().hex[:10]}'


def generate_element_type_id() -> str:
    return _gen_id('el-type')


def generate_preset_id() -> str:
    return _gen_id('preset')


def generate_global_id() -> str:
    return _gen_id('glob')


def generate_page_id() -> str:
    return _gen_id('page')


def generate_instance_id() -> str:
    return _gen_id('inst')


def generate_revision_id() -> str:
    return _gen_id('rev')


class PageStatus(models.TextChoices):
    DRAFT = 'draft', 'Draft'
    PUBLISHED = 'published', 'Published'
    ARCHIVED = 'archived', 'Archived'


class PageVariant(models.TextChoices):
    HOME = 'home', 'Home'
    INNER = 'inner', 'Inner'


class ShellSlot(models.TextChoices):
    HEADER = 'header', 'Header'
    FOOTER = 'footer', 'Footer'
    MENU = 'menu', 'Menu'
    SECTION = 'section', 'Section'
    MODAL = 'modal', 'Modal'


class ElementType(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_element_type_id)
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=120, unique=True)
    component_key = models.CharField(max_length=100, unique=True, db_index=True)
    category = models.CharField(max_length=40, db_index=True)
    description = models.TextField(blank=True, default='')
    default_config = models.JSONField(default=dict, blank=True)
    configuration_schema = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category', 'name']

    def __str__(self):
        return f'{self.name} ({self.component_key})'


class ElementPreset(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_preset_id)
    element_type_id = models.CharField(max_length=100, db_index=True)
    component_key = models.CharField(max_length=100, db_index=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True, default='')
    content = models.JSONField(default=dict, blank=True)
    settings = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class GlobalElement(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_global_id)
    name = models.CharField(max_length=160)
    slot = models.CharField(max_length=24, choices=ShellSlot.choices, db_index=True)
    component_key = models.CharField(max_length=100)
    content = models.JSONField(default=dict, blank=True)
    settings = models.JSONField(default=dict, blank=True)
    is_default_for_slot = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['slot', '-is_default_for_slot', 'name']
        constraints = [
            UniqueConstraint(
                fields=['slot'],
                condition=Q(is_default_for_slot=True, slot__in=['header', 'footer', 'menu']),
                name='unique_default_global_element_per_shell_slot',
            )
        ]

    def __str__(self):
        return f'{self.name} [{self.slot}]'


class Page(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_page_id)
    name = models.CharField(max_length=160)
    slug = models.CharField(max_length=255, unique=True, db_index=True)
    title = models.CharField(max_length=255, blank=True, default='')
    description = models.TextField(blank=True, default='')
    page_variant = models.CharField(
        max_length=16,
        choices=PageVariant.choices,
        default=PageVariant.INNER,
    )
    seo_metadata = models.JSONField(default=dict, blank=True)
    overrides = models.JSONField(default=dict, blank=True)
    custom_scripts = models.JSONField(default=dict, blank=True)
    data_source = models.JSONField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=PageStatus.choices,
        default=PageStatus.DRAFT,
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['slug']
        indexes = [
            models.Index(fields=['slug', 'status']),
        ]

    def __str__(self):
        return f'{self.name} ({self.slug})'


class PageElement(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_instance_id)
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='elements')
    element_type_id = models.CharField(max_length=100, blank=True, default='')
    component_key = models.CharField(max_length=100)
    global_element = models.ForeignKey(
        GlobalElement,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_page_elements',
    )
    position = models.PositiveIntegerField(default=1, db_index=True)
    is_enabled = models.BooleanField(default=True)
    content = models.JSONField(default=dict, blank=True)
    settings = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['position', 'id']

    def __str__(self):
        return f'{self.page.slug} #{self.position} ({self.component_key})'


class PageRevision(models.Model):
    id = models.CharField(max_length=100, primary_key=True, default=generate_revision_id)
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='revisions')
    revision_number = models.PositiveIntegerField()
    page_snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=160, blank=True, default='Showroom Admin')

    class Meta:
        ordering = ['-revision_number']
        unique_together = [('page', 'revision_number')]

    def __str__(self):
        return f'{self.page.slug} rev #{self.revision_number}'
