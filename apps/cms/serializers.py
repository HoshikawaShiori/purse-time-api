from rest_framework import serializers

from apps.cms.models import (
    ElementPreset,
    ElementType,
    GlobalElement,
    Page,
    PageElement,
    PageRevision,
)
from apps.cms.routing import is_dynamic_slug_pattern, normalize_slug


class ElementTypeSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)

    class Meta:
        model = ElementType
        fields = [
            'id',
            'name',
            'slug',
            'component_key',
            'category',
            'description',
            'default_config',
            'configuration_schema',
            'is_active',
            'version',
            'created_at',
            'updated_at',
        ]


class ElementPresetSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)

    class Meta:
        model = ElementPreset
        fields = [
            'id',
            'element_type_id',
            'component_key',
            'name',
            'description',
            'content',
            'settings',
            'created_at',
            'updated_at',
        ]


class GlobalElementSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)

    class Meta:
        model = GlobalElement
        fields = [
            'id',
            'name',
            'slot',
            'component_key',
            'content',
            'settings',
            'is_default_for_slot',
            'created_at',
            'updated_at',
        ]


class PageElementSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)
    page_id = serializers.CharField(source='page.id', read_only=True)
    global_element_id = serializers.CharField(
        source='global_element.id',
        allow_null=True,
        required=False,
        default=None,
    )

    class Meta:
        model = PageElement
        fields = [
            'id',
            'page_id',
            'element_type_id',
            'component_key',
            'global_element_id',
            'position',
            'is_enabled',
            'content',
            'settings',
            'created_at',
            'updated_at',
        ]


class PageSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)

    class Meta:
        model = Page
        fields = [
            'id',
            'name',
            'slug',
            'title',
            'description',
            'page_variant',
            'seo_metadata',
            'overrides',
            'custom_scripts',
            'data_source',
            'status',
            'published_at',
            'created_at',
            'updated_at',
        ]

    def validate_slug(self, value: str) -> str:
        normalized = normalize_slug(value)
        qs = Page.objects.filter(slug__iexact=normalized)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f'Another page already uses URL "{normalized}".')
        return normalized

    def validate(self, attrs):
        slug = attrs.get('slug', getattr(self.instance, 'slug', '/'))
        if is_dynamic_slug_pattern(slug) and not attrs.get('data_source'):
            existing_ds = getattr(self.instance, 'data_source', None)
            if not existing_ds:
                attrs['data_source'] = {
                    'enabled': True,
                    'entity': 'product',
                    'paramName': 'slug',
                    'previewSlug': 'hermes-kelly-25-red-calfskin',
                }
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data.get('data_source') is None:
            data.pop('data_source', None)
        return data


class PageRevisionSerializer(serializers.ModelSerializer):
    page_id = serializers.CharField(source='page.id', read_only=True)

    class Meta:
        model = PageRevision
        fields = [
            'id',
            'page_id',
            'revision_number',
            'page_snapshot',
            'created_at',
            'created_by',
        ]


def serialize_resolved_page(
    page: Page,
    *,
    matched_params: dict[str, str] | None = None,
    matched_slug_value: str | None = None,
) -> dict:
    elements = page.elements.select_related('global_element').order_by('position', 'id')
    payload = {
        'page': PageSerializer(page).data,
        'elements': PageElementSerializer(elements, many=True).data,
    }
    if matched_params:
        payload['matched_params'] = matched_params
    if matched_slug_value:
        payload['matched_slug_value'] = matched_slug_value
    return payload
