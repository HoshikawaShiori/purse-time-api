import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts.models import User, UserRole
from apps.catalog.models import Product, ProductViewEvent
from apps.cms.models import (
    ElementPreset,
    ElementType,
    GlobalElement,
    Page,
    PageElement,
    PageRevision,
)
from apps.inquiries.models import Inquiry
from apps.media_library.models import MediaAsset
from apps.site_config.models import NavigationConfigRecord, SiteSettingsRecord


def _load_json(path: Path):
    with path.open('r', encoding='utf-8') as fh:
        return json.load(fh)


class Command(BaseCommand):
    help = 'Seed Purse TIME PostgreSQL database from purse-time-cms mock-api fixtures.'

    def add_arguments(self, parser):
        default_mock_dir = (
            Path(settings.BASE_DIR).parent / 'purse-time-cms' / 'public' / 'mock-api'
        )
        parser.add_argument(
            '--source',
            type=str,
            default=str(default_mock_dir),
            help='Path to purse-time-cms/public/mock-api directory.',
        )
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Clear existing showroom content before seeding.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        src = Path(options['source'])
        if not src.exists():
            self.stderr.write(self.style.ERROR(f'Mock API directory not found: {src}'))
            return

        if options['reset']:
            PageRevision.objects.all().delete()
            PageElement.objects.all().delete()
            Page.objects.all().delete()
            GlobalElement.objects.all().delete()
            ElementPreset.objects.all().delete()
            ElementType.objects.all().delete()
            ProductViewEvent.objects.all().delete()
            Inquiry.objects.all().delete()
            Product.objects.all().delete()
            MediaAsset.objects.all().delete()

        # 1. Default Admin / Editor / Viewer demo accounts
        demo_users = [
            ('admin@pursetime.example.com', 'admin1234', 'Showroom Admin', UserRole.ADMIN, True, True),
            ('editor@pursetime.example.com', 'editor1234', 'Showroom Editor', UserRole.EDITOR, False, False),
            ('viewer@pursetime.example.com', 'viewer1234', 'Showroom Viewer', UserRole.VIEWER, False, False),
        ]
        for email, password, name, role, is_staff, is_super in demo_users:
            if not User.objects.filter(email=email).exists():
                User.objects.create_user(
                    email=email,
                    password=password,
                    name=name,
                    role=role,
                    is_staff=is_staff,
                    is_superuser=is_super,
                )

        # 2. Products
        products_data = _load_json(src / 'products.json')
        for item in products_data:
            Product.objects.update_or_create(
                id=item['id'],
                defaults={
                    'slug': item['slug'],
                    'meta_title': item.get('metaTitle', ''),
                    'meta_description': item.get('metaDescription', ''),
                    'order': item.get('order', 0),
                    'featured': bool(item.get('featured', False)),
                    'maison_key': item.get('maisonKey', ''),
                    'maison': item.get('maison', ''),
                    'title': item.get('title', ''),
                    'full_name': item.get('fullName', ''),
                    'origin': item.get('origin', ''),
                    'year': int(item.get('year', 2024)),
                    'silhouette': item.get('silhouette', ''),
                    'hardware_type': item.get('hardwareType', ''),
                    'material': item.get('material', ''),
                    'hardware': item.get('hardware', ''),
                    'spec': item.get('spec', ''),
                    'condition': item.get('condition', ''),
                    'image': item.get('image', ''),
                    'alt': item.get('alt', ''),
                    'description': item.get('description', []),
                    'gallery': item.get('gallery', []),
                },
            )

        # Seed initial product view events so Analytics dashboard has realistic initial counts
        if ProductViewEvent.objects.count() == 0:
            now = timezone.now()
            seed_views = {'prod-1': 18, 'prod-2': 14, 'prod-6': 11, 'prod-4': 9, 'prod-3': 7}
            events = []
            for pid, count in seed_views.items():
                if Product.objects.filter(pk=pid).exists():
                    for i in range(count):
                        events.append(ProductViewEvent(product_id=pid))
            created_events = ProductViewEvent.objects.bulk_create(events)
            for idx, ev in enumerate(created_events):
                ev.viewed_at = now - timedelta(days=idx % 25)
            ProductViewEvent.objects.bulk_update(created_events, ['viewed_at'])

        # 3. Element Types
        for item in _load_json(src / 'elements.json'):
            ElementType.objects.update_or_create(
                id=item['id'],
                defaults={
                    'name': item['name'],
                    'slug': item['slug'],
                    'component_key': item['componentKey'],
                    'category': item.get('category', 'editorial'),
                    'description': item.get('description', ''),
                    'default_config': item.get('defaultConfig', {}),
                    'configuration_schema': item.get('configurationSchema', {}),
                    'is_active': bool(item.get('isActive', True)),
                    'version': int(item.get('version', 1)),
                },
            )

        # 4. Element Presets
        for item in _load_json(src / 'element-presets.json'):
            ElementPreset.objects.update_or_create(
                id=item['id'],
                defaults={
                    'element_type_id': item.get('elementTypeId', ''),
                    'component_key': item['componentKey'],
                    'name': item['name'],
                    'description': item.get('description', ''),
                    'content': item.get('content', {}),
                    'settings': item.get('settings', {}),
                },
            )

        # 5. Global Elements
        globals_path = src / 'admin' / 'global-elements.json'
        if globals_path.exists():
            # Reset default flags first to avoid unique constraint conflicts during update
            GlobalElement.objects.filter(is_default_for_slot=True).update(is_default_for_slot=False)
            for item in _load_json(globals_path):
                GlobalElement.objects.update_or_create(
                    id=item['id'],
                    defaults={
                        'name': item['name'],
                        'slot': item['slot'],
                        'component_key': item['componentKey'],
                        'content': item.get('content', {}),
                        'settings': item.get('settings', {}),
                        'is_default_for_slot': bool(item.get('isDefaultForSlot', False)),
                    },
                )

        # 6. Pages & Page Elements
        pages_dir = src / 'pages'
        for page_meta in _load_json(src / 'pages.json'):
            slug = page_meta['slug']
            file_stem = 'home' if slug == '/' else slug.strip('/')
            page_file = pages_dir / f'{file_stem}.json'
            resolved = _load_json(page_file) if page_file.exists() else {'page': page_meta, 'elements': []}
            p = resolved.get('page', page_meta)

            page_obj, _ = Page.objects.update_or_create(
                id=p['id'],
                defaults={
                    'name': p['name'],
                    'slug': p['slug'],
                    'title': p.get('title', ''),
                    'description': p.get('description', ''),
                    'page_variant': p.get('pageVariant', 'inner'),
                    'seo_metadata': p.get('seoMetadata', {}),
                    'overrides': p.get('overrides', {}),
                    'custom_scripts': p.get('customScripts', {'head': '', 'bodyEnd': '', 'enabled': False}),
                    'data_source': p.get('dataSource'),
                    'status': p.get('status', 'published'),
                    'published_at': parse_datetime(p['publishedAt']) if p.get('publishedAt') else None,
                },
            )

            page_obj.elements.all().delete()
            valid_global_ids = set(GlobalElement.objects.values_list('id', flat=True))
            for idx, el in enumerate(resolved.get('elements', []), start=1):
                glob_id = el.get('globalElementId')
                if glob_id not in valid_global_ids:
                    glob_id = None
                PageElement.objects.create(
                    id=el['id'],
                    page=page_obj,
                    element_type_id=el.get('elementTypeId', ''),
                    component_key=el['componentKey'],
                    global_element_id=glob_id,
                    position=el.get('position', idx),
                    is_enabled=bool(el.get('isEnabled', True)),
                    content=el.get('content', {}),
                    settings=el.get('settings', {}),
                )

        # 7. Site Settings & Navigation
        SiteSettingsRecord.objects.update_or_create(
            key='default',
            defaults={'data': _load_json(src / 'site-settings.json')},
        )
        NavigationConfigRecord.objects.update_or_create(
            key='default',
            defaults={'data': _load_json(src / 'navigation.json')},
        )

        # 8. Media Library
        media_path = src / 'media.json'
        if media_path.exists():
            for item in _load_json(media_path):
                MediaAsset.objects.update_or_create(
                    id=item['id'],
                    defaults={
                        'url': item['url'],
                        'alt': item.get('alt', ''),
                        'width': item.get('width'),
                        'height': item.get('height'),
                        'kind': item.get('kind', 'image'),
                        'storage_provider': item.get('storageProvider', 'external-url'),
                    },
                )

        # 9. Inquiries
        inquiries_path = src / 'admin' / 'inquiries.json'
        if inquiries_path.exists():
            for item in _load_json(inquiries_path):
                prod = Product.objects.filter(pk=item.get('pieceId')).first() if item.get('pieceId') else None
                Inquiry.objects.update_or_create(
                    id=item['id'],
                    defaults={
                        'reference_id': item['referenceId'],
                        'product': prod,
                        'piece_id': item.get('pieceId', ''),
                        'piece_slug': item.get('pieceSlug', ''),
                        'piece_name': item.get('pieceName', ''),
                        'name': item['name'],
                        'email': item['email'],
                        'message': item.get('message', ''),
                        'status': item.get('status', 'new'),
                        'notes': item.get('notes', ''),
                        'received_at': parse_datetime(item['receivedAt']) if item.get('receivedAt') else timezone.now(),
                    },
                )

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded Purse TIME showroom: '
                f'{Product.objects.count()} products, '
                f'{Page.objects.count()} pages, '
                f'{ElementType.objects.count()} element types, '
                f'{GlobalElement.objects.count()} global elements, '
                f'{Inquiry.objects.count()} inquiries, '
                f'{MediaAsset.objects.count()} media assets.'
            )
        )
