class AccessCacheMiddleware:
    """Cache permission reads only within one HTTP request, never across requests."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            request.user._access_request_cache = {}
        return self.get_response(request)
