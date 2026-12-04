import io
import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from ietf.doc.models import Document
from . import core, tests as native_tests
from .models import DocumentAttribution, DocumentFormat, DocumentListing, DocumentVersion


def pdf_bytes(marker=0):
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=595 + marker, height=842)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False)
class LiaisonImportTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.bundle = Path(self.folder.name)
        (self.bundle / 'files').mkdir()
        (self.bundle / 'reading').mkdir()

    def write_bundle(self, liaisons, files=None):
        for name, data in (files or {}).items():
            (self.bundle / name).write_bytes(data)
        (self.bundle / 'manifest.json').write_text(json.dumps({'liaisons': liaisons}), encoding='utf-8')

    def entry(self, **changes):
        return {'name': 'sp18-sg13-00273', 'reference': 'SG13-LS273', 'title': 'LS on initiation of Y.Trust-agen-eval',
                'file': 'files/sp18-sg13-00273.pdf', 'reading_pdf': 'reading/sp18-sg13-00273.pdf', 'direction': 'input',
                'source': 'ITU-T SG13', 'destination': 'ITU-T SG17, SG20, FG-TIDA', 'purpose': 'For information',
                'posted_date': '2026-07-02', 'authors': ['ITU-T Study Group 13'], 'contacts': ['Example Contact'],
                'abstract': 'For information to FG-TIDA.', **changes}

    def run_import(self, apply=False):
        out = StringIO()
        call_command('import_fgtida_liaisons', str(self.bundle), apply=apply, stdout=out, stderr=out)
        return out.getvalue()

    def test_plan_only_changes_nothing_and_apply_imports_once(self):
        self.write_bundle([self.entry()], {'files/sp18-sg13-00273.pdf': pdf_bytes(), 'reading/sp18-sg13-00273.pdf': pdf_bytes(1)})
        self.assertIn('Plan only', self.run_import())
        self.assertFalse(Document.objects.filter(name='sp18-sg13-00273').exists())
        self.run_import(apply=True)
        document = Document.objects.get(name='sp18-sg13-00273')
        listing = DocumentListing.objects.get(document=document)
        self.assertEqual((listing.direction, listing.source, str(listing.posted_date)), ('input', 'ITU-T SG13', '2026-07-02'))
        self.assertEqual(DocumentAttribution.objects.get(document=document).public_type.name.lower().rstrip('s'), 'liaison statement')
        self.assertTrue(DocumentFormat.objects.filter(document=document, kind='pdf').exists())
        self.assertEqual(DocumentVersion.objects.get(document=document).source_metadata['liaison_reference'], 'SG13-LS273')
        self.assertIn('already recorded', self.run_import(apply=True))
        self.assertEqual(Document.objects.filter(name='sp18-sg13-00273').count(), 1)
        page = self.client.get(reverse('fgtida:liaisons'))
        self.assertContains(page, 'LS on initiation of Y.Trust-agen-eval')
        self.assertContains(page, 'ITU-T SG13')

    def test_same_file_or_reference_under_another_name_is_a_duplicate(self):
        self.write_bundle([self.entry()], {'files/sp18-sg13-00273.pdf': pdf_bytes(), 'reading/sp18-sg13-00273.pdf': pdf_bytes(1)})
        self.run_import(apply=True)
        self.write_bundle([self.entry(name='renamed-copy')])
        self.assertIn('same file checksum', self.run_import(apply=True))
        existing = Document.objects.create(name='manual-ls', title='SG13-LS280 on safe operation', type_id='tida', group=core.groups().get(acronym='tida'))
        self.write_bundle([self.entry(name='sp18-sg13-00280', reference='SG13-LS280', title='Another title', file='files/other.pdf', reading_pdf='')],
                          {'files/other.pdf': pdf_bytes(7)})
        output = self.run_import(apply=True)
        self.assertIn(existing.name, output)
        self.assertFalse(Document.objects.filter(name='sp18-sg13-00280').exists())

    def test_existing_statements_only_receive_missing_or_explicit_corrections(self):
        document = Document.objects.create(name='sp18-etsitcsai-00006', title='Acceptance of cooperation with ITU-T FG TIDA',
                                           type_id='tida', group=core.groups().get(acronym='tida'))
        DocumentListing.objects.create(document=document, direction='input', source='ITU', purpose='Kept as entered')
        self.write_bundle([{'existing': 'sp18-etsitcsai-00006', 'reference': 'SAI(26)014030r1',
                            'overwrite': {'source': 'ETSI TC SAI'}, 'fill': {'purpose': 'For information', 'destination': 'FG-TIDA'}}])
        self.run_import(apply=True)
        listing = DocumentListing.objects.get(document=document)
        self.assertEqual((listing.source, listing.purpose, listing.destination), ('ETSI TC SAI', 'Kept as entered', 'FG-TIDA'))
        self.assertIn('already complete', self.run_import(apply=True))

    def test_manifest_paths_cannot_leave_the_bundle(self):
        self.write_bundle([self.entry(file='../secret.pdf')])
        self.assertIn('not imported', self.run_import(apply=True))
        self.assertFalse(Document.objects.filter(name='sp18-sg13-00273').exists())
