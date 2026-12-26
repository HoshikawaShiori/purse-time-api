from rest_framework import serializers

from apps.catalog.models import Product


class ProductSerializer(serializers.ModelSerializer):
    id = serializers.CharField(required=False)

    class Meta:
        model = Product
        fields = [
            'id',
            'slug',
            'meta_title',
            'meta_description',
            'order',
            'featured',
            'maison_key',
            'maison',
            'title',
            'full_name',
            'origin',
            'year',
            'silhouette',
            'hardware_type',
            'material',
            'hardware',
            'spec',
            'condition',
            'image',
            'alt',
            'description',
            'gallery',
        ]

    def validate_slug(self, value: str) -> str:
        clean = value.strip().lower().strip('/')
        if not clean:
            raise serializers.ValidationError('A unique slug is required.')
        qs = Product.objects.filter(slug__iexact=clean)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f'Another handbag already uses slug "{clean}".')
        return clean

    def validate(self, attrs):
        title = attrs.get('title', getattr(self.instance, 'title', ''))
        maison = attrs.get('maison', getattr(self.instance, 'maison', ''))
        if not attrs.get('full_name') and (title or maison):
            attrs['full_name'] = f'{maison} {title}'.strip()
        return attrs
