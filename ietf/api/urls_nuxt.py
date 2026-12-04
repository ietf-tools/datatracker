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

from ietf.api import views_header, views_home, views_profile

nuxt_patterns = [
    path("anon/v1/_site.json", views_header.SiteView.as_view(), name="ietf.api.header.site"),
    path(
        "anon/v1/group-menu.json",
        views_header.GroupMenuView.as_view(),
        name="ietf.api.header.group-menu",
    ),
    path("my/v1/header.json", views_header.MyHeaderView.as_view(), name="ietf.api.header.my"),
    path("anon/v1/home.json", views_home.HomeView.as_view(), name="ietf.api.home"),
    path("my/v1/accounts/profile.json", views_profile.ProfileView.as_view(), name="ietf.api.profile"),
    path(
        "my/v1/accounts/profile/details/",
        views_profile.ProfileDetailsView.as_view(),
        name="ietf.api.profile.details",
    ),
    path(
        "my/v1/accounts/profile/ascii-suggestion/",
        views_profile.AsciiSuggestionView.as_view(),
        name="ietf.api.profile.ascii-suggestion",
    ),
    path(
        "my/v1/accounts/profile/emails/",
        views_profile.ProfileEmailsView.as_view(),
        name="ietf.api.profile.emails",
    ),
    path(
        "my/v1/accounts/profile/new-email/",
        views_profile.NewEmailsView.as_view(),
        name="ietf.api.profile.new-email",
    ),
    path(
        "my/v1/accounts/profile/roles/",
        views_profile.ProfileRolesView.as_view(),
        name="ietf.api.profile.roles",
    ),
]

urlpatterns = [path("api/", include(nuxt_patterns))]
