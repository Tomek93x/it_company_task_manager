from core import health

PROBES = {
    "/health/": health.health,
    "/ready/": health.ready,
}


class HealthCheckMiddleware:
    """Answer health probes before the Host header is validated.

    Kubernetes and Docker probe the pod by its IP address, which is not (and
    should not be) in ALLOWED_HOSTS. Must be the first middleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        probe = PROBES.get(request.path_info)
        if probe is not None and request.method in ("GET", "HEAD"):
            return probe(request)
        return self.get_response(request)


# All scripts are static files (no inline JS, no CDN), so scripts are 'self' only.
# Inline styles stay allowed: progress-bar widths and htmx's indicator styles.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
# Django admin and Swagger/ReDoc (assets from a CDN) keep their own rules.
CSP_EXEMPT_PREFIXES = ("/admin/", "/api/docs/", "/api/redoc/")
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path_info.startswith(CSP_EXEMPT_PREFIXES):
            response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
