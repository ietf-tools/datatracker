"""Import the published Report 2 as a checked native Session 13 document."""
from datetime import date
import hashlib
from pathlib import Path
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from ietf.doc.models import Document, State
from ietf.meeting.models import Session, SessionPresentation
from ietf.fgtida import core
from ietf.fgtida.github_client import GitHubClient

NAME = 'paris-2026-dispatch-report-2-working-groups'
TITLE = 'Dispatch Committee - Report 2: Working Groups to discuss - Arnaud Taddei'
REPOSITORY = 'FG-TIDA/meetings'
COMMIT = 'ff227b8600806c87dfcbdd0566ad28ebcb94f088'
SOURCE_PATH = 'dispatch/2026-11-30-paris-dispatch-report-2-working-groups-v0.7.md'
SOURCE_URL = 'https://github.com/'+REPOSITORY+'/blob/main/'+SOURCE_PATH
EXPECTED_SHA256 = '2aed3f41b54c6f88a69b551b5c50014a3025afe21d73fccf149e056bf2da9300'


class Command(BaseCommand):
    help = 'Preview adding the full Markdown Report 2 to Paris Session 13; --apply imports and links it without rescheduling.'

    def add_arguments(self, parser):
        parser.add_argument('--meeting', default='tida-2026-11-30-first-focus-group-meeting')
        parser.add_argument('--apply', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        sessions = Session.objects.filter(meeting__number=options['meeting'], meeting__date=date(2026, 11, 30),
            meeting__type_id='tida', on_agenda=True, name__regex=r'^Session 13([^0-9]|$)')
        if sessions.count() != 1:
            raise CommandError('Select exactly one active Paris Session 13. No changes saved.')
        session = sessions.select_for_update().get()
        pinned_url = SOURCE_URL.replace('/blob/main/', '/blob/'+COMMIT+'/')
        choices = Document.objects.filter(Q(name=NAME) | Q(external_url__iexact=SOURCE_URL) | Q(external_url__iexact=pinned_url))
        if choices.count() > 1:
            raise CommandError('Multiple documents match this report. Review the existing mappings; no duplicate was created.')
        document = choices.select_for_update().first()
        if not options['apply']:
            self.stdout.write('Plan only: '+('reuse' if document else 'import')+' Report 2 v0.7, credit Arnaud Taddei, and attach it to Session 13 Documents/Slides. Session times and other materials remain unchanged.')
            return
        # Public, immutable snapshot; no App installation or repository writes.
        try:
            client = GitHubClient(SimpleNamespace(installation_id=None))
            data = client.blob(SimpleNamespace(full_name=REPOSITORY), COMMIT, SOURCE_PATH, limit=512*1024)
        except Exception:
            raise CommandError('The public report snapshot could not be downloaded. Check GitHub connectivity and retry; no changes saved.') from None
        if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
            raise CommandError('The report checksum does not match the reviewed v0.7 snapshot. No changes saved.')
        if document and document.uploaded_filename:
            path = Path(document.get_file_name())
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != EXPECTED_SHA256:
                raise CommandError('An existing report archive is missing or differs from the reviewed snapshot. Preserve the editor override and review it manually; no changes saved.')
            from ietf.fgtida.file_safety import validate_file
            try:
                validate_file(data, 'dispatch-report-2.md')
            except ValidationError:
                raise CommandError('The report must pass the configured file security checks before linking. No changes saved.') from None
        else:
            if document is None:
                document = Document(name=NAME, title=TITLE, group=core.groups().get(acronym='tida'),
                    type_id='slides', external_url=SOURCE_URL)
            state = None if document.pk and document.states.exists() else State.objects.filter(type_id=document.type_id, slug='active').first()
            try:
                core.save_document(document, core.actor_for(), 'Added the published Dispatch Committee Report 2 for Arnaud Taddei to Paris Session 13.',
                    data=data, filename='dispatch-report-2-working-groups-v0.7.md', version='0.7', state=state,
                    source_metadata={'authors': ['Arnaud Taddei'], 'snapshot': {'repository': 'https://github.com/'+REPOSITORY,
                        'commit': COMMIT, 'path': SOURCE_PATH, 'sha256': EXPECTED_SHA256}})
            except ValidationError:
                raise CommandError('The report must pass file security and archive-version checks before import. No changes saved.') from None
        order = max(session.presentations.values_list('order', flat=True), default=0)+1
        _, created = SessionPresentation.objects.get_or_create(session=session, document=document, defaults={'order': order})
        self.stdout.write('Report 2 v0.7 '+('attached' if created else 'already attached')+' to Session 13. Full reading preview and Markdown source use the existing file security checks. No agenda times, other materials, contribution numbers or approvals changed.')
