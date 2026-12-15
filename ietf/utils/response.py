# Copyright The IETF Trust 2020, All Rights Reserved
# -*- coding: utf-8 -*-

from urllib.parse import quote

from django.core.exceptions import PermissionDenied
from django.utils.html import format_html


def permission_denied(request, msg):
    "A wrapper around the PermissionDenied exception"
    if not request.user.is_authenticated:
        msg = format_html(
            '{}  <br>You may want to <a href="/accounts/login?next={}">log in</a> if you have a datatracker role that lets you access this page.',
            msg,
            quote(request.path),
        )
    raise PermissionDenied(msg)
