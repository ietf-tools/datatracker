# Copyright The IETF Trust 2026, All Rights Reserved
"""Tests for the profile page API."""

from unittest import mock

from django.urls import reverse as urlreverse
from rest_framework import status
from rest_framework.test import APIClient

from ietf.group.factories import RoleFactory
from ietf.person.factories import EmailFactory, PersonFactory
from ietf.person.models import Email
from ietf.utils.test_utils import TestCase


class ProfileApiTests(TestCase):
    client_class = APIClient

    def setUp(self):
        super().setUp()
        self.person = PersonFactory()
        self.sign_in_as(self.person)

    def sign_in_as(self, person):
        self.assertTrue(
            self.client.login(
                username=person.user.username, password=person.user.username + "+password"
            )
        )

    def reverse_profile_url(self, name):
        return urlreverse("ietf.api.profile" + name)

    def test_requires_login(self):
        self.client.logout()
        for name in ("", ".details", ".emails", ".roles", ".new-email", ".ascii-suggestion"):
            response = self.client.get(self.reverse_profile_url(name))
            self.assertIn(response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN), name)

    def test_read(self):
        response = self.client.get(self.reverse_profile_url(""))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("private", response["Cache-Control"])
        data = response.json()
        self.assertEqual(data["username"], self.person.user.username)
        self.assertEqual(data["person"]["name"], self.person.name)
        self.assertEqual(data["person"]["pronoun_choices"], ["he/him", "she/her", "they/them"])
        self.assertFalse(data["person"]["can_edit_biography"])
        self.assertIsNone(data["person"]["photo_url"])
        self.assertIn("support_email_address", data)
        self.assertIn("is_nomcom_eligible", data)
        self.assertEqual(
            [e["address"] for e in data["emails"]], [e.address for e in self.person.email_set.all()][:1]
        )

    def test_details_update(self):
        response = self.client.patch(
            self.reverse_profile_url(".details"), {"name": "Ann Example", "pronouns_selectable": ["she/her"]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        self.person.refresh_from_db()
        self.assertEqual(self.person.name, "Ann Example")
        self.assertEqual(self.person.pronouns_selectable, ["she/her"])
        self.assertTrue(self.person.alias_set.filter(name="Ann Example").exists())

    def test_details_field_error(self):
        response = self.client.patch(self.reverse_profile_url(".details"), {"name": "x@y.org"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = response.json()["errors"][0]
        self.assertEqual(error["attr"], "name")

    def test_details_pronouns_exclusive(self):
        response = self.client.patch(
            self.reverse_profile_url(".details"),
            {"pronouns_selectable": ["he/him"], "pronouns_freetext": "xe/xem"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["errors"][0]["code"], "pronouns_exclusive")

    def test_details_ascii_reconstructed(self):
        response = self.client.patch(
            self.reverse_profile_url(".details"), {"name": "Zoë Müller", "ascii": ""}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        error = response.json()["errors"][0]
        self.assertEqual(error["code"], "ascii_reconstructed")
        self.assertEqual(error["attr"], "ascii")

    def test_biography_needs_role(self):
        response = self.client.patch(self.reverse_profile_url(".details"), {"biography": "Hi"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        RoleFactory(person=self.person, name_id="chair")
        response = self.client.patch(self.reverse_profile_url(".details"), {"biography": "Hi"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)

    def test_ascii_suggestion(self):
        response = self.client.get(self.reverse_profile_url(".ascii-suggestion"), {"name": "Zoë"})
        self.assertEqual(response.json(), {"ascii": "Zoe", "differs_from_name": True})
        response = self.client.get(self.reverse_profile_url(".ascii-suggestion"), {"name": "Zoe"})
        self.assertFalse(response.json()["differs_from_name"])

    def test_emails_update(self):
        second = EmailFactory(person=self.person, active=True)
        primary = self.person.email_set.exclude(pk=second.pk).first()
        response = self.client.put(
            self.reverse_profile_url(".emails"),
            {"primary_email_address": second.address, "active_email_addresses": [second.address]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        second.refresh_from_db()
        primary.refresh_from_db()
        self.assertTrue(second.primary)
        self.assertFalse(primary.primary)
        self.assertFalse(primary.active)

    def test_emails_rejects_foreign_address(self):
        other = EmailFactory()
        mine = self.person.email_set.first()
        response = self.client.put(
            self.reverse_profile_url(".emails"),
            {"primary_email_address": mine.address, "active_email_addresses": [other.address]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["errors"][0]["code"], "unknown_email")

    def test_new_email(self):
        with mock.patch("ietf.ietfauth.profile_services.send_new_email_confirmation_request") as send:
            response = self.client.post(
                self.reverse_profile_url(".new-email"), {"addresses": ["new@example.org"]}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED, response.content)
        self.assertEqual(response.json(), {"requested": ["new@example.org"]})
        send.assert_called_once()

    def test_new_email_invalid(self):
        response = self.client.post(self.reverse_profile_url(".new-email"), {"addresses": ["nope"]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.post(self.reverse_profile_url(".new-email"), {"addresses": []}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_roles_update(self):
        role = RoleFactory(person=self.person, name_id="chair", group__state_id="active")
        other = EmailFactory(person=self.person, active=True)
        response = self.client.put(
            self.reverse_profile_url(".roles"), {"roles": [{"id": role.pk, "email_address": other.address}]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.content)
        role.refresh_from_db()
        self.assertEqual(role.email_id, other.address)

    def test_roles_rejects_foreign_role(self):
        foreign = RoleFactory(name_id="chair", group__state_id="active")
        response = self.client.put(
            self.reverse_profile_url(".roles"),
            {"roles": [{"id": foreign.pk, "email_address": foreign.email_id}]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["errors"][0]["code"], "unknown_role")

    def test_csrf_enforced(self):
        client = APIClient(enforce_csrf_checks=True)
        client.login(username=self.person.user.username, password=self.person.user.username + "+password")
        response = client.patch(self.reverse_profile_url(".details"), {"name": "Ann"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Email.objects.filter(person=self.person).count() > 0, True)
