from typing import Any

from django.db.models import Q, QuerySet

from apps.catalog.models import Product


def _to_bool(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ('true', '1', 'yes'):
            return True
        if low in ('false', '0', 'no'):
            return False
    return None


def _to_int(val: Any) -> int | None:
    if val is None or val == '':
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def filter_and_sort_products(
    queryset: QuerySet[Product],
    params: dict[str, Any],
) -> list[Product]:
    qs = queryset

    exclude_id = (params.get('exclude_id') or params.get('excludeId') or '').strip()
    if exclude_id:
        qs = qs.exclude(id=exclude_id)

    exclude_slug = (params.get('exclude_slug') or params.get('excludeSlug') or '').strip().lower()
    if exclude_slug:
        qs = qs.exclude(slug__iexact=exclude_slug)

    raw_ids = params.get('selected_ids') or params.get('selectedIds') or params.get('ids')
    if isinstance(raw_ids, str):
        selected_ids = [s.strip() for s in raw_ids.split(',') if s.strip()]
    elif isinstance(raw_ids, (list, tuple)):
        selected_ids = [str(s).strip() for s in raw_ids if str(s).strip()]
    else:
        selected_ids = []

    if selected_ids:
        by_id = {p.id: p for p in qs.filter(id__in=selected_ids)}
        ordered = [by_id[pid] for pid in selected_ids if pid in by_id]
        limit = _to_int(params.get('limit'))
        if limit and limit > 0:
            ordered = ordered[:limit]
        return ordered

    maison = (params.get('maison') or '').strip().lower()
    if maison and maison != 'all':
        qs = qs.filter(maison_key__iexact=maison)

    brand = (params.get('brand') or '').strip().lower()
    if brand and brand != 'all':
        qs = qs.filter(Q(maison_key__iexact=brand) | Q(maison__icontains=brand))

    silhouette = (params.get('silhouette') or '').strip().lower()
    if silhouette and silhouette != 'all':
        qs = qs.filter(silhouette__iexact=silhouette)

    hardware = (params.get('hardware') or '').strip().lower()
    if hardware and hardware != 'all':
        qs = qs.filter(hardware_type__iexact=hardware)

    featured_only = _to_bool(params.get('featured_only') if 'featured_only' in params else params.get('featuredOnly'))
    if featured_only is True:
        qs = qs.filter(featured=True)

    search = (params.get('search') or params.get('q') or '').strip()[:200]
    if search:
        qs = qs.filter(
            Q(full_name__icontains=search)
            | Q(title__icontains=search)
            | Q(maison__icontains=search)
            | Q(material__icontains=search)
            | Q(hardware__icontains=search)
            | Q(origin__icontains=search)
            | Q(slug__icontains=search)
        )

    min_year = _to_int(params.get('min_year') or params.get('minYear') or params.get('year_min'))
    if min_year and min_year > 0:
        qs = qs.filter(year__gte=min_year)

    max_year = _to_int(params.get('max_year') or params.get('maxYear') or params.get('year_max'))
    if max_year and max_year > 0:
        qs = qs.filter(year__lte=max_year)

    exact_year = _to_int(params.get('year'))
    if exact_year and exact_year > 0:
        qs = qs.filter(year=exact_year)

    material = (params.get('material') or '').strip()
    if material:
        qs = qs.filter(material__icontains=material)

    origin = (params.get('origin') or '').strip()
    if origin:
        qs = qs.filter(origin__icontains=origin)

    sort_key = (params.get('sort') or 'curated').strip().lower()
    if sort_key == 'year-desc':
        qs = qs.order_by('-year', 'order', 'title')
    elif sort_key == 'year-asc':
        qs = qs.order_by('year', 'order', 'title')
    elif sort_key == 'maison-asc':
        qs = qs.order_by('maison', 'title')
    elif sort_key == 'title-asc':
        qs = qs.order_by('title')
    else:
        qs = qs.order_by('-featured', 'order', 'title')

    limit = _to_int(params.get('limit'))
    if limit and limit > 0:
        qs = qs[: min(limit, 200)]

    items = list(qs)

    page = _to_int(params.get('page'))
    page_size = _to_int(params.get('page_size') or params.get('pageSize'))
    if page and page > 0 and page_size and page_size > 0:
        capped_page_size = min(page_size, 200)
        start = (page - 1) * capped_page_size
        items = items[start : start + capped_page_size]

    return items
