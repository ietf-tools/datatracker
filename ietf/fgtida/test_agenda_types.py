from datetime import date
from io import StringIO
from importlib import import_module
from django.apps import apps
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from ietf.doc.models import Document
from ietf.group.models import Group
from ietf.meeting.models import Meeting, Session
from . import tests as native_tests
from .models import DocumentAttribution, PublicDocumentType
from .templatetags.fgtida import document_type


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_MAIL_ENABLED=False)
class AgendaTypeTests(TestCase):
    setUp = native_tests.NativeDatatrackerTests.setUp

    def test_downloadable_agenda_is_replaced_once_with_old_bytes_and_locations_preserved(self):
        import subprocess, tempfile
        from pathlib import Path
        from ietf.meeting.models import Room, TimeSlot, Schedule, SchedTimeSessAssignment
        from . import core
        meeting = Meeting.objects.create(number='paris-file-test', type_id='tida', date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        session = Session.objects.create(meeting=meeting, group=self.root, name='Session 1 – High-level session', purpose_id='regular', type_id='session')
        room = Room.objects.create(meeting=meeting, name='Existing assigned room')
        schedule = Schedule.objects.create(meeting=meeting, name='official', owner=core.actor_for(), public=True, visible=True)
        meeting.schedule = schedule
        meeting.save(update_fields=['schedule'])
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        slot = TimeSlot.objects.create(meeting=meeting, type_id='session', time=datetime(2026,11,30,9,tzinfo=ZoneInfo('Europe/Paris')), duration=timedelta(minutes=30), location=room)
        SchedTimeSessAssignment.objects.create(schedule=schedule, session=session, timeslot=slot)
        doc = Document(name='paris-download-agenda', title='Paris meeting agenda', type_id='tida', group=self.root)
        core.save_document(doc, core.actor_for(), 'Previous agenda', data=b'Previous agenda bytes', filename='agenda.txt', session=session)
        old_path = Path(doc.get_file_name())
        word = subprocess.run(['pandoc','-f','rst','-t','docx'], input=b'Revised Paris agenda\n====================\n', capture_output=True, check=True).stdout
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'revised.docx'
            source.write_bytes(word)
            call_command('update_paris_agenda', agenda_file=str(source), stdout=StringIO())
            self.assertEqual(old_path.read_bytes(), b'Previous agenda bytes')
            call_command('update_paris_agenda', agenda_file=str(source), apply=True, stdout=StringIO())
            doc = Document.objects.get(pk=doc.pk)
            self.assertEqual(Path(doc.get_file_name()).read_bytes(), word)
            self.assertEqual(old_path.read_bytes(), b'Previous agenda bytes')
            revision = doc.rev
            call_command('update_paris_agenda', agenda_file=str(source), apply=True, stdout=StringIO())
            doc = Document.objects.get(pk=doc.pk)
            self.assertEqual(doc.rev, revision)
        slot.refresh_from_db()
        self.assertEqual(slot.location.name, 'ROOM XI')
        self.assertEqual(Document.objects.filter(session__meeting=meeting, name=doc.name).distinct().count(), 1)

    def test_bundled_v08_preserves_previous_download_and_updates_public_session_links(self):
        from pathlib import Path
        from . import core
        from .models import DocumentVersion
        meeting = Meeting.objects.create(number='paris-final-file-test', type_id='tida',
            date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        session = Session.objects.create(meeting=meeting, group=self.root,
            name='Session 1 – High-level session', purpose_id='regular', type_id='session')
        doc = Document(name='paris-final-agenda', title='Paris meeting agenda', type_id='tida', group=self.root)
        removed_session = Session.objects.create(meeting=meeting, group=self.root,
            name='Session 10 – Conclusion of Day 1', purpose_id='regular', type_id='session')
        from ietf.meeting.models import SessionPresentation
        retained_slides = Document.objects.create(name='paris-old-conclusion-slides',
            title='Earlier conclusion slides', type_id='slides', group=self.root)
        SessionPresentation.objects.create(session=removed_session, document=retained_slides)
        previous = Path(__file__).with_name('paris_agenda_2026_final.docx').read_bytes()
        core.save_document(doc, core.actor_for(), 'Previous agenda', data=previous,
            filename='agenda.docx', session=session, version='0.6')
        old_file = Path(doc.get_file_name())
        call_command('update_paris_agenda', meeting=meeting.number, bundled_agenda=True,
            apply=True, stdout=StringIO())
        doc.refresh_from_db()
        # Re-fetch to discard the model's memoized path from the earlier version.
        doc = Document.objects.get(pk=doc.pk)
        self.assertEqual(Path(doc.get_file_name()).read_bytes(),
            Path(__file__).with_name('paris_agenda_2026_v08.docx').read_bytes())
        self.assertEqual(old_file.read_bytes(), previous)
        self.assertEqual(DocumentVersion.objects.get(document=doc, revision=doc.rev).version, '0.8')
        call_command('update_paris_agenda', meeting=meeting.number, bundled_agenda=True,
            apply=True, stdout=StringIO())
        self.assertEqual(DocumentVersion.objects.filter(document=doc).count(), 2)
        removed_session.refresh_from_db()
        self.assertFalse(removed_session.on_agenda)
        self.assertTrue(SessionPresentation.objects.filter(session=removed_session, document=retained_slides).exists())
        self.assertEqual(meeting.session_set.filter(on_agenda=True).count(), 30)
        self.client.logout()
        page = self.client.get(f'/meeting/{meeting.number}/agenda/')
        self.assertContains(page, 'Gabriela RAMOS')
        self.assertContains(page, 'href="https://tida-datatracker.org/doc/fg-tida-contribution-96/"')
        self.assertContains(page, 'Frank Van Damme')
        self.assertContains(page, 'Semantic Naming and Semantic Contexts')
        self.assertContains(page, 'Invariant and Variant Properties of Agent Identity')
        self.assertContains(page, 'Cheng-Kang Chu')
        self.assertContains(page, 'Matías Salgado Mancilla')
        self.assertContains(page, 'Candidate definitions of artificial intelligence')
        self.assertContains(page, 'FG-TIDA-INCUBATION-024')
        session.refresh_from_db()
        self.assertEqual(session.agenda_presenters, 'FG-TIDA Co-Chairs')
        self.assertNotIn('Led by:', session.agenda_note)

    def test_all_leadership_roles_can_use_a_person_without_a_login_account(self):
        from ietf.person.models import Person, Email
        from ietf.group.models import Role
        person = Person.objects.create(name='External meeting leader', ascii='External meeting leader')
        email = Email.objects.create(address='external-leader@example.test', person=person, origin='Admin')
        group = Group.objects.get(acronym='tidawg0')
        for name in ['chair', 'cochair', 'editor', 'rapporteur']:
            response = self.client.post('/admin/group/role/add/', {
                'group': group.pk, 'name': name, 'person': person.pk, 'email': email.pk})
            self.assertEqual(response.status_code, 302, getattr(response, 'context_data', {}).get('errors'))
        self.assertEqual(Role.objects.filter(group=group, person=person).count(), 4)
        person.refresh_from_db()
        self.assertIsNone(person.user_id)
        self.assertContains(self.client.get('/group/tidawg0/about/'), 'Rapporteur')
        profile_form = self.client.get('/admin/person/person/add/').context['adminform'].form
        self.assertFalse(profile_form.fields['user'].required)

    def test_revised_topics_keep_their_original_session_identifiers(self):
        meeting = Meeting.objects.create(number='paris-topic-test', type_id='tida', date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        originals = {}
        for number, wg, topic in [(4, 0, 'Terminology and Use Cases'), (6, 1, 'Continuous Attestation'), (11, 2, 'Identity-Behaviour-Enforcement')]:
            originals[wg] = Session.objects.create(meeting=meeting, group=self.root,
                name=f'Session {number} – WG{wg}: {topic}', purpose_id='regular', type_id='session').pk
        originals[5] = Session.objects.create(meeting=meeting, group=self.root,
            name='Session 16: ICAP', purpose_id='regular', type_id='session').pk
        feedback = Session.objects.create(meeting=meeting, group=self.root,
            name='Session 18 – Feedback and future directions', purpose_id='regular', type_id='session')
        call_command('update_paris_agenda', apply=True, stdout=StringIO())
        for wg, pk in originals.items():
            session = Session.objects.get(pk=pk)
            self.assertTrue(session.on_agenda)
            self.assertIn(f'WG{wg}', session.name)
            if wg == 5:
                self.assertIn('WG5 Co-Chairs', session.agenda_note)
            else:
                self.assertEqual(session.agenda_presenters, f'WG{wg} Co-Chairs')
        self.assertEqual(meeting.session_set.filter(name__icontains='ICAP').count(), 1)
        feedback.refresh_from_db()
        self.assertEqual(feedback.name, 'Session 22 – Feedback and future directions')
        self.assertTrue(feedback.on_agenda)

    def test_paris_closing_adjustment_preserves_history_and_handles_an_already_deleted_break(self):
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        from ietf.meeting.models import Schedule, TimeSlot, SchedTimeSessAssignment, SessionPresentation
        from . import core
        meeting = Meeting.objects.create(number='tida-2026-11-30-first-focus-group-meeting', type_id='tida',
            date=date(2026,11,30), days=2, time_zone='Europe/Paris')
        call_command('update_paris_agenda', apply=True, stdout=StringIO())
        meeting.refresh_from_db()
        zone = ZoneInfo('Europe/Paris')
        clock = lambda hour, minute: datetime(2026,12,1,hour,minute,tzinfo=zone)
        feedback = meeting.session_set.get(name__contains='Feedback and future directions')
        dinner = meeting.session_set.get(name__startswith='Networking & Trustech')
        feedback_entry = feedback.timeslotassignments.get(schedule=meeting.schedule)
        dinner_entry = dinner.timeslotassignments.get(schedule=meeting.schedule)
        TimeSlot.objects.filter(pk=feedback_entry.timeslot_id).update(time=clock(17,0))
        TimeSlot.objects.filter(pk=dinner_entry.timeslot_id).update(duration=timedelta(minutes=45))
        room = feedback_entry.timeslot.location_id
        alternative = Schedule.objects.create(meeting=meeting, name='historical', owner=core.actor_for(self.user))
        historical_entry = SchedTimeSessAssignment.objects.create(schedule=alternative, session=feedback, timeslot_id=feedback_entry.timeslot_id)
        migration = import_module('ietf.fgtida.migrations.0050_adjust_paris_closing_agenda')
        migration.adjust_closing_agenda(apps, connection.schema_editor())  # Break was already removed.
        coffee = Session.objects.create(meeting=meeting, group=self.root, name='Coffee break', purpose_id='regular', type_id='session', on_agenda=True)
        slot = TimeSlot.objects.create(meeting=meeting, name='Coffee break', type_id='session', time=clock(16,45), duration=timedelta(minutes=15))
        SchedTimeSessAssignment.objects.create(schedule=meeting.schedule, session=coffee, timeslot=slot)
        note = Document.objects.create(name='retained-coffee-note', title='Historical note', type_id='tida', group=self.root)
        SessionPresentation.objects.create(session=coffee, document=note)
        for _ in range(2):
            migration.adjust_closing_agenda(apps, connection.schema_editor())
        feedback_entry.refresh_from_db()
        dinner_entry.refresh_from_db()
        historical_entry.refresh_from_db()
        coffee.refresh_from_db()
        self.assertFalse(coffee.on_agenda)
        self.assertFalse(coffee.timeslotassignments.filter(schedule=meeting.schedule).exists())
        self.assertTrue(SessionPresentation.objects.filter(session=coffee, document=note).exists())
        self.assertEqual(feedback_entry.timeslot.time, clock(16,45))
        self.assertEqual(feedback_entry.timeslot.duration, timedelta(minutes=30))
        self.assertEqual(feedback_entry.timeslot.location_id, room)
        self.assertEqual(dinner_entry.timeslot.time, clock(17,30))
        self.assertEqual(dinner_entry.timeslot.duration, timedelta(minutes=270))
        self.assertEqual(historical_entry.timeslot.time, clock(17,0))

    def test_renamed_wg2_parts_keep_separate_existing_slide_links(self):
        from ietf.meeting.models import SessionPresentation
        meeting = Meeting.objects.create(number='paris-split-topic-test', type_id='tida',
            date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        originals = []
        for part in (1, 2):
            session = Session.objects.create(meeting=meeting, group=self.root,
                name=f'Session {part} - WG2 former title - part {part}',
                purpose_id='regular', type_id='session')
            slide = Document.objects.create(name=f'paris-wg2-part-{part}-slides',
                title=f'Part {part} slides', type_id='slides', group=self.root)
            SessionPresentation.objects.create(session=session, document=slide)
            originals.append((session, slide, part))
        for _ in range(2):
            call_command('update_paris_agenda', meeting=meeting.number, apply=True, stdout=StringIO())
        for session, slide, part in originals:
            session.refresh_from_db()
            self.assertTrue(session.on_agenda)
            self.assertTrue(session.name.endswith(f'part {part}'))
            self.assertTrue(SessionPresentation.objects.filter(session=session, document=slide).exists())
        self.assertEqual(meeting.session_set.filter(on_agenda=True).count(), 30)

    def test_admin_can_delete_session_and_its_hidden_scheduling_history(self):
        from django.contrib import admin
        from django.test import RequestFactory
        from ietf.meeting.models import SchedulingEvent, SessionPresentation
        from . import core
        meeting = Meeting.objects.create(number='session-delete-test', type_id='tida', date=date(2026,11,30), days=2)
        coffee = Session.objects.create(meeting=meeting, group=self.root, name='Coffee break', purpose_id='regular', type_id='session')
        history = SchedulingEvent.objects.create(session=coffee, status_id='appr', by=core.actor_for(self.user))
        document = Document.objects.create(name='session-linked-note', title='Retained document', type_id='tida', group=self.root)
        SessionPresentation.objects.create(session=coffee, document=document)
        request = RequestFactory().get('/')
        request.user = self.user
        self.assertFalse(admin.site._registry[SchedulingEvent].has_delete_permission(request, history))
        response = self.client.get(f'/admin/meeting/session/{coffee.pk}/delete/')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['perms_lacking'])
        self.assertFalse(admin.site._registry[SchedulingEvent].has_delete_permission(request, history))
        self.assertEqual(self.client.post(f'/admin/meeting/session/{coffee.pk}/delete/', {'post':'yes'}).status_code, 302)
        self.assertFalse(Session.objects.filter(pk=coffee.pk).exists())
        self.assertFalse(SchedulingEvent.objects.filter(pk=history.pk).exists())
        self.assertTrue(Document.objects.filter(pk=document.pk).exists())

    def test_import_is_repeatable_and_keeps_open_ended_event_and_outcomes(self):
        meeting = Meeting.objects.create(number='paris-test', type_id='tida', date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        call_command('update_paris_agenda', stdout=StringIO())
        self.assertFalse(meeting.session_set.exists())
        call_command('update_paris_agenda', apply=True, stdout=StringIO())
        identifiers = set(meeting.session_set.values_list('pk', flat=True))
        self.assertEqual(len(identifiers), 30)
        first = meeting.session_set.get(short='paris2026-01')
        self.assertEqual(first.agenda_outcome, '')
        self.assertIn('1.2 Address by the French Government', first.agenda_note)
        self.assertEqual(meeting.session_set.filter(agenda_open_ended=True).count(), 0)
        for wg, label in [('WG3', 'WG3 Co-Chairs'), ('WG6', 'WG6 Co-Chairs')]:
            self.assertEqual(meeting.session_set.get(name__contains=wg + ':').agenda_presenters, label)
        self.assertIn('David Kelts', meeting.session_set.get(name__contains='WG4:').agenda_note)
        self.assertIn('WG5 Co-Chairs', meeting.session_set.get(name__contains='WG5:').agenda_note)
        from pathlib import Path
        import json, re
        rows = json.loads(Path('ietf/fgtida/paris_agenda_2026.json').read_text())
        self.assertTrue(all(re.fullmatch(r'\d{2}:\d{2}–\d{2}:\d{2}', row['time']) for row in rows))
        self.assertEqual([row['time'] for row in rows if row['day'] == 0][:7],
            ['09:00–09:30', '09:30–10:00', '10:00–10:15', '10:15–10:45',
             '10:45–11:15', '11:15–11:45', '11:45–12:45'])
        self.assertEqual([row['time'] for row in rows if row['day'] == 0][-3:],
            ['16:45–17:15', '17:15–17:35', '18:05–22:00'])
        end_of_day = [row for row in rows if row['day'] == 1][-2:]
        self.assertEqual([row['time'] for row in end_of_day], ['17:40–18:00', '18:00–22:00'])
        call_command('update_paris_agenda', apply=True, stdout=StringIO())
        self.assertEqual(identifiers, set(meeting.session_set.values_list('pk', flat=True)))
        page = self.client.get('/meeting/paris-test/agenda/')
        self.assertNotContains(page, '<th scope="col">Status / expected outcome</th>')
        self.assertContains(page, 'Opening address and thanks to the sponsors')
        self.assertContains(self.client.get(f'/admin/meeting/session/{first.pk}/change/'), 'Status / expected outcome')

    def test_categories_migrate_to_types_and_wg0_use_cases_are_contributions(self):
        wg0 = Group.objects.get(acronym='tidawg0')
        proposal = Document.objects.create(name='wg0-example', title='WG0 proposal', type_id='tida', group=wg0)
        proposal.tags.add('tida-use-cases')
        untagged = Document.objects.create(name='wg0-typed-example', title='Typed WG0 example', type_id='tida', group=wg0)
        DocumentAttribution.objects.create(document=untagged, public_type=PublicDocumentType.objects.get(name='Use case'))
        resource = Document.objects.create(name='resource-example', title='Resource example', type_id='tida', group=self.root)
        resource.tags.add('tida-resources')
        import_module('ietf.fgtida.migrations.0037_unify_document_types').migrate_types(apps, connection.schema_editor())
        self.assertEqual(document_type(Document.objects.get(pk=proposal.pk)), 'Contribution')
        self.assertEqual(document_type(Document.objects.get(pk=untagged.pk)), 'Contribution')
        self.assertEqual(document_type(Document.objects.get(pk=resource.pk)), 'Resource')
        kind = PublicDocumentType.objects.get(name='Contribution')
        self.assertContains(self.client.get('/doc/', {'type': f'public-{kind.pk}'}), proposal.title)
        self.assertNotContains(self.client.get('/doc/'), 'Work category')
        self.assertNotContains(self.client.get(f'/doc/{resource.name}/'), '<th scope="row">Category</th>')
        response = self.client.get(f'/admin/doc/document/{resource.pk}/change/')
        self.assertNotIn('tags', response.context['adminform'].form.fields)
        self.assertEqual(self.client.get('/admin/name/doctagname/add/').status_code, 404)

    def test_source_sync_retains_editor_type_override(self):
        from .document_types import assign_source_type
        doc = Document.objects.create(name='type-override', title='Example', type_id='tida', group=self.root)
        assign_source_type(doc, 'themes')
        metadata = DocumentAttribution.objects.get(document=doc)
        self.assertEqual(metadata.public_type.name, 'Theme')
        metadata.public_type = PublicDocumentType.objects.get_or_create(name='Technical note')[0]
        metadata.save()
        assign_source_type(doc, 'resources')
        metadata.refresh_from_db()
        self.assertEqual(metadata.public_type.name, 'Technical note')
