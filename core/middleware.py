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
