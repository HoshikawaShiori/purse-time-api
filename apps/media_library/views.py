import os
import re
import uuid

from django.conf import settings
from django.core.files.storage import default_storage
from django.shortcuts import get_object_or_404
from PIL import Image
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsEditorOrAdmin, PublicReadEditorWrite
from apps.media_library.models import MediaAsset, MediaKind, MediaStorageProvider
from apps.media_library.serializers import MediaAssetSerializer

IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif', '.svg'}
VIDEO_EXTS = {'.mp4', '.webm', '.ogg', '.mov'}
FONT_EXTS = {'.woff2', '.woff', '.ttf', '.otf'}

MAX_BYTES_BY_KIND = {
    MediaKind.IMAGE: 25 * 1024 * 1024,
    MediaKind.VIDEO: 100 * 1024 * 1024,
    MediaKind.FONT: 10 * 1024 * 1024,
}


def _sanitize_filename(name: str) -> str:
    base, ext = os.path.splitext(os.path.basename(name or 'upload'))
    safe_base = re.sub(r'[^a-zA-Z0-9_-]+', '-', base).strip('-')[:60] or 'asset'
    safe_ext = re.sub(r'[^a-zA-Z0-9.]+', '', ext.lower())[:12]
    return f'{safe_base}-{uuid.uuid4().hex[:8]}{safe_ext}'


def _detect_kind(file_name: str, content_type: str, requested_kind: str | None) -> str | None:
    ext = os.path.splitext(file_name.lower())[1]
    ctype = (content_type or '').lower()
    if requested_kind == MediaKind.FONT or ext in FONT_EXTS or 'font' in ctype:
        return MediaKind.FONT if ext in FONT_EXTS else None
    if ext in VIDEO_EXTS or ctype.startswith('video/'):
        return MediaKind.VIDEO
    if ext in IMAGE_EXTS or ctype.startswith('image/'):
        return MediaKind.IMAGE
    return None


def _build_public_url(saved_path: str, request) -> str:
    raw_url = default_storage.url(saved_path)
    if raw_url.startswith('http://') or raw_url.startswith('https://'):
        return raw_url
    base = getattr(settings, 'PUBLIC_API_BASE_URL', '').rstrip('/')
    if base:
        return f'{base}{raw_url}'
    return request.build_absolute_uri(raw_url)


class MediaListCreateView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        qs = MediaAsset.objects.exclude(kind=MediaKind.FONT)
        if request.query_params.get('include_fonts') in ('1', 'true'):
            qs = MediaAsset.objects.all()
        kind = request.query_params.get('kind')
        if kind in (MediaKind.IMAGE, MediaKind.VIDEO, MediaKind.FONT):
            qs = qs.filter(kind=kind)
        return Response(MediaAssetSerializer(qs, many=True).data)

    def post(self, request):
        serializer = MediaAssetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        asset = serializer.save()
        return Response(MediaAssetSerializer(asset).data, status=status.HTTP_201_CREATED)


class MediaUploadView(APIView):
    permission_classes = [IsEditorOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded = request.FILES.get('file')
        if uploaded is None:
            return Response(
                {'detail': 'No file provided under form field "file".'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        requested_kind = (request.data.get('kind') or '').strip().lower() or None
        kind = _detect_kind(uploaded.name, getattr(uploaded, 'content_type', ''), requested_kind)
        if kind is None:
            return Response(
                {
                    'detail': (
                        f'Unsupported file type "{uploaded.name}". '
                        'Allowed: PNG/JPG/WebP/GIF/AVIF/SVG images, MP4/WebM/OGG videos, '
                        'or WOFF2/WOFF/TTF/OTF fonts.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        max_bytes = MAX_BYTES_BY_KIND[kind]
        if uploaded.size > max_bytes:
            limit_mb = max_bytes // (1024 * 1024)
            return Response(
                {'detail': f'File exceeds the {limit_mb} MB limit for {kind} uploads.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        width = None
        height = None
        if kind == MediaKind.IMAGE and not uploaded.name.lower().endswith('.svg'):
            try:
                uploaded.seek(0)
                with Image.open(uploaded) as img:
                    width, height = img.size
                uploaded.seek(0)
            except Exception:
                uploaded.seek(0)

        folder = {'image': 'images', 'video': 'videos', 'font': 'fonts'}[kind]
        storage_key = f'uploads/{folder}/{_sanitize_filename(uploaded.name)}'
        saved_path = default_storage.save(storage_key, uploaded)
        public_url = _build_public_url(saved_path, request)

        alt_text = (
            (request.data.get('alt') or request.data.get('name') or '').strip()
            or os.path.splitext(uploaded.name)[0].replace('-', ' ').replace('_', ' ').strip()
            or 'Uploaded media asset'
        )
        storage_provider = (
            MediaStorageProvider.CDN
            if getattr(settings, 'STORAGE_BACKEND', 'local') == 's3'
            else MediaStorageProvider.CDN
        )

        asset = MediaAsset.objects.create(
            url=public_url,
            alt=alt_text,
            width=width,
            height=height,
            kind=kind,
            mime_type=getattr(uploaded, 'content_type', '') or '',
            file_name=uploaded.name,
            size_bytes=uploaded.size,
            storage_provider=storage_provider,
            cdn_key=saved_path,
        )
        return Response(MediaAssetSerializer(asset).data, status=status.HTTP_201_CREATED)


class MediaDetailView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request, pk: str):
        asset = get_object_or_404(MediaAsset, pk=pk)
        return Response(MediaAssetSerializer(asset).data)

    def delete(self, request, pk: str):
        asset = get_object_or_404(MediaAsset, pk=pk)
        if asset.cdn_key:
            try:
                if default_storage.exists(asset.cdn_key):
                    default_storage.delete(asset.cdn_key)
            except Exception:
                pass
        asset.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
