import urllib.request
import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError

from apps.media_library.storage import build_public_media_url, get_s3_options, is_s3_storage_enabled


class Command(BaseCommand):
    help = 'Verify active media storage (local or AWS S3) with a write/exists/URL/delete probe.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--keep',
            action='store_true',
            help='Keep the uploaded probe object instead of deleting it.',
        )
        parser.add_argument(
            '--verify-http',
            action='store_true',
            help='Perform an HTTP HEAD request against the resolved public URL.',
        )

    def handle(self, *args, **options):
        backend = getattr(settings, 'STORAGE_BACKEND', 'local')
        self.stdout.write(f'Storage backend: {backend}')

        if is_s3_storage_enabled():
            opts = get_s3_options()
            if not opts.get('bucket_name'):
                raise CommandError('STORAGE_BACKEND=s3 requires AWS_STORAGE_BUCKET_NAME.')
            self.stdout.write(f"  Bucket:        {opts.get('bucket_name')}")
            self.stdout.write(f"  Region:        {opts.get('region_name')}")
            self.stdout.write(f"  Location:      {opts.get('location') or '(root)'}")
            self.stdout.write(f"  Custom domain: {opts.get('custom_domain') or '(S3 default)'}")
            if opts.get('endpoint_url'):
                self.stdout.write(f"  Endpoint URL:  {opts.get('endpoint_url')}")
            auth_mode = 'Static Access Key' if opts.get('access_key') else 'IAM Role / Default AWS Credential Chain'
            self.stdout.write(f'  Auth mode:     {auth_mode}')
        else:
            self.stdout.write(f'  MEDIA_ROOT:    {settings.MEDIA_ROOT}')

        probe_key = f'uploads/_healthcheck/storage-probe-{uuid.uuid4().hex[:8]}.txt'
        payload = ContentFile(b'purse-time-storage-ok\n')
        payload.content_type = 'text/plain'

        saved_path = default_storage.save(probe_key, payload)
        if not default_storage.exists(saved_path):
            raise CommandError(f'Probe write succeeded but exists({saved_path}) returned False.')

        public_url = build_public_media_url(saved_path)
        self.stdout.write(self.style.SUCCESS(f'Write OK:  {saved_path}'))
        self.stdout.write(f'Public URL: {public_url}')

        if options['verify_http']:
            req = urllib.request.Request(public_url, method='HEAD')
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    self.stdout.write(
                        self.style.SUCCESS(
                            f'HTTP HEAD OK: {resp.status} (Content-Type: {resp.headers.get("Content-Type")})'
                        )
                    )
            except Exception as exc:
                if not options['keep']:
                    default_storage.delete(saved_path)
                raise CommandError(f'HTTP HEAD check failed for {public_url}: {exc}') from exc

        if not options['keep']:
            default_storage.delete(saved_path)
            self.stdout.write(self.style.SUCCESS(f'Cleanup OK: deleted {saved_path}'))
        else:
            self.stdout.write(self.style.WARNING(f'Kept probe file: {saved_path}'))
