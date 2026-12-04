"""Mask personal e-mail addresses on pages served to the public.

Contribution metadata, liaison statements and document previews contain the
e-mail addresses of their authors and contacts. Visitors who are not signed
in see them masked (``j•••@example.org``): the organization stays
visible, but the address cannot be harvested. ``mailto:`` links to masked
addresses are removed. Signed-in members see the full addresses.

The FG-TIDA Secretariat address (and any address listed in
``FGTIDA_PUBLIC_EMAILS``) is never masked. Original files offered for
download are not changed.
"""
import re

from django.conf import settings

EMAIL = re.compile(r'(?<![\w.%+-])([A-Za-z0-9][A-Za-z0-9._%+-]{0,63})@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24})(?![\w-])')
MAILTO = re.compile(r'href=(["\'])mailto:([^"\']*)\1', re.IGNORECASE)
MASKED_TYPES = {'text/html', 'text/plain', 'application/xhtml+xml'}


def public_addresses():
    addresses = {getattr(settings, 'SECRETARIAT_SUPPORT_EMAIL', ''), 'tsbfgtida@itu.int'}
    addresses.update(getattr(settings, 'FGTIDA_PUBLIC_EMAILS', []) or [])
    sender = getattr(settings, 'DEFAULT_FROM_EMAIL', '')
    found = EMAIL.search(sender or '')
    if found:
        addresses.add(found.group(0))
    return {address.casefold() for address in addresses if address}


def mask(text, allowed=None):
    allowed = public_addresses() if allowed is None else allowed

    def unlink(match):
        target = match.group(2).split('?', 1)[0]
        from urllib.parse import unquote
        return match.group(0) if unquote(target).casefold() in allowed else 'href="#" aria-disabled="true"'

    def hide(match):
        if match.group(0).casefold() in allowed:
            return match.group(0)
        return f'{match.group(1)[0]}•••@{match.group(2)}'

    return EMAIL.sub(hide, MAILTO.sub(unlink, text))


class EmailMaskingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated:
            return response
        if getattr(response, 'streaming', False) or response.has_header('Content-Disposition'):
            return response
        content_type = response.get('Content-Type', '').split(';', 1)[0].strip().lower()
        if content_type not in MASKED_TYPES or b'@' not in response.content:
            return response
        charset = response.charset or 'utf-8'
        text = response.content.decode(charset, 'replace')
        masked = mask(text)
        if masked != text:
            response.content = masked.encode(charset)
            if response.has_header('Content-Length'):
                response['Content-Length'] = str(len(response.content))
            if response.has_header('ETag'):
                del response['ETag']
        return response
