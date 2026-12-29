from rest_framework import serializers

from apps.catalog.models import Product
from apps.inquiries.models import Inquiry, generate_reference_id


class AdminInquirySerializer(serializers.ModelSerializer):
    piece_id = serializers.CharField(required=False, allow_blank=True)
    piece_slug = serializers.CharField(required=False, allow_blank=True)
    piece_name = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Inquiry
        fields = [
            'id',
            'reference_id',
            'piece_id',
            'piece_slug',
            'piece_name',
            'name',
            'email',
            'message',
            'status',
            'notes',
            'received_at',
        ]
        read_only_fields = ['id', 'reference_id', 'received_at']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for optional_key in ('piece_id', 'piece_slug', 'piece_name'):
            if not data.get(optional_key):
                data.pop(optional_key, None)
        return data


class PublicInquiryCreateSerializer(serializers.Serializer):
    piece_id = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    piece_slug = serializers.CharField(max_length=160, required=False, allow_blank=True, default='')
    piece_name = serializers.CharField(max_length=240, required=False, allow_blank=True, default='')
    name = serializers.CharField(max_length=160)
    email = serializers.EmailField(max_length=254)
    message = serializers.CharField(max_length=5000, required=False, allow_blank=True, default='')

    def create(self, validated_data):
        piece_id = (validated_data.get('piece_id') or '').strip()
        piece_slug = (validated_data.get('piece_slug') or '').strip()
        piece_name = (validated_data.get('piece_name') or '').strip()

        product = None
        if piece_id:
            product = Product.objects.filter(pk=piece_id).first()
        if product is None and piece_slug:
            product = Product.objects.filter(slug__iexact=piece_slug).first()

        if product is not None:
            piece_id = piece_id or product.id
            piece_slug = piece_slug or product.slug
            piece_name = piece_name or product.full_name

        return Inquiry.objects.create(
            reference_id=generate_reference_id(piece_id or None),
            product=product,
            piece_id=piece_id,
            piece_slug=piece_slug,
            piece_name=piece_name,
            name=validated_data['name'].strip(),
            email=validated_data['email'].strip().lower(),
            message=(validated_data.get('message') or '').strip(),
        )
