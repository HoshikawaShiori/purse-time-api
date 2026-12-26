from django.urls import re_path

from apps.catalog.views import ProductBySlugView, ProductDetailView, ProductListCreateView

urlpatterns = [
    re_path(r'^$', ProductListCreateView.as_view(), name='product-list'),
    re_path(r'^slug/(?P<slug>[^/]+)/?$', ProductBySlugView.as_view(), name='product-by-slug'),
    re_path(r'^(?P<pk>[^/]+)/?$', ProductDetailView.as_view(), name='product-detail'),
]
