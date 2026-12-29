from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import (
    IsEditorOrAdmin,
    IsViewerOrAbove,
    PublicReadEditorWrite,
)
from apps.cms.models import (
    ElementPreset,
    ElementType,
    GlobalElement,
    Page,
    PageElement,
    PageRevision,
    PageStatus,
    generate_instance_id,
)
from apps.cms.routing import is_dynamic_slug_pattern, match_dynamic_page_slug, normalize_slug
from apps.cms.serializers import (
    ElementPresetSerializer,
    ElementTypeSerializer,
    GlobalElementSerializer,
    PageElementSerializer,
    PageRevisionSerializer,
    PageSerializer,
    serialize_resolved_page,
)


def _is_authenticated_staff(request) -> bool:
    user = getattr(request, 'user', None)
    return bool(user and user.is_authenticated and user.is_active)


def _resolve_page_by_identifier(
    identifier: str,
    *,
    published_only: bool,
) -> tuple[Page | None, dict[str, str] | None, str | None]:
    raw = (identifier or '').strip()
    qs = Page.objects.all()
    if published_only:
        qs = qs.filter(status=PageStatus.PUBLISHED)

    # 1. Direct primary key match (used by Admin Page Editor: GET /api/pages/page-home)
    by_id = qs.filter(pk=raw).first()
    if by_id is not None:
        return by_id, None, None

    # 2. Exact slug match ("home" -> "/", "gallery" -> "/gallery")
    slug_candidate = '/' if raw.lower() in ('', 'home') else normalize_slug(raw)
    by_slug = qs.filter(slug__iexact=slug_candidate).first()
    if by_slug is not None:
        return by_slug, None, None

    # 3. Dynamic `:slug` pattern match (e.g. "/testpage/chanel-..." -> "/testpage/:slug")
    for candidate in qs:
        if not is_dynamic_slug_pattern(candidate.slug):
            continue
        matched = match_dynamic_page_slug(candidate.slug, slug_candidate)
        if matched:
            params, slug_val = matched
            return candidate, params, slug_val

    return None, None, None


class PageListCreateView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        status_param = (request.query_params.get('status') or '').strip().lower()
        qs = Page.objects.all()
        if status_param == PageStatus.PUBLISHED or not _is_authenticated_staff(request):
            qs = qs.filter(status=PageStatus.PUBLISHED)
        elif status_param in (PageStatus.DRAFT, PageStatus.ARCHIVED):
            qs = qs.filter(status=status_param)
        return Response(PageSerializer(qs, many=True).data)

    def post(self, request):
        data = dict(request.data)
        name = (data.get('name') or '').strip()
        slug = normalize_slug(data.get('slug') or '')
        title = (data.get('title') or '').strip() or f'{name} — Purse TIME'
        description = (data.get('description') or '').strip()

        if not data.get('seo_metadata'):
            data['seo_metadata'] = {
                'title': title,
                'description': description,
                'canonicalPath': slug,
                'ogType': 'website',
                'twitterCard': 'summary_large_image',
            }
        if not data.get('overrides'):
            data['overrides'] = {
                'header': {'mode': 'inherit'},
                'footer': {'mode': 'inherit'},
                'themeMode': 'inherit',
                'disableGlobalScripts': False,
            }
        if not data.get('custom_scripts'):
            data['custom_scripts'] = {'head': '', 'bodyEnd': '', 'enabled': False}
        elif not request.user.is_admin_role:
            return Response(
                {'detail': 'Only Admin users can set custom JavaScript on pages.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        data['slug'] = slug
        data['title'] = title
        serializer = PageSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        page = serializer.save()
        return Response(serialize_resolved_page(page), status=status.HTTP_201_CREATED)


class PageDetailView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request, identifier: str):
        status_param = (request.query_params.get('status') or '').strip().lower()
        published_only = (
            status_param == PageStatus.PUBLISHED or not _is_authenticated_staff(request)
        )
        page, matched_params, matched_slug_val = _resolve_page_by_identifier(
            identifier,
            published_only=published_only,
        )
        if page is None:
            return Response({'detail': 'Page not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            serialize_resolved_page(
                page,
                matched_params=matched_params,
                matched_slug_value=matched_slug_val,
            )
        )

    def patch(self, request, identifier: str):
        page = get_object_or_404(Page, pk=identifier)
        data = dict(request.data)

        if 'custom_scripts' in data and data['custom_scripts'] != page.custom_scripts:
            if not request.user.is_admin_role:
                return Response(
                    {'detail': 'Only Admin users can modify page custom JavaScript.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

        serializer = PageSerializer(page, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(PageSerializer(updated).data)

    def delete(self, request, identifier: str):
        page = get_object_or_404(Page, pk=identifier)
        if page.slug in ('/', '/404'):
            return Response(
                {'detail': f'System page "{page.slug}" cannot be deleted.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        page.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PageElementsView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request, page_id: str):
        page = get_object_or_404(Page, pk=page_id)
        if page.status != PageStatus.PUBLISHED and not _is_authenticated_staff(request):
            return Response({'detail': 'Page not found.'}, status=status.HTTP_404_NOT_FOUND)
        qs = page.elements.select_related('global_element').order_by('position', 'id')
        return Response(PageElementSerializer(qs, many=True).data)

    @transaction.atomic
    def put(self, request, page_id: str):
        page = get_object_or_404(Page, pk=page_id)
        raw_items = request.data
        if not isinstance(raw_items, list):
            return Response(
                {'detail': 'Expected a JSON array of page element instances.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(raw_items) > 100:
            return Response(
                {'detail': 'A page cannot exceed 100 element instances.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        page.elements.all().delete()
        created_instances: list[PageElement] = []
        valid_global_ids = set(GlobalElement.objects.values_list('id', flat=True))

        for idx, item in enumerate(raw_items, start=1):
            if not isinstance(item, dict):
                continue
            inst_id = (item.get('id') or '').strip() or generate_instance_id()
            glob_id = item.get('global_element_id') or None
            if glob_id and glob_id not in valid_global_ids:
                glob_id = None
            created_instances.append(
                PageElement(
                    id=inst_id,
                    page=page,
                    element_type_id=(item.get('element_type_id') or '').strip(),
                    component_key=(item.get('component_key') or '').strip(),
                    global_element_id=glob_id,
                    position=idx,
                    is_enabled=bool(item.get('is_enabled', True)),
                    content=item.get('content') if isinstance(item.get('content'), dict) else {},
                    settings=item.get('settings') if isinstance(item.get('settings'), dict) else {},
                )
            )

        PageElement.objects.bulk_create(created_instances)
        saved = page.elements.select_related('global_element').order_by('position', 'id')
        return Response(PageElementSerializer(saved, many=True).data)


class PagePublishView(APIView):
    permission_classes = [IsEditorOrAdmin]

    @transaction.atomic
    def post(self, request, page_id: str):
        page = get_object_or_404(Page, pk=page_id)
        now = timezone.now()
        page.status = PageStatus.PUBLISHED
        page.published_at = now
        page.save(update_fields=['status', 'published_at', 'updated_at'])

        last_rev = page.revisions.order_by('-revision_number').first()
        next_num = (last_rev.revision_number + 1) if last_rev else 1
        snapshot = serialize_resolved_page(page)
        author = getattr(request.user, 'name', '') or request.user.email
        PageRevision.objects.create(
            page=page,
            revision_number=next_num,
            page_snapshot=snapshot,
            created_by=author,
        )
        return Response(snapshot)


class PageRevisionsView(APIView):
    permission_classes = [IsViewerOrAbove]

    def get(self, request, page_id: str):
        page = get_object_or_404(Page, pk=page_id)
        revs = page.revisions.order_by('-revision_number')
        return Response(PageRevisionSerializer(revs, many=True).data)


class ElementTypeListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        qs = ElementType.objects.filter(is_active=True)
        return Response(ElementTypeSerializer(qs, many=True).data)


class ElementTypeDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk: str):
        el = get_object_or_404(ElementType, pk=pk)
        return Response(ElementTypeSerializer(el).data)


class ElementPresetListCreateView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        qs = ElementPreset.objects.all()
        el_type_id = request.query_params.get('element_type_id')
        if el_type_id:
            qs = qs.filter(element_type_id=el_type_id)
        return Response(ElementPresetSerializer(qs, many=True).data)

    def post(self, request):
        serializer = ElementPresetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        preset = serializer.save()
        return Response(ElementPresetSerializer(preset).data, status=status.HTTP_201_CREATED)


class GlobalElementListCreateView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        qs = GlobalElement.objects.all()
        slot = request.query_params.get('slot')
        if slot:
            qs = qs.filter(slot=slot)
        return Response(GlobalElementSerializer(qs, many=True).data)

    @transaction.atomic
    def post(self, request):
        serializer = GlobalElementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        slot = serializer.validated_data.get('slot')
        if serializer.validated_data.get('is_default_for_slot') and slot in ('header', 'footer', 'menu'):
            GlobalElement.objects.filter(slot=slot, is_default_for_slot=True).update(
                is_default_for_slot=False
            )
        item = serializer.save()
        return Response(GlobalElementSerializer(item).data, status=status.HTTP_201_CREATED)


class GlobalElementDetailView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request, pk: str):
        item = get_object_or_404(GlobalElement, pk=pk)
        return Response(GlobalElementSerializer(item).data)

    @transaction.atomic
    def patch(self, request, pk: str):
        item = GlobalElement.objects.filter(pk=pk).first()
        if item is None:
            # Support upsert (`PATCH /global-elements/<new_id>` from GlobalElementsPage)
            data = dict(request.data)
            data['id'] = pk
            serializer = GlobalElementSerializer(data=data)
            serializer.is_valid(raise_exception=True)
            slot = serializer.validated_data.get('slot')
            if serializer.validated_data.get('is_default_for_slot') and slot in ('header', 'footer', 'menu'):
                GlobalElement.objects.filter(slot=slot, is_default_for_slot=True).update(
                    is_default_for_slot=False
                )
            created = serializer.save()
            return Response(GlobalElementSerializer(created).data, status=status.HTTP_201_CREATED)

        serializer = GlobalElementSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        slot = serializer.validated_data.get('slot', item.slot)
        if serializer.validated_data.get('is_default_for_slot') and slot in ('header', 'footer', 'menu'):
            GlobalElement.objects.filter(slot=slot, is_default_for_slot=True).exclude(pk=item.pk).update(
                is_default_for_slot=False
            )
        updated = serializer.save()
        return Response(GlobalElementSerializer(updated).data)

    def delete(self, request, pk: str):
        item = get_object_or_404(GlobalElement, pk=pk)
        if item.is_default_for_slot:
            return Response(
                {'detail': 'Cannot delete the active Site Default element for this slot.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GlobalElementSetDefaultView(APIView):
    permission_classes = [IsEditorOrAdmin]

    @transaction.atomic
    def post(self, request, pk: str):
        item = get_object_or_404(GlobalElement, pk=pk)
        slot = request.data.get('slot') or item.slot
        if slot not in ('header', 'footer', 'menu'):
            return Response(
                {'detail': 'Only header, footer, and menu slots have a Site Default.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        GlobalElement.objects.filter(slot=slot, is_default_for_slot=True).update(
            is_default_for_slot=False
        )
        item.is_default_for_slot = True
        item.save(update_fields=['is_default_for_slot', 'updated_at'])
        return Response(GlobalElementSerializer(GlobalElement.objects.all(), many=True).data)
