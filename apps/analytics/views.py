import base64
from datetime import timedelta
from urllib.parse import urlparse

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsViewerOrAbove
from apps.analytics.crm import dispatch_crm_event_async
from apps.analytics.models import AnalyticsEvent
from apps.catalog.models import Product, ProductViewEvent
from apps.cms.models import Page, PageStatus
from apps.inquiries.models import Inquiry

# 43-byte transparent 1x1 GIF for first-party tracking pixel responses
TRANSPARENT_1X1_GIF = base64.b64decode(
    'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
)

ALLOWED_EVENT_NAMES = {
    'page_view',
    'view_item',
    'view_item_list',
    'select_item',
    'begin_inquiry',
    'generate_lead',
    'search',
    'filter_catalog',
    'outbound_click',
    'custom_event',
}


class TrackEventThrottle(AnonRateThrottle):
    scope = 'track'


def _delta_pct(current: int, previous: int) -> int:
    if previous <= 0:
        return 100 if current > 0 else 0
    return round(((current - previous) / previous) * 100)


def _clean_str(val, max_len: int) -> str:
    if val is None:
        return ''
    return str(val).replace('\r', ' ').replace('\n', ' ').strip()[:max_len]


def _clean_properties(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    cleaned = {}
    for idx, (k, v) in enumerate(raw.items()):
        if idx >= 20:
            break
        key = _clean_str(k, 64)
        if not key:
            continue
        if isinstance(v, (bool, int, float)):
            cleaned[key] = v
        elif isinstance(v, str):
            cleaned[key] = _clean_str(v, 255)
    return cleaned


def _extract_referrer_host(ref: str) -> str:
    clean = (ref or '').strip()
    if not clean:
        return 'Direct'
    try:
        parsed = urlparse(clean)
        return (parsed.hostname or 'Direct').lower()
    except Exception:
        return 'Direct'


def _record_storefront_event(
    *,
    event_name: str,
    event_id: str = '',
    session_id: str = '',
    page_path: str = '',
    page_title: str = '',
    referrer: str = '',
    utm_source: str = '',
    utm_medium: str = '',
    utm_campaign: str = '',
    product_id: str = '',
    slug: str = '',
    maison_key: str = '',
    source_channel: str = 'event',
    properties: dict | None = None,
) -> tuple[AnalyticsEvent | None, Product | None]:
    clean_event = _clean_str(event_name, 64).lower()
    if clean_event not in ALLOWED_EVENT_NAMES:
        clean_event = 'custom_event'

    clean_eid = _clean_str(event_id, 80)
    if clean_eid and AnalyticsEvent.objects.filter(event_id=clean_eid).exists():
        existing = AnalyticsEvent.objects.filter(event_id=clean_eid).first()
        return existing, existing.product if existing else None

    product = None
    clean_pid = _clean_str(product_id, 100)
    clean_slug = _clean_str(slug, 160).lower().strip('/')
    if clean_pid:
        product = Product.objects.filter(pk=clean_pid).first()
    if product is None and clean_slug:
        product = (
            Product.objects.filter(slug__iexact=clean_slug).first()
            or Product.objects.filter(pk=clean_slug).first()
        )

    clean_maison = _clean_str(maison_key, 80).lower()
    if not clean_maison and product is not None:
        clean_maison = product.maison_key

    clean_path = _clean_str(page_path, 300)
    if clean_path and not clean_path.startswith('/'):
        clean_path = '/' + clean_path

    event = AnalyticsEvent.objects.create(
        event_name=clean_event,
        event_id=clean_eid,
        session_id=_clean_str(session_id, 80),
        page_path=clean_path,
        page_title=_clean_str(page_title, 255),
        referrer=_clean_str(referrer, 500),
        utm_source=_clean_str(utm_source, 120).lower(),
        utm_medium=_clean_str(utm_medium, 120).lower(),
        utm_campaign=_clean_str(utm_campaign, 120),
        product=product,
        maison_key=clean_maison,
        source_channel=_clean_str(source_channel, 32) or 'event',
        properties=_clean_properties(properties),
    )

    if clean_event == 'view_item' and product is not None:
        ProductViewEvent.objects.create(product=product)

    dispatch_crm_event_async(
        clean_event,
        {
            'event': clean_event,
            'eventId': event.event_id or str(event.id),
            'timestamp': event.created_at.isoformat(),
            'sessionId': event.session_id,
            'pagePath': event.page_path,
            'pageTitle': event.page_title,
            'utm': {
                'source': event.utm_source,
                'medium': event.utm_medium,
                'campaign': event.utm_campaign,
            },
            'item': (
                {
                    'id': product.id,
                    'slug': product.slug,
                    'name': product.full_name,
                    'brand': product.maison,
                    'category': product.silhouette,
                }
                if product is not None
                else None
            ),
            'properties': event.properties,
        },
    )

    return event, product


class AnalyticsOverviewView(APIView):
    permission_classes = [IsViewerOrAbove]

    def get(self, request):
        now = timezone.now()
        d30 = now - timedelta(days=30)
        d60 = now - timedelta(days=60)

        total_products = Product.objects.count()
        featured_products = Product.objects.filter(featured=True).count()
        published_pages = Page.objects.filter(status=PageStatus.PUBLISHED).count()

        inquiries_30d = Inquiry.objects.filter(received_at__gte=d30).count()
        inquiries_prev_30d = Inquiry.objects.filter(
            received_at__gte=d60, received_at__lt=d30
        ).count()

        views_30d = ProductViewEvent.objects.filter(viewed_at__gte=d30).count()
        views_prev_30d = ProductViewEvent.objects.filter(
            viewed_at__gte=d60, viewed_at__lt=d30
        ).count()

        events_30d_qs = AnalyticsEvent.objects.filter(created_at__gte=d30)
        events_prev_30d_qs = AnalyticsEvent.objects.filter(
            created_at__gte=d60, created_at__lt=d30
        )

        page_views_30d = events_30d_qs.filter(event_name='page_view').count()
        page_views_prev_30d = events_prev_30d_qs.filter(event_name='page_view').count()
        unique_sessions_30d = (
            events_30d_qs.exclude(session_id='').values('session_id').distinct().count()
        )
        inquiry_opens_30d = events_30d_qs.filter(event_name='begin_inquiry').count()
        conversion_denom = max(views_30d, page_views_30d, 1)
        conversion_rate_pct = (
            round((inquiries_30d / conversion_denom) * 100, 1) if inquiries_30d > 0 else 0.0
        )

        event_counts_30d = {
            row['event_name']: row['total']
            for row in events_30d_qs.values('event_name').annotate(total=Count('id'))
        }

        top_pages = [
            {'path': row['page_path'], 'views': row['views']}
            for row in events_30d_qs.filter(event_name='page_view')
            .exclude(page_path='')
            .values('page_path')
            .annotate(views=Count('id'))
            .order_by('-views', 'page_path')[:5]
        ]

        source_counts: dict[str, int] = {}
        for row in (
            events_30d_qs.filter(event_name='page_view')
            .values('utm_source', 'referrer')
            .annotate(total=Count('id'))
        ):
            src = row['utm_source'] or _extract_referrer_host(row['referrer'])
            source_counts[src] = source_counts.get(src, 0) + row['total']
        top_sources = [
            {'source': src, 'visits': count}
            for src, count in sorted(source_counts.items(), key=lambda x: (-x[1], x[0]))[:5]
        ]

        # Weekly inquiry buckets (Wk 1 = oldest, Wk 4 = most recent 7 days)
        inquiries_by_week = []
        for idx in range(4):
            end = now - timedelta(days=(3 - idx) * 7)
            start = end - timedelta(days=7)
            cnt = Inquiry.objects.filter(received_at__gte=start, received_at__lt=end).count()
            inquiries_by_week.append({'label': f'Wk {idx + 1}', 'count': cnt})

        # Demand by brand (maison)
        brand_map: dict[str, dict] = {}
        products_annotated = Product.objects.annotate(
            views_30=Count('view_events', filter=Q(view_events__viewed_at__gte=d30), distinct=True),
            inqs_30=Count('inquiries', filter=Q(inquiries__received_at__gte=d30), distinct=True),
        )
        for p in products_annotated:
            entry = brand_map.setdefault(
                p.maison_key,
                {'maison': p.maison, 'key': p.maison_key, 'inquiries': 0, 'views': 0},
            )
            entry['inquiries'] += p.inqs_30
            entry['views'] += p.views_30

        demand_by_maison = sorted(
            brand_map.values(),
            key=lambda x: (-x['inquiries'], -x['views'], x['maison']),
        )

        top_products = [
            {
                'id': p.id,
                'slug': p.slug,
                'full_name': p.full_name,
                'maison': p.maison,
                'views': p.views_30,
                'inquiries': p.inqs_30,
            }
            for p in sorted(
                products_annotated,
                key=lambda x: (-x.views_30, -x.inqs_30, x.order),
            )[:5]
        ]

        return Response(
            {
                'range_label': 'Last 30 days',
                'kpis': {
                    'total_products': total_products,
                    'featured_products': featured_products,
                    'inquiries_30d': inquiries_30d,
                    'inquiries_delta_pct': _delta_pct(inquiries_30d, inquiries_prev_30d),
                    'published_pages': published_pages,
                    'dossier_views_30d': views_30d,
                    'views_delta_pct': _delta_pct(views_30d, views_prev_30d),
                    'page_views_30d': page_views_30d,
                    'page_views_delta_pct': _delta_pct(page_views_30d, page_views_prev_30d),
                    'unique_sessions_30d': unique_sessions_30d,
                    'inquiry_opens_30d': inquiry_opens_30d,
                    'conversion_rate_pct': conversion_rate_pct,
                },
                'inquiries_by_week': inquiries_by_week,
                'demand_by_maison': demand_by_maison,
                'top_products': top_products,
                'event_counts_30d': event_counts_30d,
                'top_pages': top_pages,
                'top_sources': top_sources,
            }
        )


class TrackProductView(APIView):
    """First-party event collector (supports GA4 event envelopes and legacy product view payloads)."""

    permission_classes = [AllowAny]
    throttle_classes = [TrackEventThrottle]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        raw_event_name = (
            data.get('event_name')
            or data.get('event')
            or ''
        )
        product_id = _clean_str(data.get('product_id'), 100)
        slug = _clean_str(data.get('slug'), 160).lower()

        # Legacy payload without event_name defaults to view_item and preserves 404 on unknown product
        if not raw_event_name:
            product = None
            if product_id:
                product = Product.objects.filter(pk=product_id).first()
            elif slug:
                product = Product.objects.filter(slug__iexact=slug).first()
            if product is None:
                return Response({'detail': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
            event, _ = _record_storefront_event(
                event_name='view_item',
                product_id=product.id,
                slug=product.slug,
                maison_key=product.maison_key,
                page_path=f'/product/{product.slug}',
                source_channel='event',
            )
            return Response(
                {'status': 'recorded', 'event_id': str(event.id) if event else ''},
                status=status.HTTP_201_CREATED,
            )

        utm = data.get('utm') if isinstance(data.get('utm'), dict) else {}
        event, _ = _record_storefront_event(
            event_name=str(raw_event_name),
            event_id=_clean_str(data.get('event_id'), 80),
            session_id=_clean_str(data.get('session_id'), 80),
            page_path=_clean_str(data.get('page_path'), 300),
            page_title=_clean_str(data.get('page_title'), 255),
            referrer=_clean_str(data.get('referrer'), 500),
            utm_source=_clean_str(utm.get('source') or data.get('utm_source'), 120),
            utm_medium=_clean_str(utm.get('medium') or data.get('utm_medium'), 120),
            utm_campaign=_clean_str(utm.get('campaign') or data.get('utm_campaign'), 120),
            product_id=product_id,
            slug=slug,
            maison_key=_clean_str(data.get('maison_key'), 80),
            source_channel=_clean_str(data.get('source_channel') or 'event', 32),
            properties=data.get('properties'),
        )
        return Response(
            {
                'status': 'recorded',
                'event_name': event.event_name if event else str(raw_event_name),
                'event_id': event.event_id or (str(event.id) if event else ''),
            },
            status=status.HTTP_201_CREATED,
        )


class PixelTrackerView(APIView):
    """First-party 1x1 transparent GIF pixel tracker (/api/analytics/pixel.gif)."""

    permission_classes = [AllowAny]
    throttle_classes = [TrackEventThrottle]

    def get(self, request):
        qp = request.query_params
        event_name = qp.get('e') or qp.get('event') or 'page_view'
        _record_storefront_event(
            event_name=event_name,
            event_id=qp.get('eid') or qp.get('event_id') or '',
            session_id=qp.get('sid') or qp.get('session_id') or '',
            page_path=qp.get('p') or qp.get('path') or '',
            page_title=qp.get('t') or qp.get('title') or '',
            referrer=qp.get('ref') or request.META.get('HTTP_REFERER', ''),
            utm_source=qp.get('us') or qp.get('utm_source') or '',
            utm_medium=qp.get('um') or qp.get('utm_medium') or '',
            utm_campaign=qp.get('uc') or qp.get('utm_campaign') or '',
            product_id=qp.get('pid') or qp.get('product_id') or '',
            slug=qp.get('s') or qp.get('slug') or '',
            maison_key=qp.get('m') or qp.get('maison') or '',
            source_channel='pixel',
        )
        resp = HttpResponse(TRANSPARENT_1X1_GIF, content_type='image/gif')
        resp['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
        resp['Pragma'] = 'no-cache'
        resp['Expires'] = '0'
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp
