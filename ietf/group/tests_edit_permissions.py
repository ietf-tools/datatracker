# Copyright The IETF Trust 2026, All Rights Reserved
# -*- coding: utf-8 -*-
"""Tests of which group edit form fields each kind of user may change"""

from pyquery import PyQuery

from django.urls import reverse as urlreverse

import debug  # pyflakes:ignore

from ietf.group.factories import GroupFactory, RoleFactory
from ietf.group.forms import GroupForm
from ietf.group.models import Group, GroupEvent
from ietf.group.utils import editable_group_fields
from ietf.name.models import GroupStateName
from ietf.person.factories import EmailFactory, PersonFactory
from ietf.person.models import Person
from ietf.utils.test_utils import TestCase


def role_fields(*slugs):
    return {f"{slug}_roles" for slug in slugs}


GENERAL_FIELDS = {"list_subscribe", "list_archive", "description", "resources", "urls"}
NAME_FIELDS = {"name", "list_email"}
AUTHORITY_FIELDS = {"state", "closing_note", "parent"}


class EditableGroupFieldsTests(TestCase):
    def setUp(self):
        super().setUp()
        self.secretary = Person.objects.get(user__username="secretary").user
        # an area director who has no role in the groups under test
        ad_role = RoleFactory(name_id="ad", group__type_id="area")
        RoleFactory(name_id="ad", group=Group.objects.get(acronym="iesg"), person=ad_role.person)
        self.ad = ad_role.person.user
        self.pre_ad = RoleFactory(name_id="pre-ad", group__type_id="area").person.user
        # the ad role in an area, without the ad role in the IESG
        self.area_only_ad = RoleFactory(name_id="ad", group__type_id="area").person.user
        self.plain = PersonFactory().user

    def member(self, group, slug):
        return RoleFactory(name_id=slug, group=group).person.user

    def assertFields(self, user, group, expected):
        self.assertEqual(editable_group_fields(user, group), expected)

    def all_fields(self, group):
        return (
            GENERAL_FIELDS
            | NAME_FIELDS
            | AUTHORITY_FIELDS
            | role_fields(*(group.used_roles or group.features.default_used_roles))
        )

    def test_wg(self):
        group = GroupFactory(type_id="wg")
        working_roles = role_fields(
            "editor", "matman", "techadv", "liaison_contact", "liaison_cc_contact"
        )
        self.assertFields(self.secretary, group, self.all_fields(group))
        # area directors are an authority for working groups
        self.assertFields(self.ad, group, self.all_fields(group))
        self.assertFields(
            self.member(group, "chair"),
            group,
            GENERAL_FIELDS | working_roles | role_fields("secr", "delegate"),
        )
        for slug in ("delegate", "secr"):
            self.assertFields(self.member(group, slug), group, GENERAL_FIELDS | working_roles)
        # a role that does not manage the group
        self.assertFields(self.member(group, "techadv"), group, set())
        self.assertFields(self.plain, group, set())

    def test_rg(self):
        group = GroupFactory(type_id="rg")
        irtf_chair = Person.objects.get(user__username="irtf-chair").user
        self.assertFields(irtf_chair, group, self.all_fields(group))
        self.assertFields(
            self.member(group, "chair"),
            group,
            GENERAL_FIELDS | role_fields("techadv", "secr", "delegate"),
        )
        self.assertFields(self.member(group, "delegate"), group, GENERAL_FIELDS | role_fields("techadv"))
        # research groups have no AD role, and an area director is not an authority for them
        self.assertFields(self.ad, group, set())

    def test_team(self):
        group = GroupFactory(type_id="team")
        working_roles = role_fields("member", "liaison", "atlarge", "matman", "techadv")
        self.assertFields(
            self.member(group, "chair"),
            group,
            GENERAL_FIELDS | NAME_FIELDS | working_roles | role_fields("secr", "delegate"),
        )
        self.assertFields(
            self.member(group, "delegate"), group, GENERAL_FIELDS | NAME_FIELDS | working_roles
        )

    def test_review_teams(self):
        for type_id in ("dir", "review"):
            with self.subTest(type_id=type_id):
                group = GroupFactory(type_id=type_id)
                self.assertFields(self.secretary, group, self.all_fields(group))
                # any area director sets these roles, and nothing else
                self.assertFields(self.ad, group, role_fields("chair", "secr", "delegate", "ad"))
                self.assertFields(self.pre_ad, group, set())
                self.assertFields(self.area_only_ad, group, set())
                for slug in ("secr", "delegate"):
                    self.assertFields(
                        self.member(group, slug),
                        group,
                        GENERAL_FIELDS | NAME_FIELDS | role_fields("reviewer"),
                    )
                self.assertFields(self.member(group, "reviewer"), group, set())

    def test_area(self):
        group = GroupFactory(type_id="area")
        area_ad = self.member(group, "ad")
        # only the Secretariat sets the ADs of an area
        self.assertFields(
            area_ad,
            group,
            GENERAL_FIELDS | NAME_FIELDS | role_fields("liaison_contact", "liaison_cc_contact"),
        )
        self.assertFields(self.ad, group, set())
        self.assertFields(self.secretary, group, self.all_fields(group))

    def test_nomcom(self):
        group = GroupFactory(type_id="nomcom")
        self.assertFields(
            self.member(group, "chair"),
            group,
            GENERAL_FIELDS | NAME_FIELDS | role_fields("member", "liaison", "techadv"),
        )
        self.assertFields(self.member(group, "advisor"), group, GENERAL_FIELDS | NAME_FIELDS)
        self.assertFields(self.secretary, group, self.all_fields(group))

    def test_groups_with_leads(self):
        for type_id in ("program", "iabasg"):
            with self.subTest(type_id=type_id):
                group = GroupFactory(type_id=type_id)
                for slug in ("chair", "lead"):
                    self.assertFields(
                        self.member(group, slug),
                        group,
                        GENERAL_FIELDS | NAME_FIELDS | role_fields("member", "delegate"),
                    )
                self.assertFields(
                    self.member(group, "delegate"),
                    group,
                    GENERAL_FIELDS | NAME_FIELDS | role_fields("member"),
                )

    def test_leadership_groups(self):
        iab = Group.objects.get(acronym="iab")
        iab.used_roles = ["chair", "delegate", "exofficio", "liaison", "liaison_coordinator", "member"]
        iab.save()
        iab_chair = Person.objects.get(user__username="iab-chair").user
        self.assertFields(
            iab_chair, iab, GENERAL_FIELDS | NAME_FIELDS | role_fields("delegate", "exofficio", "liaison")
        )
        self.assertFields(
            self.member(iab, "delegate"), iab, GENERAL_FIELDS | NAME_FIELDS | role_fields("exofficio", "liaison")
        )
        self.assertFields(self.secretary, iab, self.all_fields(iab))

        ietf = Group.objects.get(acronym="ietf")
        ietf_chair = Person.objects.get(user__username="ietf-chair").user
        self.assertFields(
            ietf_chair,
            ietf,
            GENERAL_FIELDS | NAME_FIELDS | role_fields("member", "comdir", "delegate", "execdir"),
        )
        # any area director sets the AD role outside areas
        self.assertFields(self.ad, ietf, role_fields("ad"))
        self.assertFields(
            self.member(ietf, "delegate"),
            ietf,
            GENERAL_FIELDS | NAME_FIELDS | role_fields("member", "comdir", "execdir"),
        )

        irsg = GroupFactory(type_id="irtf", acronym="irsg")
        self.assertFields(self.member(irsg, "chair"), irsg, GENERAL_FIELDS | NAME_FIELDS | role_fields("delegate"))
        rsab = GroupFactory(type_id="edappr", acronym="rsab")
        self.assertFields(self.member(rsab, "chair"), rsab, GENERAL_FIELDS | NAME_FIELDS)
        rpc = GroupFactory(type_id="rfcedtyp", acronym="rpc")
        self.assertFields(self.member(rpc, "chair"), rpc, GENERAL_FIELDS | NAME_FIELDS)
        # the same role in another group of the type is not limited
        other = GroupFactory(type_id="edappr")
        self.assertFields(self.member(other, "chair"), other, GENERAL_FIELDS | NAME_FIELDS | role_fields("member"))


class GroupEditFieldLimitTests(TestCase):
    def setUp(self):
        super().setUp()
        self.area = GroupFactory(type_id="area")
        self.other_area = GroupFactory(type_id="area")
        self.group = GroupFactory(
            type_id="wg",
            parent=self.area,
            name="Original Name",
            list_email="original@lists.example",
            list_subscribe="original list subscribe text",
            list_archive="original list archive text",
        )
        self.chair = RoleFactory(name_id="chair", group=self.group, person__user__username="wgchair").person
        self.delegate = RoleFactory(name_id="delegate", group=self.group, person__user__username="wgdelegate").person
        self.area_ad = RoleFactory(name_id="ad", group=self.area, person__user__username="areaad").person
        RoleFactory(name_id="ad", group=Group.objects.get(acronym="iesg"), person=self.area_ad)
        self.url = urlreverse("ietf.group.views.edit", kwargs=dict(acronym=self.group.acronym, action="edit"))

    def login(self, username):
        self.client.login(username=username, password=f"{username}+password")

    def field_url(self, field):
        return urlreverse(
            "ietf.group.views.edit", kwargs=dict(acronym=self.group.acronym, action="edit", field=field)
        )

    def full_post_data(self, **kwargs):
        data = dict(
            name="Changed Name",
            acronym=self.group.acronym,
            state=GroupStateName.objects.get(slug="conclude").pk,
            parent=self.other_area.pk,
            chair_roles=[self.delegate.email().address],
            ad_roles=[self.area_ad.email().address],
            secr_roles=[],
            delegate_roles=[],
            list_email="changed@lists.example",
            list_subscribe=self.group.list_subscribe,
            list_archive=self.group.list_archive,
            resources="",
            closing_note="A new closing note",
        )
        data.update(kwargs)
        return data

    def test_form_fields_shown(self):
        self.login("wgdelegate")
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        names = {e.get("name") for e in q("#content form").find("input, select, textarea")}
        for name in ("state", "parent", "name", "list_email", "chair_roles", "ad_roles", "secr_roles", "delegate_roles", "closing_note"):
            self.assertNotIn(name, names)
        for name in ("acronym", "list_subscribe", "list_archive", "resources", "techadv_roles"):
            self.assertIn(name, names)

        self.login("areaad")
        r = self.client.get(self.url)
        q = PyQuery(r.content)
        names = {e.get("name") for e in q("#content form").find("input, select, textarea")}
        for name in ("state", "parent", "name", "list_email", "chair_roles", "ad_roles", "secr_roles", "delegate_roles", "closing_note"):
            self.assertIn(name, names)

    def test_posted_values_for_other_fields_are_ignored(self):
        GroupEvent.objects.create(group=self.group, by=self.area_ad, type="closing_note", desc="The original note")
        for username in ("wgdelegate", "wgchair"):
            with self.subTest(username=username):
                self.login(username)
                r = self.client.post(self.url, self.full_post_data())
                self.assertEqual(r.status_code, 302)
                group = Group.objects.get(pk=self.group.pk)
                self.assertEqual(group.state_id, "active")
                self.assertEqual(group.parent, self.area)
                self.assertEqual(group.name, "Original Name")
                self.assertEqual(group.list_email, "original@lists.example")
                self.assertEqual(
                    list(group.role_set.filter(name="chair").values_list("person", flat=True)),
                    [self.chair.pk],
                )
                self.assertFalse(group.role_set.filter(name="ad").exists())
                self.assertEqual(group.latest_event(type="closing_note").desc, "The original note")
                self.assertEqual(group.groupevent_set.filter(type="closing_note").count(), 1)
                # the posted form has no delegates: a delegate cannot remove one, the chair can
                self.assertEqual(
                    group.role_set.filter(name="delegate").exists(), username == "wgdelegate"
                )

        # the area director can change all of them
        self.login("areaad")
        r = self.client.post(self.url, self.full_post_data())
        self.assertEqual(r.status_code, 302)
        group = Group.objects.get(pk=self.group.pk)
        self.assertEqual(group.state_id, "conclude")
        self.assertEqual(group.parent, self.other_area)
        self.assertEqual(group.name, "Changed Name")
        self.assertEqual(group.list_email, "changed@lists.example")
        self.assertEqual(
            list(group.role_set.filter(name="chair").values_list("person", flat=True)),
            [self.delegate.pk],
        )
        self.assertEqual(list(group.role_set.filter(name="ad").values_list("person", flat=True)), [self.area_ad.pk])
        self.assertEqual(group.latest_event(type="closing_note").desc, "A new closing note")

    def test_single_field_edit(self):
        self.login("wgchair")
        for field in ("state", "closing_note", "parent", "name", "list_email", "chair", "ad"):
            with self.subTest(field=field):
                self.assertEqual(self.client.get(self.field_url(field)).status_code, 403)
                self.assertEqual(self.client.post(self.field_url(field), self.full_post_data()).status_code, 403)
        group = Group.objects.get(pk=self.group.pk)
        self.assertEqual(group.state_id, "active")
        self.assertEqual(group.name, "Original Name")

        # A single field edit leaves the closing note as it is
        GroupEvent.objects.create(group=self.group, by=self.area_ad, type="closing_note", desc="The original note")
        r = self.client.post(self.field_url("list_archive"), {"list_archive": "https://archive.example/wg/"})
        self.assertEqual(r.status_code, 302)
        group = Group.objects.get(pk=self.group.pk)
        self.assertEqual(group.list_archive, "https://archive.example/wg/")
        self.assertEqual(group.groupevent_set.filter(type="closing_note").count(), 1)
        self.assertEqual(group.latest_event(type="closing_note").desc, "The original note")

    def test_user_with_no_editable_field(self):
        PersonFactory(user__username="plainuser")
        self.login("plainuser")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.full_post_data()).status_code, 403)

    def test_list_fields_are_validated(self):
        self.login("areaad")
        unchanged = dict(
            name=self.group.name,
            state=self.group.state.pk,
            parent=self.area.pk,
            chair_roles=[self.chair.email().address],
            ad_roles=[],
            delegate_roles=[self.delegate.email().address],
            list_email=self.group.list_email,
            closing_note="",
        )
        for field, value in (
            ("list_email", "one@lists.example, two@lists.example"),
            ("list_email", "not an address"),
            ("list_subscribe", "ftp://lists.example/subscribe"),
            ("list_subscribe", "some other text"),
            ("list_archive", "ftp://lists.example/archive"),
            ("list_archive", "archive@lists.example"),
            ("list_archive", "some other text"),
        ):
            with self.subTest(field=field, value=value):
                r = self.client.post(self.url, self.full_post_data(**dict(unchanged, **{field: value})))
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.context["form"].errors.get(field))

        # values stored before the validation existed stay until somebody changes them
        r = self.client.post(self.url, self.full_post_data(**dict(unchanged, name="Another Name")))
        self.assertEqual(r.status_code, 302)
        group = Group.objects.get(pk=self.group.pk)
        self.assertEqual(group.name, "Another Name")
        self.assertEqual(group.list_subscribe, "original list subscribe text")
        self.assertEqual(group.list_archive, "original list archive text")

        for subscribe in ("https://lists.example/subscribe", "subscribe@lists.example"):
            r = self.client.post(
                self.url,
                self.full_post_data(
                    **dict(unchanged, list_subscribe=subscribe, list_archive="https://lists.example/archive/")
                ),
            )
            self.assertEqual(r.status_code, 302)
            group = Group.objects.get(pk=self.group.pk)
            self.assertEqual(group.list_subscribe, subscribe)
            self.assertEqual(group.list_archive, "https://lists.example/archive/")

    def test_ad_role_is_validated(self):
        not_an_ad = EmailFactory()
        pre_ad = RoleFactory(name_id="pre-ad", group=self.other_area).email
        form_kwargs = dict(group=self.group, group_type="wg", field="ad")
        form = GroupForm({"ad_roles": [not_an_ad.address]}, **form_kwargs)
        self.assertFalse(form.is_valid())
        self.assertIn("ad_roles", form.errors)
        for email in (self.area_ad.email(), pre_ad):
            form = GroupForm({"ad_roles": [email.address]}, **form_kwargs)
            self.assertTrue(form.is_valid(), form.errors)
        # somebody who already holds the role in the group can stay
        RoleFactory(name_id="ad", group=self.group, person=not_an_ad.person, email=not_an_ad)
        form = GroupForm({"ad_roles": [not_an_ad.address, self.area_ad.email().address]}, **form_kwargs)
        self.assertTrue(form.is_valid(), form.errors)

    def test_about_page_edit_buttons(self):
        url = self.group.about_url()

        def edit_fields(username):
            self.login(username)
            q = PyQuery(self.client.get(url).content)
            prefix = urlreverse("ietf.group.views.edit", kwargs=dict(acronym=self.group.acronym, action="edit"))
            return {
                a.get("href")[len(prefix):].strip("/")
                for a in q(f'a[href^="{prefix}"]')
                if a.get("href") != prefix
            }

        # the page has a row, and so a button, only for roles that somebody holds
        fields = edit_fields("wgchair")
        self.assertTrue({"list_subscribe", "list_archive", "delegate"}.issubset(fields), fields)
        self.assertFalse(fields.intersection({"name", "state", "list_email", "chair"}), fields)
        fields = edit_fields("areaad")
        self.assertTrue({"name", "state", "list_email", "chair", "delegate"}.issubset(fields), fields)


class GroupArchivesPageTests(TestCase):
    def test_archive_links(self):
        linked = GroupFactory(type_id="wg", list_archive="https://lists.example/archive/linked/")
        not_linked = GroupFactory(type_id="wg", list_archive="httpx:not-a-web-address")
        r = self.client.get(urlreverse("ietf.mailinglists.views.groups"))
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        self.assertEqual(len(q(f'a[href="{linked.list_archive}"]')), 1)
        self.assertContains(r, not_linked.acronym)
        self.assertEqual(len(q('a[href^="httpx:"]')), 0)
