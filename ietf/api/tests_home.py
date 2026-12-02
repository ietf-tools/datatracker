# Copyright The IETF Trust 2026, All Rights Reserved
"""Tests for the home page API."""

from django.urls import reverse as urlreverse
from rest_framework.test import APIClient

from ietf.doc.views_search import SearchForm
from ietf.group.factories import GroupFactory, RoleFactory
from ietf.person.factories import PersonFactory
from ietf.utils.test_utils import TestCase

URL = "/api/anon/v1/home.json"
OPTION_LISTS = ("document_types", "areas", "streams", "iesg_states", "iesg_substates", "irtf_states")


class HomeApiTests(TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.area = GroupFactory(type_id="area", acronym="tst", name="Test Area")
        self.ad = PersonFactory(name="Alex Director")
        RoleFactory(group=self.area, person=self.ad, name_id="ad")

    def values(self, options):
        return [o["value"] for o in options]

    def test_url_name(self):
        self.assertEqual(urlreverse("ietf.api.home"), URL)

    def test_shape(self):
        r = self.client.get(URL)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(set(data), set(OPTION_LISTS) | {"area_directors"})
        for name in OPTION_LISTS:
            for option in data[name]:
                self.assertEqual(set(option), {"value", "label"}, name)
                self.assertIsInstance(option["value"], str)
                self.assertNotEqual(option["value"], "", name)
        self.assertEqual([g["label"] for g in data["area_directors"]], ["Active", "Inactive"])

    def test_options_match_the_search_form(self):
        data = self.client.get(URL).json()
        form_fields = SearchForm().fields
        self.assertEqual(
            self.values(data["areas"]),
            [str(pk) for pk, _ in form_fields["area"].choices if str(pk)],
        )
        self.assertIn(str(self.area.pk), self.values(data["areas"]))
        self.assertIn("Test Area", [o["label"] for o in data["areas"]])

    def test_active_ad_is_listed(self):
        data = self.client.get(URL).json()
        active = next(g for g in data["area_directors"] if g["label"] == "Active")
        self.assertIn(str(self.ad.pk), self.values(active["options"]))

    def test_document_types_exclude_those_with_their_own_checkbox(self):
        slugs = self.values(self.client.get(URL).json()["document_types"])
        for excluded in ("draft", "rfc", "bcp", "std", "fyi", "liai-att"):
            self.assertNotIn(excluded, slugs)
        self.assertIn("slides", slugs)

    def test_substates_include_no_substate(self):
        values = self.values(self.client.get(URL).json()["iesg_substates"])
        self.assertIn("0", values)

    def test_anonymous_and_cacheable(self):
        person = PersonFactory()
        self.client.force_authenticate(user=person.user)
        anonymous = APIClient().get(URL)
        signed_in = self.client.get(URL)
        self.assertEqual(signed_in.content, anonymous.content)
        self.assertIn("public", anonymous.headers["Cache-Control"])
        self.assertNotIn("Cookie", anonymous.headers.get("Vary", ""))
