# Copyright The IETF Trust 2026, All Rights Reserved
"""Rules and side effects of the profile page, shared by the Django view and the JSON API.

The profile view (ietf.ietfauth.views.profile) and the profile API (ietf.api.views_profile)
MUST call these functions, so the two cannot diverge while both exist.
"""

from unidecode import unidecode

from django.db import models

from ietf.nomcom.models import NomCom
from ietf.person.models import Alias, Email
from ietf.group.models import Role
from ietf.ietfauth.utils import send_new_email_confirmation_request
from ietf.utils.timezone import date_today

PRONOUN_CHOICES = ["he/him", "she/her", "they/them"]
UNKNOWN_EMAIL_ADDRESS_PREFIX = "unknown-email-"

# The values of NomCom volunteer status. They are part of the JSON contract.
NOMCOM_STATUS_VOLUNTEERED = "volunteered"
NOMCOM_STATUS_ALLOW = "allow"
NOMCOM_STATUS_DENY = "deny"
NOMCOM_STATUS_CHOICES = [NOMCOM_STATUS_VOLUNTEERED, NOMCOM_STATUS_ALLOW, NOMCOM_STATUS_DENY]


def get_profile_emails(person):
    """The email addresses the profile page lists, active first and newest first."""
    return (
        Email.objects.filter(person=person)
        .exclude(address__startswith=UNKNOWN_EMAIL_ADDRESS_PREFIX)
        .order_by("-active", "-time")
    )


def get_profile_roles(person):
    """The active roles whose email the person can choose."""
    return Role.objects.filter(person=person, group__state="active").order_by(
        "name__name", "group__name"
    )


def get_role_email_queryset(role):
    """The addresses that a role may use. The person's own, and the one already on the role."""
    return Email.objects.filter(
        models.Q(person=role.person_id) | models.Q(role=role)
    ).distinct()


def format_role_email_label(email):
    """An address as offered for a role, in parentheses when it is inactive."""
    if email.active:
        return email.address
    return "({})".format(email.address)


def format_role_label(role):
    return "%s in %s" % (role.name, role.group.acronym.upper())


def get_nomcom_volunteer_status(person):
    """The current NomCom and whether the person volunteered, may volunteer, or cannot."""
    nomcom = NomCom.objects.filter(group__acronym__icontains=date_today().year).first()
    if nomcom and nomcom.volunteer_set.filter(person=person).exists():
        return nomcom, NOMCOM_STATUS_VOLUNTEERED
    if nomcom and nomcom.is_accepting_volunteers:
        return nomcom, NOMCOM_STATUS_ALLOW
    return nomcom, NOMCOM_STATUS_DENY


def reconstruct_ascii(name):
    """The Latin-only form of a name."""
    return unidecode(name)


def ensure_person_aliases(person):
    """Create the aliases for the person's current names that do not exist yet."""
    existing = set(Alias.objects.filter(person=person).values_list("name", flat=True))
    current = set(
        name
        for name in [
            person.name,
            person.ascii,
            person.ascii_short,
            person.plain_name(),
            person.plain_ascii(),
        ]
        if name
    )
    for name in current - existing:
        Alias.objects.create(person=person, name=name)


def set_emails_state(person, emails, primary_email_address, active_email_addresses):
    """Set which of the person's emails are active, and which one is primary.

    A primary address is always active. A blank origin is set to the username.
    """
    for email in emails:
        email.active = email.address in active_email_addresses
        email.primary = email.address == primary_email_address
        if email.primary and not email.active:
            email.active = True
        if not email.origin:
            email.origin = person.user.username
        email.save()


def set_role_email(role, email):
    """Point a role at an email. Returns True when it changed."""
    if role.email_id == email.pk:
        return False
    role.email = email
    role.save()
    return True


def request_email_confirmations(person, addresses):
    """Send a confirmation request for each non-blank address. Returns the addresses."""
    requested = []
    for address in addresses:
        if not address:
            continue
        requested.append(address)
        send_new_email_confirmation_request(person, address)
    return requested
