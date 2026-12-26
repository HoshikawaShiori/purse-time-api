from django.urls import re_path

from apps.cms.views import (
    ElementPresetListCreateView,
    ElementTypeDetailView,
    ElementTypeListView,
    GlobalElementDetailView,
    GlobalElementListCreateView,
    GlobalElementSetDefaultView,
    PageDetailView,
    PageElementsView,
    PageListCreateView,
    PagePublishView,
    PageRevisionsView,
)

page_urlpatterns = [
    re_path(r'^$', PageListCreateView.as_view(), name='page-list'),
    re_path(r'^(?P<page_id>[^/]+)/elements/?$', PageElementsView.as_view(), name='page-elements'),
    re_path(r'^(?P<page_id>[^/]+)/publish/?$', PagePublishView.as_view(), name='page-publish'),
    re_path(r'^(?P<page_id>[^/]+)/revisions/?$', PageRevisionsView.as_view(), name='page-revisions'),
    re_path(r'^(?P<identifier>.+?)/?$', PageDetailView.as_view(), name='page-detail'),
]

element_urlpatterns = [
    re_path(r'^$', ElementTypeListView.as_view(), name='element-type-list'),
    re_path(r'^(?P<pk>[^/]+)/?$', ElementTypeDetailView.as_view(), name='element-type-detail'),
]

preset_urlpatterns = [
    re_path(r'^$', ElementPresetListCreateView.as_view(), name='element-preset-list'),
]

global_element_urlpatterns = [
    re_path(r'^$', GlobalElementListCreateView.as_view(), name='global-element-list'),
    re_path(
        r'^(?P<pk>[^/]+)/set-default/?$',
        GlobalElementSetDefaultView.as_view(),
        name='global-element-set-default',
    ),
    re_path(r'^(?P<pk>[^/]+)/?$', GlobalElementDetailView.as_view(), name='global-element-detail'),
]
