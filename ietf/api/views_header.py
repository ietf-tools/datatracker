# Copyright The IETF Trust 2026, All Rights Reserved
"""Site header APIs: anonymous site and group menu data, and per-user menu data."""

from django.conf import settings
from django.middleware.csrf import get_token
from django.urls import reverse as urlreverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import extend_schema
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ietf.api import header_menu
from ietf.api.serializers_header import (
    GroupMenuResponseSerializer,
    MyHeaderResponseSerializer,
    SiteResponseSerializer,
)

ANONYMOUS_MAX_AGE_SECONDS = 30 * 60


class AnonymousHeaderAPIView(APIView):
    """Base for anonymous views that shared caches may store.

    No authentication is attempted, so the response cannot depend on the user.
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    # Plain AutoSchema. These views take no input, so they need no standard error responses.
    schema = AutoSchema()


@method_decorator(cache_control(public=True, max_age=ANONYMOUS_MAX_AGE_SECONDS), name="get")
@extend_schema(
    responses=SiteResponseSerializer,
    description=(
        "Menus and footer data that are identical for every visitor, so shared caches "
        "may store the response."
    ),
)
class SiteView(AnonymousHeaderAPIView):
    def get(self, request):
        response_data = {
            "menu": header_menu.build_site_menu(),
            "user_menu": header_menu.build_anonymous_user_menu(),
            "footer": header_menu.build_footer_info(settings.BUG_REPORT_EMAIL),
        }
        return Response(SiteResponseSerializer(response_data).data)


@method_decorator(cache_control(public=True, max_age=ANONYMOUS_MAX_AGE_SECONDS), name="get")
@extend_schema(
    responses=GroupMenuResponseSerializer,
    description=(
        "The groups under each parent in the Groups menu, keyed by parent node id. "
        "Identical for every visitor."
    ),
)
class GroupMenuView(AnonymousHeaderAPIView):
    def get(self, request):
        return Response(GroupMenuResponseSerializer(header_menu.build_group_menus_by_parent_id()).data)


@method_decorator(cache_control(private=True, no_store=True), name="get")
@extend_schema(
    responses=MyHeaderResponseSerializer,
    description=(
        "Menu items and details that depend on the signed-in user. Not cached. "
        "An anonymous visitor gets is_authenticated=false."
    ),
)
class MyHeaderView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    schema = AutoSchema()

    def get(self, request):
        user = request.user
        if not user.is_authenticated:
            response_data = {
                "is_authenticated": False,
                "username": None,
                "display_name": None,
                "user_menu": None,
                "items": {},
                "sign_out": None,
            }
        else:
            person = getattr(user, "person", None)
            username = header_menu.get_username_without_domain(user)
            response_data = {
                "is_authenticated": True,
                "username": username,
                "display_name": person.name if person else username,
                "user_menu": header_menu.build_authenticated_user_menu(user),
                "items": header_menu.build_user_menu_items_by_node_id(user),
                "sign_out": {
                    "post_url": urlreverse("django.contrib.auth.views.logout"),
                    "csrf_token": get_token(request._request),
                },
            }
        return Response(MyHeaderResponseSerializer(response_data).data)
