from datetime import date
import hashlib
from io import StringIO
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from ietf.doc.models import Document
from ietf.meeting.models import Meeting, Session, SessionPresentation
from . import core, tests as native_tests
from .models import FileScan
from .management.commands import import_paris_dispatch_report as command


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False, FGTIDA_MAIL_ENABLED=False)
class DispatchMaterialTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.meeting = Meeting.objects.create(number='dispatch-material-test', type_id='tida',
            date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        self.session = Session.objects.create(meeting=self.meeting, group=self.root, name='Session 13 - Plenary',
            type_id='session', purpose_id='regular', on_agenda=True, agenda_note='Keep the live agenda note')
        self.data = b'# Dispatch Committee\n\n## Report 2\n\nFull dispatch analysis remains visible in Datatracker.\n'

    def import_report(self, **options):
        with patch.object(command, 'EXPECTED_SHA256', hashlib.sha256(self.data).hexdigest()), \
                patch.object(command.GitHubClient, 'blob', return_value=self.data) as blob:
            call_command('import_paris_dispatch_report', meeting=self.meeting.number, stdout=StringIO(), skip_checks=True, **options)
        return blob

    def test_import_has_full_reading_preview_and_one_material_in_both_panels(self):
        self.import_report().assert_not_called()
        self.assertFalse(Document.objects.filter(name=command.NAME).exists())
        for _ in range(2):
            self.import_report(apply=True)
        doc = Document.objects.get(name=command.NAME)
        self.assertEqual(doc.tida_versions.count(), 1)
        self.assertEqual(doc.tida_versions.get().version, '0.7')
        self.assertEqual(doc.tida_versions.get().source_metadata['authors'], ['Arnaud Taddei'])
        self.assertEqual(SessionPresentation.objects.filter(session=self.session, document=doc).count(), 1)
        self.session.refresh_from_db()
        self.assertEqual(self.session.agenda_note, 'Keep the live agenda note')
        self.client.logout()
        self.assertContains(self.client.get('/doc/'+doc.name+'/'), 'Full dispatch analysis remains visible in Datatracker.')
        for tab in ['documents', 'slides']:
            panel = self.client.get(f'/session/{self.session.pk}/materials/?tab={tab}')
            self.assertContains(panel, command.TITLE)
            self.assertContains(panel, '/doc/'+doc.name+'/')
        from .templatetags.fgtida import session_actions
        actions = session_actions(Session.objects.get(pk=self.session.pk))['actions']
        source = next(item for item in actions if item['key'] == 'source')
        self.assertEqual(source['icon'], 'file-earmark-text')
        self.assertEqual(source['links'][0][1], f'/session/{self.session.pk}/materials/?tab=slides')
        self.assertFalse(next(item for item in actions if item['key'] == 'pptx')['links'])

    def test_wrong_snapshot_does_not_create_or_link_a_document(self):
        with patch.object(command.GitHubClient, 'blob', return_value=b'Unreviewed source'):
            with self.assertRaisesMessage(CommandError, 'checksum'):
                call_command('import_paris_dispatch_report', meeting=self.meeting.number, apply=True, stdout=StringIO(), skip_checks=True)
        self.assertFalse(Document.objects.filter(name=command.NAME).exists())
        self.assertFalse(self.session.presentations.exists())

    def test_existing_editor_file_is_not_overwritten(self):
        doc = Document(name=command.NAME, title='Editor title', type_id='slides', group=self.root)
        core.save_document(doc, core.actor_for(), 'Editor content', data=b'# Editor-maintained report', filename='report.md', version='0.7')
        with self.assertRaisesMessage(CommandError, 'editor override'):
            self.import_report(apply=True)
        doc.refresh_from_db()
        self.assertEqual(doc.title, 'Editor title')
        self.assertEqual(doc.tida_versions.count(), 1)
        self.assertFalse(self.session.presentations.exists())

    def test_security_failure_never_publishes_and_revocation_blocks_original(self):
        with patch('ietf.fgtida.file_safety.validate_file', side_effect=ValidationError('Scanner unavailable')):
            with self.assertRaisesMessage(CommandError, 'security'):
                self.import_report(apply=True)
        self.assertFalse(Document.objects.filter(name=command.NAME).exists())
        self.import_report(apply=True)
        doc = Document.objects.get(name=command.NAME)
        FileScan.objects.create(sha256=hashlib.sha256(self.data).hexdigest(), filename='report.md', size=len(self.data),
            status='rejected', formats=['md'])
        with override_settings(FGTIDA_UPLOAD_SCAN_REQUIRED=True):
            self.assertEqual(self.client.get('/doc/'+doc.name+'/download/0.7/').status_code, 403)
            self.assertNotContains(self.client.get('/doc/'+doc.name+'/'), 'Full dispatch analysis remains visible in Datatracker.')
