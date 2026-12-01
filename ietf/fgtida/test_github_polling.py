"""Read-side polling: immutable versions, overrides, coverage and API boundaries."""
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from . import core, tests as native_tests
from .github_catalog import store_source, sync_repository, preserve_manual_document
from .github_client import GitHubClient, GitHubRateLimit
from .models import GitHubAccount, GitHubRepository, GitHubSource, GitHubWorkingCopy, WorkingGroupConfiguration, WorkItem


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class PublicReadTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.account = SimpleNamespace(pk=1, installation_id=None)

    def response(self, status, body=None, headers=None):
        response = Mock(status_code=status, headers=headers or {})
        response.iter_content.return_value = [json.dumps(body).encode()] if body is not None else []
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        return response

    def test_public_fallback_never_enables_writes(self):
        with patch('ietf.fgtida.github_client.installation_token', side_effect=OSError('Secret file unavailable')):
            client = GitHubClient(self.account, public_read=True)
            self.assertIsNone(client.token)
            with self.assertRaises(ValidationError):
                client.request('POST', '/repos/o/r')
            with self.assertRaises(OSError):
                GitHubClient(self.account, write=True, public_read=True)

    def test_redirects_are_bounded_and_never_forward_tokens_to_another_host(self):
        with patch('ietf.fgtida.github_client.installation_token', return_value='fixture'), patch('ietf.fgtida.github_client.requests.request') as request:
            request.side_effect = [self.response(301, headers={'Location': 'https://api.github.com/repos/o/new'}), self.response(200, {'id': 1})]
            self.assertEqual(GitHubClient(self.account, public_read=True).request('GET', '/repos/o/old'), {'id': 1})
            request.reset_mock()
            request.side_effect = [self.response(302, headers={'Location': 'https://127.0.0.1/private'})]
            with self.assertRaises(ValidationError):
                GitHubClient(self.account, public_read=True).request('GET', '/repos/o/old')
            self.assertEqual(request.call_count, 1)

    def test_conditional_read_revalidates_and_uses_304_body(self):
        with patch('ietf.fgtida.github_client.installation_token', return_value=None), patch('ietf.fgtida.github_client.requests.request') as request:
            request.side_effect = [self.response(200, {'sha': 'a'*40}, {'ETag': '"fixture"'}), self.response(304)]
            for _ in range(2):
                self.assertEqual(GitHubClient(self.account, public_read=True).request('GET', '/repos/o/r/commits/main')['sha'], 'a'*40)
            self.assertEqual(request.call_args.kwargs['headers']['If-None-Match'], '"fixture"')

    def test_rate_limit_stops_without_retrying(self):
        with patch('ietf.fgtida.github_client.installation_token', return_value=None), patch('ietf.fgtida.github_client.requests.request', return_value=self.response(403, headers={'X-RateLimit-Remaining': '0'})) as request:
            with self.assertRaises(GitHubRateLimit):
                GitHubClient(self.account, public_read=True).request('GET', '/repos/o/r')
            self.assertEqual(request.call_count, 1)

    def test_bold_rst_charter_history_and_bulleted_version(self):
        from .source_versions import declared_version
        for source in ['- **Charter version:** v0.1\n',
                'Revision History\n================\n\n.. list-table::\n\n   * - Version\n     - Date\n   * - **0.1**\n     - 2026-11-27\n']:
            self.assertEqual(declared_version(source), '0.1')

    def test_two_hour_poll_and_minute_queue_are_independent(self):
        from deploy import maintenance
        clock, sleeps = [1000.0], []
        def sleep(seconds):
            sleeps.append(seconds)
            if len(sleeps) == 5:
                raise StopIteration
            clock[0] += 7200 if len(sleeps) == 3 else seconds
        with patch.dict(os.environ, {}, clear=True), patch.object(maintenance, 'invoke', return_value=True) as invoke, patch.object(maintenance.time, 'monotonic', side_effect=lambda: clock[0]), patch.object(maintenance.time, 'sleep', side_effect=sleep):
            with self.assertRaises(StopIteration):
                maintenance.main('github')
        jobs = [call.args[0][0] for call in invoke.call_args_list]
        self.assertEqual(jobs, ['process_fgtida_github', 'sync_fgtida_github', 'process_fgtida_github', 'process_fgtida_github', 'sync_fgtida_github', 'process_fgtida_github'])

    def test_invalid_poll_interval_does_not_affect_mail_loop(self):
        from deploy import maintenance
        with patch.dict(os.environ, {'FGTIDA_GITHUB_POLL_SECONDS': 'invalid'}), patch.object(maintenance.time, 'sleep', side_effect=StopIteration):
            with self.assertRaises(SystemExit):
                maintenance.main('github')
            with self.assertRaises(StopIteration):
                maintenance.main('mail')


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False)
class PollingDocumentTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.account = GitHubAccount.objects.create(organization='FG-TIDA')
        self.repo = GitHubRepository.objects.create(account=self.account, name='charter', group=self.root,
            github_id=123, mode='files', paths=['charter.md'])

    def store(self, text, sha='a'*40):
        return store_source(self.repo, 'file:charter.md', text, 'charter.md', 'Test charter',
            self.repo.url+'/blob/main/charter.md', sha, source_metadata={'github_commit': sha}, verified_public=True)

    def test_new_meeting_minutes_are_linked_before_writing_the_archive(self):
        from datetime import date
        from django.conf import settings
        from ietf.meeting.models import Meeting
        meeting = Meeting.objects.create(number='tida-2026-11-04-preparation-meeting-5',
            date=date(2026, 11, 4), type_id='tida', days=1, time_zone='UTC')
        self.repo.name, self.repo.document_type = 'meetings', 'slides'
        self.repo.paths = ['20*/minutes.md']
        self.repo.save()
        client = Mock()
        source_path = '2026-11-4-preparation-meeting-5/minutes.md'
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [
            {'type': 'blob', 'path': source_path, 'sha': 'b'*40}]}
        client.blob.return_value = b'# Meeting minutes\n\nVersion: 0.1\n\nMeeting discussion.'
        permitted = Path(settings.AGENDA_PATH).resolve()
        original_open = Path.open
        def guarded_open(path, mode='r', *args, **kwargs):
            if any(flag in mode for flag in 'wax+') and not path.resolve().is_relative_to(permitted):
                raise PermissionError(13, 'Read-only application directory', str(path))
            return original_open(path, mode, *args, **kwargs)
        with patch.object(Path, 'open', guarded_open):
            sync_repository(self.repo, client=client, metadata={'id': 123})
        source = GitHubSource.objects.get(repository=self.repo, source_key='file:'+source_path)
        document = source.document
        self.assertEqual(document.get_related_meeting().pk, meeting.pk)
        self.assertTrue(Path(document.get_file_name()).is_relative_to(permitted / meeting.number / 'minutes'))
        self.assertEqual(Path(document.get_file_name()).read_bytes(), client.blob.return_value)
        self.assertTrue(Path(document.get_file_name()).with_suffix('.txt').exists())
        self.assertEqual(sync_repository(self.repo, client=client, metadata={'id': 123}), ['unchanged; equal'])
        self.assertEqual(document.session_set.count(), 1)

    def test_missing_meeting_does_not_create_or_archive_minutes_in_preview_or_apply(self):
        from ietf.meeting.models import Session
        self.repo.name = 'meetings'
        self.repo.save()
        for dry_run in [True, False]:
            with self.assertRaisesMessage(ValidationError, 'No existing FG-TIDA meeting'):
                store_source(self.repo, 'file:2026-11-4-preparation-meeting-5/minutes.md',
                    b'# Minutes\nVersion: 0.1', 'minutes.md', 'Minutes',
                    self.repo.url+'/blob/main/2026-11-4-preparation-meeting-5/minutes.md', 'a'*40,
                    kind='minutes', dry_run=dry_run, verified_public=True)
        self.assertFalse(GitHubSource.objects.filter(repository=self.repo).exists())
        self.assertFalse(Session.objects.exists())

    def test_partial_reusable_slide_import_is_linked_on_retry_without_moving_files(self):
        from datetime import date
        from ietf.meeting.models import Meeting
        self.repo.name, self.repo.document_type = 'meetings', 'slides'
        self.repo.paths = ['20*/*.txt']
        self.repo.save()
        client = Mock()
        path = '2026-11-4-preparation-meeting-5/slides.txt'
        client.request.side_effect = lambda method, route: {'sha': 'a'*40} if '/commits/' in route else {'tree': [
            {'type': 'blob', 'path': path, 'sha': 'b'*40}]}
        client.blob.return_value = b'Version: 0.1\nSlides already imported'
        sync_repository(self.repo, client=client, metadata={'id': 123})
        doc = GitHubSource.objects.get(repository=self.repo).document
        original_path = doc.get_file_name()
        self.assertFalse(doc.session_set.exists())
        meeting = Meeting.objects.create(number='tida-2026-11-04-preparation-meeting-5',
            date=date(2026, 11, 4), type_id='tida', days=1, time_zone='UTC')
        self.assertEqual(sync_repository(self.repo, client=client, metadata={'id': 123}), ['unchanged; equal'])
        doc.refresh_from_db()
        self.assertTrue(doc.session_set.filter(meeting=meeting).exists())
        self.assertEqual(doc.get_file_name(), original_path)
        self.assertEqual(Path(original_path).read_bytes(), client.blob.return_value)
        self.assertEqual(doc.tida_versions.count(), 1)
        self.assertEqual(client.blob.call_count, 1)

    def test_manual_meeting_source_does_not_create_or_change_material_links(self):
        from datetime import date
        from ietf.meeting.models import Meeting
        self.store(b'Version: 0.1\nManual record')
        source = GitHubSource.objects.get(repository=self.repo)
        source.source_key = 'file:2026-11-4-preparation-meeting-5/minutes.md'
        source.sync_mode = 'manual'
        source.save()
        self.repo.name = 'meetings'
        self.repo.save()
        meeting = Meeting.objects.create(number='tida-2026-11-04-preparation-meeting-5',
            date=date(2026, 11, 4), type_id='tida', days=1, time_zone='UTC')
        result = store_source(self.repo, source.source_key, b'Version: 0.2\nChanged upstream',
            'minutes.md', 'Minutes', self.repo.url+'/blob/main/'+source.source_key[5:], 'b'*40,
            kind='minutes', verified_public=True)
        self.assertEqual(result, 'manual/excluded')
        self.assertFalse(meeting.session_set.exists())
        self.assertFalse(source.document.session_set.exists())
        self.assertEqual(Path(source.document.get_file_name()).read_bytes(), b'Version: 0.1\nManual record')

    def test_failed_meeting_file_validation_rolls_back_material_session(self):
        from datetime import date
        from ietf.meeting.models import Meeting
        meeting = Meeting.objects.create(number='tida-2026-11-04-preparation-meeting-5',
            date=date(2026, 11, 4), type_id='tida', days=1, time_zone='UTC')
        self.repo.name = 'meetings'
        self.repo.save()
        with patch('ietf.fgtida.github_catalog.core.save_document', side_effect=ValidationError('Security check required')):
            with self.assertRaisesMessage(ValidationError, 'Security check required'):
                store_source(self.repo, 'file:2026-11-4-preparation-meeting-5/minutes.md',
                    b'# Minutes\nVersion: 0.1', 'minutes.md', 'Minutes',
                    self.repo.url+'/blob/main/2026-11-4-preparation-meeting-5/minutes.md', 'a'*40,
                    kind='minutes', verified_public=True)
        self.assertFalse(meeting.session_set.exists())
        self.assertFalse(GitHubSource.objects.filter(repository=self.repo).exists())

    def test_permission_error_is_reported_as_storage_failure(self):
        with patch('ietf.fgtida.management.commands.sync_fgtida_github.GitHubClient') as client, patch(
                'ietf.fgtida.management.commands.sync_fgtida_github.sync_repository', side_effect=PermissionError('denied')):
            client.return_value.request.return_value = {'id': 123}
            with self.assertRaisesMessage(CommandError, 'Filesystem access was denied during import'):
                call_command('sync_fgtida_github', repository=self.repo.full_name, apply=True, skip_checks=True, stdout=io.StringIO())
        self.repo.refresh_from_db()
        self.assertIn('Filesystem access was denied', self.repo.last_error)

    def test_same_version_changes_preserve_reading_preview_and_archive(self):
        self.store(b'# Test charter\nVersion: 0.1\nOriginal body.')
        source = GitHubSource.objects.get(repository=self.repo)
        doc = source.document
        original = Path(doc.get_file_name()).read_bytes()
        self.assertIn('equal version; kept', self.store(b'# Test charter\nVersion: 0.1\nChanged body.', 'b'*40))
        doc.refresh_from_db()
        self.assertEqual(doc.rev, '00')
        self.assertEqual(Path(doc.get_file_name()).read_bytes(), original)
        self.assertNotContains(self.client.get('/doc/'+doc.name+'/'), 'Changed body.')
        self.assertFalse(GitHubWorkingCopy.objects.filter(document=doc).exists())
        archive = self.client.get('/doc/'+doc.name+'/revision/0.1/')
        self.assertContains(archive, 'Original body.')
        self.assertNotContains(archive, 'Changed body.')
        self.store(b'# Test charter\nVersion: 0.2\nNext archive.', 'c'*40)
        doc.refresh_from_db()
        self.assertEqual(doc.tida_versions.get(revision=doc.rev).version, '0.2')
        self.assertFalse(GitHubWorkingCopy.objects.filter(document=doc).exists())

    def test_manual_override_hides_working_source_and_remains_untouched(self):
        self.store(b'Version: 0.1\nOriginal')
        self.store(b'Version: 0.1\nWorking', 'b'*40)
        doc = GitHubSource.objects.get(repository=self.repo).document
        preserve_manual_document(doc)
        self.assertEqual(self.store(b'Version: 0.2\nUpstream edit'), 'manual/excluded')
        self.assertNotContains(self.client.get('/doc/'+doc.name+'/'), 'GitHub working copy')
        self.assertEqual(self.client.get('/doc/'+doc.name+'/github-working-source/').status_code, 404)

    def test_working_download_blocks_revoked_scan_status(self):
        self.store(b'Version: 0.1\nOriginal')
        doc = GitHubSource.objects.get(repository=self.repo).document
        self.repo.mode = 'workitem'
        self.repo.save()
        WorkItem.objects.create(document=doc, repository=self.repo, short_name='test')
        self.store(b'Version: 0.2\nWorking', 'b'*40)
        url = '/doc/'+doc.name+'/github-working-source/'
        self.assertEqual(self.client.get(url).status_code, 200)
        with override_settings(FGTIDA_UPLOAD_SCAN_REQUIRED=True):
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertNotContains(self.client.get('/doc/'+doc.name+'/'), '<p>Working</p>')

    def test_unchanged_tree_avoids_blob_download_and_extra_archives(self):
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [{'type': 'blob', 'path': 'charter.md', 'sha': 'b'*40}]}
        client.blob.return_value = b'# Test charter\nVersion: 0.1\nBody.'
        for _ in range(2):
            sync_repository(self.repo, client=client, metadata={'id': 123})
        self.assertEqual(client.blob.call_count, 1)
        self.assertEqual(GitHubSource.objects.get(repository=self.repo).document.tida_versions.count(), 1)

    def test_changed_chapter_invalidates_unchanged_entry_blob(self):
        self.repo.paths = ['src/doc/index.rst']
        self.repo.save()
        client = Mock()
        tree = {'tree': [{'type': 'blob', 'path': 'src/doc/index.rst', 'sha': 'a'*40},
                         {'type': 'blob', 'path': 'src/doc/chapters/body.rst', 'sha': 'b'*40}]}
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else tree
        client.blob.side_effect = lambda repo, sha, path, **kwargs: b'Chapter content.' if '/chapters/' in path else b'Version: 0.1\nIndex.'
        sync_repository(self.repo, client=client, metadata={'id': 123})
        tree['tree'][1]['sha'] = 'c'*40
        sync_repository(self.repo, client=client, metadata={'id': 123})
        self.assertEqual(client.blob.call_count, 4)

    def test_identical_source_moved_to_another_repository_refreshes_its_url(self):
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [
            {'type': 'blob', 'path': 'charter.md', 'sha': 'b'*40}]}
        client.blob.return_value = b'# Test charter\nVersion: 0.1\nOriginal body.'
        sync_repository(self.repo, client=client, metadata={'id': 123})
        source = GitHubSource.objects.get(repository=self.repo)
        document_id = source.document_id
        target = GitHubRepository.objects.create(account=self.account, name='new-location', group=self.root,
            github_id=456, mode='files', paths=['charter.md'])
        source.repository = target
        source.save(update_fields=['repository'])
        sync_repository(target, client=client, metadata={'id': 456})
        source.refresh_from_db()
        self.assertEqual(source.document_id, document_id)
        self.assertEqual(source.source_url, target.url+'/blob/main/charter.md')
        self.assertEqual(source.document.tida_versions.count(), 1)
        self.assertEqual(client.blob.call_count, 2)

    def test_explicit_resume_does_not_skip_identical_tree_after_admin_override(self):
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [
            {'type': 'blob', 'path': 'charter.md', 'sha': 'b'*40}]}
        client.blob.return_value = b'# Test charter\nVersion: 0.1\nOriginal body.'
        sync_repository(self.repo, client=client, metadata={'id': 123})
        source = GitHubSource.objects.get(repository=self.repo)
        preserve_manual_document(source.document)
        # GitHubSourceAdmin clears checksum when an editor explicitly resumes.
        GitHubSource.objects.filter(pk=source.pk).update(sync_mode='automatic', checksum='')
        sync_repository(self.repo, client=client, metadata={'id': 123})
        self.assertEqual(client.blob.call_count, 2)
        self.assertFalse(GitHubWorkingCopy.objects.filter(document=source.document).exists())

    def test_one_invalid_source_does_not_skip_other_valid_sources(self):
        self.repo.paths = ['*.md']
        self.repo.save()
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [
            {'type': 'blob', 'path': 'first.md', 'sha': 'b'*40}, {'type': 'blob', 'path': 'second.md', 'sha': 'c'*40}]}
        client.blob.return_value = b'Body'
        with patch('ietf.fgtida.github_catalog.store_source', side_effect=[ValidationError('Held file'), 'created']) as store:
            with self.assertRaisesMessage(ValidationError, 'Other valid sources were processed'):
                sync_repository(self.repo, client=client, metadata={'id': 123})
        self.assertEqual(store.call_count, 2)

    def test_versioned_work_item_keeps_higher_branch_version_out_of_archive(self):
        self.store(b'Version: 0.1\nOriginal')
        doc = GitHubSource.objects.get(repository=self.repo).document
        self.repo.mode = 'workitem'
        self.repo.save()
        WorkItem.objects.create(document=doc, repository=self.repo, short_name='test')
        self.store(b'Version: 0.2\nBranch draft', 'b'*40)
        self.assertEqual(doc.tida_versions.count(), 1)
        self.assertEqual(GitHubWorkingCopy.objects.get(document=doc).declared_version, '0.2')

    def test_template_issue_updates_keep_the_rst_package(self):
        from .source_packages import pack
        package = pack({'index.rst': b'Title\n=====\n\nVersion: 0.2\nUpdated issue.'})
        metadata = {'authors': [], 'affiliations': [], 'contacts': [], 'contact_emails': [],
            'template_adaptation': {'version': '0.2'}}
        self.store(b'Version: 0.1\nOriginal')
        source = GitHubSource.objects.get(repository=self.repo)
        source.source_key, source.source_metadata = 'issue:1', {'issue_template': True}
        source.save()
        with patch('ietf.fgtida.issue_packages.prepare_issue', return_value=(package, metadata)):
            store_source(self.repo, 'issue:1', b'Version: 0.2\nUpdated Markdown', 'issue.md', 'Title', self.repo.url+'/issues/1', 'updated')
        source.document.refresh_from_db()
        self.assertEqual(Path(source.document.get_file_name()).read_bytes(), package)
        self.assertContains(self.client.get('/doc/'+source.document.name+'/'), 'Updated issue.')

    def test_verified_rename_keeps_mapping_and_document_identity(self):
        self.store(b'Version: 0.1\nOriginal')
        source = GitHubSource.objects.get(repository=self.repo)
        original_id = source.document_id
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [{'type': 'blob', 'path': 'charter.md', 'sha': 'b'*40}]}
        client.blob.return_value = b'Version: 0.1\nOriginal'
        sync_repository(self.repo, client=client, metadata={'id': 123, 'full_name': 'FG-TIDA/renamed'})
        self.repo.refresh_from_db()
        source.refresh_from_db()
        self.assertEqual(self.repo.name, 'renamed')
        self.assertEqual(source.document_id, original_id)
        self.assertIn('/renamed/', source.source_url)
        with self.assertRaises(ValidationError):
            sync_repository(self.repo, client=client, metadata={'id': 123, 'full_name': 'unconfigured/renamed'})

    def test_discovery_supports_uppercase_and_nonprefixed_specs_without_reenabling(self):
        from .github_discovery import discover
        WorkingGroupConfiguration.objects.create(group=self.root, number=6, github_account=self.account)
        client = Mock()
        def repo(name, number):
            return {'id': number, 'name': name, 'full_name': 'FG-TIDA/'+name, 'html_url': 'https://github.com/FG-TIDA/'+name, 'default_branch': 'main'}
        client.pages.return_value = [repo('WG6-ATHENA-charter', 456), repo('trustmgt-registries', 789), repo('disabled', 123)]
        client.request.return_value = {'tree': [{'type': 'blob', 'path': 'src/doc/index.rst'}]}
        self.repo.enabled = False
        self.repo.save()
        discover(lambda account: client, True, lambda message: None)
        self.assertEqual(GitHubRepository.objects.count(), 3)
        self.assertTrue(GitHubRepository.objects.filter(name='WG6-ATHENA-charter', document_type='charter').exists())
        self.repo.refresh_from_db()
        self.assertFalse(self.repo.enabled)

    def test_local_audit_is_read_only_and_excludes_user_contacts(self):
        self.store(b'Version: 0.1\nOriginal')
        output = io.StringIO()
        call_command('audit_fgtida_github_sync', stdout=output, skip_checks=True)
        self.assertTrue(json.loads(output.getvalue())['read_only'])
        self.assertNotIn(self.user.email, output.getvalue())

    def test_encoded_source_link_reuses_existing_document(self):
        from ietf.doc.models import Document
        document = Document(name='fg-tida-legacy-encoded-source', title='Legacy document', group=self.root,
            type_id='tida', external_url=self.repo.url+'/blob/main/charter%20draft.md')
        core.save_document(document, core.actor_for(), 'Legacy source', data=b'Original', filename='original.txt')
        store_source(self.repo, 'file:charter draft.md', b'Version: 0.1\nUpdated', 'charter draft.md', 'Updated',
            self.repo.url+'/blob/main/charter draft.md', 'a'*40)
        self.assertEqual(GitHubSource.objects.get(repository=self.repo).document_id, document.pk)

    def test_targeted_cli_failure_updates_last_error(self):
        with patch('ietf.fgtida.management.commands.sync_fgtida_github.GitHubClient') as client, patch('ietf.fgtida.management.commands.sync_fgtida_github.sync_repository', side_effect=ValidationError('Source validation failed')):
            client.return_value.request.return_value = {'id': 123}
            with self.assertRaises(CommandError):
                call_command('sync_fgtida_github', repository=self.repo.full_name, apply=True, skip_checks=True, stdout=io.StringIO())
        self.repo.refresh_from_db()
        self.assertEqual(self.repo.last_error, 'Source validation failed')

    def test_unknown_numeric_identity_cannot_auto_accept_a_rename(self):
        self.repo.github_id = None
        self.repo.save()
        with patch('ietf.fgtida.management.commands.sync_fgtida_github.GitHubClient') as client:
            client.return_value.request.return_value = {'id': 456, 'full_name': 'FG-TIDA/renamed'}
            with self.assertRaises(CommandError):
                call_command('sync_fgtida_github', repository=self.repo.full_name, apply=True, skip_checks=True, stdout=io.StringIO())
        self.repo.refresh_from_db()
        self.assertIsNone(self.repo.github_id)
        self.assertEqual(self.repo.name, 'charter')

    def test_bad_utf8_source_does_not_skip_valid_sources(self):
        self.repo.paths = ['*.md']
        self.repo.save()
        client = Mock()
        client.request.side_effect = lambda method, path: {'sha': 'a'*40} if '/commits/' in path else {'tree': [
            {'type': 'blob', 'path': 'first.md', 'sha': 'b'*40}, {'type': 'blob', 'path': 'second.md', 'sha': 'c'*40}]}
        client.blob.side_effect = [b'\xff', b'# Valid text']
        with patch('ietf.fgtida.github_catalog.store_source', return_value='created') as store:
            with self.assertRaises(ValidationError):
                sync_repository(self.repo, client=client, metadata={'id': 123})
        self.assertEqual(store.call_count, 1)
        self.assertEqual(store.call_args.args[1], 'file:second.md')

    def test_missing_branch_is_a_reported_failure(self):
        client = Mock()
        client.request.return_value = None
        with self.assertRaisesMessage(ValidationError, 'branch is unavailable'):
            sync_repository(self.repo, client=client, metadata={'id': 123})
        client.blob.assert_not_called()

    def test_rate_limited_cli_stops_before_the_next_repository(self):
        GitHubRepository.objects.create(account=self.account, name='another', group=self.root, github_id=456)
        with patch('ietf.fgtida.management.commands.sync_fgtida_github.GitHubClient') as client, patch('ietf.fgtida.management.commands.sync_fgtida_github.sync_repository', side_effect=GitHubRateLimit('Rate limited')) as sync:
            client.return_value.request.return_value = {'id': 123}
            with self.assertRaises(CommandError):
                call_command('sync_fgtida_github', apply=True, skip_checks=True, stdout=io.StringIO())
        self.assertEqual(sync.call_count, 1)
