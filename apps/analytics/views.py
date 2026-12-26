from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsViewerOrAbove
from apps.catalog.models import Product, ProductViewEvent
from apps.cms.models import Page, PageStatus
from apps.inquiries.models import Inquiry


class TrackEventThrottle(AnonRateThrottle):
    scope = 'track'


def _delta_pct(current: int, previous: int) -> int:
    if previous <= 0:
        return 100 if current > 0 else 0
    return round(((current - previous) / previous) * 100)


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
                },
                'inquiries_by_week': inquiries_by_week,
                'demand_by_maison': demand_by_maison,
                'top_products': top_products,
            }
        )


class TrackProductView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TrackEventThrottle]

    def post(self, request):
        product_id = (request.data.get('product_id') or '').strip()
        slug = (request.data.get('slug') or '').strip().lower()
        product = None
        if product_id:
            product = Product.objects.filter(pk=product_id).first()
        elif slug:
            product = Product.objects.filter(slug__iexact=slug).first()
        if product is None:
            return Response({'detail': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)
        ProductViewEvent.objects.create(product=product)
        return Response({'status': 'recorded'}, status=status.HTTP_201_CREATED)
