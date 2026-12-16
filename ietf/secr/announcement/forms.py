# Copyright The IETF Trust 2013-2020, All Rights Reserved
# -*- coding: utf-8 -*-


from django import forms

from ietf.group.models import Group, Role
from ietf.utils.html import unescape
from ietf.ietfauth.utils import has_role
from ietf.message.models import Message, AnnouncementFrom
from ietf.utils.fields import MultiEmailField
from ietf.utils.mail import is_valid_email

# ---------------------------------------------
# Globals
# ---------------------------------------------

TO_LIST = (
    "IETF Announcement List <ietf-announce@ietf.org>",
    "I-D Announcement List <i-d-announce@ietf.org>",
    "RFP Announcement List <rfp-announce@ietf.org>",
    "The IESG <iesg@ietf.org>",
    "Working Group Chairs <wgchairs@ietf.org>",
    "BOF Chairs <bofchairs@ietf.org>",
    "Other...",
)

# ---------------------------------------------
# Helper Functions
# ---------------------------------------------


def get_from_choices(user):
    """
    This function returns a choices tuple containing
    all the Announced From choices.  Including
    leadership chairs and other entities.
    """
    addresses = []
    if has_role(user, "Secretariat"):
        addresses = (
            AnnouncementFrom.objects.values_list("address", flat=True)
            .order_by("address")
            .distinct()
        )
    else:
        for role in user.person.role_set.all():
            addresses.extend(
                AnnouncementFrom.objects.filter(name=role.name, group=role.group)
                .values_list("address", flat=True)
                .order_by("address")
            )

    nomcom_choices = get_nomcom_choices(user)
    if nomcom_choices:
        addresses = list(addresses) + nomcom_choices

    choices = list(zip(addresses, addresses))
    if len(choices) > 1:
        choices.insert(0, ("", "(Choose an option)"))
    return choices


def get_nomcom_choices(user):
    """
    Returns the list of nomcom email addresses for given user
    """
    nomcoms = Role.objects.filter(
        name="chair",
        group__acronym__startswith="nomcom",
        group__state="active",
        group__type="nomcom",
        person=user.person,
    )
    addresses = []
    for nomcom in nomcoms:
        year = nomcom.group.acronym[-4:]
        addresses.append("NomCom Chair %s <nomcom-chair-%s@ietf.org>" % (year, year))

    return addresses


def get_to_choices():
    return list(zip(TO_LIST, TO_LIST))


# ---------------------------------------------
# Forms
# ---------------------------------------------


class AnnounceForm(forms.ModelForm):
    nomcom = forms.ModelChoiceField(
        queryset=Group.objects.filter(
            acronym__startswith="nomcom", type="nomcom", state="active"
        ),
        required=False,
    )
    to_custom = MultiEmailField(required=False)

    class Meta:
        model = Message
        fields = (
            "nomcom",
            "to",
            "to_custom",
            "frm",
            "cc",
            "bcc",
            "reply_to",
            "subject",
            "body",
        )
        labels = {"frm": "From"}
        help_texts = {
            "to": "Select name OR select Other... and enter email below",
            "cc": "Use comma separated lists for emails (Cc, Bcc, Reply To)",
        }

    def __init__(self, *args, **kwargs):
        if "hidden" in kwargs:
            self.hidden = kwargs.pop("hidden")
        else:
            self.hidden = False
        user = kwargs.pop("user")
        person = user.person
        super(AnnounceForm, self).__init__(*args, **kwargs)
        self.to_choices = get_to_choices()
        self.frm_choices = get_from_choices(user)
        self.fields["to"].widget = forms.Select(choices=self.to_choices)
        self.fields["frm"].widget = forms.Select(choices=self.frm_choices)
        self.fields["reply_to"].required = True
        # nomcom field is defined declaratively so label and help_text must be set here
        self.fields["nomcom"].label = "NomCom message:"
        self.fields["nomcom"].help_text = (
            "If this is a NomCom announcement specify which NomCom group here"
        )
        nomcom_roles = person.role_set.filter(
            group__in=self.fields["nomcom"].queryset, name="chair"
        )
        secr_roles = person.role_set.filter(group__acronym="secretariat", name="secr")
        if nomcom_roles:
            self.initial["nomcom"] = nomcom_roles[0].group.pk
        if not secr_roles:
            # others can only mark a message as being for a NomCom they chair
            self.fields["nomcom"].queryset = self.fields["nomcom"].queryset.filter(
                pk__in=[role.group_id for role in nomcom_roles]
            )
        if not nomcom_roles and not secr_roles:
            self.fields["nomcom"].widget = forms.HiddenInput()

        if self.hidden:
            for key in list(self.fields.keys()):
                self.fields[key].widget = forms.HiddenInput()

    def _clean_choice(self, field_name, choices):
        """The To and From widgets are selects, so only their options are valid"""
        value = self.cleaned_data[field_name]
        allowed = {choice for choice, _ in choices if choice}
        if value not in allowed and unescape(value) not in allowed:
            raise forms.ValidationError(
                "Select a valid choice. That choice is not one of the available choices.",
                "invalid_choice",
            )
        return value

    def clean_to(self):
        return self._clean_choice("to", self.to_choices)

    def clean_frm(self):
        return self._clean_choice("frm", self.frm_choices)

    def clean_cc(self):
        cc_data = self.cleaned_data["cc"]
        cc = [addr.strip() for addr in cc_data.split(",") if addr.strip()]
        errors = [
            forms.ValidationError(
                "Invalid address: %(addr)s", "invalid_cc", {"addr": addr}
            )
            for addr in cc
            if not is_valid_email(addr)
        ]
        if errors:
            raise forms.ValidationError(errors)
        return cc_data

    def clean(self):
        super(AnnounceForm, self).clean()
        data = self.cleaned_data
        if self.errors:
            return self.cleaned_data

        if data.get("to") == "Other..." and data.get("to_custom", []) == []:
            self.add_error(
                None, forms.ValidationError('Must specify a "To" address', "empty_to")
            )

        for k in [
            "to",
            "frm",
            "cc",
        ]:
            data[k] = unescape(data[k])

        return data

    def save(self, *args, **kwargs):
        user = kwargs.pop("user")
        message = super(AnnounceForm, self).save(commit=False)
        message.by = user.person
        if self.cleaned_data["to"] == "Other...":
            message.to = self.cleaned_data["to_custom"]
        if kwargs["commit"]:
            message.save()

        # handle nomcom message
        nomcom = self.cleaned_data.get("nomcom", False)
        if nomcom:
            message.related_groups.add(nomcom)

        return message
