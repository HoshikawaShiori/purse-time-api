from djangorestframework_camel_case.util import camelize
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PublicReadEditorWrite
from apps.site_config.models import NavigationConfigRecord, SiteSettingsRecord

DEFAULT_SITE_SETTINGS = {
    'brandName': 'Purse TIME',
    'tagline': 'Multi-brand handbag showroom',
    'footerTagline': 'Multi-brand handbag showroom',
    'copyright': '© 2026 Purse TIME',
    'disclaimer': 'All brand names belong to their respective owners.',
    'modalFooterLeft': 'Purse TIME',
    'modalFooterRight': 'Direct email replies only',
    'logos': {
        'black': '/assets/logo/purse-time-logo-black-512.png',
        'white': '/assets/logo/purse-time-logo-white-512.png',
        'color': '/assets/logo/purse-time-logo-color-512.png',
    },
    'customScripts': {'head': '', 'bodyEnd': '', 'enabled': False},
}

DEFAULT_NAVIGATION = {
    'topStart': [],
    'topEnd': [],
    'modalPrimary': [],
    'modalGroups': [],
    'footerGroups': [],
}


class SiteSettingsView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        record, _ = SiteSettingsRecord.objects.get_or_create(
            key='default',
            defaults={'data': DEFAULT_SITE_SETTINGS},
        )
        return Response(record.data)

    def patch(self, request):
        record, _ = SiteSettingsRecord.objects.get_or_create(
            key='default',
            defaults={'data': DEFAULT_SITE_SETTINGS},
        )
        incoming = camelize(dict(request.data))
        if 'customScripts' in incoming and incoming['customScripts'] != record.data.get('customScripts'):
            if not request.user.is_admin_role:
                return Response(
                    {'detail': 'Only Admin users can modify global custom JavaScript.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
        merged = {**record.data, **incoming}
        record.data = merged
        record.save(update_fields=['data', 'updated_at'])
        return Response(record.data)

    def put(self, request):
        return self.patch(request)


class NavigationConfigView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        record, _ = NavigationConfigRecord.objects.get_or_create(
            key='default',
            defaults={'data': DEFAULT_NAVIGATION},
        )
        return Response(record.data)

    def patch(self, request):
        record, _ = NavigationConfigRecord.objects.get_or_create(
            key='default',
            defaults={'data': DEFAULT_NAVIGATION},
        )
        incoming = camelize(dict(request.data))
        record.data = {**record.data, **incoming}
        record.save(update_fields=['data', 'updated_at'])
        return Response(record.data)

    def put(self, request):
        return self.patch(request)
