# Copyright The IETF Trust 2026, All Rights Reserved
"""Data for the Nuxt home page, which is the document search form."""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from ietf.api.views_header import ANONYMOUS_MAX_AGE_SECONDS, AnonymousHeaderAPIView
from ietf.doc.templatetags.ietf_filters import capfirst_allcaps
from ietf.doc.views_search import SearchForm


class OptionSerializer(serializers.Serializer):
    value = serializers.CharField(help_text="Value to submit")
    label = serializers.CharField(help_text="Text to show")


class OptionGroupSerializer(serializers.Serializer):
    label = serializers.CharField()
    options = OptionSerializer(many=True)


class HomeResponseSerializer(serializers.Serializer):
    """Choices for the document search form. Each list is the choice list of the SearchForm field of the same purpose."""

    document_types = OptionSerializer(many=True, help_text="Additional document types")
    areas = OptionSerializer(many=True)
    streams = OptionSerializer(many=True)
    area_directors = OptionGroupSerializer(many=True, help_text="Active ADs, then inactive ADs")
    iesg_states = OptionSerializer(many=True)
    iesg_substates = OptionSerializer(many=True)
    irtf_states = OptionSerializer(many=True)


def _build_option_dicts(choices):
    """Option dicts for a form field's choices, without the empty "any" choice."""
    return [{"value": str(value), "label": str(label)} for value, label in choices if str(value) != ""]


def build_home_response():
    """Choices for the search form, taken from SearchForm so the two cannot disagree."""
    fields = SearchForm().fields
    # SearchForm lists the "any AD" choice, the active ADs, a separator_index with an empty value,
    # then the inactive ADs.
    choices = list(fields["ad"].choices)
    separator_index = next(i for i, (value, _) in enumerate(choices) if i > 0 and value == "")
    return {
        "document_types": [
            {"value": str(value), "label": capfirst_allcaps(str(label))}
            for value, label in fields["doctypes"].choices
        ],
        "areas": _build_option_dicts(fields["area"].choices),
        "streams": _build_option_dicts(fields["stream"].choices),
        "area_directors": [
            {"label": "Active", "options": _build_option_dicts(choices[:separator_index])},
            {"label": "Inactive", "options": _build_option_dicts(choices[separator_index + 1 :])},
        ],
        "iesg_states": _build_option_dicts(fields["state"].choices),
        "iesg_substates": _build_option_dicts(fields["substate"].choices),
        "irtf_states": _build_option_dicts(fields["irtfstate"].choices),
    }


@method_decorator(cache_control(public=True, max_age=ANONYMOUS_MAX_AGE_SECONDS), name="get")
@extend_schema(
    responses=HomeResponseSerializer,
    description=(
        "Choices for the document search form on the home page. Identical for every "
        "visitor, so shared caches may store the response."
    ),
)
class HomeView(AnonymousHeaderAPIView):
    def get(self, request):
        return Response(HomeResponseSerializer(build_home_response()).data)
