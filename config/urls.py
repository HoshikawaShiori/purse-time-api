from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from strawberry.django.views import GraphQLView

from apps.accounts.permissions import IsViewerOrAbove
from apps.catalog.views import ProductListCreateView
from apps.cms.urls import (
    element_urlpatterns,
    global_element_urlpatterns,
    page_urlpatterns,
    preset_urlpatterns,
)
from apps.cms.views import (
    ElementPresetListCreateView,
    ElementTypeListView,
    GlobalElementListCreateView,
    PageListCreateView,
)
from apps.graphql_api.schema import schema as graphql_schema
from apps.inquiries.views import InquiryListCreateView
from apps.media_library.views import MediaListCreateView
from apps.site_config.views import NavigationConfigView, SiteSettingsView
from config.views import health_check

urlpatterns = [
    path('admin/', admin.site.urls),
    re_path(r'^api/health/?$', health_check, name='api-health'),
    path('api-auth/', include('rest_framework.urls')),
    # OpenAPI schema & interactive Swagger docs (restricted to authenticated staff in production)
    path(
        'api/schema/',
        SpectacularAPIView.as_view(
            permission_classes=[] if settings.EXPOSE_API_DOCS else [IsViewerOrAbove]
        ),
        name='api-schema',
    ),
    path(
        'api/docs/',
        SpectacularSwaggerView.as_view(
            url_name='api-schema',
            permission_classes=[] if settings.EXPOSE_API_DOCS else [IsViewerOrAbove],
        ),
        name='api-docs',
    ),
    # Strawberry GraphQL endpoint (matches VITE_GRAPHQL_ENDPOINT)
    re_path(
        r'^graphql/?$',
        csrf_exempt(
            GraphQLView.as_view(
                schema=graphql_schema,
                graphql_ide='graphiql' if settings.DEBUG else None,
            )
        ),
        name='graphql',
    ),
    # Auth & Analytics
    path('api/auth/', include('apps.accounts.urls')),
    path('api/analytics/', include('apps.analytics.urls')),
    # Collection roots (accept both `/api/<res>` and `/api/<res>/` without 301 redirects)
    re_path(r'^api/products/?$', ProductListCreateView.as_view(), name='product-root'),
    path('api/products/', include('apps.catalog.urls')),
    re_path(r'^api/pages/?$', PageListCreateView.as_view(), name='page-root'),
    path('api/pages/', include(page_urlpatterns)),
    re_path(r'^api/elements/?$', ElementTypeListView.as_view(), name='element-root'),
    path('api/elements/', include(element_urlpatterns)),
    re_path(r'^api/element-presets/?$', ElementPresetListCreateView.as_view(), name='preset-root'),
    path('api/element-presets/', include(preset_urlpatterns)),
    re_path(r'^api/global-elements/?$', GlobalElementListCreateView.as_view(), name='global-element-root'),
    path('api/global-elements/', include(global_element_urlpatterns)),
    re_path(r'^api/inquiries/?$', InquiryListCreateView.as_view(), name='inquiry-root'),
    path('api/inquiries/', include('apps.inquiries.urls')),
    re_path(r'^api/media/?$', MediaListCreateView.as_view(), name='media-root'),
    path('api/media/', include('apps.media_library.urls')),
    re_path(r'^api/site-settings/?$', SiteSettingsView.as_view(), name='site-settings'),
    re_path(r'^api/navigation/?$', NavigationConfigView.as_view(), name='navigation-config'),
]

if settings.DEBUG and settings.STORAGE_BACKEND == 'local':
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
