"""Defensive HTTP security headers middleware for Purse TIME API."""


class SecurityHeadersMiddleware:
    SENSITIVE_PREFIXES = ('/api/auth/', '/api/inquiries/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        response.setdefault(
            'Permissions-Policy',
            'camera=(), microphone=(), geolocation=(), payment=()',
        )
        response.setdefault('X-Permitted-Cross-Domain-Policies', 'none')

        path = request.path or ''
        if any(path.startswith(prefix) for prefix in self.SENSITIVE_PREFIXES):
            response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
            response['Pragma'] = 'no-cache'

        return response
