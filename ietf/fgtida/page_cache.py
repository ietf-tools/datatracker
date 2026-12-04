"""Short-lived caching of public pages and of the FG-TIDA group list.

* ``public_page`` caches the HTML of list pages (documents, meetings,
  liaison statements, photos) for visitors who are not signed in, for
  ``FGTIDA_PUBLIC_PAGE_CACHE_SECONDS`` (60 in production, off elsewhere).
  Signed-in users, other methods, errors and responses that set cookies are
  never cached. Changes therefore appear on public pages within a minute.
* ``group_ids`` keeps the FG-TIDA group tree in the cache; it is cleared
  whenever a group is saved or deleted.
"""
from functools import wraps
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse

GROUP_KEY = 'fgtida:group-ids:v1'


def cache_seconds():
    return int(getattr(settings, 'FGTIDA_PUBLIC_PAGE_CACHE_SECONDS', 0) or 0)


def public_page(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        seconds = cache_seconds()
        user = getattr(request, 'user', None)
        if (not seconds or request.method not in {'GET', 'HEAD'} or (user is not None and user.is_authenticated)
                or 'messages' in request.COOKIES):
            return view(request, *args, **kwargs)
        key = 'fgtida:page:' + hashlib.sha256(request.get_full_path().encode()).hexdigest()
        stored = cache.get(key)
        if stored:
            content, content_type = stored
            response = HttpResponse(content, content_type=content_type)
            response['X-FG-TIDA-Cache'] = 'hit'
            return response
        response = view(request, *args, **kwargs)
        if (response.status_code == 200 and not getattr(response, 'streaming', False) and not response.cookies
                and not response.has_header('Content-Disposition')):
            if hasattr(response, 'render') and callable(response.render):
                response.render()
            cache.set(key, (response.content, response['Content-Type']), seconds)
        return response
    return wrapper


def group_ids():
    identifiers = cache.get(GROUP_KEY)
    if identifiers is None:
        from ietf.group.models import Group
        identifiers = set(Group.objects.filter(acronym='tida').values_list('pk', flat=True))
        frontier = identifiers.copy()
        while frontier:
            frontier = set(Group.objects.filter(parent_id__in=frontier).values_list('pk', flat=True)) - identifiers
            identifiers.update(frontier)
        identifiers = sorted(identifiers)
        cache.set(GROUP_KEY, identifiers, 3600)
    return identifiers


def clear_groups(**kwargs):
    cache.delete(GROUP_KEY)
