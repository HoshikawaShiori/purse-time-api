import mimetypes
import os
import re
import uuid
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from django.conf import settings
from django.core.files.storage import default_storage

EXTENSION_CONTENT_TYPES = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
    '.avif': 'image/avif',
    '.svg': 'image/svg+xml',
    '.mp4': 'video/mp4',
    '.webm': 'video/webm',
    '.ogg': 'video/ogg',
    '.mov': 'video/quicktime',
    '.woff2': 'font/woff2',
    '.woff': 'font/woff',
    '.ttf': 'font/ttf',
    '.otf': 'font/otf',
}


def is_s3_storage_enabled() -> bool:
    return getattr(settings, 'STORAGE_BACKEND', 'local') == 's3'


def resolve_content_type(file_name: str, provided_content_type: str = '') -> str:
    ext = os.path.splitext((file_name or '').lower())[1]
    if ext in EXTENSION_CONTENT_TYPES:
        return EXTENSION_CONTENT_TYPES[ext]
    cleaned = (provided_content_type or '').strip()
    if cleaned and cleaned != 'application/octet-stream':
        return cleaned
    guessed, _ = mimetypes.guess_type(file_name or '')
    return guessed or 'application/octet-stream'


def sanitize_filename(name: str) -> str:
    base, ext = os.path.splitext(os.path.basename(name or 'upload'))
    safe_base = re.sub(r'[^a-zA-Z0-9_-]+', '-', base).strip('-')[:60] or 'asset'
    safe_ext = re.sub(r'[^a-zA-Z0-9.]+', '', ext.lower())[:12]
    return f'{safe_base}-{uuid.uuid4().hex[:8]}{safe_ext}'


def build_storage_key(kind: str, file_name: str) -> str:
    folder = {'image': 'images', 'video': 'videos', 'font': 'fonts'}[kind]
    return f'uploads/{folder}/{sanitize_filename(file_name)}'


def get_s3_options() -> dict[str, Any]:
    return settings.STORAGES.get('default', {}).get('OPTIONS', {})


def build_full_s3_object_key(relative_key: str) -> str:
    location = (get_s3_options().get('location') or '').strip('/')
    clean_rel = relative_key.lstrip('/')
    return f'{location}/{clean_rel}' if location else clean_rel


def build_public_media_url(saved_path: str, request=None) -> str:
    raw_url = default_storage.url(saved_path)
    if raw_url.startswith('http://') or raw_url.startswith('https://'):
        return raw_url
    if raw_url.startswith('//'):
        return f'https:{raw_url}'
    base = getattr(settings, 'PUBLIC_API_BASE_URL', '').rstrip('/')
    if base:
        return f'{base}{raw_url}'
    if request is not None:
        return request.build_absolute_uri(raw_url)
    return raw_url


def create_s3_client():
    opts = get_s3_options()
    client_kwargs: dict[str, Any] = {
        'region_name': opts.get('region_name') or 'us-east-1',
        'config': BotoConfig(signature_version=opts.get('signature_version') or 's3v4'),
    }
    if opts.get('endpoint_url'):
        client_kwargs['endpoint_url'] = opts['endpoint_url']
    if opts.get('access_key') and opts.get('secret_key'):
        client_kwargs['aws_access_key_id'] = opts['access_key']
        client_kwargs['aws_secret_access_key'] = opts['secret_key']
    return boto3.client('s3', **client_kwargs)


def create_presigned_put_upload(
    relative_key: str,
    content_type: str,
    expires_in: int | None = None,
) -> dict[str, Any]:
    opts = get_s3_options()
    bucket_name = opts.get('bucket_name')
    if not bucket_name:
        raise ValueError('AWS_STORAGE_BUCKET_NAME is not configured.')

    ttl = expires_in or int(getattr(settings, 'STORAGE_PRESIGN_EXPIRES_SECONDS', 900))
    cache_control = (opts.get('object_parameters') or {}).get(
        'CacheControl',
        'public, max-age=31536000, immutable',
    )
    object_key = build_full_s3_object_key(relative_key)

    client = create_s3_client()
    params = {
        'Bucket': bucket_name,
        'Key': object_key,
        'ContentType': content_type,
        'CacheControl': cache_control,
    }
    upload_url = client.generate_presigned_url(
        ClientMethod='put_object',
        Params=params,
        ExpiresIn=ttl,
    )

    return {
        'mode': 'presigned',
        'method': 'PUT',
        'uploadUrl': upload_url,
        'headers': {
            'Content-Type': content_type,
            'Cache-Control': cache_control,
        },
        'cdnKey': relative_key,
        'publicUrl': build_public_media_url(relative_key),
        'expiresIn': ttl,
    }
