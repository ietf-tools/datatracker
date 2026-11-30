"""Link the published dispatch report without replacing the live meeting agenda."""
from datetime import date
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from ietf.meeting.models import Session
from ietf.fgtida.session_inventory import agenda_references


class Command(BaseCommand):
    help = 'Preview the Paris Session 5 dispatch-report link; use --apply to add it without rescheduling sessions.'

    def add_arguments(self, parser):
        parser.add_argument('--meeting', default='tida-2026-11-30-first-focus-group-meeting')
        parser.add_argument('--apply', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(__file__).resolve().parents[2] / 'paris_agenda_2026.json'
        rows = [row for row in json.loads(path.read_text(encoding='utf-8')) if row['event'].startswith('Session 5 ')]
        if len(rows) != 1:
            raise CommandError('Select exactly one reviewed Session 5 entry. No changes saved.')
        references = [item for item in agenda_references(rows[0]['event'])
            if item['url'].startswith('https://github.com/FG-TIDA/meetings/blob/main/dispatch/')]
        if not references:
            raise CommandError('The reviewed agenda has no published dispatch-report reference. No changes saved.')
        sessions = Session.objects.select_for_update().filter(meeting__number=options['meeting'],
            meeting__date=date(2026, 11, 30), meeting__type_id='tida', on_agenda=True,
            name__regex=r'^Session 5([^0-9]|$)')
        if sessions.count() != 1:
            raise CommandError('Select exactly one current Paris Session 5. No changes saved.')
        session = sessions.get()
        existing = {item['url'] for item in agenda_references(session.agenda_note)}
        missing = [item for item in references if item['url'] not in existing]
        if missing and options['apply']:
            session.agenda_note = '\n\n'.join([session.agenda_note.rstrip(), *(
                f'Document: [{item["title"]}]({item["url"]})' for item in missing)]).lstrip()
            session.save(update_fields=['agenda_note'])
        self.stdout.write(f'{"Applied" if options["apply"] else "Plan only"}: '
            f'{len(missing)} dispatch-report link(s) {"added" if options["apply"] else "to add"}. '
            'Session times, other agenda text, materials, contribution assignments and approvals unchanged.')
