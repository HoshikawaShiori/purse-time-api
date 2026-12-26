from django.urls import re_path

from apps.accounts.views import LoginView, LogoutView, MeView, RefreshView

urlpatterns = [
    re_path(r'^login/?$', LoginView.as_view(), name='auth-login'),
    re_path(r'^refresh/?$', RefreshView.as_view(), name='auth-refresh'),
    re_path(r'^logout/?$', LogoutView.as_view(), name='auth-logout'),
    re_path(r'^me/?$', MeView.as_view(), name='auth-me'),
]
