"""Per-address request limits enforced by the application.

The Docker Compose profile limits requests in nginx, but the Render profile
has no nginx in front of Django. This middleware applies comparable limits
everywhere, using the shared cache (Memcached on Render), so they hold across
all Gunicorn workers:

* sign-in, password reset, account creation and administrator sign-in: few
  POSTs per address in 15 minutes;
* contribution submissions: per address, in addition to the per-account limit;
* searches: per address per minute;
* everything else except static files, images and health checks: a generous
  per-address ceiling that only automated clients reach.

Limits apply when ``FGTIDA_RATE_LIMITS`` is true (default: on in production).
A blocked request gets HTTP 429 with ``Retry-After``.
"""
import hashlib
import re
import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse

# (name, method or None for any, path pattern, needs a search query, limit, window seconds)
RULES = [
    ('sign-in', 'POST', re.compile(r'^/(accounts/login|admin/login)/$'), False, 10, 900),
    ('account', 'POST', re.compile(r'^/accounts/(reset|create)(/confirm/[^/]+)?/$'), False, 5, 900),
    ('submission', 'POST', re.compile(r'^/submit/'), False, 30, 900),
    ('search', 'GET', re.compile(r'^/(doc|liaison|meeting/(upcoming|past))/$'), True, 60, 60),
]
GENERAL = ('general', 600, 60)
EXEMPT = re.compile(r'^/(static/|health/$|meeting/[^/]+/photos/\d+/|people/\d+/photo/|favicon)')
SEARCH_PARAMETERS = ('q', 'name', 'author', 'source', 'destination')


def enabled():
    configured = getattr(settings, 'FGTIDA_RATE_LIMITS', None)
    if configured is not None:
        return bool(configured)
    return getattr(settings, 'SERVER_MODE', '') == 'production'


def client_address(request):
    if getattr(settings, 'FGTIDA_CLIENT_IP_FROM_FORWARDED_FOR', False):
        # The hosting proxy appends the address it received the request from;
        # earlier entries are supplied by the client and are not trusted.
        forwarded = [part.strip() for part in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if part.strip()]
        if forwarded:
            return forwarded[-1]
    return request.META.get('REMOTE_ADDR', '')


def hit(name, address, limit, window):
    """Count one request; return seconds to wait when over the limit, else 0."""
    bucket = int(time.time() // window)
    digest = hashlib.sha256(f'{name}:{address}'.encode()).hexdigest()[:32]
    key = f'fgtida-rate:{name}:{digest}:{bucket}'
    if cache.add(key, 1, timeout=window + 5):
        count = 1
    else:
        try:
            count = cache.incr(key)
        except ValueError:  # Expired between add and incr.
            cache.add(key, 1, timeout=window + 5)
            count = 1
    if count > limit:
        return max(1, int(window - time.time() % window))
    return 0


class RateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if enabled():
            blocked = self.check(request)
            if blocked:
                return blocked
        return self.get_response(request)

    def check(self, request):
        path = request.path_info
        if EXEMPT.match(path):
            return None
        address = client_address(request)
        if not address:
            return None
        for name, method, pattern, needs_query, limit, window in RULES:
            if method and request.method != method:
                continue
            if not pattern.match(path):
                continue
            if needs_query and not any(request.GET.get(key) for key in SEARCH_PARAMETERS):
                continue
            wait = hit(name, address, limit, window)
            if wait:
                return self.refuse(wait)
        name, limit, window = GENERAL
        wait = hit(name, address, limit, window)
        return self.refuse(wait) if wait else None

    @staticmethod
    def refuse(wait):
        return HttpResponse('Too many requests from your network. Please wait and try again.', status=429,
                            content_type='text/plain; charset=utf-8', headers={'Retry-After': str(wait), 'Cache-Control': 'no-store'})
