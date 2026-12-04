# Copyright The IETF Trust 2026, All Rights Reserved
"""The read model of the profile page, as plain dicts for the serializers in serializers_profile."""

from django.conf import settings
from django.urls import reverse as urlreverse

from ietf.ietfauth.profile_services import (
    PRONOUN_CHOICES,
    nomcom_volunteer_status,
    profile_emails,
    profile_roles,
    role_email_label,
    role_email_queryset,
    role_label,
)
from ietf.person.templatetags.person_filters import is_nomcom_eligible


def profile_details(person):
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


def profile_role(role):
    return {
        "id": role.pk,
        "label": role_label(role),
        "description": "Email to use for %s role in %s" % (role.name, role.group.name),
        "email": role.email_id,
        "email_choices": [
            {"value": email.pk, "label": role_email_label(email)}
            for email in role_email_queryset(role)
        ],
    }


def profile_roles_data(person):
    return [profile_role(role) for role in profile_roles(person).select_related("name", "group")]


def profile_emails_data(person):
    return list(profile_emails(person))


def nomcom_data(person):
    nomcom, status = nomcom_volunteer_status(person)
    if not nomcom:
        return None
    return {"name": nomcom.group.name, "volunteer_status": status}


def profile_links(person):
    document = "ietf.doc.views_doc.document_main"
    return {
        "change_username": urlreverse("ietf.ietfauth.views.change_username"),
        "change_password": urlreverse("ietf.ietfauth.views.change_password"),
        "edit_external_resources": urlreverse("ietf.ietfauth.views.edit_person_externalresources"),
        "nomcom_volunteer": urlreverse("ietf.nomcom.views.volunteer"),
        "public_profile": urlreverse("ietf.person.views.profile", kwargs={"email_or_name": person.name}),
        "rfc8713": urlreverse(document, kwargs={"name": "rfc8713"}),
        "rfc9389": urlreverse(document, kwargs={"name": "rfc9389"}),
    }


def external_resources(person):
    return [
        {"name": resource.name.name, "value": resource.value, "display_name": resource.display_name}
        for resource in person.personextresource_set.select_related("name")
    ]


def profile_data(user):
    person = user.person
    return {
        "username": user.username,
        "person": profile_details(person),
        "emails": profile_emails_data(person),
        "roles": profile_roles_data(person),
        "nomcom": nomcom_data(person),
        "nomcom_eligible": bool(is_nomcom_eligible(person)),
        "support_email": settings.SECRETARIAT_SUPPORT_EMAIL,
        "external_resources": external_resources(person),
        "links": profile_links(person),
    }
