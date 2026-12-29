"""SSRF-safe outbound CRM webhook helper for high-intent showroom events."""

import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import threading
import urllib.request
from typing import Any
from urllib.parse import urlparse

from apps.site_config.models import SiteSettingsRecord

logger = logging.getLogger(__name__)

CRM_FORWARDABLE_EVENTS = {'generate_lead', 'begin_inquiry', 'view_item'}


def is_safe_public_https_url(raw_url: str) -> bool:
    """Validate that a webhook URL is strictly HTTPS and does not resolve to private/loopback/IMDS IPs."""
    url = (raw_url or '').strip()
    if not url or len(url) > 500:
        return False
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme != 'https' or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    host = parsed.hostname.lower().strip('.')
    if host in ('localhost', 'metadata.google.internal') or host.endswith('.local') or host.endswith('.internal'):
        return False

    # Reject literal private/loopback/link-local/reserved IPs immediately
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_global
    except ValueError:
        pass

    # Resolve DNS and ensure every address is globally routable (prevents IMDS / VPC SSRF)
    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return False
        if not ip.is_global:
            return False
    return True


def _post_webhook(url: str, secret: str, payload: dict[str, Any]) -> None:
    if not is_safe_public_https_url(url):
        logger.warning('Blocked CRM webhook dispatch to non-public or non-HTTPS URL.')
        return
    body = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'User-Agent': 'PurseTIME-Events/1.0',
    }
    if secret:
        sig = hmac.new(secret.encode('utf-8'), body, hashlib.sha256).hexdigest()
        headers['X-PurseTime-Signature'] = f'sha256={sig}'
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            _ = resp.status
    except Exception as exc:
        logger.warning('CRM webhook delivery failed: %s', exc)


def dispatch_crm_event_async(event_name: str, payload: dict[str, Any]) -> None:
    """Non-blocking CRM webhook forwarder if configured in SiteSettings.tracking."""
    if event_name not in CRM_FORWARDABLE_EVENTS:
        return
    try:
        record = SiteSettingsRecord.objects.filter(key='default').first()
        tracking = (record.data or {}).get('tracking') if record else None
        if not isinstance(tracking, dict):
            return
        webhook_url = (tracking.get('crmWebhookUrl') or '').strip()
        if not webhook_url:
            return
        secret = (tracking.get('crmWebhookSecret') or '').strip()
    except Exception:
        return

    t = threading.Thread(
        target=_post_webhook,
        args=(webhook_url, secret, payload),
        daemon=True,
    )
    t.start()
