import io
import json
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.accounts.models import User, UserRole
from apps.catalog.models import Product
from apps.cms.models import GlobalElement, Page, PageStatus


class PurseTimeApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin_user = User.objects.create_user(
            email='admin@test.local',
            password='password123',
            name='Admin Tester',
            role=UserRole.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.editor_user = User.objects.create_user(
            email='editor@test.local',
            password='password123',
            name='Editor Tester',
            role=UserRole.EDITOR,
        )
        self.viewer_user = User.objects.create_user(
            email='viewer@test.local',
            password='password123',
            name='Viewer Tester',
            role=UserRole.VIEWER,
        )

        self.prod_kelly = Product.objects.create(
            id='prod-1',
            slug='hermes-kelly-25-red-calfskin',
            meta_title='Hermès Kelly 25 | Purse TIME',
            meta_description='Red calfskin Kelly 25.',
            order=1,
            featured=True,
            maison_key='hermes',
            maison='Hermès',
            title='Kelly 25',
            full_name='Hermès Kelly 25',
            origin='Paris, 2019',
            year=2019,
            silhouette='top-handle',
            hardware_type='palladium',
            material='Polished red calfskin',
            hardware='Palladium clasp',
            spec='Red calfskin, palladium',
            condition='Clean corners',
            image='/assets/images/kelly.jpg',
            alt='Hermès Kelly 25',
            description=['Structured top handle.'],
            gallery=[{'src': '/assets/images/kelly.jpg', 'thumb': '/assets/images/kelly.jpg', 'alt': 'Kelly'}],
        )
        self.prod_goya = Product.objects.create(
            id='prod-6',
            slug='loewe-goya-flap-teal-calfskin',
            meta_title='Loewe Goya Flap | Purse TIME',
            meta_description='Teal calfskin Goya Flap.',
            order=2,
            featured=False,
            maison_key='loewe',
            maison='Loewe',
            title='Goya Flap',
            full_name='Loewe Goya Flap',
            origin='Madrid, 2024',
            year=2024,
            silhouette='flap',
            hardware_type='gold',
            material='Teal pebbled calfskin',
            hardware='Gold clasp',
            spec='Teal calfskin, gold clasp',
            condition='Clean grain',
            image='/assets/images/goya.jpg',
            alt='Loewe Goya Flap',
            description=['Minimal flap bag.'],
            gallery=[],
        )

    def _auth_as(self, email: str, password: str = 'password123') -> dict:
        res = self.client.post(
            '/api/auth/login',
            {'email': email, 'password': password},
            format='json',
        )
        self.assertEqual(res.status_code, 200)
        token = res.json()['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return res.json()

    def test_health_endpoint(self):
        res = self.client.get('/api/health')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {'status': 'ok', 'service': 'purse-time-api'})

    def test_jwt_auth_and_me(self):
        login_data = self._auth_as('admin@test.local')
        self.assertEqual(login_data['user']['role'], 'admin')
        me = self.client.get('/api/auth/me')
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()['email'], 'admin@test.local')

        refreshed = self.client.post(
            '/api/auth/refresh',
            {'refresh': login_data['refresh']},
            format='json',
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn('access', refreshed.json())

    def test_rbac_viewer_cannot_write_and_editor_cannot_edit_custom_scripts(self):
        page = Page.objects.create(
            id='page-about',
            name='About Us',
            slug='/about',
            title='About Us — Purse TIME',
            status=PageStatus.PUBLISHED,
            custom_scripts={'head': '', 'bodyEnd': '', 'enabled': False},
        )

        # Viewer gets 403 on product creation
        self._auth_as('viewer@test.local')
        res = self.client.post(
            '/api/products',
            {'slug': 'viewer-bag', 'maisonKey': 'chanel', 'maison': 'Chanel', 'title': 'Mini'},
            format='json',
        )
        self.assertEqual(res.status_code, 403)

        # Editor can update page title, but gets 403 when changing customScripts
        self._auth_as('editor@test.local')
        ok_res = self.client.patch(
            f'/api/pages/{page.id}',
            {'title': 'About Purse TIME'},
            format='json',
        )
        self.assertEqual(ok_res.status_code, 200)

        denied_js = self.client.patch(
            f'/api/pages/{page.id}',
            {'customScripts': {'head': '<script>1</script>', 'bodyEnd': '', 'enabled': True}},
            format='json',
        )
        self.assertEqual(denied_js.status_code, 403)

        # Admin CAN update customScripts
        self._auth_as('admin@test.local')
        admin_js = self.client.patch(
            f'/api/pages/{page.id}',
            {'customScripts': {'head': '<script>1</script>', 'bodyEnd': '', 'enabled': True}},
            format='json',
        )
        self.assertEqual(admin_js.status_code, 200)
        self.assertTrue(admin_js.json()['customScripts']['enabled'])

    def test_products_filter_sort_slug_and_duplicate_guard(self):
        res = self.client.get('/api/products?maison=loewe')
        self.assertEqual(res.status_code, 200)
        items = res.json()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['slug'], 'loewe-goya-flap-teal-calfskin')

        by_slug = self.client.get('/api/products/slug/hermes-kelly-25-red-calfskin')
        self.assertEqual(by_slug.status_code, 200)
        self.assertEqual(by_slug.json()['fullName'], 'Hermès Kelly 25')

        self._auth_as('editor@test.local')
        dup = self.client.post(
            '/api/products',
            {
                'slug': 'hermes-kelly-25-red-calfskin',
                'maisonKey': 'hermes',
                'maison': 'Hermès',
                'title': 'Duplicate Kelly',
            },
            format='json',
        )
        self.assertEqual(dup.status_code, 400)

    def test_dynamic_slug_page_publish_revisions_and_resolution(self):
        self._auth_as('editor@test.local')
        created = self.client.post(
            '/api/pages',
            {
                'name': 'Test Dynamic Bag',
                'slug': '/testpage/:slug',
                'title': 'Test Bag',
                'description': 'Dynamic bag page.',
                'pageVariant': 'inner',
                'dataSource': {
                    'enabled': True,
                    'entity': 'product',
                    'paramName': 'slug',
                    'previewSlug': 'hermes-kelly-25-red-calfskin',
                },
            },
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        page_id = created.json()['page']['id']

        put_els = self.client.put(
            f'/api/pages/{page_id}/elements',
            [
                {
                    'id': 'inst-spot-1',
                    'elementTypeId': 'el-type-spotlight-piece',
                    'componentKey': 'spotlight_piece',
                    'position': 1,
                    'isEnabled': True,
                    'content': {'heading': 'Featured piece'},
                    'settings': {
                        'singleProductSource': {
                            'entity': 'product',
                            'lookupMode': 'query_or_route',
                        }
                    },
                }
            ],
            format='json',
        )
        self.assertEqual(put_els.status_code, 200)
        self.assertEqual(len(put_els.json()), 1)

        pub = self.client.post(f'/api/pages/{page_id}/publish', {}, format='json')
        self.assertEqual(pub.status_code, 200)
        self.assertEqual(pub.json()['page']['status'], 'published')

        revs = self.client.get(f'/api/pages/{page_id}/revisions')
        self.assertEqual(revs.status_code, 200)
        self.assertEqual(len(revs.json()), 1)
        self.assertEqual(revs.json()[0]['revisionNumber'], 1)

        # Public visitor resolves dynamic :slug path
        self.client.credentials()
        resolved = self.client.get('/api/pages/testpage/loewe-goya-flap-teal-calfskin?status=published')
        self.assertEqual(resolved.status_code, 200)
        body = resolved.json()
        self.assertEqual(body['page']['slug'], '/testpage/:slug')
        self.assertEqual(body['matchedSlugValue'], 'loewe-goya-flap-teal-calfskin')
        self.assertEqual(body['matchedParams'], {'slug': 'loewe-goya-flap-teal-calfskin'})

    def test_global_element_set_default_atomic_swap(self):
        g1 = GlobalElement.objects.create(
            id='glob-header-1',
            name='Default Header',
            slot='header',
            component_key='site_header',
            is_default_for_slot=True,
        )
        g2 = GlobalElement.objects.create(
            id='glob-header-2',
            name='Minimal Header',
            slot='header',
            component_key='site_header',
            is_default_for_slot=False,
        )
        self._auth_as('editor@test.local')
        res = self.client.post(
            f'/api/global-elements/{g2.id}/set-default',
            {'slot': 'header'},
            format='json',
        )
        self.assertEqual(res.status_code, 200)
        g1.refresh_from_db()
        g2.refresh_from_db()
        self.assertFalse(g1.is_default_for_slot)
        self.assertTrue(g2.is_default_for_slot)

    def test_public_inquiry_and_admin_inbox_update(self):
        res = self.client.post(
            '/api/inquiries',
            {
                'pieceId': 'prod-1',
                'pieceSlug': 'hermes-kelly-25-red-calfskin',
                'pieceName': 'Hermès Kelly 25',
                'name': 'Jane Collector',
                'email': 'jane@example.com',
                'message': 'Is the box included?',
            },
            format='json',
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['status'], 'sent')
        self.assertTrue(res.json()['referenceId'].startswith('INQ-'))

        self._auth_as('editor@test.local')
        inbox = self.client.get('/api/inquiries')
        self.assertEqual(inbox.status_code, 200)
        inq_id = inbox.json()[0]['id']

        updated = self.client.patch(
            f'/api/inquiries/{inq_id}',
            {'status': 'replied', 'notes': 'Sent box photos.'},
            format='json',
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['status'], 'replied')

    @override_settings(
        STORAGE_BACKEND='local',
        STORAGES={
            'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
            'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
        },
    )
    def test_media_upload_image_and_reject_invalid_extension(self):
        self._auth_as('editor@test.local')
        buf = io.BytesIO()
        Image.new('RGB', (64, 48), color=(18, 42, 85)).save(buf, format='PNG')
        buf.seek(0)
        upload = SimpleUploadedFile('test-bag.png', buf.read(), content_type='image/png')

        res = self.client.post(
            '/api/media/upload',
            {'file': upload, 'alt': 'Test navy bag', 'kind': 'image'},
            format='multipart',
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['width'], 64)
        self.assertEqual(data['height'], 48)
        self.assertEqual(data['kind'], 'image')
        self.assertEqual(data['storageProvider'], 'local-mock')

        # Cleanup uploaded file via DELETE
        del_res = self.client.delete(f"/api/media/{data['id']}")
        self.assertEqual(del_res.status_code, 204)

        # Reject executable file
        bad = SimpleUploadedFile('evil.exe', b'MZ...', content_type='application/octet-stream')
        bad_res = self.client.post('/api/media/upload', {'file': bad}, format='multipart')
        self.assertEqual(bad_res.status_code, 400)

    @override_settings(
        STORAGE_BACKEND='local',
        STORAGES={
            'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
            'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
        },
    )
    def test_media_presign_local_and_s3_plus_complete_and_check_storage(self):
        self._auth_as('editor@test.local')

        # Local mode gracefully falls back to direct multipart endpoint
        local_presign = self.client.post(
            '/api/media/presign',
            {
                'fileName': 'campaign-film.mp4',
                'contentType': 'video/mp4',
                'sizeBytes': 5 * 1024 * 1024,
            },
            format='json',
        )
        self.assertEqual(local_presign.status_code, 200)
        self.assertEqual(local_presign.json()['mode'], 'direct')
        self.assertEqual(local_presign.json()['uploadUrl'], '/api/media/upload')

        # Oversized font (>10 MB) is rejected before signing
        oversized = self.client.post(
            '/api/media/presign',
            {
                'fileName': 'brand.woff2',
                'sizeBytes': 12 * 1024 * 1024,
                'kind': 'font',
            },
            format='json',
        )
        self.assertEqual(oversized.status_code, 400)

        # S3 mode issues a presigned PUT URL with exact Content-Type & Cache-Control headers
        fake_client = MagicMock()
        fake_client.generate_presigned_url.return_value = (
            'https://purse-time-media.s3.us-east-1.amazonaws.com/uploads/fonts/brand.woff2?X-Amz-Signature=abc'
        )
        s3_storages = {
            'default': {
                'BACKEND': 'storages.backends.s3.S3Storage',
                'OPTIONS': {
                    'bucket_name': 'purse-time-media',
                    'region_name': 'us-east-1',
                    'custom_domain': 'media.pursetime.example.com',
                    'location': '',
                    'signature_version': 's3v4',
                    'object_parameters': {
                        'CacheControl': 'public, max-age=31536000, immutable',
                    },
                },
            },
            'staticfiles': {
                'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
            },
        }
        with (
            override_settings(STORAGE_BACKEND='s3', STORAGES=s3_storages),
            patch('apps.media_library.storage.create_s3_client', return_value=fake_client),
            patch(
                'apps.media_library.storage.build_public_media_url',
                side_effect=lambda key, request=None: f'https://media.pursetime.example.com/{key}',
            ),
        ):
            s3_presign = self.client.post(
                '/api/media/presign',
                {
                    'fileName': 'brand-serif.woff2',
                    'sizeBytes': 85_000,
                    'kind': 'font',
                },
                format='json',
            )
            self.assertEqual(s3_presign.status_code, 200)
            body = s3_presign.json()
            self.assertEqual(body['mode'], 'presigned')
            self.assertEqual(body['method'], 'PUT')
            self.assertEqual(body['headers']['Content-Type'], 'font/woff2')
            self.assertEqual(body['headers']['Cache-Control'], 'public, max-age=31536000, immutable')
            self.assertTrue(body['cdnKey'].startswith('uploads/fonts/brand-serif-'))
            self.assertTrue(body['publicUrl'].startswith('https://media.pursetime.example.com/uploads/fonts/'))

        # Complete flow verifies object exists and blocks invalid paths
        bad_complete = self.client.post(
            '/api/media/complete',
            {'cdnKey': '../secrets.txt', 'fileName': 'secrets.txt'},
            format='json',
        )
        self.assertEqual(bad_complete.status_code, 400)

        saved_key = default_storage.save('uploads/videos/sample-clip.mp4', ContentFile(b'fake-mp4-bytes'))
        try:
            complete = self.client.post(
                '/api/media/complete',
                {
                    'cdnKey': saved_key,
                    'fileName': 'sample-clip.mp4',
                    'alt': 'Showroom campaign clip',
                },
                format='json',
            )
            self.assertEqual(complete.status_code, 201)
            asset_data = complete.json()
            self.assertEqual(asset_data['kind'], 'video')
            self.assertEqual(asset_data['mimeType'], 'video/mp4')
            self.assertEqual(asset_data['cdnKey'], saved_key)
            self.client.delete(f"/api/media/{asset_data['id']}")
        finally:
            if default_storage.exists(saved_key):
                default_storage.delete(saved_key)

        # Management command probe runs cleanly
        out = io.StringIO()
        call_command('check_storage', stdout=out)
        self.assertIn('Write OK:', out.getvalue())
        self.assertIn('Cleanup OK:', out.getvalue())

    def test_strawberry_graphql_products_and_single_product(self):
        query = """
        query GetGalleryBags($minYear: Int, $sort: String) {
          products(minYear: $minYear, sort: $sort) {
            id
            slug
            fullName
            year
          }
        }
        """
        res = self.client.post(
            '/graphql',
            data=json.dumps({'operationName': 'GetGalleryBags', 'query': query, 'variables': {'minYear': 2024, 'sort': 'year-desc'}}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertNotIn('errors', payload)
        products = payload['data']['products']
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]['slug'], 'loewe-goya-flap-teal-calfskin')

        single_query = """
        query GetProductBySlug($slug: String!) {
          product(slug: $slug) {
            id
            slug
            fullName
            maison
          }
        }
        """
        single_res = self.client.post(
            '/graphql',
            data=json.dumps({'operationName': 'GetProductBySlug', 'query': single_query, 'variables': {'slug': 'hermes-kelly-25-red-calfskin'}}),
            content_type='application/json',
        )
        self.assertEqual(single_res.status_code, 200)
        self.assertEqual(single_res.json()['data']['product']['fullName'], 'Hermès Kelly 25')

    def test_analytics_track_and_overview(self):
        track = self.client.post(
            '/api/analytics/track',
            {'slug': 'hermes-kelly-25-red-calfskin'},
            format='json',
        )
        self.assertEqual(track.status_code, 201)

        self._auth_as('viewer@test.local')
        overview = self.client.get('/api/analytics/overview')
        self.assertEqual(overview.status_code, 200)
        kpis = overview.json()['kpis']
        self.assertEqual(kpis['totalProducts'], 2)
        self.assertEqual(kpis['dossierViews30d'], 1)
