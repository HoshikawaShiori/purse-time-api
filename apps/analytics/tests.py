import io

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.analytics.crm import is_safe_public_https_url
from apps.analytics.models import AnalyticsEvent
from apps.catalog.models import Product, ProductViewEvent


class AnalyticsTrackingAndSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email='sec-admin@pursetime.example.com',
            password='StrongPassword123!',
            name='Security Admin',
            role=UserRole.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.editor = User.objects.create_user(
            email='sec-editor@pursetime.example.com',
            password='StrongPassword123!',
            name='Showroom Editor',
            role=UserRole.EDITOR,
        )
        self.product = Product.objects.create(
            id='prod-sec-1',
            slug='hermes-birkin-25-noir',
            maison_key='hermes',
            maison='Hermès',
            title='Birkin 25',
            full_name='Hermès Birkin 25 Noir',
            year=2024,
        )

    def test_track_event_and_deduplication(self):
        payload = {
            'eventName': 'view_item',
            'eventId': 'evt-unique-001',
            'sessionId': 'sess-abc-123',
            'pagePath': '/product/hermes-birkin-25-noir',
            'pageTitle': 'Birkin 25 — Purse TIME',
            'slug': 'hermes-birkin-25-noir',
            'utm': {'source': 'instagram', 'medium': 'social', 'campaign': 'winter'},
            'properties': {'item_brand': 'Hermès'},
        }
        res1 = self.client.post('/api/analytics/track', payload, format='json')
        self.assertEqual(res1.status_code, 201)
        res2 = self.client.post('/api/analytics/track', payload, format='json')
        self.assertEqual(res2.status_code, 201)

        # Deduplicated by event_id
        self.assertEqual(AnalyticsEvent.objects.filter(event_id='evt-unique-001').count(), 1)
        self.assertEqual(ProductViewEvent.objects.filter(product=self.product).count(), 1)

    def test_pixel_gif_tracker_records_page_and_product_views(self):
        res = self.client.get(
            '/api/analytics/pixel.gif',
            {
                'e': 'view_item',
                'eid': 'evt-pixel-001',
                'sid': 'sess-pix-1',
                'p': '/product/hermes-birkin-25-noir',
                's': 'hermes-birkin-25-noir',
                'us': 'google',
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res['Content-Type'], 'image/gif')
        self.assertIn('no-store', res['Cache-Control'])
        self.assertTrue(res.content.startswith(b'GIF89a'))
        self.assertEqual(AnalyticsEvent.objects.filter(source_channel='pixel').count(), 1)
        self.assertEqual(ProductViewEvent.objects.filter(product=self.product).count(), 1)

    def test_analytics_overview_includes_storefront_telemetry(self):
        self.client.post(
            '/api/analytics/track',
            {
                'eventName': 'page_view',
                'eventId': 'evt-pv-1',
                'sessionId': 'sess-ov-1',
                'pagePath': '/gallery',
                'utm': {'source': 'newsletter'},
            },
            format='json',
        )
        self.client.post(
            '/api/analytics/track',
            {
                'eventName': 'begin_inquiry',
                'eventId': 'evt-bi-1',
                'sessionId': 'sess-ov-1',
                'pagePath': '/product/hermes-birkin-25-noir',
                'slug': 'hermes-birkin-25-noir',
            },
            format='json',
        )
        self.client.force_authenticate(user=self.admin)
        res = self.client.get('/api/analytics/overview')
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['kpis']['pageViews30d'], 1)
        self.assertEqual(data['kpis']['uniqueSessions30d'], 1)
        self.assertEqual(data['kpis']['inquiryOpens30d'], 1)
        self.assertEqual(data['topPages'][0]['path'], '/gallery')
        self.assertEqual(data['topSources'][0]['source'], 'newsletter')

    def test_tracking_settings_rbac_and_private_webhook_redaction(self):
        # Editor cannot modify tracking settings
        self.client.force_authenticate(user=self.editor)
        res_ed = self.client.patch(
            '/api/site-settings',
            {'tracking': {'ga4MeasurementId': 'G-ABC1234567'}},
            format='json',
        )
        self.assertEqual(res_ed.status_code, 403)

        # Admin rejected for invalid GA4 ID or SSRF webhook URL
        self.client.force_authenticate(user=self.admin)
        res_bad_ga4 = self.client.patch(
            '/api/site-settings',
            {'tracking': {'ga4MeasurementId': 'invalid<script>'}},
            format='json',
        )
        self.assertEqual(res_bad_ga4.status_code, 400)

        res_ssrf = self.client.patch(
            '/api/site-settings',
            {'tracking': {'crmWebhookUrl': 'https://169.254.169.254/latest/meta-data/'}},
            format='json',
        )
        self.assertEqual(res_ssrf.status_code, 400)

        # Admin can save valid GA4 / GTM / Meta IDs
        res_ok = self.client.patch(
            '/api/site-settings',
            {
                'tracking': {
                    'firstPartyEnabled': True,
                    'pixelFallbackEnabled': True,
                    'ga4MeasurementId': 'G-ABC1234567',
                    'gtmContainerId': 'GTM-XYZ9876',
                    'metaPixelId': '123456789012345',
                    'crmWebhookSecret': 'super-secret-token',
                }
            },
            format='json',
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.json()['tracking']['crmWebhookSecret'], 'super-secret-token')

        # Public GET must redact private webhook secret/URL while exposing public IDs
        self.client.force_authenticate(user=None)
        pub = self.client.get('/api/site-settings').json()
        self.assertEqual(pub['tracking']['ga4MeasurementId'], 'G-ABC1234567')
        self.assertNotIn('crmWebhookSecret', pub['tracking'])
        self.assertNotIn('crmWebhookUrl', pub['tracking'])

    def test_ssrf_url_guard_blocks_internal_targets(self):
        self.assertFalse(is_safe_public_https_url('http://example.com/hook'))
        self.assertFalse(is_safe_public_https_url('https://127.0.0.1/hook'))
        self.assertFalse(is_safe_public_https_url('https://169.254.169.254/latest'))
        self.assertFalse(is_safe_public_https_url('https://localhost/hook'))
        self.assertFalse(is_safe_public_https_url('https://10.0.0.1/hook'))

    def test_media_upload_blocks_svg_xss_and_spoofed_images(self):
        self.client.force_authenticate(user=self.editor)

        bad_svg = SimpleUploadedFile(
            'evil.svg',
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            content_type='image/svg+xml',
        )
        res_svg = self.client.post('/api/media/upload', {'file': bad_svg}, format='multipart')
        self.assertEqual(res_svg.status_code, 400)

        spoof_png = SimpleUploadedFile(
            'fake.png',
            b'<html><body>not a png</body></html>',
            content_type='image/png',
        )
        res_fake = self.client.post('/api/media/upload', {'file': spoof_png}, format='multipart')
        self.assertEqual(res_fake.status_code, 400)

        # Valid PNG still succeeds
        buf = io.BytesIO()
        Image.new('RGB', (4, 4), color='navy').save(buf, format='PNG')
        valid_png = SimpleUploadedFile('valid.png', buf.getvalue(), content_type='image/png')
        res_ok = self.client.post('/api/media/upload', {'file': valid_png}, format='multipart')
        self.assertEqual(res_ok.status_code, 201)

        # Unsafe javascript: URL blocked on POST /api/media
        res_url = self.client.post(
            '/api/media',
            {'url': 'javascript:alert(1)', 'alt': 'Bad', 'kind': 'image'},
            format='json',
        )
        self.assertEqual(res_url.status_code, 400)

    def test_security_headers_present(self):
        res = self.client.get('/api/health')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Permissions-Policy', res)
        self.assertEqual(res['X-Permitted-Cross-Domain-Policies'], 'none')

        login_res = self.client.post(
            '/api/auth/login',
            {'email': 'sec-admin@pursetime.example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertIn('no-store', login_res['Cache-Control'])

    def test_auth_login_rate_limit_blocks_brute_force(self):
        cache.clear()
        statuses = []
        for _ in range(12):
            r = self.client.post(
                '/api/auth/login',
                {'email': 'sec-admin@pursetime.example.com', 'password': 'wrong-password'},
                format='json',
            )
            statuses.append(r.status_code)
        self.assertIn(429, statuses)
