from django.urls import re_path

from apps.inquiries.views import InquiryDetailView, InquiryListCreateView

urlpatterns = [
    re_path(r'^$', InquiryListCreateView.as_view(), name='inquiry-list'),
    re_path(r'^(?P<pk>[^/]+)/?$', InquiryDetailView.as_view(), name='inquiry-detail'),
]
