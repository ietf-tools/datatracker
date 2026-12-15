# Copyright The IETF Trust 2014-2026, All Rights Reserved


import datetime
import json
import uuid
from unittest import mock

from io import StringIO, BytesIO
from PIL import Image
from django.utils.html import escape
from pyquery import PyQuery

import django.core.signing
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.utils import IntegrityError
from django.http import HttpRequest
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse as urlreverse, NoReverseMatch
from django.utils import timezone
from django.utils.encoding import iri_to_uri

import debug                            # pyflakes:ignore

from ietf.community.models import CommunityList
from ietf.doc.factories import WgDraftFactory, WgRfcFactory
from ietf.doc.models import RelatedDocument
from ietf.group.factories import RoleFactory
from ietf.group.models import Group
from ietf.message.models import Message
from ietf.nomcom.models import NomCom
from ietf.nomcom.test_data import nomcom_test_data
from ietf.nomcom.factories import NomComFactory, NomineeFactory, NominationFactory, FeedbackFactory, PositionFactory
from ietf.nomcom.utils import make_nomineeposition_for_newperson
from ietf.person.factories import (
    EmailFactory,
    PersonFactory,
    PersonUUIDFactory,
)
from ietf.person.models import Person, PersonUUID
from ietf.person.tasks import push_person_uuids_task, check_person_uuids_task
from ietf.person.utils import (merge_persons, determine_merge_order, send_merge_notification,
    handle_users, get_extra_primary, move_related_objects, merge_nominees,
    handle_reviewer_settings, get_dots, assign_primary_uuid, ensure_primary_uuid,
    get_person_uuid_object)
from ietf.submit.utils import ensure_person_email_info_exists
from kombu.exceptions import OperationalError as KombuOperationalError
from ietf.review.models import ReviewerSettings
from ietf.utils.test_utils import TestCase, login_testing_unauthorized
from ietf.utils.mail import outbox, empty_outbox, get_payload_text


def get_person_no_user():
    person = PersonFactory()
    person.user = None
    person.save()
    return person


class PersonTests(TestCase):
    def test_ajax_search_emails(self):
        person = PersonFactory()

        r = self.client.get(urlreverse("ietf.person.views.ajax_select2_search", kwargs={ "model_name": "email"}), dict(q=person.name))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data[0]["id"], person.email_address())

    def test_ajax_person_email_json(self):
        person = PersonFactory()
        EmailFactory.create_batch(5, person=person)
        primary_email = person.email()
        primary_email.primary = True
        primary_email.save()
        
        bad_url = urlreverse('ietf.person.ajax.person_email_json', kwargs=dict(personid=12345))
        url = urlreverse('ietf.person.ajax.person_email_json', kwargs=dict(personid=person.pk))
        
        login_testing_unauthorized(self, 'secretary', bad_url)
        r = self.client.get(bad_url)
        self.assertEqual(r.status_code, 404)
        self.client.logout()

        login_testing_unauthorized(self, 'secretary', url)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertCountEqual(
            json.loads(r.content),
            [dict(address=email.address, primary=email.primary) for email in person.email_set.all()],
        )

    def test_default_email(self):
        person = PersonFactory()
        primary = person.email_set.get()
        self.assertEqual(primary.primary, True)
        self.assertEqual(primary.active, True)
        EmailFactory(person=person, primary=False, active=True)
        EmailFactory(person=person, primary=False, active=False)
        self.assertTrue(primary.address in person.formatted_email())

    def test_person_profile(self):
        person = PersonFactory(with_bio=True,pronouns_freetext="foo/bar")
        
        self.assertTrue(person.photo is not None)
        self.assertTrue(person.photo.name is not None)

        url = urlreverse("ietf.person.views.profile", kwargs={ "email_or_name": person.plain_name()})
        r = self.client.get(url)
        #debug.show('person.name')
        #debug.show('person.plain_name()')
        #debug.show('person.photo_name()')
        self.assertContains(r, person.photo_name(), status_code=200)
        self.assertContains(r, "foo/bar")
        q = PyQuery(r.content)
        self.assertIn("Photo of %s"%person.name, q("div.bio-text img").attr("alt"))

        bio_text  = q("div.bio-text").text()
        self.assertIsNotNone(bio_text)

        photo_url = q("div.bio-text img").attr("src")
        r = self.client.get(photo_url)
        self.assertEqual(r.status_code, 200)

    def test_person_profile_biography_links(self):
        """Links in the rendered biography keep only web and mail targets"""
        person = PersonFactory(with_bio=True)
        person.biography = "See `one <other:thing>`_ and `two <https://example.com/>`_ and *three*."
        person.save()
        r = self.client.get(urlreverse("ietf.person.views.profile", kwargs={"email_or_name": person.plain_name()}))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "other:thing")
        self.assertContains(r, "<a>one</a>")
        self.assertContains(r, '<a href="https://example.com/">two</a>')
        self.assertContains(r, "<em>three</em>")

    def test_person_profile_query_count(self):
        """The page's cost must not scale with how much a person has written"""

        def profile_queries(rfcs, active, expired, replaced):
            person = PersonFactory()
            RoleFactory(person=person, name_id="chair")
            WgRfcFactory.create_batch(rfcs, authors=[person])
            WgDraftFactory.create_batch(active, authors=[person])
            WgDraftFactory.create_batch(
                expired, authors=[person], states=[("draft", "expired")]
            )
            for old in WgDraftFactory.create_batch(
                replaced, authors=[person], states=[("draft", "repl")]
            ):
                RelatedDocument.objects.create(
                    source=WgDraftFactory(), target=old, relationship_id="replaces"
                )
            url = urlreverse(
                "ietf.person.views.profile",
                kwargs={"email_or_name": person.plain_name()},
            )
            with CaptureQueriesContext(connection) as context:
                r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            return len(context.captured_queries)

        few = profile_queries(1, 1, 1, 1)
        many = profile_queries(6, 4, 5, 3)
        self.assertEqual(
            many,
            few,
            f"{many} queries for 18 documents vs {few} for 4 - a query per row crept in",
        )

    def test_person_profile_replaced_drafts(self):
        person = PersonFactory()
        expired = WgDraftFactory(authors=[person], states=[("draft", "expired")])
        replaced = WgDraftFactory(authors=[person], states=[("draft", "repl")])
        replacements = WgDraftFactory.create_batch(2)
        for replacement in replacements:
            RelatedDocument.objects.create(
                source=replacement, target=replaced, relationship_id="replaces"
            )
        # Nothing stops the same relationship being recorded twice
        RelatedDocument.objects.create(
            source=replacements[0], target=replaced, relationship_id="replaces"
        )

        r = self.client.get(
            urlreverse(
                "ietf.person.views.profile",
                kwargs={"email_or_name": person.plain_name()},
            )
        )
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        lists = {
            PyQuery(h).text().split(" (")[0]: PyQuery(h).next("ul")
            for h in q("h2")
        }
        self.assertEqual(
            [a.text.strip() for a in lists["Expired Internet-Drafts"]("a")],
            [expired.name],
        )
        self.assertEqual(
            [a.text.strip() for a in lists["Replaced Internet-Drafts"]("a")],
            [replaced.name] + sorted(d.name for d in replacements),
        )

    @override_settings(
        CACHES={
            "default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"},
            "slowpages": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "test-person-profile",
            },
        }
    )
    def test_person_profile_sections_cached(self):
        person = PersonFactory()
        WgRfcFactory(authors=[person])
        WgDraftFactory(authors=[person])
        url = urlreverse(
            "ietf.person.views.profile", kwargs={"email_or_name": person.plain_name()}
        )

        first = self.client.get(url)
        self.assertEqual(first.status_code, 200)
        with CaptureQueriesContext(connection) as context:
            second = self.client.get(url)
        self.assertEqual(second.status_code, 200)
        # The cached section is HTML, not text to be escaped again.
        self.assertEqual(first.content, second.content)
        self.assertContains(second, escape(person.name))
        self.assertLess(len(context.captured_queries), 5)

    def test_person_profile_without_email(self):
        person = PersonFactory(name="foobar@example.com")
        # delete Email record
        person.email().delete()
        url = urlreverse("ietf.person.views.profile", kwargs={ "email_or_name": person.plain_name()})
        r = self.client.get(url)
        self.assertContains(r, person.name, status_code=200)

    def test_person_profile_by_uuid(self):
        person_a = PersonFactory(name="A Fine Person")
        url_a = urlreverse(
            "ietf.person.views.profile_by_uuid",
            kwargs={"uuid": person_a.primary_uuid},
        )

        person_b = PersonFactory(name="Brilliant Person")
        url_b = urlreverse(
            "ietf.person.views.profile_by_uuid",
            kwargs={"uuid": person_b.primary_uuid},
        )

        r = self.client.get(url_a)
        self.assertContains(r, person_a.name)
        self.assertNotContains(r, person_b.name)

        r = self.client.get(url_b)
        self.assertNotContains(r, person_a.name)
        self.assertContains(r, person_b.name)

        # Move b's UUID to a as a prior UUID, as a merge would...
        person_b.uuids.update(person=person_a, primary=False)
        # ... and the old address redirects to a's canonical one
        r = self.client.get(url_b)
        self.assertRedirects(r, url_a)
        r = self.client.get(url_b, follow=True)
        self.assertContains(r, person_a.name)
        self.assertNotContains(r, person_b.name)

    def test_person_profile_by_uuid_upper_case(self):
        person = PersonFactory()
        uuid_value = person.primary_uuid
        url = urlreverse(
            "ietf.person.views.profile_by_uuid", kwargs={"uuid": uuid_value}
        )
        upper = url.replace(str(uuid_value), str(uuid_value).upper())
        self.assertNotEqual(url, upper)
        r = self.client.get(upper)
        self.assertContains(r, escape(person.name), status_code=200)

    def test_person_profile_by_uuid_unknown(self):
        url = urlreverse(
            "ietf.person.views.profile_by_uuid", kwargs={"uuid": uuid.uuid4()}
        )
        r = self.client.get(url)
        self.assertEqual(r.status_code, 404)

    def test_case_insensitive(self):
        # Case insensitive seach
        person = PersonFactory(name="Test Person")
        url = urlreverse("ietf.person.views.profile", kwargs={ "email_or_name": "test person"})
        r = self.client.get(url)
        self.assertContains(r, person.name, status_code=200)
        self.assertNotIn('More than one person', r.content.decode())

    def test_person_profile_duplicates(self):
        # same Person name and email - should not show on the profile as multiple Person records
        person = PersonFactory(name="bazquux@example.com", user__email="bazquux@example.com")
        url = urlreverse("ietf.person.views.profile", kwargs={ "email_or_name": person.plain_name()})
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('More than one person', r.content.decode())

        # Change that person's name but leave their email address. Create a new person whose name
        # is the email address. This *should* be flagged as multiple Person records on the profile.
        person.name = 'different name'
        person.save()
        PersonFactory(name="bazquux@example.com")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertIn('More than one person', r.content.decode())

    def test_person_profile_404(self):
        urls = [
                urlreverse("ietf.person.views.profile", kwargs={ "email_or_name": "nonexistent@example.com"}),
                urlreverse("ietf.person.views.profile", kwargs={ "email_or_name": "Nonexistent Person"}),]

        for url in urls:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 404)

    def test_person_photo(self):
        person = PersonFactory(with_bio=True)
        
        self.assertTrue(person.photo is not None)
        self.assertTrue(person.photo.name is not None)

        url = urlreverse("ietf.person.views.photo", kwargs={ "email_or_name": person.email()})
        r = self.client.get(url)
        self.assertEqual(r['Content-Type'], 'image/jpg')
        self.assertEqual(r.status_code, 200)
        img = Image.open(BytesIO(r.content))
        self.assertEqual(img.width, 80)

        r = self.client.get(url+'?size=200')
        self.assertEqual(r['Content-Type'], 'image/jpg')
        self.assertEqual(r.status_code, 200)
        img = Image.open(BytesIO(r.content))
        self.assertEqual(img.width, 200)

        for param in ("s", "size"):
            for size in ("0", "1001", "60000", "100000", "-1", "1e3", "x", "\u0663"):
                with self.subTest(param=param, size=size):
                    with mock.patch("ietf.person.views.Image.Image.resize") as mock_resize:
                        r = self.client.get(url, {param: size})
                    self.assertEqual(r.status_code, 400)
                    self.assertFalse(mock_resize.called)

        r = self.client.get(url + "?s=1000")
        self.assertEqual(r.status_code, 200)
        img = Image.open(BytesIO(r.content))
        self.assertEqual(img.width, 1000)

    def test_person_photo_height_limit(self):
        person = PersonFactory(with_bio=True)
        url = urlreverse("ietf.person.views.photo", kwargs={"email_or_name": person.email()})
        Image.new("RGB", (10, 200)).save(person.photo.path)
        # 10 x 200 scaled to a width of 60 would be 1200 high
        r = self.client.get(url + "?s=60")
        self.assertEqual(r.status_code, 400)
        r = self.client.get(url + "?s=50")
        self.assertEqual(r.status_code, 200)
        img = Image.open(BytesIO(r.content))
        self.assertEqual((img.width, img.height), (50, 1000))

    def test_person_photo_duplicates(self):
        person = PersonFactory(name="bazquux@example.com", user__username="bazquux@example.com", with_bio=True)
        PersonFactory(name="bazquux@example.com", user__username="foobar@example.com", with_bio=True)

        url = urlreverse("ietf.person.views.photo", kwargs={ "email_or_name": person.plain_name()})
        r = self.client.get(url)
        self.assertEqual(r.status_code, 404)

    def test_name_methods(self):
        person = PersonFactory(name="Dr. Jens F. Möller", )

        self.assertEqual(person.name, "Dr. Jens F. Möller" )
        self.assertEqual(person.ascii_name(), "Dr. Jens F. Moller" )
        self.assertEqual(person.plain_name(), "Jens Möller" )
        self.assertEqual(person.plain_ascii(), "Jens Moller" )
        self.assertEqual(person.initials(), "J. F.")
        self.assertEqual(person.first_name(), "Jens" )
        self.assertEqual(person.last_name(), "Möller" )

        person = PersonFactory(name="吴建平")
        # The following are probably incorrect because the given name should
        # be Jianping and the surname should be Wu ...
        # TODO: Figure out better handling for names with CJK characters.
        # Maybe use ietf.person.cjk.*
        self.assertEqual(person.ascii_name(), "Wu Jian Ping")

    def test_duplicate_person_name(self):
        p = PersonFactory(name="Föö Bär")
        empty_outbox()
        PersonFactory(name=p.name)
        self.assertEqual(len(outbox), 1)
        self.assertIn("Possible duplicate Person objects for Foo Bar, ", str(outbox[0]["Subject"]))
        self.assertIn("There are now 2 Person objects sharing at least one of those names.", get_payload_text(outbox[0]))

    def test_duplicate_notice_names_the_shared_name(self):
        """The duplicate notice names the name that matched, not the new person's full name."""
        existing = PersonFactory(name="John Smith", ascii="John Smith")
        third = PersonFactory(name="John Smith", ascii="John Smith")
        empty_outbox()
        person = PersonFactory(name="Dr. John Q. Smith Jr.", ascii="Dr. John Q. Smith Jr.")
        self.assertEqual(len(outbox), 1)
        self.assertEqual(str(outbox[0]["Subject"]), "Possible duplicate Person objects for John Smith")
        body = get_payload_text(outbox[0])
        self.assertIn(f"Dr. John Q. Smith Jr. (pk={person.pk}) now has this name, which other Person objects also have:", body)
        self.assertIn("There are now 3 Person objects sharing that name.", body)
        for p in (existing, third, person):
            self.assertIn(f"(pk={p.pk})", body)
        self.assertIn(f"{settings.IDTRACKER_BASE_URL}/person/merge?source={existing.pk}&target={person.pk}", body)

    def test_save_fills_missing_alias_without_duplicate_notice(self):
        """A save that doesn't change a name restores a missing alias without a duplicate notice."""
        PersonFactory(name="Föö Bär")
        person = PersonFactory(name="Föö Bär")
        person.alias_set.filter(name="Föö Bär").delete()
        empty_outbox()
        person.biography = "Unrelated change."
        person.save()
        self.assertTrue(person.alias_set.filter(name="Föö Bär").exists())
        self.assertEqual(len(outbox), 0)

    def test_merge(self):
        url = urlreverse("ietf.person.views.merge")
        login_testing_unauthorized(self, "secretary", url)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)

    def test_merge_with_params(self):
        p1 = get_person_no_user()
        p2 = PersonFactory()
        url = urlreverse("ietf.person.views.merge_submit") + "?source={}&target={}".format(p1.pk, p2.pk)
        login_testing_unauthorized(self, "secretary", url)
        r = self.client.get(url)
        self.assertContains(r, 'retaining login', status_code=200)

    def test_merge_with_params_bad_id(self):
        url = urlreverse("ietf.person.views.merge_submit") + "?source=1000&target=2000"
        login_testing_unauthorized(self, "secretary", url)
        r = self.client.get(url)
        self.assertContains(r, 'ID does not exist', status_code=200)

    def test_merge_post(self):
        p1 = get_person_no_user()
        p2 = PersonFactory()
        url = urlreverse("ietf.person.views.merge_submit")
        expected_url = urlreverse("ietf.secr.rolodex.views.view", kwargs={'id': p2.pk})
        login_testing_unauthorized(self, "secretary", url)
        data = {'source': p1.pk, 'target': p2.pk}
        r = self.client.post(url, data, follow=True)
        self.assertRedirects(r, expected_url)
        self.assertContains(r, 'Merged', status_code=200)
        self.assertFalse(Person.objects.filter(pk=p1.pk))

    def test_absolute_url(self):
        p = PersonFactory()
        self.assertEqual(p.get_absolute_url(), iri_to_uri('/person/%s' % p.name))

    @override_settings(SERVE_CDN_PHOTOS=True)
    def test_cdn_photo_url_cdn_on(self):
        p = PersonFactory(with_bio=True)
        self.assertIn('cdn-cgi/image',p.cdn_photo_url())

    @override_settings(SERVE_CDN_PHOTOS=False)
    def test_cdn_photo_url_cdn_off(self):
        p = PersonFactory(with_bio=True)
        self.assertNotIn('cdn-cgi/photo',p.cdn_photo_url())

    def test_invalid_name_characters_rejected(self):
        for disallowed in "/:@":
            # build() does not save the new object
            person_with_bad_name = PersonFactory.build(name=f"I have a {disallowed}", user=None)
            with self.assertRaises(ValidationError, msg=f"Name with a {disallowed} char should be rejected"):
                person_with_bad_name.full_clean()  # calls validators (save() does *not*)


class PersonUtilsTests(TestCase):
    def test_determine_merge_order(self):
        p1 = get_person_no_user()
        p2 = PersonFactory()
        p3 = get_person_no_user()
        p4 = PersonFactory()

        # target has User
        results = determine_merge_order(p1, p2)
        self.assertEqual(results,(p1,p2))

        # source has User
        results = determine_merge_order(p2, p1)
        self.assertEqual(results,(p1,p2))
        
        # neither have User
        results = determine_merge_order(p1, p3)
        self.assertEqual(results,(p1,p3))

        # both have User
        today = timezone.now()
        p2.user.last_login = today
        p2.user.save()
        p4.user.last_login = today - datetime.timedelta(days=30)
        p4.user.save()
        results = determine_merge_order(p2, p4)
        self.assertEqual(results,(p4,p2))

    def test_send_merge_notification(self):
        person = PersonFactory()
        len_before = len(outbox)
        send_merge_notification(person,['Record Merged'])
        self.assertEqual(len(outbox),len_before+1)
        self.assertTrue('IETF Datatracker records merged' in outbox[-1]['Subject'])

    def test_handle_reviewer_settings(self):
        groups = Group.objects.all()
        # no ReviewerSettings
        source = PersonFactory()
        target = PersonFactory()
        result = handle_reviewer_settings(source, target)
        self.assertEqual(result, [])

        # source ReviewerSettings only
        source = PersonFactory()
        target = PersonFactory()
        ReviewerSettings.objects.create(team=groups[0],person=source,min_interval=14)
        result = handle_reviewer_settings(source, target)
        self.assertEqual(result, [])

        # source and target ReviewerSettings, non-conflicting
        source = PersonFactory()
        target = PersonFactory()
        rs1 = ReviewerSettings.objects.create(team=groups[0],person=source,min_interval=14)
        ReviewerSettings.objects.create(team=groups[1],person=target,min_interval=14)
        result = handle_reviewer_settings(source, target)
        self.assertEqual(result, [])

        # source and target ReviewerSettings, conflicting
        source = PersonFactory()
        target = PersonFactory()
        rs1 = ReviewerSettings.objects.create(team=groups[0],person=source,min_interval=14)
        ReviewerSettings.objects.create(team=groups[0],person=target,min_interval=7)
        self.assertEqual(source.reviewersettings_set.count(), 1)
        result = handle_reviewer_settings(source, target)
        self.assertEqual(result, ['REVIEWER SETTINGS ACTION: dropping duplicate ReviewSettings for team: {}'.format(rs1.team)])
        self.assertEqual(source.reviewersettings_set.count(), 0)
        self.assertEqual(target.reviewersettings_set.count(), 1)

    def test_handle_users(self):
        source1 = get_person_no_user()
        target1 = get_person_no_user()
        source2 = get_person_no_user()
        target2 = PersonFactory()
        source3 = PersonFactory()
        target3 = get_person_no_user()
        source4 = PersonFactory()
        target4 = PersonFactory()

        # no Users
        result = handle_users(source1, target1)
        self.assertTrue("DATATRACKER LOGIN ACTION: none" in result)

        # target user
        result = handle_users(source2, target2)
        self.assertTrue("DATATRACKER LOGIN ACTION: retaining login {}".format(target2.user) in result)

        # source user
        user = source3.user
        result = handle_users(source3, target3)
        self.assertTrue("DATATRACKER LOGIN ACTION: retaining login {}".format(user) in result)
        self.assertTrue(target3.user == user)

        # both have user
        source_user = source4.user
        target_user = target4.user
        result = handle_users(source4, target4)
        self.assertTrue("DATATRACKER LOGIN ACTION: retaining login: {}, removing login: {}".format(target_user,source_user) in result)
        self.assertTrue(target4.user == target_user)
        self.assertTrue(source4.user == None)

    def test_get_extra_primary(self):
        source = PersonFactory()
        target = PersonFactory()
        extra = get_extra_primary(source, target)
        self.assertEqual(set(extra), set(source.email_set.filter(primary=True)))

    def test_merge_persons_with_shared_alias(self):
        """Merging persons that share an alias leaves the target with one alias of each name."""
        source = PersonFactory(name="Jane Doe", ascii="Jane Doe")
        target = PersonFactory(name="Jane Doe", ascii="Jane Doe")
        source.alias_set.create(name="J. Doe-Former")
        request = HttpRequest()
        request.user = RoleFactory(group__acronym="secretariat", name_id="secr").person.user
        success, _ = merge_persons(request, source, target, file=StringIO())
        self.assertTrue(success)
        self.assertCountEqual(
            target.alias_set.values_list("name", flat=True),
            ["Jane Doe", "J. Doe-Former"],
        )

    def test_merge_nominees(self):
        nomcom_test_data()
        nomcom = NomCom.objects.first()
        source = PersonFactory()
        source.nominee_set.create(nomcom=nomcom,email=source.email())
        target = PersonFactory()
        merge_nominees(source, target)
        self.assertTrue(target.nominee_set.all())

    def test_move_related_objects(self):
        source = PersonFactory()
        target = PersonFactory()
        source_email = source.email_set.first()
        source_alias = source.alias_set.first()
        move_related_objects(source, target, file=StringIO())
        self.assertTrue(source_email in target.email_set.all())
        self.assertTrue(source_alias in target.alias_set.all())

    def test_merge_persons(self):
        secretariat_role = RoleFactory(group__acronym='secretariat', name_id='secr')
        user = secretariat_role.person.user
        request = HttpRequest()
        request.user = user
        source = PersonFactory()
        PersonUUIDFactory(person=source)  # give them an extra
        target = PersonFactory()
        mars = RoleFactory(name_id='chair',group__acronym='mars').group
        source_id = source.pk
        source_uuids = {source.primary_uuid, *source.prior_uuids}
        target_uuids = {target.primary_uuid, *target.prior_uuids}
        source_email = source.email_set.first()
        source_alias = source.alias_set.first()
        source_user = source.user
        communitylist = CommunityList.objects.create(person=source, group=mars)
        nomcom = NomComFactory()
        position = PositionFactory(nomcom=nomcom)
        nominee = NomineeFactory(nomcom=nomcom, person=mars.get_chair().person)
        feedback = FeedbackFactory(person=source, author=source.email().address, nomcom=nomcom)
        feedback.nominees.add(nominee)
        nomination = NominationFactory(nominee=nominee, person=source, position=position, comments=feedback)
        merge_persons(request, source, target, file=StringIO())
        self.assertTrue(source_email in target.email_set.all())
        self.assertTrue(source_alias in target.alias_set.all())
        self.assertIn(communitylist, target.communitylist_set.all())
        self.assertIn(feedback, target.feedback_set.all())
        self.assertIn(nomination, target.nomination_set.all())
        self.assertFalse(Person.objects.filter(id=source_id))
        self.assertFalse(source_user.is_active)
        self.assertEqual(
            {target.primary_uuid, *target.prior_uuids},
            source_uuids | target_uuids,
        )
        # The survivor keeps its own primary; the source's UUIDs become priors
        self.assertIsNotNone(target.primary_uuid)
        self.assertIn(target.primary_uuid, target_uuids)
        self.assertEqual(set(target.prior_uuids), source_uuids)

    def test_merge_persons_reviewer_settings(self):
        secretariat_role = RoleFactory(group__acronym='secretariat', name_id='secr')
        user = secretariat_role.person.user
        request = HttpRequest()
        request.user = user
        source = PersonFactory()
        target = PersonFactory()
        groups = Group.objects.all()
        ReviewerSettings.objects.create(team=groups[0],person=source,min_interval=14)
        ReviewerSettings.objects.create(team=groups[0],person=target,min_interval=7)
        merge_persons(request, source, target, file=StringIO())
        self.assertFalse(Person.objects.filter(pk=source.pk))
        self.assertEqual(target.reviewersettings_set.count(), 1)
        rs = target.reviewersettings_set.first()
        self.assertEqual(rs.min_interval, 7)

    def test_dots(self):
        noroles = PersonFactory()
        self.assertEqual(get_dots(noroles),[])
        wgchair = RoleFactory(name_id='chair',group__type_id='wg').person
        self.assertEqual(get_dots(wgchair),['chair'])
        ad = RoleFactory(name_id='ad',group__acronym='iesg').person
        self.assertEqual(get_dots(ad),['iesg'])
        iabmember = RoleFactory(name_id='member',group__acronym='iab').person
        self.assertEqual(get_dots(iabmember),['iab'])
        iabchair = RoleFactory(name_id='chair',group__acronym='iab').person
        RoleFactory(person=iabchair,group__acronym='iab',name_id='member')
        self.assertEqual(set(get_dots(iabchair)),set(['iab','iesg']))
        llcboard = RoleFactory(name_id='member',group__acronym='llc-board').person
        self.assertEqual(get_dots(llcboard),['llc'])
        ietftrust = RoleFactory(name_id='member',group__acronym='ietf-trust').person
        self.assertEqual(get_dots(ietftrust),['trust'])
        ncmember = RoleFactory(group__acronym='nomcom2020',group__type_id='nomcom',name_id='member').person
        self.assertEqual(get_dots(ncmember),['nomcom'])
        ncchair = RoleFactory(group__acronym='nomcom2020',group__type_id='nomcom',name_id='chair').person
        self.assertEqual(get_dots(ncchair),['nomcom'])

    def test_send_merge_request(self):
        empty_outbox()
        message_count_before = Message.objects.count()
        source = PersonFactory()
        target = PersonFactory()
        url = urlreverse('ietf.person.views.send_merge_request')
        url = url + f'?source={source.pk}&target={target.pk}'
        login_testing_unauthorized(self, 'secretary', url)
        r = self.client.get(url)
        initial = r.context['form'].initial
        subject = 'Action requested: Merging possible duplicate IETF Datatracker accounts'
        self.assertEqual(initial['to'], ', '.join([source.user.username, target.user.username]))
        self.assertEqual(initial['subject'], subject)
        self.assertEqual(initial['reply_to'], 'support@ietf.org')
        self.assertEqual(r.status_code, 200)
        r = self.client.post(url, data=initial)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(outbox), 1)
        self.assertIn(source.user.username, outbox[0]['To'])
        message_count_after = Message.objects.count()
        message = Message.objects.last()
        self.assertEqual(message_count_after, message_count_before + 1)
        self.assertIn(source.user.username, message.to)


class PersonUUIDTests(TestCase):
    def test_every_creation_path_assigns_a_primary(self):
        """Each production route that creates a Person gives it one primary UUID"""
        # ietf.ietfauth.views.confirm_account
        confirm_url = urlreverse(
            "ietf.ietfauth.views.confirm_account",
            kwargs={
                "auth": django.core.signing.dumps(
                    "uuidtest@example.com", salt="create_account"
                )
            },
        )
        self.client.post(
            confirm_url,
            {
                "name": "UUID Test",
                "ascii": "UUID Test",
                "password": "secret+password",
                "password_confirmation": "secret+password",
            },
        )
        created = Person.objects.get(name="UUID Test")
        self.assertIsNotNone(created.primary_uuid)
        self.assertEqual(created.prior_uuids, [])

        # ietf.nomcom.utils.make_nomineeposition_for_newperson
        nomcom = NomComFactory(group__acronym="nomcom2021")
        position = PositionFactory(nomcom=nomcom)
        make_nomineeposition_for_newperson(
            nomcom,
            "New Nominee",
            "newnominee@example.com",
            position,
            PersonFactory().email(),
        )
        nominee_person = Person.objects.get(name="New Nominee")
        self.assertIsNotNone(nominee_person.primary_uuid)
        self.assertEqual(nominee_person.prior_uuids, [])

        # ietf.submit.utils.ensure_person_email_info_exists
        ensure_person_email_info_exists(
            "Draft Author", "draftauthor@example.com", "draft-uuid-test"
        )
        author = Person.objects.get(name="Draft Author")
        self.assertIsNotNone(author.primary_uuid)
        self.assertEqual(author.prior_uuids, [])

    def test_factory_assigns_a_primary(self):
        person = PersonFactory()
        # Reads the rows directly: this is what proves the accessors below agree with
        # the model, so it must not go through them
        self.assertEqual(person.uuids.filter(primary=True).count(), 1)
        self.assertIsNotNone(person.primary_uuid)
        self.assertEqual(person.prior_uuids, [])

    def test_factory_can_skip_the_primary(self):
        person = PersonFactory(primary_uuid=False)
        self.assertEqual(person.uuids.count(), 0)
        self.assertIsNone(person.primary_uuid)
        self.assertEqual(person.prior_uuids, [])

    def test_prior_uuids_holds_the_superseded_ones_in_order(self):
        person = PersonFactory()
        primary = person.primary_uuid
        older = PersonUUIDFactory(
            person=person, time=timezone.now() - datetime.timedelta(days=2)
        )
        newer = PersonUUIDFactory(
            person=person, time=timezone.now() - datetime.timedelta(days=1)
        )
        # The primary is not in the prior list, and the priors are oldest-first
        self.assertEqual(person.primary_uuid, primary)
        self.assertEqual(person.prior_uuids, [older.uuid, newer.uuid])

    def test_assign_primary_uuid_is_idempotent(self):
        person = PersonFactory()
        first = person.primary_uuid
        assign_primary_uuid(person)
        self.assertEqual(person.uuids.count(), 1)
        self.assertEqual(person.primary_uuid, first)

    def test_only_one_primary_per_person(self):
        person = PersonFactory()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PersonUUID.objects.create(person=person, primary=True)

    def test_ensure_primary_uuid_promotes_earliest(self):
        person = PersonFactory()
        oldest = person.uuids.get()
        PersonUUIDFactory(person=person)
        person.uuids.update(primary=False)  # deliberately inconsistent state
        promoted = ensure_primary_uuid(person)
        self.assertEqual(promoted.uuid, oldest.uuid)
        self.assertEqual(person.uuids.filter(primary=True).count(), 1)

    def test_ensure_primary_uuid_creates_when_none(self):
        person = PersonFactory(primary_uuid=False)
        created = ensure_primary_uuid(person)
        self.assertTrue(created.primary)
        self.assertEqual(person.uuids.count(), 1)

    def test_get_person_uuid_object(self):
        person = PersonFactory()
        prior = PersonUUIDFactory(person=person)
        self.assertIsNone(get_person_uuid_object(uuid.uuid4()))
        primary_obj = get_person_uuid_object(person.primary_uuid)
        self.assertEqual(primary_obj.person, person)
        self.assertTrue(primary_obj.primary)
        prior_obj = get_person_uuid_object(prior.uuid)
        self.assertEqual(prior_obj.person, person)
        self.assertFalse(prior_obj.primary)

    def test_deleting_a_person_deletes_its_uuids(self):
        person = PersonFactory()
        values = [person.primary_uuid, *person.prior_uuids]
        person.delete()
        self.assertEqual(PersonUUID.objects.filter(uuid__in=values).count(), 0)
        for value in values:
            self.assertIsNone(get_person_uuid_object(value))

    def test_merge_chain_keeps_one_primary(self):
        secretariat_role = RoleFactory(group__acronym="secretariat", name_id="secr")
        request = HttpRequest()
        request.user = secretariat_role.person.user
        a, b, c = PersonFactory.create_batch(3)
        a_uuids = {a.primary_uuid, *a.prior_uuids}
        b_uuids = {b.primary_uuid, *b.prior_uuids}
        c_primary = c.primary_uuid
        merge_persons(request, a, b, file=StringIO())
        merge_persons(request, b, c, file=StringIO())
        c.refresh_from_db()
        self.assertIsNotNone(c.primary_uuid)
        self.assertEqual(c.primary_uuid, c_primary)
        self.assertEqual(set(c.prior_uuids), a_uuids | b_uuids)
        for value in a_uuids | b_uuids:
            self.assertEqual(get_person_uuid_object(value).person, c)

    def test_merge_promotes_a_primary_for_a_target_without_one(self):
        secretariat_role = RoleFactory(group__acronym="secretariat", name_id="secr")
        request = HttpRequest()
        request.user = secretariat_role.person.user
        source = PersonFactory()
        target = PersonFactory()
        target.uuids.update(primary=False)  # deliberately inconsistent state
        merge_persons(request, source, target, file=StringIO())
        target.refresh_from_db()
        self.assertIsNotNone(target.primary_uuid)

    @mock.patch("ietf.person.utils.transaction.on_commit", side_effect=lambda f: f())
    @mock.patch("ietf.person.tasks.push_person_uuids_task.apply_async")
    def test_creating_a_person_does_not_push(self, mock_apply, mock_on_commit):
        # A brand-new Person has no Authentik account, so there is nothing to push to.
        person = PersonFactory()
        self.assertFalse(mock_apply.called)

        person.name = person.name + " Jr"
        person.save()
        self.assertFalse(mock_apply.called)  # nor does an unrelated save

    @mock.patch("ietf.person.utils.transaction.on_commit", side_effect=lambda f: f())
    @mock.patch("ietf.person.tasks.push_person_uuids_task.apply_async")
    def test_push_is_dispatched_when_the_set_changes(self, mock_apply, mock_on_commit):
        secretariat_role = RoleFactory(group__acronym="secretariat", name_id="secr")
        request = HttpRequest()
        request.user = secretariat_role.person.user
        source = PersonFactory()
        target = PersonFactory()
        mock_apply.reset_mock()

        merge_persons(request, source, target, file=StringIO())
        self.assertTrue(mock_apply.called)
        self.assertEqual(
            mock_apply.call_args.kwargs["kwargs"], {"person_pk": target.pk}
        )
        # Celery's default retry policy applies - short enough for the request path,
        # and enough to ride out a broker blip. See queue_person_uuid_push().
        self.assertNotIn("retry", mock_apply.call_args.kwargs)

        # Promoting a primary for a Person that already existed does push
        mock_apply.reset_mock()
        other = PersonFactory()
        other.uuids.update(primary=False)  # deliberately inconsistent state
        ensure_primary_uuid(other)
        self.assertEqual(mock_apply.call_args.kwargs["kwargs"], {"person_pk": other.pk})

    @mock.patch("ietf.person.utils.transaction.on_commit", side_effect=lambda f: f())
    @mock.patch("ietf.person.tasks.push_person_uuids_task.apply_async")
    @mock.patch("ietf.person.utils.log.log")
    def test_unreachable_broker_does_not_break_the_caller(
        self, mock_log, mock_apply, mock_on_commit
    ):
        mock_apply.side_effect = KombuOperationalError("no broker here")
        person = PersonFactory()
        person.uuids.update(primary=False)  # deliberately inconsistent state
        ensure_primary_uuid(person)  # must not raise
        self.assertIsNotNone(person.primary_uuid)
        self.assertIn("Could not queue UUID push", mock_log.call_args[0][0])

    @mock.patch("ietf.person.tasks.log.log")
    def test_push_person_uuids_task(self, mock_log):
        person = PersonFactory()
        prior = PersonUUIDFactory(person=person)
        push_person_uuids_task(person_pk=person.pk)
        message = mock_log.call_args[0][0]
        self.assertIn(str(person.primary_uuid), message)
        self.assertIn(str(prior.uuid), message)

        mock_log.reset_mock()
        push_person_uuids_task(person_pk=person.pk + 10000)
        self.assertIn("no such Person", mock_log.call_args[0][0])

    @mock.patch("ietf.person.tasks.log.log")
    def test_check_person_uuids_task(self, mock_log):
        good = PersonFactory()
        broken = PersonFactory(primary_uuid=False)
        demoted = PersonFactory()
        demoted.uuids.update(primary=False)  # deliberately inconsistent state

        def logged():
            return "\n".join(call[0][0] for call in mock_log.call_args_list)

        self.assertEqual(check_person_uuids_task(), 2)
        report = logged()
        self.assertIn(f"Person {broken.pk}", report)
        self.assertIn("no UUIDs at all", report)
        self.assertIn(f"Person {demoted.pk}", report)
        self.assertIn("no primary UUID", report)
        self.assertNotIn(f"Person {good.pk} ", report)
        self.assertIn("2 Person(s) need attention", report)

        mock_log.reset_mock()
        self.assertEqual(check_person_uuids_task(fix=True), 2)
        self.assertIn("2 Person(s) repaired", logged())
        for person in (broken, demoted):
            self.assertIsNotNone(person.primary_uuid)

        mock_log.reset_mock()
        self.assertEqual(check_person_uuids_task(), 0)
        self.assertIn("every Person has exactly one primary UUID", logged())


@override_settings(
    APP_API_TOKENS={
        "ietf.person.api_uuid": ["uuid-api-token"],
        "ietf.person.api_uuid_by_pk": ["by-pk-token"],
    }
)
class PersonUUIDApiTests(TestCase):
    def retrieve_url(self, uuid_value):
        return urlreverse(
            "ietf.api.person_api.person-uuid-detail", kwargs={"uuid": uuid_value}
        )

    @property
    def lookup_url(self):
        return urlreverse("ietf.api.person_api.person-uuid-lookup")

    @property
    def by_pk_url(self):
        return urlreverse("ietf.api.person_api.person-uuid-by-pk")

    def test_requires_a_valid_api_key(self):
        person = PersonFactory()
        url = self.retrieve_url(person.primary_uuid)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(
            self.client.get(url, headers={"X-Api-Key": "nope"}).status_code, 403
        )
        self.assertEqual(
            self.client.get(url, headers={"X-Api-Key": "by-pk-token"}).status_code, 403
        )
        self.assertEqual(
            self.client.get(url, headers={"X-Api-Key": "uuid-api-token"}).status_code,
            200,
        )

    def test_retrieve_primary(self):
        person = PersonFactory()
        r = self.client.get(
            self.retrieve_url(person.primary_uuid),
            headers={"X-Api-Key": "uuid-api-token"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            r.json(),
            {
                "uuid": str(person.primary_uuid),
                "is_primary": True,
                "primary_uuid": str(person.primary_uuid),
                "prior_uuids": [],
            },
        )

    def test_retrieve_superseded(self):
        person = PersonFactory()
        prior = PersonUUIDFactory(person=person)
        r = self.client.get(
            self.retrieve_url(prior.uuid), headers={"X-Api-Key": "uuid-api-token"}
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            r.json(),
            {
                "uuid": str(prior.uuid),
                "is_primary": False,
                "primary_uuid": str(person.primary_uuid),
                "prior_uuids": [str(prior.uuid)],
            },
        )

    def test_response_carries_identifiers_only(self):
        person = PersonFactory()
        r = self.client.get(
            self.retrieve_url(person.primary_uuid),
            headers={"X-Api-Key": "uuid-api-token"},
        )
        self.assertEqual(
            set(r.json().keys()),
            {"uuid", "is_primary", "primary_uuid", "prior_uuids"},
        )

    def test_retrieve_unknown(self):
        r = self.client.get(
            self.retrieve_url(uuid.uuid4()), headers={"X-Api-Key": "uuid-api-token"}
        )
        self.assertEqual(r.status_code, 404)

    def test_retrieve_upper_case(self):
        person = PersonFactory()
        url = self.retrieve_url(person.primary_uuid)
        upper = url.replace(str(person.primary_uuid), str(person.primary_uuid).upper())
        self.assertNotEqual(url, upper)
        r = self.client.get(upper, headers={"X-Api-Key": "uuid-api-token"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["uuid"], str(person.primary_uuid))

    def test_retrieve_malformed(self):
        # Test that a non-uuid will 404 without retrieving a non-reversible URL.
        # This avoids UrlCoverageWarnings.
        with self.assertRaises(NoReverseMatch):
            self.retrieve_url("not-a-uuid")

    def test_batch(self):
        person = PersonFactory()
        prior = PersonUUIDFactory(person=person)
        missing = uuid.uuid4()
        r = self.client.post(
            self.lookup_url,
            {
                "uuids": [
                    str(prior.uuid),
                    str(person.primary_uuid),
                    str(missing),
                    str(prior.uuid),
                ]
            },
            content_type="application/json",
            headers={"X-Api-Key": "uuid-api-token"},
        )
        self.assertEqual(r.status_code, 200)
        results = r.json()["results"]
        # One entry per distinct requested UUID, duplicates collapsed
        self.assertEqual(len(results), 3)
        by_uuid = {entry["uuid"]: entry for entry in results}
        # Same shape as a resolved entry, with the identifiers nulled out
        self.assertEqual(
            by_uuid[str(missing)],
            {
                "uuid": str(missing),
                "status": "unknown",
                "is_primary": None,
                "primary_uuid": None,
                "prior_uuids": [],
            },
        )
        self.assertEqual(by_uuid[str(prior.uuid)]["status"], "resolved")
        self.assertFalse(by_uuid[str(prior.uuid)]["is_primary"])
        self.assertEqual(
            by_uuid[str(prior.uuid)]["primary_uuid"], str(person.primary_uuid)
        )
        self.assertTrue(by_uuid[str(person.primary_uuid)]["is_primary"])

    def test_batch_query_count_is_independent_of_size(self):
        people = PersonFactory.create_batch(6)
        # Resolve the UUIDs up front so the capture below sees only the API's queries
        values = [str(p.primary_uuid) for p in people]

        def post(subset):
            return self.client.post(
                self.lookup_url,
                {"uuids": subset},
                content_type="application/json",
                headers={"X-Api-Key": "uuid-api-token"},
            )

        with CaptureQueriesContext(connection) as small:
            self.assertEqual(post(values[:2]).status_code, 200)
        with CaptureQueriesContext(connection) as large:
            self.assertEqual(post(values).status_code, 200)
        self.assertEqual(len(small.captured_queries), len(large.captured_queries))

    def test_batch_rejects_bad_input(self):
        for payload in (
            {"uuids": []},
            {"uuids": ["not-a-uuid"]},
            {"uuids": [str(uuid.uuid4()) for _ in range(501)]},
            {},
        ):
            r = self.client.post(
                self.lookup_url,
                payload,
                content_type="application/json",
                headers={"X-Api-Key": "uuid-api-token"},
            )
            self.assertEqual(r.status_code, 400, payload)

    def test_by_person_pk(self):
        person = PersonFactory()
        prior = PersonUUIDFactory(person=person)
        r = self.client.post(
            self.by_pk_url,
            {"person_pks": [person.pk, person.pk + 10000]},
            content_type="application/json",
            headers={"X-Api-Key": "by-pk-token"},
        )
        self.assertEqual(r.status_code, 200)
        results = r.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertEqual(
            results[0],
            {
                "person_pk": person.pk,
                "status": "resolved",
                "primary_uuid": str(person.primary_uuid),
                "prior_uuids": [str(prior.uuid)],
            },
        )
        self.assertEqual(
            results[1],
            {
                "person_pk": person.pk + 10000,
                "status": "unknown",
                "primary_uuid": None,
                "prior_uuids": [],
            },
        )

    def test_by_person_pk_has_its_own_token(self):
        person = PersonFactory()
        r = self.client.post(
            self.by_pk_url,
            {"person_pks": [person.pk]},
            content_type="application/json",
            headers={"X-Api-Key": "uuid-api-token"},
        )
        self.assertEqual(r.status_code, 403)

    def test_by_person_pk_rejects_over_cap(self):
        r = self.client.post(
            self.by_pk_url,
            {"person_pks": list(range(501))},
            content_type="application/json",
            headers={"X-Api-Key": "by-pk-token"},
        )
        self.assertEqual(r.status_code, 400)
