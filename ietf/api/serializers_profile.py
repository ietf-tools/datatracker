# Copyright The IETF Trust 2026, All Rights Reserved
"""Serializers for the profile page API (see ietf.api.views_profile)."""

from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail

from django.core.exceptions import ValidationError as DjangoValidationError

from ietf.ietfauth.profile_services import (
    PRONOUN_CHOICES,
    profile_emails,
    profile_roles,
    reconstruct_ascii,
    role_email_queryset,
    ensure_person_aliases,
)
from ietf.ietfauth.validators import clean_ascii_name, clean_full_name, is_allowed_address
from ietf.person.models import Person
from ietf.person.serializers import EmailSerializer

ASCII_RECONSTRUCTED = (
    "Name contained non-ASCII characters, and was automatically reconstructed using only Latin "
    "characters. Check the result - if you are happy, submit again."
)
PRONOUNS_EXCLUSIVE = (
    "Either select from the pronoun checkboxes or provide a custom value, but not both"
)


def _field_error(field, message, code):
    return serializers.ValidationError({field: [ErrorDetail(message, code=code)]})


def _clean(cleaner, value):
    """Run a Django validator that raises ValidationError as a DRF validation error."""
    try:
        return cleaner(value)
    except DjangoValidationError as error:
        raise serializers.ValidationError(error.messages)


class ProfileDetailsSerializer(serializers.Serializer):
    name = serializers.CharField()
    plain = serializers.CharField()
    ascii = serializers.CharField(help_text="Blank when it equals the name")
    ascii_short = serializers.CharField(allow_null=True)
    pronouns_selectable = serializers.ListField(child=serializers.CharField())
    pronoun_choices = serializers.ListField(
        child=serializers.CharField(), help_text="The pronouns offered as checkboxes"
    )
    pronouns_freetext = serializers.CharField(allow_null=True)
    biography = serializers.CharField()
    can_edit_biography = serializers.BooleanField(
        help_text="Only people who hold a role have a biography"
    )
    photo_url = serializers.CharField(allow_null=True)


class ProfileDetailsChangeSerializer(serializers.ModelSerializer):
    """Changes to the personal details. The request context MUST hold the person."""

    pronouns_selectable = serializers.ListField(
        child=serializers.ChoiceField(choices=PRONOUN_CHOICES), required=False
    )
    pronouns_freetext = serializers.CharField(
        max_length=30, allow_blank=True, allow_null=True, required=False
    )

    class Meta:
        model = Person
        fields = [
            "name",
            "plain",
            "ascii",
            "ascii_short",
            "pronouns_selectable",
            "pronouns_freetext",
            "biography",
        ]
        extra_kwargs = {
            "ascii": {"required": False, "allow_blank": True},
            "ascii_short": {"required": False, "allow_blank": True, "allow_null": True},
        }

    def validate_name(self, value):
        return _clean(clean_full_name, value)

    def validate_ascii(self, value):
        if not value.strip():
            return value
        return _clean(clean_ascii_name, value)

    def validate_ascii_short(self, value):
        if not value:
            return value
        return _clean(clean_ascii_name, value)

    def validate_pronouns_freetext(self, value):
        return value or None

    def validate(self, attrs):
        person = self.context["person"]
        if "biography" in attrs and not person.role_set.exists():
            raise _field_error(
                "biography", "Only people who hold a role have a biography.", "biography_not_allowed"
            )
        self._reconstruct_blank_ascii(person, attrs)
        selectable = attrs.get("pronouns_selectable", person.pronouns_selectable)
        freetext = attrs.get("pronouns_freetext", person.pronouns_freetext)
        if selectable and freetext:
            raise _field_error("pronouns_freetext", PRONOUNS_EXCLUSIVE, "pronouns_exclusive")
        return attrs

    def _reconstruct_blank_ascii(self, person, attrs):
        """A blank ASCII name is the name itself, unless the name is not ASCII.

        The person has to confirm a reconstructed Latin form, as on the Django form.
        """
        if "ascii" not in attrs or attrs["ascii"].strip():
            return
        name = attrs.get("name", person.name)
        reconstructed = reconstruct_ascii(name)
        if reconstructed != name:
            raise _field_error("ascii", ASCII_RECONSTRUCTED, "ascii_reconstructed")
        attrs["ascii"] = reconstructed

    def update(self, instance, validated_data):
        person = super().update(instance, validated_data)
        ensure_person_aliases(person)
        return person


class AsciiSuggestionQuerySerializer(serializers.Serializer):
    name = serializers.CharField()


class AsciiSuggestionSerializer(serializers.Serializer):
    ascii = serializers.CharField()
    differs = serializers.BooleanField(help_text="The Latin form is not the name itself")


class ProfileEmailSerializer(EmailSerializer):
    """An email address of the person, without the person field of EmailSerializer."""

    class Meta(EmailSerializer.Meta):
        fields = ["address", "primary", "active", "origin"]


class EmailsChangeSerializer(serializers.Serializer):
    """Which addresses are active and which is primary. The context MUST hold the person."""

    primary_email = serializers.CharField(allow_blank=True)
    active_emails = serializers.ListField(child=serializers.CharField(), allow_empty=True)

    def validate(self, attrs):
        known = {email.address for email in profile_emails(self.context["person"])}
        unknown = [address for address in attrs["active_emails"] if address not in known]
        if unknown:
            raise _field_error(
                "active_emails", "Not one of your addresses: %s" % ", ".join(unknown), "unknown_email"
            )
        primary = attrs["primary_email"]
        if known and primary not in known:
            raise _field_error("primary_email", "Choose one of your addresses.", "unknown_email")
        return attrs


class EmailsResponseSerializer(serializers.Serializer):
    emails = ProfileEmailSerializer(many=True)


class NewEmailsChangeSerializer(serializers.Serializer):
    addresses = serializers.ListField(
        child=serializers.EmailField(validators=[is_allowed_address]), allow_empty=False
    )


class NewEmailsResponseSerializer(serializers.Serializer):
    requested = serializers.ListField(
        child=serializers.CharField(),
        help_text="The addresses that were asked to confirm. Does not say which already existed.",
    )


class RoleEmailOptionSerializer(serializers.Serializer):
    value = serializers.CharField(help_text="The address to submit")
    label = serializers.CharField(help_text="The address, in parentheses when it is inactive")


class ProfileRoleSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    label = serializers.CharField()
    description = serializers.CharField()
    email = serializers.CharField()
    email_choices = RoleEmailOptionSerializer(many=True)


class RoleEmailAssignmentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.CharField()


class RolesChangeSerializer(serializers.Serializer):
    """The email of each listed role. Roles that are not listed are unchanged. The context MUST hold the person."""

    roles = RoleEmailAssignmentSerializer(many=True)

    def validate_roles(self, assignments):
        roles = {role.pk: role for role in profile_roles(self.context["person"])}
        seen = set()
        resolved = []
        for index, assignment in enumerate(assignments):
            role = roles.get(assignment["id"])
            if role is None or assignment["id"] in seen:
                raise _field_error(
                    "roles", "Role %s is not one of your roles, or is listed twice." % assignment["id"], "unknown_role"
                )
            seen.add(assignment["id"])
            email = role_email_queryset(role).filter(address=assignment["email"]).first()
            if email is None:
                raise _field_error(
                    "roles", "%s is not available for role %s." % (assignment["email"], role.pk), "unknown_email"
                )
            resolved.append((role, email))
        self._resolved = resolved
        return assignments

    @property
    def resolved(self):
        """The (role, email) pairs of validated data."""
        return self._resolved


class RolesResponseSerializer(serializers.Serializer):
    roles = ProfileRoleSerializer(many=True)


class NomComStatusSerializer(serializers.Serializer):
    name = serializers.CharField()
    volunteer_status = serializers.ChoiceField(choices=["volunteered", "allow", "deny"])


class ExternalResourceSerializer(serializers.Serializer):
    name = serializers.CharField()
    value = serializers.CharField()
    display_name = serializers.CharField(allow_blank=True)


class ProfileLinksSerializer(serializers.Serializer):
    change_username = serializers.CharField()
    change_password = serializers.CharField()
    edit_external_resources = serializers.CharField()
    nomcom_volunteer = serializers.CharField()
    public_profile = serializers.CharField(allow_null=True)
    rfc8713 = serializers.CharField()
    rfc9389 = serializers.CharField()


class ProfileResponseSerializer(serializers.Serializer):
    username = serializers.CharField()
    person = ProfileDetailsSerializer()
    emails = ProfileEmailSerializer(many=True)
    roles = ProfileRoleSerializer(many=True)
    nomcom = NomComStatusSerializer(allow_null=True)
    nomcom_eligible = serializers.BooleanField()
    support_email = serializers.CharField()
    external_resources = ExternalResourceSerializer(many=True)
    links = ProfileLinksSerializer()
