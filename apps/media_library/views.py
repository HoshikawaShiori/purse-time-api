import os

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
from apps.media_library.storage import (
    build_public_media_url,
    build_storage_key,
    create_presigned_put_upload,
    is_s3_storage_enabled,
    resolve_content_type,
)

IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif', '.svg'}
VIDEO_EXTS = {'.mp4', '.webm', '.ogg', '.mov'}
FONT_EXTS = {'.woff2', '.woff', '.ttf', '.otf'}

MAX_BYTES_BY_KIND = {
    MediaKind.IMAGE: 25 * 1024 * 1024,
    MediaKind.VIDEO: 100 * 1024 * 1024,
    MediaKind.FONT: 10 * 1024 * 1024,
}


def _detect_kind(file_name: str, content_type: str, requested_kind: str | None) -> str | None:
    ext = os.path.splitext((file_name or '').lower())[1]
    ctype = (content_type or '').lower()
    if requested_kind == MediaKind.FONT or ext in FONT_EXTS or 'font' in ctype:
        return MediaKind.FONT if ext in FONT_EXTS else None
    if ext in VIDEO_EXTS or ctype.startswith('video/'):
        return MediaKind.VIDEO
    if ext in IMAGE_EXTS or ctype.startswith('image/'):
        return MediaKind.IMAGE
    return None


def _default_alt_text(file_name: str, raw_alt: str = '') -> str:
    return (
        (raw_alt or '').strip()
        or os.path.splitext(os.path.basename(file_name or ''))[0]
        .replace('-', ' ')
        .replace('_', ' ')
        .strip()
        or 'Uploaded media asset'
    )


def _current_storage_provider() -> str:
    return MediaStorageProvider.CDN if is_s3_storage_enabled() else MediaStorageProvider.LOCAL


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
        raw_ctype = getattr(uploaded, 'content_type', '') or ''
        kind = _detect_kind(uploaded.name, raw_ctype, requested_kind)
        if kind is None:
            return Response(
                {
                    'detail': (
                        f'Unsupported file type "{uploaded.name}". '
                        'Allowed: PNG/JPG/WebP/GIF/AVIF/SVG images, MP4/WebM/OGG/MOV videos, '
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

        resolved_ctype = resolve_content_type(uploaded.name, raw_ctype)
        uploaded.content_type = resolved_ctype

        storage_key = build_storage_key(kind, uploaded.name)
        saved_path = default_storage.save(storage_key, uploaded)
        public_url = build_public_media_url(saved_path, request)

        alt_text = _default_alt_text(
            uploaded.name,
            request.data.get('alt') or request.data.get('name') or '',
        )

        asset = MediaAsset.objects.create(
            url=public_url,
            alt=alt_text,
            width=width,
            height=height,
            kind=kind,
            mime_type=resolved_ctype,
            file_name=uploaded.name,
            size_bytes=uploaded.size,
            storage_provider=_current_storage_provider(),
            cdn_key=saved_path,
        )
        return Response(MediaAssetSerializer(asset).data, status=status.HTTP_201_CREATED)


class MediaPresignView(APIView):
    """Issue a short-lived S3 presigned PUT URL for direct browser uploads."""

    permission_classes = [IsEditorOrAdmin]

    def post(self, request):
        file_name = (request.data.get('file_name') or '').strip()
        if not file_name:
            return Response(
                {'detail': 'fileName is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_ctype = (request.data.get('content_type') or request.data.get('mime_type') or '').strip()
        requested_kind = (request.data.get('kind') or '').strip().lower() or None
        kind = _detect_kind(file_name, raw_ctype, requested_kind)
        if kind is None:
            return Response(
                {
                    'detail': (
                        f'Unsupported file type "{file_name}". '
                        'Allowed: PNG/JPG/WebP/GIF/AVIF/SVG images, MP4/WebM/OGG/MOV videos, '
                        'or WOFF2/WOFF/TTF/OTF fonts.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        size_bytes = request.data.get('size_bytes')
        if size_bytes is not None:
            try:
                size_int = int(size_bytes)
            except (TypeError, ValueError):
                return Response(
                    {'detail': 'sizeBytes must be a valid integer.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if size_int <= 0:
                return Response(
                    {'detail': 'sizeBytes must be greater than zero.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            max_bytes = MAX_BYTES_BY_KIND[kind]
            if size_int > max_bytes:
                limit_mb = max_bytes // (1024 * 1024)
                return Response(
                    {'detail': f'File exceeds the {limit_mb} MB limit for {kind} uploads.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if not is_s3_storage_enabled():
            return Response(
                {
                    'mode': 'direct',
                    'method': 'POST',
                    'uploadUrl': '/api/media/upload',
                    'kind': kind,
                },
                status=status.HTTP_200_OK,
            )

        content_type = resolve_content_type(file_name, raw_ctype)
        storage_key = build_storage_key(kind, file_name)
        try:
            payload = create_presigned_put_upload(storage_key, content_type)
        except Exception as exc:
            return Response(
                {'detail': f'Could not generate S3 upload URL: {exc}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        payload['kind'] = kind
        return Response(payload, status=status.HTTP_200_OK)


class MediaCompleteView(APIView):
    """Finalize a direct-to-S3 presigned upload by registering the MediaAsset row."""

    permission_classes = [IsEditorOrAdmin]

    def post(self, request):
        cdn_key = (request.data.get('cdn_key') or '').strip().lstrip('/')
        if not cdn_key or not cdn_key.startswith('uploads/') or '..' in cdn_key:
            return Response(
                {'detail': 'Invalid cdnKey. Expected a key under uploads/.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not default_storage.exists(cdn_key):
            return Response(
                {'detail': f'Uploaded object "{cdn_key}" was not found in storage.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        file_name = (request.data.get('file_name') or os.path.basename(cdn_key)).strip()
        raw_ctype = (request.data.get('mime_type') or request.data.get('content_type') or '').strip()
        requested_kind = (request.data.get('kind') or '').strip().lower() or None
        kind = _detect_kind(file_name, raw_ctype, requested_kind)
        if kind is None:
            return Response(
                {'detail': f'Unsupported media file "{file_name}".'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        size_bytes = request.data.get('size_bytes')
        if size_bytes is None:
            try:
                size_bytes = default_storage.size(cdn_key)
            except Exception:
                size_bytes = None

        asset = MediaAsset.objects.create(
            url=build_public_media_url(cdn_key, request),
            alt=_default_alt_text(file_name, request.data.get('alt') or ''),
            width=request.data.get('width') or None,
            height=request.data.get('height') or None,
            kind=kind,
            mime_type=resolve_content_type(file_name, raw_ctype),
            file_name=file_name,
            size_bytes=size_bytes,
            storage_provider=_current_storage_provider(),
            cdn_key=cdn_key,
            poster_url=(request.data.get('poster_url') or '').strip(),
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
