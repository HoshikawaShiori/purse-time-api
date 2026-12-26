from django.urls import re_path

from apps.media_library.views import (
    MediaCompleteView,
    MediaDetailView,
    MediaListCreateView,
    MediaPresignView,
    MediaUploadView,
)

urlpatterns = [
    re_path(r'^$', MediaListCreateView.as_view(), name='media-list'),
    re_path(r'^upload/?$', MediaUploadView.as_view(), name='media-upload'),
    re_path(r'^presign/?$', MediaPresignView.as_view(), name='media-presign'),
    re_path(r'^complete/?$', MediaCompleteView.as_view(), name='media-complete'),
    re_path(r'^(?P<pk>[^/]+)/?$', MediaDetailView.as_view(), name='media-detail'),
]
