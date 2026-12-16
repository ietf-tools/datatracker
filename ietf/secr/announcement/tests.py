# Copyright The IETF Trust 2013-2020, All Rights Reserved
# -*- coding: utf-8 -*-


from pyquery import PyQuery

from django.urls import reverse

import debug  # pyflakes:ignore

from ietf.utils.test_utils import TestCase
from ietf.group.factories import RoleFactory
from ietf.group.models import Group
from ietf.message.models import Message
from ietf.name.models import RoleName
from ietf.nomcom.test_data import nomcom_test_data
from ietf.message.models import AnnouncementFrom
from ietf.utils.mail import outbox, empty_outbox

SECR_USER = "secretary"
WG_USER = ""
AD_USER = ""


class SecrAnnouncementTestCase(TestCase):
    def setUp(self):
        super().setUp()
        chair = RoleName.objects.get(slug="chair")
        secr = RoleName.objects.get(slug="secr")
        ietf = Group.objects.get(acronym="ietf")
        iab = Group.objects.get(acronym="iab")
        secretariat = Group.objects.get(acronym="secretariat")
        AnnouncementFrom.objects.create(
            name=secr,
            group=secretariat,
            address="IETF Secretariat <ietf-secretariat@ietf.org>",
        )
        AnnouncementFrom.objects.create(
            name=chair, group=ietf, address="IETF Chair <chair@ietf.org>"
        )
        AnnouncementFrom.objects.create(
            name=chair, group=iab, address="IAB Chair <iab-chair@iab.org>"
        )

    def test_main(self):
        "Main Test"
        url = reverse("ietf.secr.announcement.views.main")
        self.client.login(username="secretary", password="secretary+password")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)

    def test_main_announce_from(self):
        url = reverse("ietf.secr.announcement.views.main")

        # Secretariat
        self.client.login(username="secretary", password="secretary+password")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        self.assertEqual(len(q("#id_frm option")), 4)

        # IAB Chair
        self.client.login(username="iab-chair", password="iab-chair+password")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        self.assertEqual(len(q("#id_frm option")), 1)
        self.assertTrue("<iab-chair@iab.org>" in q("#id_frm option").val())

        # IETF Chair
        self.client.login(username="ietf-chair", password="ietf-chair+password")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        q = PyQuery(r.content)
        self.assertEqual(len(q("#id_frm option")), 1)
        self.assertTrue("<chair@ietf.org>" in q("#id_frm option").val())

    def test_from_to_and_nomcom_are_validated(self):
        """Only the values the form offers the user are accepted"""
        nomcom_test_data()
        nomcom = Group.objects.get(type="nomcom")
        url = reverse("ietf.secr.announcement.views.main")
        confirm_url = reverse("ietf.secr.announcement.views.confirm")
        valid_data = {
            "to": "IETF Announcement List <ietf-announce@ietf.org>",
            "frm": "IAB Chair <iab-chair@iab.org>",
            "reply_to": "iab-chair@iab.org",
            "subject": "Test Subject",
            "body": "This is a test.",
        }
        self.client.login(username="iab-chair", password="iab-chair+password")
        empty_outbox()
        message_count = Message.objects.count()
        for field, value in (
            ("frm", "IETF Chair <chair@ietf.org>"),
            ("frm", "IETF Secretariat <ietf-secretariat@ietf.org>"),
            ("frm", "Someone Else <someone@ietf.org>"),
            ("to", "Somewhere Else <somewhere@example.org>"),
            ("nomcom", nomcom.pk),
        ):
            with self.subTest(field=field, value=value):
                post_data = dict(valid_data, **{field: value})
                response = self.client.post(url, post_data)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Confirm Announcement")
                self.assertTrue(response.context["form"].errors.get(field))
                response = self.client.post(confirm_url, post_data)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(len(outbox), 0)
                self.assertEqual(Message.objects.count(), message_count)

        response = self.client.post(url, valid_data)
        self.assertContains(response, "Confirm Announcement")
        response = self.client.post(confirm_url, valid_data, follow=True)
        self.assertRedirects(response, url)
        self.assertEqual(len(outbox), 1)
        self.assertEqual(outbox[0]["From"], "IAB Chair <iab-chair@iab.org>")


class UnauthorizedAnnouncementCase(TestCase):
    def test_unauthorized(self):
        "Unauthorized Test"
        url = reverse("ietf.secr.announcement.views.main")
        person = RoleFactory(name_id="chair", group__acronym="mars").person
        self.client.login(
            username=person.user.username, password=person.user.username + "+password"
        )
        r = self.client.get(url)
        self.assertEqual(r.status_code, 403)


class SubmitAnnouncementCase(TestCase):
    def setUp(self):
        super().setUp()
        AnnouncementFrom.objects.create(
            name=RoleName.objects.get(slug="secr"),
            group=Group.objects.get(acronym="secretariat"),
            address="IETF Secretariat <ietf-secretariat@ietf.org>",
        )

    def test_valid_submit(self):
        "Valid Submit"
        nomcom_test_data()
        empty_outbox()
        url = reverse("ietf.secr.announcement.views.main")
        confirm_url = reverse("ietf.secr.announcement.views.confirm")
        nomcom = Group.objects.get(type="nomcom")
        post_data = {
            "nomcom": nomcom.pk,
            "to": "Other...",
            "to_custom": "phil@example.com",
            "cc": "lizz@example.com, no-brackets@example.com",
            "frm": "IETF Secretariat &lt;ietf-secretariat@ietf.org&gt;",
            "reply_to": "secretariat@ietf.org",
            "subject": "Test Subject",
            "body": "This is a test.",
        }
        self.client.login(username="secretary", password="secretary+password")
        response = self.client.post(url, post_data)
        self.assertContains(response, "Confirm Announcement")
        response = self.client.post(confirm_url, post_data, follow=True)
        self.assertRedirects(response, url)
        self.assertEqual(len(outbox), 1)
        self.assertEqual(outbox[0]["subject"], "Test Subject")
        self.assertEqual(outbox[0]["to"], "<phil@example.com>")
        self.assertEqual(outbox[0]["cc"], "lizz@example.com, no-brackets@example.com")
        message = Message.objects.filter(by__user__username="secretary").last()
        self.assertEqual(message.subject, "Test Subject")
        self.assertTrue(nomcom in message.related_groups.all())
    
    def test_empty_submit(self):
            "Submit Empty Email Fields"
            nomcom_test_data()
            empty_outbox()
            url = reverse("ietf.secr.announcement.views.main")
            nomcom = Group.objects.get(type="nomcom")
            post_data = {
                    "nomcom": nomcom.pk,
                    "to": "Other...",
                    "to_custom": "",
                    "cc": "",
                    "frm": "IETF Secretariat &lt;ietf-secretariat@ietf.org&gt;",
                    "reply_to": "secretariat@ietf.org",
                    "subject": "Test Subject",
                    "body": "This is a test.",
                }
            self.client.login(username="secretary", password="secretary+password")
            response = self.client.post(url, post_data)
            self.assertNotContains(response, "Confirm Announcement")
            self.assertEqual(len(outbox), 0)
            
    def test_invalid_submit(self):
        "Invalid Submit"
        nomcom_test_data()
        empty_outbox()
        url = reverse("ietf.secr.announcement.views.main")
        nomcom = Group.objects.get(type="nomcom")
        post_data = {
                "nomcom": nomcom.pk,
                "to": "Other...",
                "to_custom": "phil@example.com",
                "cc": "lizz@example.com, invalid_email@example",
                "frm": "IETF Secretariat &lt;ietf-secretariat@ietf.org&gt;",
                "reply_to": "secretariat@ietf.org",
                "subject": "Test Subject",
                "body": "This is a test.",
            }
        post_data_badlist_to = {
                                "nomcom": nomcom.pk,
                                "to": "Other...",
                                "to_custom": "phil@example.com; test@example.com",
                                "cc": "lizz@example.com, person@example.com",
                                "frm": "IETF Secretariat &lt;ietf-secretariat@ietf.org&gt;",
                                "reply_to": "secretariat@ietf.org",
                                "subject": "Test Subject",
                                "body": "This is a test.",
                            }
        post_data_badlist_cc = {
                        "nomcom": nomcom.pk,
                        "to": "Other...",
                        "to_custom": "phil@example.com, test@example.com",
                        "cc": "lizz@example.com; person@example.com",
                        "frm": "IETF Secretariat &lt;ietf-secretariat@ietf.org&gt;",
                        "reply_to": "secretariat@ietf.org",
                        "subject": "Test Subject",
                        "body": "This is a test.",
                    }
        self.client.login(username="secretary", password="secretary+password")
        response = self.client.post(url, post_data)
        self.assertNotContains(response, "Confirm Announcement")
        self.assertEqual(len(outbox), 0)
        response = self.client.post(url, post_data_badlist_to)
        self.assertNotContains(response, "Confirm Announcement")
        self.assertEqual(len(outbox), 0)
        response = self.client.post(url, post_data_badlist_cc)
        self.assertNotContains(response, "Confirm Announcement")
        self.assertEqual(len(outbox), 0)
        
        
