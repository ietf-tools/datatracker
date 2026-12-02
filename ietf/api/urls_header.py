# Copyright The IETF Trust 2026, All Rights Reserved
"""URL patterns for the site header APIs

``header_patterns`` is included by ietf.api.urls. ``urlpatterns`` mounts the same
patterns under /api/ so the schema for just these endpoints can be exported:

    ietf/manage.py spectacular --urlconf ietf.api.urls_header \\
        --format openapi-json --file nuxt/openapi/schema.json
"""

from django.urls import include, path

from ietf.api import views_header

header_patterns = [
    path("anon/v1/_site.json", views_header.SiteView.as_view(), name="ietf.api.header.site"),
    path(
        "anon/v1/group-menu.json",
        views_header.GroupMenuView.as_view(),
        name="ietf.api.header.group-menu",
    ),
    path("my/v1/header.json", views_header.MyHeaderView.as_view(), name="ietf.api.header.my"),
]

urlpatterns = [path("api/", include(header_patterns))]
