# Copyright The IETF Trust 2026, All Rights Reserved
"""Serializers for the site header APIs (see ietf.api.header_menu)"""

from drf_spectacular.extensions import OpenApiSerializerExtension
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers


@extend_schema_field(
    {"type": "array", "items": {"$ref": "#/components/schemas/MenuNode"}}
)
class MenuNodeListField(serializers.Field):
    """A list of MenuNodes: the recursive part of MenuNodeSerializer"""

    def to_representation(self, value):
        return MenuNodeSerializer(value, many=True).data


class MenuNodeSerializer(serializers.Serializer):
    """A node in a menu tree

    A node with an href is a link. A node with children and no href is a labelled group.
    The tree is recursive; consumers render it to a limited depth.
    """

    label = serializers.CharField(help_text="Text of the link or group")
    href = serializers.CharField(required=False, help_text="Link destination")
    id = serializers.CharField(
        required=False,
        help_text="Stable identifier, present where per-user items attach",
    )
    children = MenuNodeListField(required=False)


class FooterSerializer(serializers.Serializer):
    links = MenuNodeSerializer(many=True)
    version = serializers.CharField()
    patch = serializers.CharField()
    branch = serializers.CharField()
    git_hash = serializers.CharField()
    bugreport_email = serializers.CharField(allow_null=True)


class SiteResponseSerializer(serializers.Serializer):
    """Site-wide header and footer data, identical for every visitor"""

    menu = MenuNodeSerializer(many=True)
    user_menu = MenuNodeSerializer()
    footer = FooterSerializer()


class GroupMenuResponseSerializer(serializers.Serializer):
    """Group flyouts, keyed by the id of the parent node in the site menu"""

    def to_representation(self, instance):
        return {
            parent_id: MenuNodeSerializer(nodes, many=True).data
            for parent_id, nodes in instance.items()
        }


class GroupMenuResponseSchema(OpenApiSerializerExtension):
    """Describe GroupMenuResponse as an object with arbitrary keys, each a list of MenuNodes"""

    target_class = "ietf.api.serializers_header.GroupMenuResponseSerializer"

    def map_serializer(self, auto_schema, direction):
        menu_node = auto_schema.resolve_serializer(MenuNodeSerializer, direction)
        return {
            "type": "object",
            "description": "Group flyouts, keyed by the id of the parent node in the site menu",
            "additionalProperties": {"type": "array", "items": menu_node.ref},
        }


class SignOutSerializer(serializers.Serializer):
    action = serializers.CharField(help_text="URL to POST the sign out form to")
    csrf_token = serializers.CharField(help_text="CSRF token to send with the POST")


class MyHeaderResponseSerializer(serializers.Serializer):
    """Header data that depends on who is signed in. Never shared between users."""

    authenticated = serializers.BooleanField()
    username = serializers.CharField(allow_null=True)
    display_name = serializers.CharField(allow_null=True)
    user_menu = MenuNodeSerializer(
        allow_null=True,
        help_text="Replaces the anonymous user_menu from the site data",
    )
    items = serializers.DictField(
        child=MenuNodeSerializer(many=True),
        help_text="Nodes to append to the children of the site menu node with that id",
    )
    sign_out = SignOutSerializer(allow_null=True)
