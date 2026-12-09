# Copyright The IETF Trust 2012-2020, All Rights Reserved
# -*- coding: utf-8 -*-

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpResponse, Http404
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from ietf.ietfauth.utils import has_role
from ietf.sync import tasks
from ietf.utils.log import log
from ietf.utils.response import permission_denied


@csrf_exempt # external API so we can't expect the other end to have a token
def notify(request, org, notification):
    """Notify us that something has changed on an external site so we need to
    run a sync script."""

    known_orgs = {
        "iana": "IANA",
        }

    if org not in known_orgs:
        raise Http404

    # handle auth, to make it easier for the other end, you can send
    # the username/password as POST parameters instead of having to
    # visit the login page
    user = request.user

    username = request.POST.get("username") or request.GET.get("username")
    password = request.POST.get("password") or request.GET.get("password")

    if username != None and password != None:
        # Used to reject non-https traffic here, but that's now enforced by a domain-wide upgrade
        # from http to https. Django's request.is_secure() is always False now.
        if not user.is_authenticated:
            try:
                user = User.objects.get(username__iexact=username)
            except User.DoesNotExist:
                return HttpResponse("Invalid username/password")

            if not user.check_password(password):
                return HttpResponse("Invalid username/password")

    if not has_role(user, ("Secretariat", known_orgs[org])):
        permission_denied(request, "You do not have the necessary permissions to view this page.")

    known_notifications = {
        "protocols": "an added reference to an RFC at <a href=\"%s\">the IANA protocols page</a>" % settings.IANA_SYNC_PROTOCOLS_URL,
        "changes": "new changes at <a href=\"%s\">the changes JSON dump</a>" % settings.IANA_SYNC_CHANGES_URL,
        }

    if notification not in known_notifications:
        raise Http404

    if request.method == "POST":
        if notification == "changes":
            log("Queuing IANA changes sync from notify view POST")
            # Wrap in on_commit in case a transaction is open
            # (As of 2024-11-08, this only runs in a transaction during tests)
            transaction.on_commit(
                lambda: tasks.iana_changes_update_task.delay()
            )
        elif notification == "protocols":
            log("Queuing IANA protocols sync from notify view POST")
            # Wrap in on_commit in case a transaction is open
            # (As of 2024-11-08, this only runs in a transaction during tests)
            transaction.on_commit(
                lambda: tasks.iana_protocols_update_task.delay()
            )

        return HttpResponse("OK", content_type="text/plain; charset=%s"%settings.DEFAULT_CHARSET)

    return render(request, 'sync/notify.html',
                  dict(org=known_orgs[org],
                       notification=notification,
                       help_text=known_notifications[notification],
                  ))
