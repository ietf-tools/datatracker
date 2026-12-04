"""Rate limits, e-mail masking, background submissions, disk fields, caching and liaison pages."""
from datetime import date, timedelta
import hashlib
import io
from io import StringIO
import tempfile
from unittest.mock import patch
import zipfile

from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from ietf.doc.models import Document
from ietf.group.models import Group
from . import blobstore, core, tests as native_tests
from .email_masking import mask
from .models import Contribution, DocumentListing, SubmissionJob
from .source_packages import pack
from .test_platform_hardening import office_file

LOCMEM = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'fgtida-followup'}}


class MaskingTests(SimpleTestCase):
    def test_personal_addresses_are_masked_and_secretariat_kept(self):
        html = ('<p>Contact: contact.person@operator.example, <a href="mailto:editor@institute.example">editor@institute.example</a>.'
                ' Secretariat <a href="mailto:tsbfgtida@itu.int">tsbfgtida@itu.int</a></p><style>@media print{}</style>')
        masked = mask(html)
        self.assertNotIn('contact.person@', masked)
        self.assertNotIn('operator.example', masked)
        self.assertIn('Contact: (e-mail hidden)', masked)
        self.assertNotIn('editor@', masked)
        self.assertNotIn('mailto:editor', masked)
        self.assertIn('mailto:tsbfgtida@itu.int', masked)
        self.assertIn('@media print', masked)

    def test_form_fields_keep_what_the_person_typed(self):
        html = ('<p>own@member.example</p><input type="email" name="email" value="own@member.example">'
                '<textarea name="note">reply to own@member.example</textarea>')
        masked = mask(html)
        self.assertIn('<p>(e-mail hidden)</p>', masked)
        self.assertIn('value="own@member.example"', masked)
        self.assertIn('reply to own@member.example</textarea>', masked)


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False)
class FollowupTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.blobs = tempfile.TemporaryDirectory()
        self.addCleanup(self.blobs.cleanup)
        override = self.settings(FGTIDA_BLOB_DIR=self.blobs.name)
        override.enable()
        self.addCleanup(override.disable)

    # --- rate limits -------------------------------------------------------
    def test_sign_in_attempts_are_limited_per_address(self):
        caches['default'].clear()
        with override_settings(CACHES=LOCMEM, FGTIDA_RATE_LIMITS=True):
            caches['default'].clear()
            self.client.logout()
            codes = [self.client.post('/accounts/login/', {'username': 'x', 'password': 'y'}, REMOTE_ADDR='203.0.113.9').status_code
                     for _ in range(11)]
            self.assertNotIn(429, codes[:10])
            self.assertEqual(codes[10], 429)
            # Another address is not affected.
            self.assertNotEqual(self.client.post('/accounts/login/', {'username': 'x', 'password': 'y'}, REMOTE_ADDR='203.0.113.10').status_code, 429)
            caches['default'].clear()

    def test_forwarded_address_uses_the_proxy_entry(self):
        from .ratelimit import client_address
        request = RequestFactory().get('/', HTTP_X_FORWARDED_FOR='1.1.1.1, 198.51.100.7', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(client_address(request), '10.0.0.1')
        with override_settings(FGTIDA_CLIENT_IP_FROM_FORWARDED_FOR=True):
            self.assertEqual(client_address(request), '198.51.100.7')

    # --- e-mail masking ----------------------------------------------------
    def test_pages_hide_contact_addresses_from_everyone(self):
        document = Document.objects.create(name='mask-test', title='Masking test', type_id='tida', group=self.root,
                                           abstract='Contact person@example.org for details.')
        DocumentListing.objects.create(document=document, direction='input', source='Example body', body='Write to person@example.org.')
        signed_in = self.client.get('/liaison/')
        self.assertNotContains(signed_in, 'person@example.org')
        self.assertContains(signed_in, '(e-mail hidden)')
        self.client.logout()
        page = self.client.get('/liaison/')
        self.assertNotContains(page, 'person@example.org')
        self.assertNotContains(page, '@example.org')
        self.assertContains(page, '(e-mail hidden)')

    def test_user_menu_does_not_show_the_account_address(self):
        user = get_user_model().objects.create_user('member@example.org', password='test-password')
        self.client.force_login(user)
        page = self.client.get('/')
        self.assertNotContains(page, 'member@example.org')
        self.assertNotContains(page, '(e-mail hidden)</a>')

    # --- background submissions -------------------------------------------
    def payload(self, title='Background proposal'):
        return {'title': title, 'group': Group.objects.get(acronym='tidawg1').pk, 'meeting': native_tests.open_submission_meeting().pk,
                'submission_method': 'rst', 'publication_consent': 'on', 'entry_document': 'index.rst',
                'upload': SimpleUploadedFile('source.zip', pack({'index.rst': native_tests.template_source(b'Background content.')}))}

    def test_submission_is_queued_then_processed_by_the_worker(self):
        with override_settings(FGTIDA_BACKGROUND_SUBMISSIONS=True):
            with patch('ietf.fgtida.source_packages.prepare_zip', side_effect=AssertionError('Processed in the request')):
                response = self.client.post('/submit/', self.payload())
            job = SubmissionJob.objects.get()
            self.assertRedirects(response, f'/submit/status/{job.pk}/', fetch_redirect_response=False)
            self.assertFalse(Contribution.objects.exists())
            status = self.client.get(f'/submit/status/{job.pk}/')
            self.assertContains(status, 'http-equiv="refresh"')
            self.assertContains(self.client.get('/submit/'), 'Submissions being checked')
            call_command('process_fgtida_submissions', stdout=StringIO())
            job.refresh_from_db()
            self.assertEqual(job.status, 'done')
            item = Contribution.objects.get()
            self.assertEqual(job.contribution, item)
            self.assertEqual(bytes(job.upload), b'')
            self.assertRedirects(self.client.get(f'/submit/status/{job.pk}/'), f'/submit/{item.pk}/', fetch_redirect_response=False)
            other = get_user_model().objects.create_user('someone-else', password='test-password')
            self.client.force_login(other)
            self.assertEqual(self.client.get(f'/submit/status/{job.pk}/').status_code, 404)

    def test_failed_submission_lists_problems_and_refills_the_form(self):
        with override_settings(FGTIDA_BACKGROUND_SUBMISSIONS=True):
            payload = self.payload('Broken package')
            payload['upload'] = SimpleUploadedFile('source.zip', b'not a zip')
            self.client.post('/submit/', payload)
            job = SubmissionJob.objects.get()
            call_command('process_fgtida_submissions', stdout=StringIO())
            job.refresh_from_db()
            self.assertEqual(job.status, 'failed')
            self.assertTrue(job.errors)
            page = self.client.get(f'/submit/status/{job.pk}/')
            self.assertContains(page, 'Nothing was published')
            refill = self.client.get(f'/submit/?from_job={job.pk}')
            self.assertContains(refill, 'Broken package')
            self.assertFalse(Contribution.objects.exists())

    def test_deadline_is_checked_at_the_time_of_receipt(self):
        with override_settings(FGTIDA_BACKGROUND_SUBMISSIONS=True):
            self.client.post('/submit/', self.payload())
            job = SubmissionJob.objects.get()
            meeting = job.form_data['meeting'][0]
            from ietf.meeting.models import Meeting
            from .models import MeetingSubmissionWindow
            window, _ = MeetingSubmissionWindow.objects.get_or_create(meeting=Meeting.objects.get(pk=meeting))
            window.deadline = timezone.now() + timedelta(minutes=1)
            window.save()
            with patch('ietf.fgtida.meeting_submissions.timezone.now', return_value=timezone.now() + timedelta(hours=1)):
                call_command('process_fgtida_submissions', stdout=StringIO())
            job.refresh_from_db()
            self.assertEqual(job.status, 'done', job.errors)

    def test_interrupted_jobs_are_retried_then_reported(self):
        job = SubmissionJob.objects.create(user=self.user, form_data={}, status='processing', attempts=2,
                                           started=timezone.now() - timedelta(hours=1))
        from .submission_jobs import recover_stale
        recover_stale()
        job.refresh_from_db()
        self.assertEqual(job.status, 'failed')

    # --- large files on disk ----------------------------------------------
    def test_contribution_files_are_kept_on_disk(self):
        self.client.post('/submit/', self.payload())
        item = Contribution.objects.get()
        with connection.cursor() as cursor:
            cursor.execute('SELECT content, source_archive FROM fgtida_contribution WHERE id = %s', [item.pk])
            content, archive = cursor.fetchone()
        self.assertTrue(blobstore.is_reference(bytes(content)))
        self.assertTrue(blobstore.is_reference(bytes(archive)))
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(bytes(Contribution.objects.get().content))))
        # A row from before the change is moved by the command.
        raw = bytes(Contribution.objects.get().content)
        with connection.cursor() as cursor:
            cursor.execute('UPDATE fgtida_contribution SET content = %s WHERE id = %s', [raw, item.pk])
        self.assertEqual(bytes(Contribution.objects.get().content), raw)
        call_command('move_fgtida_files_to_disk', apply=True, stdout=StringIO())
        with connection.cursor() as cursor:
            cursor.execute('SELECT content FROM fgtida_contribution WHERE id = %s', [item.pk])
            self.assertTrue(blobstore.is_reference(bytes(cursor.fetchone()[0])))
        self.assertEqual(bytes(Contribution.objects.get().content), raw)

    def test_legacy_archived_office_files_are_cleaned_when_downloaded(self):
        document = Document(name='legacy-ls', title='Legacy liaison', type_id='tida', group=self.root)
        with patch('ietf.fgtida.office_safety.neutralize', side_effect=lambda data, name: (data, [])), \
                patch('ietf.fgtida.files.extract_text', return_value='Legacy text'):
            core.save_document(document, core.actor_for(), 'Archived before link removal.', data=office_file(), filename='legacy.docx')
        from pathlib import Path
        with zipfile.ZipFile(Path(document.get_file_name())) as archived:
            self.assertIn(b'attacker', archived.read('word/_rels/document.xml.rels'))
        response = self.client.get('/doc/legacy-ls/download/0.0/')
        with zipfile.ZipFile(io.BytesIO(b''.join(response.streaming_content))) as archive:
            self.assertNotIn(b'attacker', archive.read('word/_rels/document.xml.rels'))

    # --- caching -----------------------------------------------------------
    def test_public_list_pages_are_cached_briefly_for_visitors(self):
        with override_settings(CACHES=LOCMEM, FGTIDA_PUBLIC_PAGE_CACHE_SECONDS=60):
            caches['default'].clear()
            self.client.logout()
            first = self.client.get('/liaison/')
            self.assertNotIn('X-FG-TIDA-Cache', first)
            self.assertEqual(self.client.get('/liaison/')['X-FG-TIDA-Cache'], 'hit')
            self.client.force_login(self.user)
            self.assertNotIn('X-FG-TIDA-Cache', self.client.get('/liaison/'))
            caches['default'].clear()

    def test_group_tree_cache_is_cleared_when_a_group_changes(self):
        with override_settings(CACHES=LOCMEM):
            caches['default'].clear()
            before = set(core.groups().values_list('acronym', flat=True))
            Group.objects.create(acronym='tidawg9', name='New working group', type_id='wg', state_id='active', parent=self.root)
            self.assertEqual(set(core.groups().values_list('acronym', flat=True)), before | {'tidawg9'})
            caches['default'].clear()

    # --- pages -------------------------------------------------------------
    def test_liaison_detail_threads_replies_and_lists_files(self):
        original = Document.objects.create(name='sg17-ls', title='Request from SG17', type_id='tida', group=self.root)
        reply = Document.objects.create(name='fg-tida-ls-001', title='Reply to SG17', type_id='tida', group=self.root)
        incoming = DocumentListing.objects.create(document=original, direction='input', source='ITU-T SG17', reference='SG17-LS99',
                                                  deadline=date.today() + timedelta(days=10), purpose='For action')
        outgoing = DocumentListing.objects.create(document=reply, direction='output', source='FG-TIDA', in_reply_to=incoming)
        page = self.client.get(f'/liaison/{incoming.pk}/')
        self.assertContains(page, 'Reply to SG17')
        self.assertContains(page, '10 days left')
        self.assertContains(page, 'SG17-LS99')
        self.assertContains(self.client.get(f'/liaison/{outgoing.pk}/'), 'Request from SG17')

    def test_home_page_dashboard(self):
        Document.objects.create(name='latest-doc', title='Latest working document', type_id='tida', group=self.root)
        page = self.client.get('/')
        self.assertContains(page, 'Latest working document')
        self.assertContains(page, 'Liaison statements')
        self.assertContains(page, 'Next meeting')

    def test_static_files_carry_a_content_version_and_fonts_are_local(self):
        page = self.client.get('/')
        self.assertRegex(page.content.decode(), r'/static/css/fgtida\.css\?v=[0-9a-f]{12}')
        self.assertNotContains(page, 'static.ietf.org')
        from .browser_security import POLICY
        self.assertNotIn('static.ietf.org', POLICY)
