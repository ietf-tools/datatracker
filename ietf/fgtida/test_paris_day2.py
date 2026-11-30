from datetime import date, datetime, timedelta
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo
from django.core.management import call_command
from django.test import TestCase, override_settings
from ietf.doc.models import Document
from ietf.meeting.models import Meeting, Schedule, Session, SessionPresentation, TimeSlot, SchedTimeSessAssignment
from . import core, tests as native_tests
from .models import SessionResource, SessionResourceChunk
from .paris_day2 import MOVED_DOCUMENTS, remove_moved_topics


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False, FGTIDA_MAIL_ENABLED=False)
class ParisTuesdayTests(TestCase):
    setUp = native_tests.NativeDatatrackerTests.setUp

    def test_tuesday_update_moves_topics_and_materials_without_replacing_other_monday_edits(self):
        meeting = Meeting.objects.create(number='paris-tuesday-update', type_id='tida',
            date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        meeting.schedule = Schedule.objects.create(meeting=meeting, name='official', owner=core.actor_for(), public=True, visible=True)
        meeting.save(update_fields=['schedule'])
        def session(name, day, hour, minute=0, note=''):
            item = Session.objects.create(meeting=meeting, group=self.root, name=name, agenda_note=note,
                type_id='session', purpose_id='regular', on_agenda=True)
            slot = TimeSlot.objects.create(meeting=meeting, type_id='session',
                time=datetime(2026, 11, 30, hour, minute, tzinfo=ZoneInfo('Europe/Paris'))+timedelta(days=day),
                duration=timedelta(minutes=30))
            SchedTimeSessAssignment.objects.create(schedule=meeting.schedule, session=item, timeslot=slot)
            return item, slot
        names = sorted(MOVED_DOCUMENTS)
        note = '7.1 Live editor introduction\n\n'
        for index, name in enumerate(names, 2):
            note += f'7.{index} Presentation\n\nDocument: [Contribution](https://tida-datatracker.org/doc/{name}/)\n\n'
        note += '7.9 Retain this Monday closing note'
        wg0, monday_slot = session('Session 7 - WG0: Use Cases, Taxonomy, and Terminology (UCT)', 0, 14, 45, note)
        other, _ = session('Session 4 - Unrelated live editor title', 0, 10, 20, 'Keep this editor note')
        methods, _ = session('Session 9 - Working methods', 0, 17, 35)
        plane, _ = session('Session 20 - WG8: Control Plane potentials', 1, 16, 30)
        feedback, _ = session('Session 21 - Feedback and future directions', 1, 17, 15)
        liaison, _ = session('Session 19 - Drafting of the outgoing liaison statements (LS/o) and actions for SG17', 1, 15, 30)
        deck = Document.objects.create(name='session7parismeeting', title='FG-TIDA-WG0-035 slides', type_id='slides', group=self.root)
        terminology = Document.objects.create(name='retained-terminology', title='Terminology slides', type_id='slides', group=self.root)
        method_slides = Document.objects.create(name='retained-working-methods', title='Working methods slides', type_id='slides', group=self.root)
        SessionPresentation.objects.create(session=wg0, document=deck, rev='00')
        SessionPresentation.objects.create(session=wg0, document=terminology)
        SessionPresentation.objects.create(session=methods, document=method_slides)
        resource = SessionResource.objects.create(session=wg0, kind='slides', title='FG-TIDA-WG0-057 supporting slides',
            filename='WG0-057.pdf', file_size=20, file_version='original')
        SessionResourceChunk.objects.create(resource=resource, position=0, content=b'Preserved upload bytes')
        old_note, old_time = wg0.agenda_note, monday_slot.time
        call_command('update_paris_agenda', meeting=meeting.number, tuesday_update=True, stdout=StringIO())
        wg0.refresh_from_db()
        self.assertEqual(wg0.agenda_note, old_note)
        for _ in range(2):
            call_command('update_paris_agenda', meeting=meeting.number, tuesday_update=True, apply=True, stdout=StringIO())
        target = meeting.session_set.get(name__startswith='Session 20', name__icontains='WG0')
        wg0.refresh_from_db()
        other.refresh_from_db()
        monday_slot.refresh_from_db()
        methods.refresh_from_db()
        plane.refresh_from_db()
        feedback.refresh_from_db()
        liaison.refresh_from_db()
        resource.refresh_from_db()
        self.assertEqual(monday_slot.time, old_time)
        self.assertEqual(other.agenda_note, 'Keep this editor note')
        self.assertIn('Live editor introduction', wg0.agenda_note)
        self.assertIn('Retain this Monday closing note', wg0.agenda_note)
        self.assertFalse(any(name in wg0.agenda_note for name in names))
        self.assertTrue(SessionPresentation.objects.filter(session=target, document=deck, rev='00').exists())
        self.assertFalse(SessionPresentation.objects.filter(session=wg0, document=deck).exists())
        self.assertTrue(SessionPresentation.objects.filter(session=wg0, document=terminology).exists())
        self.assertEqual(resource.session_id, target.pk)
        self.assertEqual(bytes(resource.file_chunks.get().content), b'Preserved upload bytes')
        self.assertTrue(methods.name.startswith('Session 21'))
        self.assertTrue(SessionPresentation.objects.filter(session=methods, document=method_slides).exists())
        slot = methods.timeslotassignments.get(schedule=meeting.schedule).timeslot
        self.assertEqual(slot.time.astimezone(ZoneInfo('Europe/Paris')).strftime('%Y-%m-%d %H:%M'), '2026-12-01 17:10')
        self.assertTrue(plane.name.startswith('Session 19'))
        self.assertTrue(feedback.name.startswith('Session 22'))
        self.assertFalse(liaison.on_agenda)
        self.client.logout()
        panel = self.client.get(f'/session/{target.pk}/materials/?tab=slides')
        self.assertContains(panel, 'FG-TIDA-WG0-035 slides')
        self.assertContains(panel, 'FG-TIDA-WG0-057 supporting slides')
        self.assertNotContains(panel, 'Terminology slides')
        plenary = meeting.session_set.get(name__startswith='Session 13')
        self.assertContains(self.client.get(f'/session/{plenary.pk}/materials/?tab=documents'),
            '2026-11-30-paris-dispatch-report-2-working-groups-v0.7.md')

    def test_topic_removal_retains_other_document_links(self):
        moved = sorted(MOVED_DOCUMENTS)[0]
        note = '7.1 Keep\n\nDocument: [Keep](https://example.test/keep)\n\n7.2 Move\n\nDocument: [Move](https://tida-datatracker.org/doc/'+moved+'/)\n\n7.3 Keep closing'
        cleaned, count = remove_moved_topics(note)
        self.assertEqual(count, 1)
        self.assertIn('https://example.test/keep', cleaned)
        self.assertIn('7.3 Keep closing', cleaned)
        self.assertNotIn(moved, cleaned)
