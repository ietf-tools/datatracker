# Copyright The IETF Trust 2026, All Rights Reserved
"""URL patterns for the APIs of the Nuxt front end.

``nuxt_patterns`` is included by ietf.api.urls. ``urlpatterns`` mounts the same patterns under
/api/ so that the OpenAPI schema can be exported for these endpoints only. The export MUST be
run in the dev container whenever the serializers or views change, and MUST be followed by
``npm run api:generate`` in nuxt/ to regenerate the Zod schemas:

    ietf/manage.py spectacular --settings=settings_local --urlconf ietf.api.urls_nuxt \\
        --format openapi-json --file nuxt/openapi/schema.json
"""

from django.urls import include, path

from ietf.api import views_header, views_home

nuxt_patterns = [
    path("anon/v1/_site.json", views_header.SiteView.as_view(), name="ietf.api.header.site"),
    path(
        "anon/v1/group-menu.json",
        views_header.GroupMenuView.as_view(),
        name="ietf.api.header.group-menu",
    ),
    path("my/v1/header.json", views_header.MyHeaderView.as_view(), name="ietf.api.header.my"),
    path("anon/v1/home.json", views_home.HomeView.as_view(), name="ietf.api.home"),
]

urlpatterns = [path("api/", include(nuxt_patterns))]
