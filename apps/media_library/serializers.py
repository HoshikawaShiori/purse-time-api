from urllib.parse import urlparse

from rest_framework import serializers

from apps.media_library.models import MediaAsset


def _validate_safe_media_url(value: str, *, allow_blank: bool = False) -> str:
    clean = (value or '').strip()
    if not clean:
        if allow_blank:
            return ''
        raise serializers.ValidationError('A valid media URL is required.')
    if clean.startswith('//') or clean.startswith('/\\'):
        raise serializers.ValidationError('Protocol-relative URLs are not allowed.')
    if clean.startswith('/'):
        return clean
    parsed = urlparse(clean)
    if parsed.scheme.lower() not in ('https', 'http'):
        raise serializers.ValidationError('Only http(s) or relative media URLs are allowed.')
    return clean


class MediaAssetSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)

    class Meta:
        model = MediaAsset
        fields = [
            'id',
            'url',
            'alt',
            'width',
            'height',
            'kind',
            'mime_type',
            'file_name',
            'size_bytes',
            'storage_provider',
            'cdn_key',
            'poster_url',
            'created_at',
        ]
        read_only_fields = ['created_at']

    def validate_url(self, value: str) -> str:
        return _validate_safe_media_url(value, allow_blank=False)

    def validate_poster_url(self, value: str) -> str:
        return _validate_safe_media_url(value, allow_blank=True)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for key in ('width', 'height', 'size_bytes', 'mime_type', 'file_name', 'cdn_key', 'poster_url'):
            if data.get(key) in (None, ''):
                data.pop(key, None)
        return data
