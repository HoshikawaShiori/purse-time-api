from typing import Optional

from django.conf import settings
import strawberry
from strawberry.extensions import (
    DisableIntrospection,
    MaxAliasesLimiter,
    MaxTokensLimiter,
    QueryDepthLimiter,
)
from strawberry.scalars import JSON

from apps.catalog.models import Product
from apps.catalog.queries import filter_and_sort_products
from apps.cms.models import GlobalElement, PageStatus
from apps.cms.views import _resolve_page_by_identifier
from apps.site_config.models import SiteSettingsRecord
from apps.site_config.views import DEFAULT_SITE_SETTINGS, sanitize_public_site_settings


@strawberry.type
class ProductPhotoType:
    src: str
    thumb: str
    alt: str
    pos: Optional[str] = None


@strawberry.type
class ProductType:
    id: str
    slug: str
    meta_title: str
    meta_description: str
    order: int
    featured: bool
    maison_key: str
    maison: str
    title: str
    full_name: str
    origin: str
    year: int
    silhouette: str
    hardware_type: str
    material: str
    hardware: str
    spec: str
    condition: str
    image: str
    alt: str
    description: list[str]
    gallery: list[ProductPhotoType]


@strawberry.type
class GlobalElementType:
    id: str
    name: str
    slot: str
    component_key: str
    content: JSON
    settings: JSON
    is_default_for_slot: bool


@strawberry.type
class PageElementType:
    id: str
    page_id: str
    element_type_id: str
    component_key: str
    global_element_id: Optional[str]
    position: int
    is_enabled: bool
    content: JSON
    settings: JSON


@strawberry.type
class PageType:
    id: str
    name: str
    slug: str
    title: str
    description: str
    page_variant: str
    seo_metadata: JSON
    overrides: JSON
    data_source: Optional[JSON]
    status: str


@strawberry.type
class ResolvedPageType:
    page: PageType
    elements: list[PageElementType]
    matched_params: Optional[JSON] = None
    matched_slug_value: Optional[str] = None


def _to_product_type(p: Product) -> ProductType:
    gallery_items = []
    for ph in (p.gallery or []):
        if isinstance(ph, dict):
            gallery_items.append(
                ProductPhotoType(
                    src=str(ph.get('src', '')),
                    thumb=str(ph.get('thumb', ph.get('src', ''))),
                    alt=str(ph.get('alt', p.full_name)),
                    pos=ph.get('pos'),
                )
            )
    desc_list = [str(d) for d in (p.description or [])] if isinstance(p.description, list) else []
    return ProductType(
        id=p.id,
        slug=p.slug,
        meta_title=p.meta_title,
        meta_description=p.meta_description,
        order=p.order,
        featured=p.featured,
        maison_key=p.maison_key,
        maison=p.maison,
        title=p.title,
        full_name=p.full_name,
        origin=p.origin,
        year=p.year,
        silhouette=p.silhouette,
        hardware_type=p.hardware_type,
        material=p.material,
        hardware=p.hardware,
        spec=p.spec,
        condition=p.condition,
        image=p.image,
        alt=p.alt,
        description=desc_list,
        gallery=gallery_items,
    )


@strawberry.type
class Query:
    @strawberry.field
    def products(
        self,
        maison: Optional[str] = None,
        brand: Optional[str] = None,
        silhouette: Optional[str] = None,
        hardware: Optional[str] = None,
        search: Optional[str] = None,
        featured_only: Optional[bool] = None,
        ids: Optional[list[strawberry.ID]] = None,
        sort: Optional[str] = None,
        page: Optional[int] = None,
        page_size: Optional[int] = None,
        limit: Optional[int] = None,
        min_year: Optional[int] = None,
        max_year: Optional[int] = None,
        year: Optional[int] = None,
        material: Optional[str] = None,
        origin: Optional[str] = None,
        exclude_slug: Optional[str] = None,
    ) -> list[ProductType]:
        params = {
            'maison': maison,
            'brand': brand,
            'silhouette': silhouette,
            'hardware': hardware,
            'search': search,
            'featured_only': featured_only,
            'ids': [str(i) for i in ids] if ids else None,
            'sort': sort,
            'page': page,
            'page_size': page_size,
            'limit': limit,
            'min_year': min_year,
            'max_year': max_year,
            'year': year,
            'material': material,
            'origin': origin,
            'exclude_slug': exclude_slug,
        }
        items = filter_and_sort_products(Product.objects.all(), params)
        return [_to_product_type(p) for p in items]

    @strawberry.field
    def product(self, slug: str) -> Optional[ProductType]:
        clean = (slug or '').strip().lower().strip('/')
        if not clean:
            return None
        p = (
            Product.objects.filter(slug__iexact=clean).first()
            or Product.objects.filter(id__iexact=clean).first()
        )
        return _to_product_type(p) if p else None

    @strawberry.field
    def page(self, slug: str) -> Optional[ResolvedPageType]:
        matched_page, matched_params, matched_slug_val = _resolve_page_by_identifier(
            slug,
            published_only=True,
        )
        if matched_page is None:
            return None
        elements = [
            PageElementType(
                id=el.id,
                page_id=matched_page.id,
                element_type_id=el.element_type_id,
                component_key=el.component_key,
                global_element_id=el.global_element_id,
                position=el.position,
                is_enabled=el.is_enabled,
                content=el.content,
                settings=el.settings,
            )
            for el in matched_page.elements.order_by('position', 'id')
        ]
        return ResolvedPageType(
            page=PageType(
                id=matched_page.id,
                name=matched_page.name,
                slug=matched_page.slug,
                title=matched_page.title,
                description=matched_page.description,
                page_variant=matched_page.page_variant,
                seo_metadata=matched_page.seo_metadata,
                overrides=matched_page.overrides,
                data_source=matched_page.data_source,
                status=matched_page.status,
            ),
            elements=elements,
            matched_params=matched_params,
            matched_slug_value=matched_slug_val,
        )

    @strawberry.field
    def global_elements(self, slot: Optional[str] = None) -> list[GlobalElementType]:
        qs = GlobalElement.objects.all()
        if slot:
            qs = qs.filter(slot=slot)
        return [
            GlobalElementType(
                id=g.id,
                name=g.name,
                slot=g.slot,
                component_key=g.component_key,
                content=g.content,
                settings=g.settings,
                is_default_for_slot=g.is_default_for_slot,
            )
            for g in qs
        ]

    @strawberry.field
    def site_settings(self) -> JSON:
        record, _ = SiteSettingsRecord.objects.get_or_create(
            key='default',
            defaults={'data': DEFAULT_SITE_SETTINGS},
        )
        return sanitize_public_site_settings(record.data, include_private=False)


_schema_extensions = [
    QueryDepthLimiter(max_depth=8),
    MaxAliasesLimiter(max_alias_count=15),
    MaxTokensLimiter(max_token_count=1000),
]
if not settings.DEBUG:
    _schema_extensions.append(DisableIntrospection())

schema = strawberry.Schema(query=Query, extensions=_schema_extensions)
