import re

from djangorestframework_camel_case.util import camelize
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PublicReadEditorWrite
from apps.analytics.crm import is_safe_public_https_url
from apps.site_config.models import NavigationConfigRecord, SiteSettingsRecord

GA4_ID_RE = re.compile(r'^G-[A-Z0-9]{4,20}$')
GTM_ID_RE = re.compile(r'^GTM-[A-Z0-9]{4,20}$')
META_PIXEL_RE = re.compile(r'^\d{8,20}$')

DEFAULT_TRACKING_SETTINGS = {
    'firstPartyEnabled': True,
    'pixelFallbackEnabled': True,
    'respectDnt': False,
    'ga4MeasurementId': '',
    'gtmContainerId': '',
    'metaPixelId': '',
    'crmProvider': 'custom',
    'crmWebhookUrl': '',
    'crmWebhookSecret': '',
}

PRIVATE_TRACKING_KEYS = ('crmWebhookUrl', 'crmWebhookSecret')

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
    'tracking': DEFAULT_TRACKING_SETTINGS,
}

DEFAULT_NAVIGATION = {
    'topStart': [],
    'topEnd': [],
    'modalPrimary': [],
    'modalGroups': [],
    'footerGroups': [],
}


def sanitize_public_site_settings(data: dict, *, include_private: bool = False) -> dict:
    """Return site settings safe for public exposure (redacts private CRM webhook URLs/secrets)."""
    out = dict(data or {})
    tracking = dict(DEFAULT_TRACKING_SETTINGS)
    if isinstance(out.get('tracking'), dict):
        tracking.update(out['tracking'])
    if not include_private:
        for key in PRIVATE_TRACKING_KEYS:
            tracking.pop(key, None)
    out['tracking'] = tracking
    return out


def _validate_tracking_config(raw_tracking) -> tuple[dict | None, str | None]:
    if not isinstance(raw_tracking, dict):
        return None, 'tracking must be a JSON object.'

    cleaned = dict(DEFAULT_TRACKING_SETTINGS)
    cleaned['firstPartyEnabled'] = bool(raw_tracking.get('firstPartyEnabled', True))
    cleaned['pixelFallbackEnabled'] = bool(raw_tracking.get('pixelFallbackEnabled', True))
    cleaned['respectDnt'] = bool(raw_tracking.get('respectDnt', False))

    ga4 = str(raw_tracking.get('ga4MeasurementId') or '').strip().upper()
    if ga4 and not GA4_ID_RE.match(ga4):
        return None, 'GA4 Measurement ID must match format G-XXXXXXXXXX.'
    cleaned['ga4MeasurementId'] = ga4

    gtm = str(raw_tracking.get('gtmContainerId') or '').strip().upper()
    if gtm and not GTM_ID_RE.match(gtm):
        return None, 'GTM Container ID must match format GTM-XXXXXXX.'
    cleaned['gtmContainerId'] = gtm

    meta = str(raw_tracking.get('metaPixelId') or '').strip()
    if meta and not META_PIXEL_RE.match(meta):
        return None, 'Meta Pixel ID must be an 8-20 digit numeric identifier.'
    cleaned['metaPixelId'] = meta

    provider = str(raw_tracking.get('crmProvider') or 'custom').strip().lower()
    if provider not in ('custom', 'hubspot', 'segment', 'salesforce', 'zoho'):
        provider = 'custom'
    cleaned['crmProvider'] = provider

    webhook_url = str(raw_tracking.get('crmWebhookUrl') or '').strip()
    if webhook_url and not is_safe_public_https_url(webhook_url):
        return (
            None,
            'CRM Webhook URL must be a valid public HTTPS URL (localhost and private IPs are blocked).',
        )
    cleaned['crmWebhookUrl'] = webhook_url
    cleaned['crmWebhookSecret'] = str(raw_tracking.get('crmWebhookSecret') or '').strip()[:256]

    return cleaned, None


class SiteSettingsView(APIView):
    permission_classes = [PublicReadEditorWrite]

    def get(self, request):
        record, _ = SiteSettingsRecord.objects.get_or_create(
            key='default',
            defaults={'data': DEFAULT_SITE_SETTINGS},
        )
        is_admin = bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, 'is_admin_role', False)
        )
        return Response(sanitize_public_site_settings(record.data, include_private=is_admin))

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

        if 'tracking' in incoming and incoming['tracking'] != record.data.get('tracking'):
            if not request.user.is_admin_role:
                return Response(
                    {'detail': 'Only Admin users can modify analytics & CRM tracking integrations.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            validated_tracking, err = _validate_tracking_config(incoming['tracking'])
            if err:
                return Response({'detail': err}, status=status.HTTP_400_BAD_REQUEST)
            incoming['tracking'] = validated_tracking

        merged = {**record.data, **incoming}
        record.data = merged
        record.save(update_fields=['data', 'updated_at'])
        return Response(
            sanitize_public_site_settings(record.data, include_private=request.user.is_admin_role)
        )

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
