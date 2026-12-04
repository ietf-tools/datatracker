"""Processing limits, disk file store and removal of external Office links."""
import hashlib
import io
from io import StringIO
from pathlib import Path
import tempfile
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from ietf.doc.models import Document
from . import blobstore, core, tests as native_tests
from .models import DocumentFormat, DocumentVersion, TrainingVideo, TrainingVideoChunk
from .office_safety import neutralize
from .processing import ProcessingBusy, heavy_slot, low_priority

RELS_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
OFFICE_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def office_file(template=r'file:///C:\Users\author\Templates\TSB.dotx', image='\\\\attacker\\share\\pixel.png',
                links=('https://www.itu.int/', 'file:///C:/Users/author/notes.docx', 'person@example.org')):
    document_rels = ''.join(
        f'<Relationship Id="rLink{n}" Type="{OFFICE_REL}/hyperlink" Target="{target}" TargetMode="External"/>'
        for n, target in enumerate(links))
    document_rels += f'<Relationship Id="rImg" Type="{OFFICE_REL}/image" Target="{image}" TargetMode="External"/>'
    document_rels += f'<Relationship Id="rStyles" Type="{OFFICE_REL}/styles" Target="styles.xml"/>'
    parts = {
        '[Content_Types].xml': '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        '_rels/.rels': f'<?xml version="1.0"?><Relationships xmlns="{RELS_NS}"><Relationship Id="rId1" Type="{OFFICE_REL}/officeDocument" Target="word/document.xml"/></Relationships>',
        'word/document.xml': '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Liaison text</w:t></w:r></w:p></w:body></w:document>',
        'word/_rels/document.xml.rels': f'<?xml version="1.0"?><Relationships xmlns="{RELS_NS}">{document_rels}</Relationships>',
        'word/settings.xml': '<?xml version="1.0"?><w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            f'xmlns:r="{OFFICE_REL}"><w:zoom w:percent="100"/><w:attachedTemplate r:id="rTpl"/><w:defaultTabStop w:val="720"/></w:settings>',
        'word/_rels/settings.xml.rels': f'<?xml version="1.0"?><Relationships xmlns="{RELS_NS}">'
            f'<Relationship Id="rTpl" Type="{OFFICE_REL}/attachedTemplate" Target="{template}" TargetMode="External"/></Relationships>',
        'word/styles.xml': '<?xml version="1.0"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>',
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    return buffer.getvalue()


class OfficeLinkTests(SimpleTestCase):
    def test_external_template_images_and_file_links_are_removed(self):
        original = office_file()
        cleaned, removed = neutralize(original, 'SG13-LS273.docx')
        actions = sorted(item['action'] for item in removed)
        self.assertEqual(actions, ['external part disabled', 'link disabled', 'mailto link', 'template detached'])
        with zipfile.ZipFile(io.BytesIO(cleaned)) as archive:
            rels = archive.read('word/_rels/document.xml.rels').decode()
            self.assertIn('https://www.itu.int/', rels)
            self.assertIn('mailto:person@example.org', rels)
            self.assertNotIn('attacker', rels)
            self.assertNotIn('file:', rels)
            self.assertNotIn('attachedTemplate', archive.read('word/settings.xml').decode())
            self.assertNotIn('TSB.dotx', archive.read('word/_rels/settings.xml.rels').decode())
            self.assertIn('<w:defaultTabStop', archive.read('word/settings.xml').decode())
            with zipfile.ZipFile(io.BytesIO(original)) as before:
                for name in ('word/document.xml', 'word/styles.xml', '[Content_Types].xml'):
                    self.assertEqual(archive.read(name), before.read(name))
        from .file_validation import validate_office
        validate_office(cleaned, '.docx')  # The cleaned copy passes the reading-preview checks.

    def test_clean_files_and_liaison_zip_members(self):
        clean = office_file(template='', image='media/inside.png', links=('https://www.itu.int/',))
        clean = clean.replace(b'TargetMode="External"/></Relationships>', b'/></Relationships>')
        package = io.BytesIO()
        with zipfile.ZipFile(package, 'w') as archive:
            archive.writestr('LS.docx', office_file())
            archive.writestr('annex.txt', 'Annex text')
        cleaned, removed = neutralize(package.getvalue(), 'sp18-sg13-00273.zip')
        self.assertTrue(removed)
        self.assertTrue(all(item['part'].startswith('LS.docx:') for item in removed))
        with zipfile.ZipFile(io.BytesIO(cleaned)) as archive:
            self.assertEqual(archive.read('annex.txt'), b'Annex text')
            self.assertNotIn(b'attacker', archive.read('LS.docx'))
        pdf = b'%PDF-1.7 unchanged'
        self.assertEqual(neutralize(pdf, 'reading.pdf'), (pdf, []))


class ProcessingSlotTests(SimpleTestCase):
    def test_busy_slot_reports_instead_of_blocking_and_is_reentrant(self):
        import fcntl
        with tempfile.TemporaryDirectory() as folder, override_settings(FGTIDA_PROCESSING_LOCK_DIR=folder, FGTIDA_PROCESSING_SLOTS=1):
            with heavy_slot():
                with heavy_slot():  # Nested use in the same request does not deadlock.
                    pass
            holder = (Path(folder) / 'slot-0.lock').open('a+b')
            fcntl.flock(holder.fileno(), fcntl.LOCK_EX)  # Another process is processing a file.
            try:
                with self.assertRaises(ProcessingBusy), heavy_slot(wait=0.3):
                    pass
            finally:
                holder.close()
            with heavy_slot(wait=0.3):
                pass

    def test_parsers_run_at_low_priority(self):
        command = low_priority(['python', '-m', 'ietf.fgtida.extract_worker'])
        self.assertEqual(command[-3:], ['python', '-m', 'ietf.fgtida.extract_worker'])
        self.assertTrue(command[0].endswith('nice'))


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False)
class DiskStoreTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        override = self.settings(FGTIDA_BLOB_DIR=self.folder.name)
        override.enable()
        self.addCleanup(override.disable)

    def test_new_attachments_are_written_to_disk_and_stream_ranges(self):
        from .resource_files import CHUNK_SIZE, store_upload, stream_file
        media = b'\x00\x00\x00\x18ftypmp42' + bytes(range(256)) * (CHUNK_SIZE // 128)
        video = TrainingVideo.objects.create(title='Disk video', kind='video', published=True)
        store_upload(video, SimpleUploadedFile('talk.mp4', media))
        video.refresh_from_db()
        self.assertFalse(TrainingVideoChunk.objects.filter(resource=video).exists())
        self.assertEqual(video.sha256, hashlib.sha256(media).hexdigest())
        self.assertTrue(blobstore.verify(video.sha256))
        request = RequestFactory().get('/', HTTP_RANGE=f'bytes={CHUNK_SIZE - 10}-{CHUNK_SIZE + 9}')
        response = stream_file(request, video)
        self.assertEqual(response.status_code, 206)
        self.assertEqual(b''.join(response.streaming_content), media[CHUNK_SIZE - 10:CHUNK_SIZE + 10])
        whole = stream_file(RequestFactory().get('/'), video)
        self.assertEqual(b''.join(whole.streaming_content), media)

    def test_database_attachments_keep_working_and_move_to_disk(self):
        from .resource_files import read_bytes
        media = b'\x00\x00\x00\x18ftypmp42 legacy recording bytes'
        video = TrainingVideo.objects.create(title='Legacy video', kind='video', published=True, filename='old.mp4',
            file_size=len(media), content_type='video/mp4', file_version='v1', sha256=hashlib.sha256(media).hexdigest())
        TrainingVideoChunk.objects.create(resource=video, position=0, content=media)
        document = Document.objects.create(name='disk-store-doc', title='Disk store document', type_id='tida',
                                           group=core.groups().get(acronym='tida'), rev='00')
        pdf = b'%PDF-1.4 alternative'
        alternative = DocumentFormat.objects.create(document=document, revision='00', kind='pdf', filename='a.pdf',
                                                    content=pdf, sha256=hashlib.sha256(pdf).hexdigest())
        self.assertEqual(bytes(DocumentFormat.objects.filter(pk=alternative.pk).values_list('content', flat=True).get()), b'')
        self.assertEqual(DocumentFormat.objects.get(pk=alternative.pk).data, pdf)
        # A row written before this change still holds its bytes in PostgreSQL.
        DocumentFormat.objects.filter(pk=alternative.pk).update(content=pdf)
        self.assertEqual(read_bytes(video), media)
        output = StringIO()
        call_command('move_fgtida_files_to_disk', stdout=output)
        self.assertIn('Would move', output.getvalue())
        self.assertTrue(TrainingVideoChunk.objects.exists())
        call_command('move_fgtida_files_to_disk', apply=True, stdout=StringIO())
        self.assertFalse(TrainingVideoChunk.objects.exists())
        self.assertEqual(read_bytes(TrainingVideo.objects.get(pk=video.pk)), media)
        self.assertEqual(bytes(DocumentFormat.objects.filter(pk=alternative.pk).values_list('content', flat=True).get()), b'')
        self.assertEqual(DocumentFormat.objects.get(pk=alternative.pk).data, pdf)
        self.assertIn('0 record(s)', self._run_again())

    def _run_again(self):
        output = StringIO()
        call_command('move_fgtida_files_to_disk', apply=True, stdout=output)
        return output.getvalue()

    def test_published_office_files_have_external_links_removed_and_original_kept(self):
        original = office_file()
        package = io.BytesIO()
        with zipfile.ZipFile(package, 'w') as archive:
            archive.writestr('SG13-LS273.docx', original)
        received = package.getvalue()
        document = Document(name='sp18-test-ls', title='Liaison with an external template', type_id='tida',
                            group=core.groups().get(acronym='tida'))
        core.save_document(document, core.actor_for(), 'Imported liaison.', data=received, filename='sp18-test-ls.zip')
        published = Path(document.get_file_name()).read_bytes()
        self.assertNotEqual(published, received)
        with zipfile.ZipFile(io.BytesIO(published)) as archive:
            self.assertNotIn(b'attacker', archive.read('SG13-LS273.docx'))
        version = DocumentVersion.objects.get(document=document)
        self.assertEqual(version.source_metadata['file_sha256'], hashlib.sha256(published).hexdigest())
        self.assertEqual(blobstore.read(version.source_metadata['received_sha256']), received)
        self.assertTrue(version.source_metadata['external_links_removed'])
