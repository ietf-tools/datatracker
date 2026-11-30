from datetime import date, datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings
from ietf.doc.models import Document
from ietf.meeting.models import Meeting, Session, Room, Schedule, TimeSlot, SchedTimeSessAssignment, SessionPresentation
from . import tests as native_tests, core
from .models import MeetingParticipant, DocumentListing, SessionResource


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False, FGTIDA_MAIL_ENABLED=False)
class MeetingRefreshTests(TestCase):
    setUp = native_tests.NativeDatatrackerTests.setUp
    admin_payload = native_tests.NativeDatatrackerTests.admin_payload

    def test_admin_liaison_fields_save_through_the_document_admin(self):
        from ietf.doc.models import State
        from django.core.files.uploadedfile import SimpleUploadedFile
        values = self.admin_payload('/admin/doc/document/add/', {
            'name': 'admin-liaison-detail-test', 'title': 'Admin liaison record', 'type': 'tida', 'group': self.root.pk,
            'lifecycle_state': State.objects.get(type_id='tida', slug='submitted').pk,
            'comment_about_changes': 'Record the approved liaison metadata.', 'document_direction': 'output',
            'document_source': 'FG-TIDA', 'document_destination': 'Example SDO',
            'document_posted_date': '2026-11-27', 'document_deadline': '2026-12-31',
            'document_purpose': 'For information', 'document_body': 'Public liaison message.', '_save': 'Save'})
        values['upload'] = SimpleUploadedFile('liaison.rst', b'Liaison message\n===============\n\nFor information.\n', content_type='text/plain')
        result = self.client.post('/admin/doc/document/add/', values)
        self.assertEqual(result.status_code, 302, result.context and result.context['adminform'].form.errors)
        record = DocumentListing.objects.get(document__name='admin-liaison-detail-test')
        self.assertEqual(record.destination, 'Example SDO')
        self.assertEqual(record.deadline, date(2026, 12, 31))
        self.assertEqual(record.body, 'Public liaison message.')

    def meeting(self):
        return Meeting.objects.create(number='refresh-test', type_id='tida', title='Paris meeting', date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')

    def test_all_participants_are_on_one_page_and_sort_both_directions(self):
        meeting = self.meeting()
        MeetingParticipant.objects.bulk_create([
            MeetingParticipant(meeting=meeting, full_name=f'Participant {number:03}', published=True)
            for number in range(105)])
        self.client.logout()
        url = f'/meeting/{meeting.number}/participants/'
        response = self.client.get(url, {'page': '2'})
        self.assertEqual(response.context['filtered_count'], 105)
        self.assertContains(response, 'Participant 000')
        self.assertContains(response, 'Participant 104')
        self.assertNotContains(response, 'Participant pages')
        self.assertContains(response, 'aria-sort="ascending"')
        descending = self.client.get(url, {'sort': '-name'})
        self.assertEqual(descending.context['participants'][0].full_name, 'Participant 104')
        self.assertContains(descending, 'aria-sort="descending"')
        self.assertContains(response, 'id="participant-meeting"')
        self.assertNotContains(response, 'Choose meeting</summary>')
        other = Meeting.objects.create(number='another-participant-meeting', type_id='tida', date=date(2027, 1, 26), days=1)
        self.assertRedirects(self.client.get(url, {'meeting': other.number}), f'/meeting/{other.number}/participants/')

    def test_participant_csv_import_is_public_field_only_idempotent_and_keeps_known_attendance(self):
        meeting = self.meeting()
        known = MeetingParticipant.objects.create(meeting=meeting, full_name='Example Known', affiliation='Example Lab', country='France', attendance='onsite')
        data = 'Full Name,Organitzation, Country\nExample Known,Example Lab,France\nExample New,Other Lab,Germany\nExample New,Other Lab,Germany\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'registrations.csv'
            path.write_text(data, encoding='utf-8-sig')
            output = StringIO()
            call_command('import_fgtida_participants', meeting=meeting.number, csv_path=str(path), publish=True, stdout=output)
            self.assertEqual(meeting.tida_participants.count(), 1)
            for _ in range(2):
                call_command('import_fgtida_participants', meeting=meeting.number, csv_path=str(path), apply=True, publish=True, stdout=output)
            self.assertNotIn('Example Known', output.getvalue())
            self.assertIn('1 duplicate CSV rows skipped', output.getvalue())
        known.refresh_from_db()
        self.assertEqual(known.attendance, 'onsite')
        self.assertTrue(known.published)
        added = meeting.tida_participants.get(full_name='Example New')
        self.assertEqual((added.first_name, added.last_name, added.attendance), ('', '', ''))
        self.assertEqual(meeting.tida_participants.count(), 2)
        MeetingParticipant.objects.create(meeting=meeting, full_name='Unpublished Person', affiliation='Hidden Org', country='Hidden Country')
        self.client.logout()
        page = self.client.get(f'/meeting/{meeting.number}/participants/')
        self.assertEqual(page.context['total'], 2)
        self.assertEqual(page.context['country_count'], 2)
        self.assertContains(page, 'First name')
        self.assertContains(page, 'Last name')
        self.assertNotContains(page, 'Family Name')
        self.assertNotContains(page, 'Hidden Org')
        self.assertEqual(self.client.get(f'/meeting/{meeting.number}/participants/?attendance=unknown').context['filtered_count'], 1)
        self.assertContains(self.client.get(f'/meeting/{meeting.number}/participants/?q=Germany'), 'Example New')
        self.assertEqual(self.client.post(f'/meeting/{meeting.number}/participants/').status_code, 405)

    def test_split_name_roster_updates_legacy_names_attendance_and_publication_without_duplicates(self):
        from django.contrib.auth.models import User
        meeting = self.meeting()
        old = MeetingParticipant.objects.create(meeting=meeting, full_name='Known Example',
            affiliation='Example Lab', country='France', published=True)
        removed = MeetingParticipant.objects.create(meeting=meeting, full_name='Earlier Registration', published=True)
        other = Meeting.objects.create(number='other-roster', type_id='tida', date=date(2027, 1, 26), days=1)
        untouched = MeetingParticipant.objects.create(meeting=other, full_name='Other Meeting', published=True)
        account_count = User.objects.count()
        data = ('First name,Last name,Organization,Country,Reg. type,Email\n'
                'Example,Known,Example Lab,France,Online,private@example.test\n'
                'Another,Person,Other Lab,Germany,Onsite,other@example.test\n'
                'Another,Person,Other Lab,Germany,Onsite,other@example.test\n')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'registrations.csv'
            path.write_text(data, encoding='utf-8-sig')
            output = StringIO()
            options = dict(meeting=meeting.number, csv_path=str(path), publish=True, replace_public=True, stdout=output)
            call_command('import_fgtida_participants', **options)
            old.refresh_from_db()
            self.assertEqual((old.first_name, old.last_name, old.attendance), ('', '', ''))
            self.assertTrue(MeetingParticipant.objects.get(pk=removed.pk).published)
            for _ in range(2):
                call_command('import_fgtida_participants', apply=True, **options)
            self.assertIn('1 duplicate CSV rows skipped', output.getvalue())
            self.assertNotIn('Example Lab', output.getvalue())
            self.assertNotIn('private@example.test', output.getvalue())
        old.refresh_from_db()
        self.assertEqual((old.first_name, old.last_name, old.full_name, old.attendance), ('Example', 'Known', '', 'remote'))
        self.assertFalse(MeetingParticipant.objects.get(pk=removed.pk).published)
        self.assertTrue(MeetingParticipant.objects.get(pk=untouched.pk).published)
        self.assertEqual(meeting.tida_participants.count(), 3)
        self.assertEqual(meeting.tida_participants.filter(published=True).count(), 2)
        self.assertEqual(User.objects.count(), account_count)
        self.client.logout()
        page = self.client.get(f'/meeting/{meeting.number}/participants/')
        self.assertEqual((page.context['onsite'], page.context['online'], page.context['total']), (1, 1, 2))
        self.assertContains(page, '<td>Example</td><td>Known</td>', html=True)
        self.assertNotContains(page, 'Earlier Registration')
        self.assertEqual(self.client.get(f'/meeting/{meeting.number}/participants/?sort=-last').context['participants'][0].last_name, 'Person')
        self.assertEqual(self.client.get(f'/meeting/{meeting.number}/participants/?attendance=online').context['filtered_count'], 1)

    def test_explicit_reversed_names_remain_distinct_on_repeated_import(self):
        meeting = self.meeting()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'registrations.csv'
            path.write_text('First name,Last name,Organization,Country,Reg. type\n'
                'Alex,Jordan,Lab,France,Online\nJordan,Alex,Lab,France,Onsite\n', encoding='utf-8')
            for _ in range(2):
                call_command('import_fgtida_participants', meeting=meeting.number, csv_path=str(path), apply=True, stdout=StringIO())
        self.assertEqual(meeting.tida_participants.count(), 2)
        self.assertEqual(meeting.tida_participants.get(first_name='Alex').attendance, 'remote')
        self.assertEqual(meeting.tida_participants.get(first_name='Jordan').attendance, 'onsite')

    def test_participant_import_rejects_conflicting_attendance_and_empty_replace_roster(self):
        from django.core.management.base import CommandError
        meeting = self.meeting()
        existing = MeetingParticipant.objects.create(meeting=meeting, first_name='Example', last_name='Person', published=True)
        header = 'First name,Last name,Organization,Country,Reg. type\n'
        invalid = [header, header + 'Example,Person,Lab,France,Unknown\n',
                   header + 'Example,Person,Lab,France,Online\nExample,Person,Lab,France,Onsite\n']
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'registrations.csv'
            for data in invalid:
                path.write_text(data, encoding='utf-8-sig')
                with self.assertRaises(CommandError):
                    call_command('import_fgtida_participants', meeting=meeting.number, csv_path=str(path),
                        publish=True, replace_public=True, apply=True, stdout=StringIO())
                self.assertTrue(MeetingParticipant.objects.get(pk=existing.pk).published)
                self.assertEqual(meeting.tida_participants.count(), 1)
            with self.assertRaisesMessage(CommandError, '--replace-public requires --publish'):
                call_command('import_fgtida_participants', meeting=meeting.number, csv_path=str(path),
                    replace_public=True, apply=True, stdout=StringIO())

    def test_ambiguous_legacy_participant_match_rolls_back_other_rows(self):
        from django.core.management.base import CommandError
        meeting = self.meeting()
        for name in ('Example Person', 'Person Example'):
            MeetingParticipant.objects.create(meeting=meeting, full_name=name, affiliation='Lab', country='France')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'registrations.csv'
            path.write_text('First name,Last name,Organization,Country,Reg. type\n'
                'New,Person,Other,Germany,Online\nExample,Person,Lab,France,Onsite\n', encoding='utf-8')
            with self.assertRaisesMessage(CommandError, 'Ambiguous existing participant identities'):
                call_command('import_fgtida_participants', meeting=meeting.number, csv_path=str(path), apply=True, stdout=StringIO())
        self.assertEqual(meeting.tida_participants.count(), 2)

    def test_liaison_filters_details_and_unpublished_document_boundary(self):
        incoming = Document.objects.create(name='incoming-liaison-test', title='Incoming example liaison', type_id='tida', group=self.root)
        outgoing = Document.objects.create(name='outgoing-liaison-test', title='Outgoing example liaison', type_id='tida', group=self.root)
        hidden = Document.objects.create(name='hidden-liaison-test', title='Hidden liaison', type_id='tida', group=self.root)
        hidden.tags.add('tida-uncatalogued')
        listing = DocumentListing.objects.create(document=incoming, direction='input', source='Example Standards Body', destination='FG-TIDA',
            posted_date=date(2026, 11, 20), deadline=date(2026, 12, 15), purpose='For information', body='Unique technical liaison phrase.')
        DocumentListing.objects.create(document=outgoing, direction='output', source='FG-TIDA', destination='Other Body', posted_date=date(2026, 11, 25))
        private = DocumentListing.objects.create(document=hidden, direction='input')
        self.client.logout()
        page = self.client.get('/liaison/')
        self.assertContains(page, f'/liaison/{listing.pk}/')
        self.assertNotContains(page, 'Hidden liaison')
        filtered = self.client.get('/liaison/', {'direction': 'input', 'source': 'Standards', 'destination': 'FG-TIDA', 'start_date': '2026-11-20', 'end_date': '2026-11-20', 'q': 'technical liaison'})
        self.assertEqual(filtered.context['page'].paginator.count, 1)
        self.assertNotContains(filtered, outgoing.title)
        detail = self.client.get(f'/liaison/{listing.pk}/')
        self.assertContains(detail, '2026-12-15')
        self.assertContains(detail, 'For information')
        self.assertContains(detail, 'Unique technical liaison phrase.')
        self.assertEqual(self.client.get(f'/liaison/{private.pk}/').status_code, 404)
        invalid = self.client.get('/liaison/?start_date=2026-12-01&end_date=2026-01-01')
        self.assertContains(invalid, 'End date must be on or after start date.')

    def test_materials_page_and_partial_keep_agenda_slides_minutes_together(self):
        meeting = self.meeting()
        session = Session.objects.create(meeting=meeting, group=self.root, purpose_id='regular', type_id='session', name='Detailed session', agenda_note='1.1 Welcome\n\n1.2 Discuss the charter')
        agenda = Document.objects.create(name='refresh-session-agenda', title='Session agenda', type_id='agenda', group=self.root)
        slides = Document.objects.create(name='refresh-session-slides', title='Example presentation', type_id='slides', group=self.root)
        minutes = Document.objects.create(name='refresh-session-minutes', title='Example minutes', type_id='minutes', group=self.root)
        for doc in (agenda, slides, minutes):
            SessionPresentation.objects.create(session=session, document=doc)
        schedule = Schedule.objects.create(meeting=meeting, name='official', owner=core.actor_for())
        meeting.schedule = schedule; meeting.save(update_fields=['schedule'])
        slot = TimeSlot.objects.create(meeting=meeting, type_id='session', name='Session', time=datetime(2026, 11, 30, 11, tzinfo=timezone.utc), duration=timedelta(minutes=45), location=Room.objects.create(meeting=meeting, name='ROOM XI'))
        SchedTimeSessAssignment.objects.create(schedule=schedule, timeslot=slot, session=session)
        self.client.logout()
        page = self.client.get(f'/session/{session.pk}/materials/')
        for text in ('1.1 Welcome', 'Example presentation', 'Example minutes', 'ROOM XI', 'fgtida-room-badge', 'XI'):
            self.assertContains(page, text)
        fragment = self.client.get(f'/session/{session.pk}/materials/?partial=1&tab=slides')
        self.assertNotContains(fragment, '<html')
        self.assertContains(fragment, 'session-material-tab active')
        self.assertEqual(fragment['Cache-Control'], 'no-store')
        self.assertEqual(self.client.post(f'/session/{session.pk}/materials/').status_code, 405)

    def test_pdf_and_powerpoint_buttons_use_the_same_checked_slides_catalogue(self):
        from .templatetags.fgtida import session_actions
        from .session_inventory import inventory
        meeting = self.meeting()
        session = Session.objects.create(meeting=meeting, group=self.root, purpose_id='regular', type_id='session', name='Shared slide catalogue')
        SessionResource.objects.create(session=session, kind='slides', title='PDF slides', url='https://example.test/slides.pdf?view=1')
        SessionResource.objects.create(session=session, kind='slides', title='PowerPoint slides', url='https://example.test/slides.pptx')
        SessionResource.objects.create(session=session, kind='recording', title='Recording only', url='https://example.test/video')
        groups, ready = inventory(session)
        self.assertEqual([row['title'] for row in groups['slides']], ['PDF slides', 'PowerPoint slides'])
        actions = session_actions(session)['actions']
        for key in ('pdf', 'pptx'):
            self.assertEqual(next(row for row in actions if row['key'] == key)['links'], [('All session slides', f'/session/{session.pk}/materials/?tab=slides')])
        with self.assertNumQueries(0):
            session_actions(session)  # Catalogue reused within this render only.
        response = self.client.get(f'/session/{session.pk}/materials/?tab=slides')
        self.assertContains(response, 'PDF slides')
        self.assertContains(response, 'PowerPoint slides')
        self.assertNotContains(response, 'Recording only')

    def test_every_word_agenda_link_is_in_its_own_session_documents_panel(self):
        from zipfile import ZipFile
        from xml.etree import ElementTree
        meeting = self.meeting()
        call_command('update_paris_agenda', meeting=meeting.number, apply=True, stdout=StringIO())
        from .management.commands.update_paris_agenda import BUNDLED_AGENDA_FILENAME
        from zoneinfo import ZoneInfo
        with ZipFile(Path(__file__).with_name(BUNDLED_AGENDA_FILENAME)) as word:
            document = ElementTree.fromstring(word.read('word/document.xml'))
            relationships = ElementTree.fromstring(word.read('word/_rels/document.xml.rels'))
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        relationship_id = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
        targets = {item.get('Id'): item.get('Target') for item in relationships
                   if item.get('Type', '').endswith('/hyperlink')}
        source_rows = [row for table in document.findall('w:body/w:tbl', ns)
                       for row in table.findall('w:tr', ns)[1:]]
        self.client.logout()
        agenda = self.client.get(f'/meeting/{meeting.number}/agenda/')
        meeting.refresh_from_db()
        total = 0
        for index, row in enumerate(source_rows, 1):
            session = meeting.session_set.get(short=f'paris2026-{index:02}')
            slot = session.timeslotassignments.get(schedule=meeting.schedule).timeslot
            start = slot.time.astimezone(ZoneInfo(meeting.time_zone))
            end = start + slot.duration
            word_time = ''.join(row.findall('w:tc', ns)[0].itertext())
            self.assertEqual(word_time, f'{start:%H:%M}–{end:%H:%M}')
            expected = list(dict.fromkeys(targets[link.get(relationship_id)]
                for link in row.findall('.//w:hyperlink', ns)))
            if not expected:
                continue
            total += len(expected)
            panel = self.client.get(f'/session/{session.pk}/materials/?partial=1&tab=documents')
            self.assertEqual(panel.context['selected_tab'], 'documents')
            references = next(items for key, label, items in panel.context['material_tabs'] if key == 'documents')
            self.assertEqual([reference['url'] for reference in references], expected)
            for url in expected:
                self.assertContains(agenda, f'href="{url}"')
                self.assertContains(panel, f'href="{url}"')
        self.assertEqual(total, 44)

    def test_dispatch_report_link_is_targeted_repeatable_and_keeps_live_agenda_edits(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        meeting = self.meeting()
        session = Session.objects.create(meeting=meeting, group=self.root, purpose_id='regular', type_id='session',
            name='Session 5 - New Work Items (NWI)', agenda_note='Live editor note\n\n[Earlier material](https://example.test/existing)')
        other = Session.objects.create(meeting=meeting, group=self.root, purpose_id='regular', type_id='session',
            name='Session 6 - WG2', agenda_note='Retain other session notes')
        meeting.schedule = Schedule.objects.create(meeting=meeting, name='official', owner=core.actor_for(), public=True, visible=True)
        meeting.save(update_fields=['schedule'])
        slot = TimeSlot.objects.create(meeting=meeting, type_id='session',
            time=datetime(2026, 11, 30, 11, 20, tzinfo=ZoneInfo('Europe/Paris')), duration=timedelta(minutes=25))
        SchedTimeSessAssignment.objects.create(schedule=meeting.schedule, session=session, timeslot=slot)
        slides = Document.objects.create(name='dispatch-existing-slides', title='Existing slides', type_id='slides', group=self.root)
        SessionPresentation.objects.create(session=session, document=slides)
        call_command('link_paris_dispatch_report', meeting=meeting.number, stdout=StringIO())
        session.refresh_from_db()
        self.assertNotIn('/dispatch/', session.agenda_note)
        for _ in range(2):
            call_command('link_paris_dispatch_report', meeting=meeting.number, apply=True, stdout=StringIO())
        session.refresh_from_db()
        other.refresh_from_db()
        slot.refresh_from_db()
        self.assertEqual(session.agenda_note.count('/dispatch/'), 1)
        self.assertIn('Live editor note', session.agenda_note)
        self.assertIn('https://example.test/existing', session.agenda_note)
        self.assertEqual(other.agenda_note, 'Retain other session notes')
        self.assertEqual(slot.time.astimezone(ZoneInfo('Europe/Paris')).hour, 11)
        self.assertEqual(slot.time.astimezone(ZoneInfo('Europe/Paris')).minute, 20)
        self.assertEqual(slot.duration, timedelta(minutes=25))
        self.assertTrue(SessionPresentation.objects.filter(session=session, document=slides).exists())
        self.client.logout()
        panel = self.client.get(f'/session/{session.pk}/materials/?partial=1&tab=documents')
        self.assertContains(panel, '2026-11-30-paris-dispatch-report-1-contributions-v0.10.md')
        self.assertContains(panel, '30 November - 1 December 2026')
        self.assertContains(self.client.get(f'/meeting/{meeting.number}/agenda/'), 'Dispatch Committee - Report 1')

    def test_agenda_references_are_deduplicated_sanitized_and_follow_admin_edits(self):
        import io
        import tarfile
        from .session_inventory import agenda_references
        note = ('[First **charter**](https://example.test/charter?q=1&v=2)\n\n'
                '[Repeated](https://example.test/charter?q=1&v=2)\n\n'
                '[Internal document](/doc/example/)\n\n'
                '[Unsafe](javascript:alert(1))\n\n'
                '![Tracking image](https://example.test/tracker.png)')
        links = agenda_references(note)
        self.assertEqual([(item['title'], item['url']) for item in links], [
            ('First charter', 'https://example.test/charter?q=1&v=2'),
            ('Internal document', '/doc/example/')])
        meeting = self.meeting()
        session = Session.objects.create(meeting=meeting, group=self.root, name='Linked references',
            purpose_id='regular', type_id='session', agenda_note=note)
        self.client.logout()
        page = self.client.get(f'/session/{session.pk}/materials/?tab=documents')
        self.assertContains(page, 'data-material-panel="documents"')
        self.assertNotContains(page, 'href="javascript:')
        # The archive contains a reference manifest, without downloading the
        # remote document or reclassifying it as a checked upload.
        archive = self.client.get(f'/session/{session.pk}/materials.tar')
        with tarfile.open(fileobj=io.BytesIO(b''.join(archive.streaming_content))) as tar:
            self.assertEqual(tar.getnames(), ['README.txt'])
            manifest = tar.extractfile('README.txt').read().decode()
        self.assertIn('https://example.test/charter?q=1&v=2', manifest)
        self.assertNotIn('javascript:', manifest)
        session.agenda_note = '[Revised reference](https://example.test/revised)'
        session.save(update_fields=['agenda_note'])
        revised = self.client.get(f'/session/{session.pk}/materials/?partial=1&tab=documents')
        self.assertContains(revised, 'href="https://example.test/revised"')
        self.assertNotContains(revised, 'href="https://example.test/charter')

    def test_paris_v03_split_wg2_timing_and_material_identity_survive_repeated_updates(self):
        meeting = Meeting.objects.create(number='paris-v03-test', type_id='tida', date=date(2026, 11, 30), days=2, time_zone='Europe/Paris')
        old = Session.objects.create(meeting=meeting, group=self.root, purpose_id='regular', type_id='session', name='Session 4 – WG2: Identity, Behaviour and Enforcement for AI Agents (IBEA)')
        material = Document.objects.create(name='kept-wg2-material', title='Keep original presentation', type_id='slides', group=self.root)
        SessionPresentation.objects.create(session=old, document=material)
        for _ in range(2):
            call_command('update_paris_agenda', meeting=meeting.number, apply=True, stdout=StringIO())
        old.refresh_from_db()
        self.assertIn('part 1', old.name)
        self.assertTrue(SessionPresentation.objects.filter(session=old, document=material).exists())
        wg2 = list(meeting.session_set.filter(on_agenda=True, name__contains='WG2').order_by('name'))
        self.assertEqual(len(wg2), 2)
        self.assertIn('11:45–11:50', wg2[0].agenda_note)
        self.assertIn('12:35–12:45', wg2[0].agenda_note)
        self.assertIn('14:00–14:10', wg2[1].agenda_note)
        self.assertEqual(meeting.session_set.filter(on_agenda=True).count(), 30)
        page = self.client.get(f'/meeting/{meeting.number}/agenda/')
        self.assertContains(page, 'Show meeting materials')
        self.assertContains(page, 'colspan="3"')
        self.assertNotContains(page, '<th scope="col">Lead / Presenter</th>')
        self.assertContains(page, 'Mariagrazia SQUICCIARINI')
        self.assertContains(page, '17:45')
