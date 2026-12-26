from rest_framework import serializers

from apps.media_library.models import MediaAsset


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

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for key in ('width', 'height', 'size_bytes', 'mime_type', 'file_name', 'cdn_key', 'poster_url'):
            if data.get(key) in (None, ''):
                data.pop(key, None)
        return data
