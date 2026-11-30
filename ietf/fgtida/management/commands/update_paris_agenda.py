"""Apply the reviewed 30 November–1 December 2026 agenda without deleting sessions."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from ietf.doc.models import Document
from ietf.fgtida import core, workflow
from ietf.meeting.models import Session, Schedule, TimeSlot, SchedTimeSessAssignment, Room


BUNDLED_AGENDA_VERSION = '0.8'
BUNDLED_AGENDA_FILENAME = 'paris_agenda_2026_v08.docx'


class Command(BaseCommand):
    help = 'Preview the Paris agenda update; use --apply after taking a database backup.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')
        parser.add_argument('--meeting', help='Exact meeting number if date lookup is ambiguous.')
        parser.add_argument('--agenda-file', help='Reviewed replacement DOCX agenda file, retained as a new document version.')
        parser.add_argument('--bundled-agenda', action='store_true', help=f'Use the reviewed Paris agenda v{BUNDLED_AGENDA_VERSION} Word document shipped with the code.')
        parser.add_argument('--agenda-document', help='Exact existing agenda document identifier when lookup is ambiguous.')
        parser.add_argument('--agenda-version', help=f'Optional new X.Y archive version. The bundled agenda defaults to {BUNDLED_AGENDA_VERSION}.')
        parser.add_argument('--tuesday-update', action='store_true', help='Update Tuesday and move the specified Monday topics/materials, preserving other live Monday agenda edits.')

    @transaction.atomic
    def handle(self, *args, **options):
        meetings = core.meetings().filter(date=date(2026, 11, 30))
        if options['meeting']:
            meetings = core.meetings().filter(number=options['meeting'])
        if meetings.count() != 1:
            raise CommandError('Select exactly one Paris meeting using --meeting NUMBER. No data was changed.')
        meeting = meetings.get()
        if meeting.date != date(2026, 11, 30) or meeting.days != 2:
            raise CommandError('The selected meeting must run 30 November–1 December 2026.')
        rows = json.loads(Path(__file__).resolve().parents[2].joinpath('paris_agenda_2026.json').read_text(encoding='utf-8-sig'))
        indexed_rows = [(index, row) for index, row in enumerate(rows, 1)
                        if not options['tuesday_update'] or row['day'] == 1]
        zone = ZoneInfo(meeting.time_zone or 'Europe/Paris')
        monday_start = datetime.combine(meeting.date, datetime.min.time(), zone)
        monday_ids = set(SchedTimeSessAssignment.objects.filter(schedule_id=meeting.schedule_id,
            session__meeting=meeting, timeslot__time__gte=monday_start,
            timeslot__time__lt=monday_start+timedelta(days=1)).values_list('session_id', flat=True)) if meeting.schedule_id else set()
        methods = Session.objects.filter(pk__in=monday_ids, name__iendswith='Working methods')
        if methods.count() > 1:
            raise CommandError('Multiple Monday Working methods sessions need review. No changes saved.')
        protected = monday_ids - set(methods.values_list('pk', flat=True)) if options['tuesday_update'] else set()
        if options.get('bundled_agenda'):
            if options['agenda_file']:
                raise CommandError('Choose --bundled-agenda or --agenda-file, not both.')
            options['agenda_file'] = str(Path(__file__).resolve().parents[2] / BUNDLED_AGENDA_FILENAME)
        replacement = agenda_document = None
        if options['agenda_file']:
            source = Path(options['agenda_file'])
            if source.suffix.lower() != '.docx' or not source.is_file() or source.stat().st_size > 10 * 1024 * 1024:
                raise CommandError('Select an existing DOCX agenda of at most 10 MB.')
            replacement = source.read_bytes()
            from ietf.fgtida.file_validation import validate_office
            validate_office(replacement, '.docx')
            choices = Document.objects.filter(session__meeting=meeting).distinct()
            if options['agenda_document']:
                choices = choices.filter(name=options['agenda_document'])
            else:
                choices = choices.filter(Q(title__icontains='agenda') | Q(type_id__in=['agenda', 'tida-agenda']))
            if choices.count() != 1:
                raise CommandError('Select exactly one existing meeting agenda using --agenda-document IDENTIFIER; no document was replaced.')
            agenda_document = choices.get()
            self.stdout.write('Replacement agenda document: ' + agenda_document.name)
        self.stdout.write(f'{meeting.number}: {len(indexed_rows)} agenda rows. ' + ('Applying.' if options['apply'] else 'Preview only; use --apply to save.'))
        actor = core.actor_for() if options['apply'] else None
        if options['apply']:
            room = Room.objects.filter(meeting=meeting, name__iexact='ROOM XI').first()
            if not room:
                room = Room.objects.create(meeting=meeting, name='ROOM XI')
            elif room.name != 'ROOM XI':
                room.name = 'ROOM XI'
                room.save(update_fields=['name'])
            dinner_room, _ = Room.objects.get_or_create(meeting=meeting, name='TBC')
        if options['apply'] and not meeting.schedule_id:
            meeting.schedule = Schedule.objects.create(meeting=meeting, name='official', owner=actor, public=True, visible=True)
            meeting.save(update_fields=['schedule'])
        matched = set()
        for index, row in indexed_rows:
            lines = row['event'].splitlines()
            title = lines[0].strip()
            short = f'paris2026-{index:02}'
            # A revised agenda can move topics AND reuse session numbers. Match
            # WG topics before row positions, preserving their linked materials.
            candidates = Session.objects.filter(meeting=meeting).exclude(pk__in=matched | protected)
            if candidates.filter(on_agenda=True).exists():
                candidates = candidates.filter(on_agenda=True)
            session = candidates.filter(name=title).first() if title.lower() not in {'coffee break', 'lunch'} else None
            if row.get('match_topic'):
                topic_matches = candidates.filter(Q(name__icontains=row['match_topic']) | Q(agenda_note__icontains=row['match_topic']))
                if topic_matches.count() > 1:
                    raise CommandError('Ambiguous topic ' + row['match_topic'] + '; review existing rows first.')
                session = topic_matches.first()
            if not session and 'ICAP' in title:
                icap = candidates.filter(name__icontains='ICAP')
                if icap.count() > 1:
                    raise CommandError('Ambiguous ICAP session; review existing rows first.')
                session = icap.first()
            wg = re.search(r'\bWG([0-9]+|[A-Z])\b', row['event'])
            if not session and wg:
                topics = candidates.filter(name__iregex=rf'(^|[^A-Za-z0-9])WG{wg[1]}([^A-Za-z0-9]|$)')
                topics = topics.filter(name__icontains='fireside') if 'fireside' in title.lower() else topics.exclude(name__icontains='fireside')
                if 'continued' in title.lower():
                    topics = topics.filter(name__icontains='continued')
                part = re.search(r'\bpart\s+(\d+)\b', title, re.I)
                if part and topics.count() > 1:
                    topics = topics.filter(name__iregex=rf'(^|[^A-Za-z0-9])part\s+{part[1]}([^A-Za-z0-9]|$)')
                if topics.count() > 1:
                    raise CommandError(f'Ambiguous WG{wg[1]} session; review existing rows first.')
                session = topics.first()
            number = re.match(r'Session (\d+)\b', title)
            if not session and number and not wg:
                topic = re.sub(r'^Session \d+\s*[:–-]\s*', '', title)
                by_topic = candidates.filter(name__iendswith=topic)
                if by_topic.count() > 1:
                    raise CommandError(f'Ambiguous topic {topic}; review existing rows first.')
                session = by_topic.first()
            # Session numbers can be reused for different topics in a revision.
            # Never move another topic's existing materials by number alone.
            times = re.findall(r'\d{2}[:.]\d{2}', row['time'])
            start = datetime.combine(meeting.date + timedelta(days=row['day']), datetime.strptime(times[0].replace('.', ':'), '%H:%M').time(), ZoneInfo(meeting.time_zone or 'Europe/Paris'))
            end = datetime.combine(start.date(), datetime.strptime(times[1].replace('.', ':'), '%H:%M').time(), start.tzinfo) if len(times) > 1 else None
            if not session:
                entries = SchedTimeSessAssignment.objects.filter(schedule_id=meeting.schedule_id, session__meeting=meeting, session__name=title, timeslot__time=start).exclude(session_id__in=matched)
                if entries.count() == 1:
                    session = entries.first().session
            self.stdout.write(f'{start:%Y-%m-%d %H:%M} {title}')
            if session:
                matched.add(session.pk)
            if not options['apply']:
                continue
            if not session:
                group = core.groups().filter(acronym='tidawg' + wg[1]).first() if wg else None
                session = Session(meeting=meeting, group=group or core.groups().get(acronym='tida'), purpose_id='regular', type_id='session')
            if wg and wg[1].isdigit():
                actual_group = core.groups().filter(tida_configuration__number=int(wg[1])).first()
                if actual_group:
                    session.group = actual_group
            session.name, session.short = title, short
            session.agenda_note = '\n'.join(lines[1:])
            session.agenda_presenters = row['presenters']
            session.agenda_outcome = row['outcome']
            session.agenda_open_ended = end is None
            session.on_agenda = True
            session.save()
            matched.add(session.pk)
            assignments = session.timeslotassignments.filter(schedule=meeting.schedule)
            if assignments.count() > 1:
                raise CommandError(f'{title} has multiple assignments. Review before updating.')
            assignment = assignments.select_related('timeslot').first()
            slot = assignment.timeslot if assignment and not assignment.timeslot.sessionassignments.exclude(pk=assignment.pk).exists() else TimeSlot(meeting=meeting, type_id='session')
            slot.time, slot.name = start, title
            slot.duration = end-start if end else timedelta(0)
            if row.get('location'):
                slot.location, _ = Room.objects.get_or_create(meeting=meeting, name=row['location'])
            elif not slot.location_id:
                slot.location = dinner_room if 'dinner' in title.lower() else room
            slot.save()
            if assignment:
                assignment.timeslot = slot
                assignment.save(update_fields=['timeslot'])
            else:
                SchedTimeSessAssignment.objects.create(session=session, schedule=meeting.schedule, timeslot=slot)
            if not session.schedulingevent_set.exists():
                workflow.set_session_status(session, 'appr', actor)
        from ietf.fgtida.paris_day2 import remove_moved_topics, move_wg0_materials
        for session in Session.objects.filter(pk__in=monday_ids).exclude(pk__in=matched):
            note, removed = remove_moved_topics(session.agenda_note)
            if removed:
                self.stdout.write(f'{removed} moved presentation block(s) removed from Monday {session.name}.')
                if options['apply']:
                    session.agenda_note = note
                    session.save(update_fields=['agenda_note'])
        target = Session.objects.filter(meeting=meeting, name__iregex=r'^Session 20\s*[-–]\s*WG0:', on_agenda=True).first()
        move_wg0_materials(meeting, monday_ids, target, apply=options['apply'], report=self.stdout.write)
        if options['apply']:
            # Keep previous session/material records, but do not mix the old
            # schedule with the replacement agenda. Historical schedules remain.
            old = Session.objects.filter(meeting=meeting).exclude(pk__in=matched | protected)
            self.stdout.write(f'{old.count()} previous unmatched sessions retained off agenda.')
            old.update(on_agenda=False)
            SchedTimeSessAssignment.objects.filter(schedule=meeting.schedule, session__in=old).delete()
            if replacement is not None:
                current = Path(agenda_document.get_file_name()) if agenda_document.uploaded_filename else None
                if current and current.is_file() and current.read_bytes() == replacement:
                    self.stdout.write('The current downloadable agenda already matches this DOCX; no extra version created.')
                else:
                    core.save_document(agenda_document, actor, 'Paris agenda updated from the supplied Word agenda, including its session details, presenters and document links.',
                        data=replacement, filename=Path(options['agenda_file']).name,
                        source_metadata={'agenda_source': 'paris-2026-11-30', 'agenda_filename': Path(options['agenda_file']).name},
                        version=options.get('agenda_version') or (BUNDLED_AGENDA_VERSION if options.get('bundled_agenda') else None))
                    from ietf.fgtida.github_catalog import preserve_manual_document
                    preserve_manual_document(agenda_document)
                    self.stdout.write('Downloadable agenda updated; earlier document versions retained.')
