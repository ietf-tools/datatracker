# Copyright The IETF Trust 2007-2020, All Rights Reserved
# -*- coding: utf-8 -*-


from django.conf import settings
from django.db import connection
from django.db.utils import OperationalError
from django.shortcuts import render
from django.utils.cache import cc_delim_re
from django.http import HttpResponsePermanentRedirect
from ietf.utils.http import is_safe_next_url
from ietf.utils.log import log, exc_parts
from ietf.utils.mail import log_smtp_exception
from opentelemetry.propagate import inject
import re
import smtplib
import unicodedata


def sql_log_middleware(get_response):
    def sql_log(request):
        response = get_response(request)
        for q in connection.queries:
            if re.match("(update|insert)", q["sql"], re.IGNORECASE):
                log(q["sql"])
        return response

    return sql_log


class SMTPExceptionMiddleware(object):
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, smtplib.SMTPException):
            (extype, value, tb) = log_smtp_exception(exception)
            return render(
                request,
                "email_failed.html",
                {"exception": extype, "args": value, "traceback": "".join(tb)},
            )
        return None


class Utf8ExceptionMiddleware(object):
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, OperationalError):
            extype, e, tb = exc_parts()
            if e.args[0] == 1366:
                log("Database 4-byte utf8 exception: %s: %s" % (extype, e))
                return render(
                    request,
                    "utf8_4byte_failed.html",
                    {"exception": extype, "args": e.args, "traceback": "".join(tb)},
                )
        return None


def redirect_trailing_period_middleware(get_response):
    def redirect_trailing_period(request):
        response = get_response(request)
        if response.status_code == 404 and request.path.endswith("."):
            path = request.path.rstrip(".")
            # A path such as "//evil.example.com." would otherwise redirect off-site
            if is_safe_next_url(path):
                return HttpResponsePermanentRedirect(path)
        return response

    return redirect_trailing_period


def unicode_nfkc_normalization_middleware(get_response):
    def unicode_nfkc_normalization(request):
        """Do Unicode NFKC normalization to turn ligatures into individual characters.
        This was prompted by somebody actually requesting an url for /wg/ipfix/charter
        where the 'fi' was composed of an \\ufb01 ligature...

        There are probably other elements of a request which may need this normalization
        too, but let's put that in as it comes up, rather than guess ahead.
        """
        request.META["PATH_INFO"] = unicodedata.normalize(
            "NFKC", request.META["PATH_INFO"]
        )
        request.path_info = unicodedata.normalize("NFKC", request.path_info)
        response = get_response(request)
        return response

    return unicode_nfkc_normalization


ANONYMOUS_API_PATH_PREFIX = "/api/anon/"


def anonymous_api_middleware(get_response):
    """Strips session state from the anonymous API responses so shared caches can serve every user.

    These views do not read the session. SESSION_SAVE_EVERY_REQUEST still adds ``Vary: Cookie``
    and a refreshed session cookie to any request that carries a session cookie. This middleware
    removes both. It MUST precede SessionMiddleware in MIDDLEWARE so that it sees the response
    after SessionMiddleware has modified it.
    """

    def strip_session_state(request):
        response = get_response(request)
        if request.path.startswith(ANONYMOUS_API_PATH_PREFIX):
            for cookie_name in (settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME):
                response.cookies.pop(cookie_name, None)
            remaining_vary_headers = [
                header
                for header in cc_delim_re.split(response.headers.get("Vary", ""))
                if header and header.lower() != "cookie"
            ]
            if remaining_vary_headers:
                response.headers["Vary"] = ", ".join(remaining_vary_headers)
            else:
                del response.headers["Vary"]
        return response

    return strip_session_state


def is_authenticated_header_middleware(get_response):
    """Middleware to add an is-authenticated header to the response"""
    def add_header(request):
        response = get_response(request)
        # Skipped for the anonymous APIs, because reading request.user loads the session.
        if not request.path.startswith(ANONYMOUS_API_PATH_PREFIX):
            response["X-Datatracker-Is-Authenticated"] = "yes" if request.user.is_authenticated else "no"
        return response

    return add_header

def add_otel_traceparent_header(get_response):
    """Middleware to add the OpenTelemetry traceparent id header to the response"""
    def add_header(request):
        response = get_response(request)
        inject(response)
        return response

    return add_header
