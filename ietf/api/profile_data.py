# Copyright The IETF Trust 2026, All Rights Reserved
"""The read model of the profile page, as plain dicts for the serializers in serializers_profile."""

from django.conf import settings
from django.urls import reverse as urlreverse

from ietf.ietfauth.profile_services import (
    PRONOUN_CHOICES,
    get_nomcom_volunteer_status,
    get_profile_emails,
    get_profile_roles,
    format_role_email_label,
    get_role_email_queryset,
    format_role_label,
)
from ietf.person.templatetags.person_filters import is_nomcom_eligible

# RFCs that the profile page links to. The JSON keys keep the RFC numbers.
NOMCOM_RFC_DOC_NAME = "rfc8713"
NOMCOM_VOLUNTEER_RFC_DOC_NAME = "rfc9389"


def build_profile_details(person):
    """The editable details. A blank ASCII name is shown when it equals the name, as in the form."""
    ascii_name = person.ascii
    if ascii_name == person.name:
        ascii_name = ""
    return {
        "name": person.name,
        "plain": person.plain,
        "ascii": ascii_name,
        "ascii_short": person.ascii_short,
        "pronouns_selectable": person.pronouns_selectable or [],
        "pronoun_choices": PRONOUN_CHOICES,
        "pronouns_freetext": person.pronouns_freetext,
        "biography": person.biography,
        "can_edit_biography": person.role_set.exists(),
        "photo_url": person.photo.url if person.photo else None,
    }


def build_profile_role(role):
    return {
        "id": role.pk,
        "label": format_role_label(role),
        "description": "Email to use for %s role in %s" % (role.name, role.group.name),
        "email_address": role.email_id,
        "email_choices": [
            {"value": email.pk, "label": format_role_email_label(email)}
            for email in get_role_email_queryset(role)
        ],
    }


def build_profile_roles(person):
    return [build_profile_role(role) for role in get_profile_roles(person).select_related("name", "group")]


def build_profile_emails(person):
    return list(get_profile_emails(person))


def build_nomcom_status(person):
    nomcom, status = get_nomcom_volunteer_status(person)
    if not nomcom:
        return None
    return {"name": nomcom.group.name, "volunteer_status": status}


def build_profile_links(person):
    document_main_url_name = "ietf.doc.views_doc.document_main"
    return {
        "change_username_path": urlreverse("ietf.ietfauth.views.change_username"),
        "change_password_path": urlreverse("ietf.ietfauth.views.change_password"),
        "edit_external_resources_path": urlreverse("ietf.ietfauth.views.edit_person_externalresources"),
        "nomcom_volunteer_path": urlreverse("ietf.nomcom.views.volunteer"),
        "public_profile_path": urlreverse("ietf.person.views.profile", kwargs={"email_or_name": person.name}),
        "rfc8713_path": urlreverse(document_main_url_name, kwargs={"name": NOMCOM_RFC_DOC_NAME}),
        "rfc9389_path": urlreverse(document_main_url_name, kwargs={"name": NOMCOM_VOLUNTEER_RFC_DOC_NAME}),
    }


def build_external_resources(person):
    return [
        {"name": resource.name.name, "value": resource.value, "display_name": resource.display_name}
        for resource in person.personextresource_set.select_related("name")
    ]


def build_profile_response(user):
    person = user.person
    return {
        "username": user.username,
        "person": build_profile_details(person),
        "emails": build_profile_emails(person),
        "roles": build_profile_roles(person),
        "nomcom": build_nomcom_status(person),
        "is_nomcom_eligible": bool(is_nomcom_eligible(person)),
        "support_email_address": settings.SECRETARIAT_SUPPORT_EMAIL,
        "external_resources": build_external_resources(person),
        "links": build_profile_links(person),
    }
