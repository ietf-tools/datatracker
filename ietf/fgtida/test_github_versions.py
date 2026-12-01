"""Prevent a remote edit or rollback from hiding a newer tracker document."""
import hashlib
import io
import json
from pathlib import Path
from unittest.mock import Mock, patch
from django.test import SimpleTestCase, TestCase, override_settings
from django.core.exceptions import ValidationError
from . import core, tests as native_tests
from .github_catalog import store_source, sync_repository, preserve_manual_document
from .github_versions import compare, status
from .models import GitHubAccount, GitHubRepository, GitHubSource, GitHubWorkingCopy, WorkItem


class NumericComparisonTests(SimpleTestCase):
    def test_only_complete_xy_versions_are_accepted(self):
        from .source_versions import declared_version
        from .versioning import parts
        for value in ['1.2.3', '1.2-beta', '1.2+build', '01.2', '1', 1.2, 1, [], {}]:
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    parts(value)
                self.assertEqual(compare('0.9', value), 'review')
                if isinstance(value, str):
                    self.assertIsNone(declared_version('Version: '+value+'\n'))
        for field in ['Version: **0.90**', '- **Charter version:** v0.90', '|Charter version|0.90|']:
            self.assertEqual(declared_version(field+'\n'), '0.90')

    def test_decimal_order_and_missing_versions(self):
        for local, remote, expected in [('0.9', '0.1', 'tracker_ahead'), ('0.90', '0.3', 'tracker_ahead'),
                ('0.9', '0.10', 'tracker_ahead'), ('0.9', '0.90', 'equal'), ('1.0', '0.90', 'tracker_ahead'),
                ('0.01', '0.1', 'github_ahead'), ('1.00', '1.0', 'equal'),
                ('0.3', '0.3', 'equal'), ('0.3', None, 'review'), (None, '0.3', 'review')]:
            self.assertEqual(compare(local, remote), expected)

    def test_markdown_history_wins_over_protocol_versions(self):
        from .source_versions import declared_version
        self.assertEqual(declared_version('# Charter\n## History\n|Version|Date|\n|---|---|\n|0.9||\n'
            '## Protocols\n|Version|Name|\n|---|---|\n|9.0|Other standard|\n'), '0.9')

    def test_history_uses_decimal_order(self):
        from .source_versions import declared_version
        self.assertEqual(declared_version('History\n-------\n|Version|Change|\n|---|---|\n'
            '|0.9|First|\n|0.10|Lower decimal value|\n'), '0.9')

    def test_report_version_with_date_wins_over_listed_contribution_versions(self):
        from .source_versions import declared_version
        for version in ['0.10', '0.7']:
            report = ('# Paris Dispatch Committee\n## Report\n\n'
                f'- **Version:** v{version}, 30 November 2026\n\n'
                '| ID | Version | Title |\n|---|---|---|\n'
                '| INCUBATION-009 | 1.1 | A listed contribution |\n')
            self.assertEqual(declared_version(report), version)

    def test_rst_metadata_version_is_not_replaced_by_a_comparison_table(self):
        from .source_versions import declared_version
        text = ('Charter\n=======\n\n.. list-table::\n\n'
            '   * - **Charter version**\n     - 0.4\n\n'
            '| Version | Protocol |\n|---|---|\n|9.0|Other standard|\n')
        self.assertEqual(declared_version(text), '0.4')


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False)
class VersionPolicyTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.account = GitHubAccount.objects.create(organization='FG-TIDA')
        self.repo = GitHubRepository.objects.create(account=self.account, name='test-charter', group=self.root,
            github_id=123, mode='files', paths=['charter.md'])

    def store(self, content, sha='a'*40, **kwargs):
        return store_source(self.repo, 'file:charter.md', content, 'charter.md', 'Charter',
            self.repo.url+'/blob/main/charter.md', sha, verified_public=True, **kwargs)

    def source(self):
        return GitHubSource.objects.select_related('repository__account', 'document').get(repository=self.repo)

    def test_older_and_unknown_sources_preserve_bytes_preview_and_versions(self):
        original = b'# Charter\nVersion: 0.90\nTracker current text.'
        self.store(original)
        doc = self.source().document
        for content, result in [(b'Version: 0.3\nOld upstream text.', 'tracker_ahead'),
                                (b'No declared version.\nUnversioned upstream text.', 'review')]:
            self.store(content, 'b'*40)
            source = self.source()
            self.assertEqual(status(source)['state'], result)
            self.assertEqual(source.checksum, hashlib.sha256(original).hexdigest())
            self.assertEqual(Path(doc.get_file_name()).read_bytes(), original)
            self.assertEqual(doc.tida_versions.count(), 1)
            response = self.client.get('/doc/'+doc.name+'/')
            self.assertContains(response, 'Tracker current text.')
            self.assertNotContains(response, 'upstream text.')
            if result == 'tracker_ahead':
                self.assertContains(response, 'Ahead of GitHub')
                self.assertContains(self.client.get('/doc/'), 'Ahead of GitHub')
            else:
                self.assertContains(response, 'GitHub version review required')
                self.assertNotContains(response, 'Ahead of GitHub')

    def test_newer_import_clears_ahead_badge_and_keeps_old_archive(self):
        self.store(b'Version: 0.9\nOriginal')
        self.store(b'Version: 0.3\nOlder')
        self.assertEqual(status(self.source())['state'], 'tracker_ahead')
        self.store(b'Version: 0.95\nLatest', 'c'*40)
        source = self.source()
        self.assertEqual(status(source)['state'], 'equal')
        self.assertEqual(set(source.document.tida_versions.values_list('version', flat=True)), {'0.9', '0.95'})
        self.assertContains(self.client.get('/doc/'+source.document.name+'/'), 'Latest')

    def test_legacy_low_label_cannot_downgrade_newer_source_contents(self):
        self.store(b'Version: 0.90\nCurrent contents')
        source = self.source()
        source.document.tida_versions.update(version='0.0')
        with self.assertRaisesMessage(ValidationError, 'archive declares version 0.90'):
            self.store(b'Version: 0.3\nOlder upstream')
        self.assertEqual(Path(source.document.get_file_name()).read_bytes(), b'Version: 0.90\nCurrent contents')
        self.assertEqual(source.document.tida_versions.count(), 1)

    def test_decimal_revision_validation_increments_and_equal_labels(self):
        from .versioning import next_version, correct_version
        self.store(b'Version: 0.9\nCurrent')
        doc = self.source().document
        self.assertEqual(next_version(doc), '1.0')
        for value in ['0.10', '0.90']:
            with self.assertRaises(ValidationError):
                next_version(doc, value)
        record = doc.tida_versions.get()
        correct_version(record, '0.90', core.actor_for())
        self.assertEqual(next_version(doc), '0.91')
        core.save_document(doc, core.actor_for(), 'Next decimal version', data=b'Version: 0.99\nNew', filename='doc.md')
        self.assertEqual(next_version(doc), '1.00')

    def test_same_decimal_source_label_keeps_archive(self):
        self.store(b'Version: 0.9\nAccepted')
        self.store(b'Version: 0.90\nDifferent upstream bytes', 'b'*40)
        source = self.source()
        self.assertEqual(status(source)['state'], 'equal')
        self.assertEqual(source.document.tida_versions.count(), 1)
        self.assertEqual(Path(source.document.get_file_name()).read_bytes(), b'Version: 0.9\nAccepted')

    def test_audit_reports_legacy_decimal_order_without_changing_records(self):
        from django.core.management import call_command
        from .models import DocumentVersion
        self.store(b'Version: 0.9\nAccepted')
        doc = self.source().document
        DocumentVersion.objects.create(document=doc, revision='01', version='0.10')
        output = io.StringIO()
        call_command('audit_fgtida_github_sync', stdout=output, skip_checks=True)
        report = json.loads(output.getvalue())
        self.assertEqual(report['version_order_review'][0]['document'], doc.name)
        self.assertEqual(list(doc.tida_versions.order_by('revision').values_list('version', flat=True)), ['0.9', '0.10'])
        with self.assertRaisesMessage(ValidationError, 'do not increase in decimal order'):
            self.store(b'Version: 1.0\nNew upstream')
        self.assertEqual(Path(doc.get_file_name()).read_bytes(), b'Version: 0.9\nAccepted')

    def test_detached_source_copy_cannot_change_another_documents_version(self):
        from .github_working import store
        from .github_versions import local_version
        self.store(b'Version: 0.1\nArchive')
        source = self.source()
        doc = source.document
        store(source, doc, b'Version: 0.9\nDraft', 'draft.md', 'Draft', '0.9', {})
        source.document = None
        source.save(update_fields=['document'])
        doc.refresh_from_db()
        self.assertEqual(local_version(doc), '0.1')

    def test_manual_override_is_observed_but_never_replaced(self):
        self.store(b'Version: 0.9\nAdmin text')
        doc = self.source().document
        preserve_manual_document(doc)
        self.store(b'Version: 0.3\nOlder')
        self.assertEqual(status(self.source())['state'], 'tracker_ahead')
        self.store(b'Version: 1.0\nNew upstream')
        source = self.source()
        self.assertEqual(status(source)['state'], 'github_ahead')
        self.assertTrue(status(source)['manual'])
        self.assertEqual(source.sync_mode, 'manual')
        self.assertEqual(doc.tida_versions.count(), 1)
        self.assertEqual(Path(doc.get_file_name()).read_bytes(), b'Version: 0.9\nAdmin text')

    def test_equal_version_changed_text_does_not_replace_archive_or_metadata(self):
        self.store(b'Version: 0.9\nAccepted text', source_metadata={'authors': ['Original author']})
        self.store(b'Version: 0.9\nChanged text', 'b'*40, source_metadata={'authors': ['Changed author']})
        source = self.source()
        self.assertEqual(status(source)['state'], 'equal')
        self.assertEqual(source.source_metadata['authors'], ['Original author'])
        self.assertEqual(Path(source.document.get_file_name()).read_bytes(), b'Version: 0.9\nAccepted text')
        self.assertEqual(source.document.tida_versions.count(), 1)

    def test_listing_version_labels_need_no_queries_or_network_after_prefetch(self):
        from .templatetags.fgtida import document_version, github_version_status
        self.store(b'Version: 0.9\nCurrent')
        self.store(b'Version: 0.3\nOlder')
        doc = self.source().document
        WorkItem.objects.create(document=doc, repository=self.repo, short_name='charter')
        records = list(core.documents().filter(pk=doc.pk))
        with self.assertNumQueries(0), patch('ietf.fgtida.github_client.GitHubClient.request') as network:
            self.assertEqual(document_version(records[0]), '0.9')
            self.assertEqual(github_version_status(records[0])['checks'][0]['state'], 'tracker_ahead')
        network.assert_not_called()

    def test_newer_pdf_and_source_never_offer_an_older_working_format_as_latest(self):
        from .github_versions import local_version, working_pdf_visible
        from .github_working import current, store
        self.store(b'Version: 0.1\nArchive')
        source = self.source()
        doc = source.document
        from pypdf import PdfWriter
        pdf = io.BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(pdf)
        item = WorkItem.objects.create(repository=self.repo, document=doc, short_name='charter',
            working_sha='a'*40, working_checksum='b'*64,
            working_pdf=pdf.getvalue(),
            working_manifest={'tracker_declared_version': '0.4'})
        store(source, doc, b'Version: 0.3\nOlder working source', 'draft.md', 'Draft', '0.3', {})
        self.assertEqual(local_version(doc), '0.4')
        self.assertTrue(working_pdf_visible(item))
        self.assertIsNone(current(doc))
        with patch('ietf.fgtida.files.extract_text', return_value='Version: 0.4\nLatest working PDF text'):
            response = self.client.get('/doc/'+doc.name+'/')
        self.assertContains(response, 'Latest working PDF text')
        self.assertContains(response, '0.4 (GitHub working PDF)')
        self.assertNotContains(response, 'Older working source')
        store(source, doc, b'Version: 0.5\nNewer working source', 'draft.md', 'Draft', '0.5', {})
        doc.refresh_from_db()
        self.assertEqual(local_version(doc), '0.5')
        self.assertFalse(working_pdf_visible(item))
        self.assertEqual(current(doc).declared_version, '0.5')
        self.repo.enabled = False
        self.repo.save()
        doc.refresh_from_db()
        self.assertEqual(local_version(doc), '0.1')
        self.assertIsNone(current(doc))

    def test_badge_requires_verified_current_source_identity(self):
        self.store(b'Version: 0.9\nOriginal')
        self.store(b'Version: 0.1\nOlder')
        source = self.source()
        source.source_url = source.source_url.replace('charter.md', 'moved.md')
        self.assertIsNone(status(source))
        source.refresh_from_db()
        source.repository.github_id = 456
        self.assertIsNone(status(source))
        source.refresh_from_db()
        source.repository.name = 'different-repository'
        self.assertIsNone(status(source))

    def test_unchanged_github_is_recompared_after_local_revision(self):
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [
            {'type': 'blob', 'path': 'charter.md', 'sha': 'b'*40}]}
        client.blob.return_value = b'Version: 0.1\nOriginal'
        sync_repository(self.repo, client=client, metadata={'id': 123})
        doc = self.source().document
        core.save_document(doc, core.actor_for(), 'Local revision', data=b'Version: 0.9\nLocal latest', filename='charter.md')
        sync_repository(self.repo, client=client, metadata={'id': 123})
        self.assertEqual(client.blob.call_count, 1)
        self.assertEqual(status(self.source())['state'], 'tracker_ahead')
        self.assertEqual(doc.tida_versions.count(), 2)

    def test_upstream_rollback_retains_newer_working_preview(self):
        self.store(b'Version: 0.1\nArchive')
        doc = self.source().document
        self.repo.mode = 'workitem'
        self.repo.save()
        WorkItem.objects.create(repository=self.repo, document=doc, short_name='charter')
        self.store(b'Version: 0.3\nAccepted draft', 'b'*40)
        self.store(b'Version: 0.2\nRolled back draft', 'c'*40)
        self.assertEqual(status(self.source())['state'], 'tracker_ahead')
        self.assertContains(self.client.get('/doc/'+doc.name+'/'), 'Accepted draft')
        self.assertEqual(GitHubWorkingCopy.objects.get(document=doc).declared_version, '0.3')

    def test_legacy_equal_or_older_working_copy_no_longer_hides_archive(self):
        from .github_working import store
        self.store(b'Version: 0.9\nLatest archive')
        source = self.source()
        store(source, source.document, b'Version: 0.1\nOld working body', 'draft.md', 'Old draft', '0.1', {})
        response = self.client.get('/doc/'+source.document.name+'/')
        self.assertContains(response, 'Latest archive')
        self.assertNotContains(response, 'Old working body')
        self.assertEqual(self.client.get('/doc/'+source.document.name+'/github-working-source/').status_code, 404)

    def test_unknown_issue_version_is_not_fabricated_by_template_adapter(self):
        self.store(b'Version: 0.9\nOriginal')
        source = self.source()
        source.source_key = 'issue:1'
        source.source_metadata = {'issue_template': True}
        source.save()
        with patch('ietf.fgtida.issue_packages.prepare_issue') as prepare:
            store_source(self.repo, 'issue:1', b'# Unversioned issue', 'issue.md', 'Issue',
                self.repo.url+'/issues/1', 'updated', verified_public=True)
        prepare.assert_not_called()
        self.assertEqual(status(self.source())['state'], 'review')
