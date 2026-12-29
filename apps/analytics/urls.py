from django.urls import re_path

from apps.analytics.views import AnalyticsOverviewView, PixelTrackerView, TrackProductView

urlpatterns = [
    re_path(r'^overview/?$', AnalyticsOverviewView.as_view(), name='analytics-overview'),
    re_path(r'^track/?$', TrackProductView.as_view(), name='analytics-track'),
    re_path(r'^pixel\.gif/?$', PixelTrackerView.as_view(), name='analytics-pixel'),
]
