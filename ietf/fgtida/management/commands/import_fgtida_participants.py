"""Import only the explicitly public fields of a meeting participant CSV."""
import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ietf.fgtida import core
from ietf.fgtida.models import MeetingParticipant


def normalized(value):
    return ' '.join(unicodedata.normalize('NFC', value or '').split())


def identity(name, affiliation, country):
    return tuple(normalized(value).casefold() for value in (name, affiliation, country))


def public_rows(path):
    """Read the public columns only, accepting both old and split-name exports."""
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        columns = {}
        for label in reader.fieldnames or []:
            key = re.sub(r'[^\w]+', ' ', normalized(label).casefold()).strip()
            if key in columns:
                raise CommandError('CSV has duplicate column headings. No rows imported.')
            columns[key] = label
        names = columns.get('full name')
        first, last = columns.get('first name'), columns.get('last name')
        organizations = columns.get('organization') or columns.get('organitzation') or columns.get('organisation')
        countries = columns.get('country') or columns.get('country territory')
        registration = columns.get('reg type') or columns.get('registration type') or columns.get('attendance')
        if not (organizations and countries and (names or (first and last))):
            raise CommandError('CSV requires First name and Last name (or Full Name), Organization and Country columns.')
        rows, duplicates, seen = [], 0, {}
        for number, row in enumerate(reader, 2):
            if not any(row.values()):
                continue
            if None in row:
                raise CommandError(f'Unexpected extra cells in CSV row {number}. No rows imported.')
            values = {
                'first_name': normalized(row.get(first)), 'last_name': normalized(row.get(last)),
                'full_name': normalized(row.get(names)), 'affiliation': normalized(row.get(organizations)),
                'country': normalized(row.get(countries)),
            }
            if values['first_name'] or values['last_name']:
                values['full_name'] = ''
            display_name = values['full_name'] or f'{values["first_name"]} {values["last_name"]}'.strip()
            limits = {'first_name': 255, 'last_name': 255, 'full_name': 511, 'affiliation': 255, 'country': 100}
            if not display_name or any(len(values[field]) > maximum for field, maximum in limits.items()):
                raise CommandError(f'Invalid or overlong public field in CSV row {number}. No rows imported.')
            kind = normalized(row.get(registration)).casefold()
            attendance = {'': '', 'onsite': 'onsite', 'on site': 'onsite', 'in person': 'onsite',
                          'online': 'remote', 'remote': 'remote'}.get(kind)
            if attendance is None:
                raise CommandError(f'Invalid registration type in CSV row {number}. Use Onsite or Online, or leave blank.')
            values['attendance'] = attendance
            key = identity(display_name, values['affiliation'], values['country'])
            if key in seen:
                previous_number, previous = seen[key]
                if previous['attendance'] != attendance:
                    raise CommandError(f'Conflicting registration types in CSV rows {previous_number} and {number}. Resolve them before importing.')
                duplicates += 1
                continue
            seen[key] = (number, values)
            rows.append(values)
    if not rows:
        raise CommandError('The CSV has no participants. No publication changes were made.')
    return rows, duplicates


class Command(BaseCommand):
    help = 'Preview/import a participant CSV without accounts, emails, invented attendance or duplicate rows.'

    def add_arguments(self, parser):
        parser.add_argument('--meeting', required=True)
        parser.add_argument('--csv', required=True, dest='csv_path')
        parser.add_argument('--apply', action='store_true')
        parser.add_argument('--publish', action='store_true', help='Publish the authorized names, organization, country and registration type.')
        parser.add_argument('--replace-public', action='store_true',
            help='With --publish, unpublish existing meeting participants absent from this complete roster; retain their records.')

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(options['csv_path'])
        if not path.is_file() or path.stat().st_size > 5 * 1024 * 1024:
            raise CommandError('Select a UTF-8 CSV file of at most 5 MB.')
        if options['replace_public'] and not options['publish']:
            raise CommandError('--replace-public requires --publish and a complete, reviewed roster.')
        try:
            rows, duplicates = public_rows(path)
        except (OSError, UnicodeError, csv.Error) as error:
            raise CommandError('Cannot read this UTF-8 CSV. No participant data was logged.') from error
        try:
            meeting = core.meetings().select_for_update().get(number=options['meeting'])
        except core.meetings().model.DoesNotExist:
            raise CommandError('Select an existing FG-TIDA meeting.') from None
        current = defaultdict(list)
        for record in MeetingParticipant.objects.filter(meeting=meeting):
            key = identity(record.display_name, record.affiliation, record.country)
            current[key].append(record)
        created = matched = published = updated = 0
        retained_ids = set()
        for values in rows:
            name = values['full_name'] or f'{values["first_name"]} {values["last_name"]}'.strip()
            candidates = current.get(identity(name, values['affiliation'], values['country']), [])
            if values['first_name'] and values['last_name']:
                exact = [record for record in candidates if
                    (normalized(record.first_name).casefold(), normalized(record.last_name).casefold()) ==
                    (values['first_name'].casefold(), values['last_name'].casefold())]
                # The new file supplies the name components. It can therefore
                # match an earlier Last First export without guessing a split.
                reverse = f'{values["last_name"]} {values["first_name"]}'
                legacy = [record for record in [*candidates, *current.get(identity(reverse, values['affiliation'], values['country']), [])]
                          if not (record.first_name or record.last_name)]
                candidates = exact or legacy
            candidates = {record.pk: record for record in candidates}
            if len(candidates) > 1 or any(pk in retained_ids for pk in candidates):
                raise CommandError('Ambiguous existing participant identities. Review them in admin before importing. No changes saved.')
            record = next(iter(candidates.values()), None)
            if record:
                matched += 1
                retained_ids.add(record.pk)
                changes = []
                for field, value in values.items():
                    if field == 'attendance' and not value:
                        continue  # A legacy or blank column must not erase known attendance.
                    if field in ('first_name', 'last_name', 'full_name') and values['full_name'] and (record.first_name or record.last_name):
                        continue  # A legacy full-name CSV must not erase explicit name components.
                    if getattr(record, field) != value:
                        setattr(record, field, value)
                        changes.append(field)
                updated += bool(changes)
                if options['publish'] and not record.published:
                    record.published = True
                    changes.append('published')
                    published += 1
                if options['apply'] and changes:
                    record.save(update_fields=changes)
            else:
                created += 1
                if options['apply']:
                    record = MeetingParticipant.objects.create(meeting=meeting, **values, published=options['publish'])
                    retained_ids.add(record.pk)
        removed = MeetingParticipant.objects.filter(meeting=meeting, published=True).exclude(pk__in=retained_ids)
        unpublished = removed.count() if options['replace_public'] else 0
        if options['apply'] and options['replace_public']:
            removed.update(published=False)
        self.stdout.write(f'{"Applied" if options["apply"] else "Plan only"}: {len(rows)} distinct participants; '
            f'{duplicates} duplicate CSV rows skipped; {created} new; {matched} already present; '
            f'{updated} existing records updated; {published} existing records newly published; '
            f'{unpublished} older records {"unpublished" if options["apply"] else "would be unpublished"}. '
            'Blank registration types retain known attendance. '
            'No accounts or emails created. No participant names were written to this log.')
