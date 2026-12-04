# Copyright The IETF Trust 2026, All Rights Reserved
"""Tests for the site header APIs."""

from urllib.parse import quote
import json

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse as urlreverse
from rest_framework.test import APIClient

from ietf.group.factories import GroupFactory, RoleFactory
from ietf.person.factories import PersonFactory
from ietf.utils.test_utils import TestCase

NODE_KEYS = {"label", "href", "id", "children"}


def collect_nodes(nodes):
    """Yields every node in a list of menu nodes, depth first."""
    for n in nodes:
        yield n
        yield from collect_nodes(n.get("children", []))


def labels(nodes):
    return {n["label"] for n in collect_nodes(nodes)}


def node_ids(nodes):
    return {n["id"] for n in collect_nodes(nodes) if "id" in n}


class HeaderApiTestCase(TestCase):
    client_class = APIClient

    def assertNodes(self, nodes):
        """Every node has a string label and only the known optional keys."""
        self.assertIsInstance(nodes, list)
        for n in collect_nodes(nodes):
            self.assertIsInstance(n["label"], str)
            self.assertLessEqual(set(n), NODE_KEYS, n)
            for key in ("href", "id"):
                if key in n:
                    self.assertIsInstance(n[key], str)
            if "children" in n:
                self.assertIsInstance(n["children"], list)

    def login(self, person):
        self.assertTrue(
            self.client.login(
                username=person.user.username,
                password=person.user.username + "+password",
            )
        )

    def person_with_role(self, role_name, **group_kwargs):
        person = PersonFactory()
        RoleFactory(person=person, name_id=role_name, **group_kwargs)
        return person


class SiteApiTests(HeaderApiTestCase):
    url = "/api/anon/v1/_site.json"

    def setUp(self):
        super().setUp()
        GroupFactory(type_id="area", acronym="tst", name="Test Area")
        GroupFactory(type_id="ietf", acronym="iab", name="Internet Architecture Board")

    def test_url_name(self):
        self.assertEqual(urlreverse("ietf.api.header.site"), self.url)

    def test_shape(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(set(data), {"menu", "user_menu", "footer"})
        self.assertNodes(data["menu"])
        self.assertEqual(
            [n["label"] for n in data["menu"]],
            ["Groups", "Documents", "Meetings", "Other"],
        )
        self.assertNodes([data["user_menu"]])
        self.assertEqual(data["user_menu"]["id"], "user")
        footer = data["footer"]
        self.assertEqual(
            set(footer),
            {"links", "version", "patch", "branch", "git_hash", "bugreport_email"},
        )
        self.assertNodes(footer["links"])
        self.assertIn("Privacy Statement", labels(footer["links"]))
        for key in ("version", "patch", "branch", "git_hash"):
            self.assertIsInstance(footer[key], str)

    def test_node_ids(self):
        ids = node_ids(self.client.get(self.url).json()["menu"])
        self.assertLessEqual(
            {"groups", "groups.other", "documents", "meetings", "other", "other.statistics"},
            ids,
        )
        self.assertIn("groups.tst", ids)  # a parent that is not a fixed name

    def test_anonymous_content_only(self):
        """Per-user items are not in the anonymous data."""
        text = self.client.get(self.url).content.decode()
        for label in (
            "My tracked docs",
            "IESG appeals",
            "IRSG ballot status",
            "Request an interim meeting",
            "Account info",
            "Sign out",
            "Annual report inputs",
        ):
            self.assertNotIn(label, text)

    def test_no_group_lists(self):
        """The per-parent group lists are served by a separate endpoint."""
        parent = next(
            n
            for n in collect_nodes(self.client.get(self.url).json()["menu"])
            if n.get("id") == "groups.tst"
        )
        self.assertNotIn("children", parent)

    def test_cacheable_and_not_user_dependent(self):
        r = self.client.get(self.url)
        cache_control = r.headers["Cache-Control"]
        self.assertIn("public", cache_control)
        self.assertIn("max-age=", cache_control)
        self.assertNotIn("cookie", r.headers.get("Vary", "").lower())
        self.assertNotIn("X-Datatracker-Is-Authenticated", r.headers)

    def test_identical_for_every_user(self):
        # Create the people first. A role in a new area adds a menu parent.
        ad = self.person_with_role("ad", group__type_id="area", group__state_id="active")
        secretariat = self.person_with_role("secr", group__acronym="secretariat")
        anonymous = self.client.get(self.url)
        for person in (ad, secretariat):
            self.login(person)
            r = self.client.get(self.url)
            self.assertEqual(r.content, anonymous.content)
            self.assertNotIn("cookie", r.headers.get("Vary", "").lower())
            self.client.logout()

    def test_in_schema(self):
        r = self.client.get("/api/schema/")
        self.assertEqual(r.status_code, 200)
        schema = None
        if r["Content-Type"].endswith("json"):
            schema = json.loads(r.content)
        if schema is None:  # YAML by default
            import yaml

            schema = yaml.safe_load(r.content)
        self.assertIn("/api/anon/v1/_site.json", schema["paths"])
        self.assertIn("/api/anon/v1/group-menu.json", schema["paths"])
        self.assertIn("/api/my/v1/header.json", schema["paths"])
        for name in ("MenuNode", "SiteResponse", "MyHeaderResponse"):
            self.assertIn(name, schema["components"]["schemas"])


class GroupMenuApiTests(HeaderApiTestCase):
    url = "/api/anon/v1/group-menu.json"

    def setUp(self):
        super().setUp()
        self.iab = GroupFactory(
            type_id="ietf", acronym="iab", name="Internet Architecture Board"
        )
        self.area = GroupFactory(type_id="area", acronym="tst", name="Test Area")
        self.wg = GroupFactory(
            type_id="wg", acronym="wgone", name="WG One & Co", parent=self.area
        )

    def test_url_name(self):
        self.assertEqual(urlreverse("ietf.api.header.group-menu"), self.url)

    def test_shape(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn("groups.tst", data)
        for nodes in data.values():
            self.assertNodes(nodes)
        wgs = next(n for n in data["groups.tst"] if n["label"] == "Working Groups")
        self.assertEqual(len(wgs["children"]), 1)
        child = wgs["children"][0]
        self.assertEqual(child["href"], urlreverse("ietf.group.views.group_home", kwargs={"group_type": "wg", "acronym": "wgone"}))
        # Labels are plain text, not HTML-escaped.
        self.assertEqual(child["label"], "wgone — WG One & Co")

    def test_iab_leads_its_own_list(self):
        data = self.client.get(self.url).json()
        first = data["groups.iab"][0]
        self.assertEqual(first["label"], "Top Level Groups")
        self.assertEqual(first["children"][0]["label"], "iab — Internet Architecture Board")

    def test_keys_match_site_menu_ids(self):
        site_ids = node_ids(self.client.get("/api/anon/v1/_site.json").json()["menu"])
        for key in self.client.get(self.url).json():
            self.assertIn(key, site_ids)

    def test_cacheable_and_not_user_dependent(self):
        r = self.client.get(self.url)
        self.assertIn("public", r.headers["Cache-Control"])
        self.assertNotIn("cookie", r.headers.get("Vary", "").lower())

    def test_same_groups_as_legacy_menu_data(self):
        legacy = self.client.get(urlreverse("ietf.group.views.group_menu_data")).json()
        legacy_count = sum(len(v) for v in legacy.values())
        new = self.client.get(self.url).json()
        new_count = sum(len(g["children"]) for v in new.values() for g in v)
        self.assertEqual(new_count, legacy_count)


class MyHeaderApiTests(HeaderApiTestCase):
    url = "/api/my/v1/header.json"

    def setUp(self):
        super().setUp()
        GroupFactory(type_id="ietf", acronym="iab", name="Internet Architecture Board")

    def get(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(
            set(data),
            {"authenticated", "username", "display_name", "user_menu", "items", "sign_out"},
        )
        for nodes in data["items"].values():
            self.assertNodes(nodes)
        if data["user_menu"]:
            self.assertNodes([data["user_menu"]])
        return r, data

    def test_url_name(self):
        self.assertEqual(urlreverse("ietf.api.header.my"), self.url)

    def test_anonymous(self):
        r, data = self.get()
        self.assertEqual(
            data,
            {
                "authenticated": False,
                "username": None,
                "display_name": None,
                "user_menu": None,
                "items": {},
                "sign_out": None,
            },
        )
        self.assertIn("no-store", r.headers["Cache-Control"])
        self.assertIn("private", r.headers["Cache-Control"])

    def test_plain_user(self):
        person = PersonFactory()
        self.login(person)
        r, data = self.get()
        self.assertTrue(data["authenticated"])
        self.assertEqual(data["username"], person.user.username.split("@")[0])
        self.assertEqual(data["display_name"], person.name)
        self.assertIn("no-store", r.headers["Cache-Control"])
        self.assertIn("private", r.headers["Cache-Control"])
        self.assertEqual(
            data["sign_out"]["action"],
            urlreverse("django.contrib.auth.views.logout"),
        )
        self.assertTrue(data["sign_out"]["csrf_token"])
        # Items every signed-in user gets.
        self.assertEqual(
            {n["label"] for n in data["items"]["documents"]},
            {"My tracked docs", "IESG", "IRSG ballot status"},
        )
        self.assertEqual([n["label"] for n in data["items"]["other.statistics"]], ["Reviews"])
        # No role-gated items.
        self.assertNotIn("meetings", data["items"])
        self.assertNotIn("other", data["items"])
        user_labels = labels([data["user_menu"]])
        self.assertLessEqual(
            {"Account info", "Public profile page", "Preferences", "Change password", "Change username", "List subscriptions"},
            user_labels,
        )
        for absent in ("Sign in", "Password reset", "New account", "My reviews", "AD dashboard", "IETF secretariat"):
            self.assertNotIn(absent, user_labels)
        self.assertEqual(data["user_menu"]["id"], "user")
        self.assertEqual(data["user_menu"]["label"], data["username"])

    def test_item_ids_exist_in_site_menu(self):
        site_ids = node_ids(self.client.get("/api/anon/v1/_site.json").json()["menu"])
        self.login(self.person_with_role("secr", group__acronym="secretariat"))
        _, data = self.get()
        for key in data["items"]:
            self.assertIn(key, site_ids)

    def test_area_director(self):
        person = self.person_with_role(
            "ad", group__type_id="area", group__state_id="active"
        )
        self.login(person)
        _, data = self.get()
        self.assertIn("RFC status changes", labels(data["items"]["documents"]))
        ad_menu = next(n for n in data["user_menu"]["children"] if n["label"] == "AD dashboard")
        self.assertEqual(
            [n["label"] for n in ad_menu["children"]],
            ["My docs", "Next telechat", "Discusses", "Milestone review", "Last Call docs"],
        )
        # The href is URL-encoded, and the random test person may have a non-ASCII name.
        self.assertIn(quote(person.full_name_as_key()), ad_menu["children"][0]["href"])
        self.assertNotIn("IETF secretariat", labels([data["user_menu"]]))

    def test_secretariat(self):
        self.login(self.person_with_role("secr", group__acronym="secretariat"))
        _, data = self.get()
        self.assertIn("RFC status changes", labels(data["items"]["documents"]))
        self.assertIn("List of other SDO groups", labels(data["items"]["other"]))
        self.assertIn("IETF secretariat", labels([data["user_menu"]]))
        self.assertNotIn("AD dashboard", labels([data["user_menu"]]))

    def test_wg_chair(self):
        wg = GroupFactory(type_id="wg", acronym="mywg", state_id="active")
        person = self.person_with_role("chair", group=wg)
        self.login(person)
        _, data = self.get()
        manage = next(n for n in data["items"]["documents"] if n["label"] == "Manage")
        self.assertIn("Approve an I-D", labels([manage]))
        self.assertIn("mywg wg docs", labels([manage]))
        self.assertNotIn("RFC status changes", labels(data["items"]["documents"]))
        meetings = data["items"]["meetings"]
        self.assertIn("Request an interim meeting", labels(meetings))
        self.assertIn("mywg wg meetings", labels(meetings))

    def test_query_count_does_not_grow_with_roles(self):
        """Each extra group the user chairs adds at most a few queries."""
        person = self.person_with_role(
            "chair", group=GroupFactory(type_id="wg", state_id="active")
        )
        self.login(person)
        self.client.get(self.url)  # warm up caches
        with CaptureQueriesContext(connection) as one:
            self.client.get(self.url)
        for _ in range(5):
            RoleFactory(
                person=person,
                name_id="chair",
                group=GroupFactory(type_id="wg", state_id="active"),
            )
        with CaptureQueriesContext(connection) as six:
            self.client.get(self.url)
        per_group = (len(six) - len(one)) / 5
        self.assertLessEqual(per_group, 8, f"{per_group} extra queries per group")


class AnonymousConditionalGetTests(HeaderApiTestCase):
    """ConditionalGetMiddleware gives the anonymous endpoints an ETag and 304 responses."""

    anonymous_urls = [
        "/api/anon/v1/_site.json",
        "/api/anon/v1/group-menu.json",
        "/api/anon/v1/home.json",
    ]

    def setUp(self):
        super().setUp()
        GroupFactory(type_id="ietf", acronym="iab", name="Internet Architecture Board")

    def test_etag_is_stable_and_conditional_requests_get_304(self):
        for url in self.anonymous_urls:
            first = self.client.get(url)
            self.assertEqual(first.status_code, 200, url)
            etag = first.headers["ETag"]
            self.assertEqual(self.client.get(url).headers["ETag"], etag, url)

            cached = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
            self.assertEqual(cached.status_code, 304, url)
            self.assertEqual(cached.content, b"", url)
            self.assertEqual(cached.headers["ETag"], etag, url)
            self.assertIn("public", cached.headers["Cache-Control"], url)

    def test_etag_changes_with_the_content(self):
        url = "/api/anon/v1/_site.json"
        before = self.client.get(url).headers["ETag"]
        GroupFactory(type_id="area", acronym="newarea", name="New Area")
        after = self.client.get(url).headers["ETag"]
        self.assertNotEqual(before, after)
        self.assertEqual(self.client.get(url, HTTP_IF_NONE_MATCH=before).status_code, 200)

    def test_per_user_endpoint_has_no_etag(self):
        self.assertNotIn("ETag", self.client.get("/api/my/v1/header.json").headers)
