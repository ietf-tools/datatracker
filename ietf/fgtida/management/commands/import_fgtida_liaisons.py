"""Import liaison statements from a reviewed bundle, never creating duplicates.

    manage.py import_fgtida_liaisons tmp/import-bundles/liaisons-2026-12          # plan only
    manage.py import_fgtida_liaisons tmp/import-bundles/liaisons-2026-12 --apply  # import

The bundle holds manifest.json, files/ (the documents to archive), reading/
(optional PDF reading copies) and originals/ (received packages that had to be
repackaged). Before creating a statement the command looks for an existing one
by document name, by file checksum, by liaison reference (for example
SG13-LS273) and by title. Entries marked "existing" only complete the list
metadata of a statement that is already published.
"""
import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path
import zipfile

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from ietf.doc.models import Document, State
from ietf.fgtida import core
from ietf.fgtida.files import MAX_BYTES, extract_text
from ietf.fgtida.models import DocumentAttribution, DocumentFormat, DocumentListing, DocumentVersion, PublicDocumentType

LISTING_FIELDS = {'direction', 'source', 'destination', 'purpose', 'body', 'posted_date', 'deadline', 'reference', 'reply_to_reference'}


def normalized(text):
    text = unicodedata.normalize('NFKC', text or '').casefold()
    return re.sub(r'[^0-9a-z]+', ' ', text).strip()


def parse_date(value):
    return date.fromisoformat(value) if value else None


def package_files(data, filename):
    if not filename.lower().endswith('.zip'):
        return [filename]
    import io
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return [info.filename for info in archive.infolist() if not info.is_dir()]


def liaison_type():
    existing = PublicDocumentType.objects.filter(name__iregex=r'^liaison statements?$').order_by('pk').first()
    return existing or PublicDocumentType.objects.create(name='Liaison Statement')


def find_existing(item, data=None):
    """Return (document, reason) for a statement that is already recorded."""
    documents = Document.objects.filter(group__in=core.groups())
    if item.get('name'):
        found = documents.filter(name=item['name']).first()
        if found:
            return found, 'same document name'
    if data is not None:
        digest = hashlib.sha256(data).hexdigest()
        version = DocumentVersion.objects.filter(source_metadata__file_sha256=digest, document__in=documents).select_related('document').first()
        if version:
            return version.document, 'same file checksum'
    reference = item.get('reference', '')
    if reference:
        token = re.escape(reference).replace(r'\-', '-').replace('-', '[-_ ]?')
        version = DocumentVersion.objects.filter(source_metadata__liaison_reference__iexact=reference, document__in=documents).select_related('document').first()
        if version:
            return version.document, 'same liaison reference'
        found = documents.filter(Q(title__iregex=r'(^|[^0-9a-z])' + token + r'([^0-9a-z]|$)') | Q(abstract__iregex=r'(^|[^0-9a-z])' + token + r'([^0-9a-z]|$)')).first()
        if found:
            return found, 'liaison reference in title or abstract'
    titles = {normalized(title) for title in [item.get('title', ''), *item.get('match_titles', [])] if title}
    if titles:
        for listing in DocumentListing.objects.filter(document__in=documents).select_related('document'):
            if normalized(listing.document.title) in titles:
                return listing.document, 'same title'
    return None, ''


class Bundle:
    """A bundle folder, or the same layout inside a ZIP file (read in memory, never extracted)."""
    MAX_MEMBER = 40 * 1024 * 1024

    def __init__(self, path):
        self.path = Path(path)
        self.archive = None
        if self.path.is_file() and self.path.suffix.lower() == '.zip':
            self.archive = zipfile.ZipFile(self.path)
            names = [info.filename for info in self.archive.infolist() if not info.is_dir()]
            # Accept a single top-level folder, as produced by "Send to > Compressed folder".
            roots = {name.split('/', 1)[0] for name in names}
            self.prefix = (roots.pop() + '/') if len(roots) == 1 and all('/' in name for name in names) else ''
        elif not self.path.is_dir():
            raise CommandError('Give the bundle folder or its ZIP file.')

    def read(self, relative):
        relative = relative.replace('\\', '/')
        if relative.startswith('/') or '..' in relative.split('/'):
            raise ValueError(f'Unsafe path in manifest: {relative}')
        if self.archive:
            info = self.archive.getinfo(self.prefix + relative)
            if info.file_size > self.MAX_MEMBER:
                raise ValueError(f'{relative} is too large.')
            return self.archive.read(info)
        return (self.path / relative).read_bytes()


class Command(BaseCommand):
    help = 'Import liaison statements from a reviewed bundle; skips any statement already recorded.'

    def add_arguments(self, parser):
        parser.add_argument('bundle', help='Folder (or ZIP of the folder) containing manifest.json and the liaison files.')
        parser.add_argument('--apply', action='store_true', help='Save the changes. Without it, only report the plan.')
        parser.add_argument('--meeting', default='', help='Optional meeting number to associate with new statements.')

    def handle(self, *args, **options):
        try:
            bundle = Bundle(options['bundle'])
            manifest = json.loads(bundle.read('manifest.json').decode('utf-8'))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            raise CommandError('Cannot read manifest.json in the bundle. No changes saved.') from None
        meeting = None
        if options['meeting']:
            meeting = core.meetings().filter(number=options['meeting']).first()
            if not meeting:
                raise CommandError('No FG-TIDA meeting has that number. No changes saved.')
        self.apply = options['apply']
        counts = {'created': 0, 'updated': 0, 'unchanged': 0, 'duplicate': 0, 'failed': 0}
        for item in manifest.get('liaisons', []):
            try:
                with transaction.atomic():
                    outcome = self.process(bundle, item, meeting)
                    if not self.apply:
                        transaction.set_rollback(True)
            except (ValidationError, OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
                outcome = 'failed'
                message = error.messages[0] if isinstance(error, ValidationError) else str(error)
                self.stderr.write(f'  {item.get("reference") or item.get("name")}: not imported - {message}')
            counts[outcome] += 1
        summary = ', '.join(f'{value} {key}' for key, value in counts.items() if value)
        if self.apply:
            self.stdout.write(self.style.SUCCESS(f'Done: {summary}.'))
        else:
            self.stdout.write(f'Plan only ({summary}). Re-run with --apply to save.')

    def process(self, bundle, item, meeting):
        label = item.get('reference') or item.get('name')
        if item.get('existing'):
            document = Document.objects.filter(group__in=core.groups(), name=item['existing']).first()
            if not document:
                document, _ = find_existing({**item, 'name': ''})
            if not document:
                self.stdout.write(f'  {label}: existing statement {item["existing"]} not found; nothing to update.')
                return 'unchanged'
            return self.complete_existing(document, item, label)
        data = bundle.read(item['file'])
        if len(data) > MAX_BYTES:
            raise ValidationError('The liaison file exceeds the 10 MB archive limit.')
        document, reason = find_existing(item, data)
        if document:
            self.stdout.write(f'  {label}: already recorded as {document.name} ({reason}); skipped.')
            return 'duplicate'
        self.stdout.write(f'  {label}: {"importing" if self.apply else "would import"} as {item["name"]} - {item["title"][:90]}')
        if self.apply:
            # Archiving writes files, so it only runs when changes are applied.
            self.create(bundle, item, data, meeting)
        return 'created'

    def complete_existing(self, document, item, label):
        listing = DocumentListing.objects.filter(document=document).first()
        changes = {}
        fill = {**({'reference': item['reference']} if item.get('reference') else {}), **item.get('fill', {})}
        for field, value in fill.items():
            if field in LISTING_FIELDS and not (getattr(listing, field, None) if listing else None):
                changes[field] = parse_date(value) if field in {'posted_date', 'deadline'} else value
        for field, value in item.get('overwrite', {}).items():
            if field in LISTING_FIELDS and (getattr(listing, field, None) if listing else None) != value:
                changes[field] = parse_date(value) if field in {'posted_date', 'deadline'} else value
        if not changes:
            self.stdout.write(f'  {label}: {document.name} already complete.')
            return 'unchanged'
        self.stdout.write(f'  {label}: {"updating" if self.apply else "would update"} {document.name}: ' + ', '.join(sorted(changes)))
        if listing:
            for field, value in changes.items():
                setattr(listing, field, value)
            listing.save()
        else:
            DocumentListing.objects.create(document=document, **{'direction': 'input', **changes})
        version = DocumentVersion.objects.filter(document=document, revision=document.rev).first()
        if version and item.get('reference') and not version.source_metadata.get('liaison_reference'):
            version.source_metadata = {**version.source_metadata, 'liaison_reference': item['reference']}
            version.save(update_fields=['source_metadata'])
        return 'updated'

    def create(self, bundle, item, data, meeting):
        filename = Path(item['file']).name
        metadata = {'liaison_reference': item['reference'], 'authors': item.get('authors', []),
                    'package_files': package_files(data, filename)}
        if item.get('received_file'):
            received = bundle.read(item['received_file'])
            metadata['received_package_sha256'] = hashlib.sha256(received).hexdigest()
            metadata['package_note'] = item.get('package_note', '')
        document = Document(name=item['name'], title=item['title'], abstract=item.get('abstract', ''), type_id='tida',
                            group=core.groups().get(acronym='tida'))
        state = State.objects.filter(type_id='tida', used=True).order_by('order').first()
        core.save_document(document, core.actor_for(), f'Imported incoming liaison statement {item["reference"]}.',
                           data=data, filename=filename, state=state, version='0.0', source_metadata=metadata)
        DocumentListing.objects.create(document=document, direction=item.get('direction', 'input'), meeting=meeting,
            source=item.get('source', ''), destination=item.get('destination', ''), purpose=item.get('purpose', ''),
            body=item.get('body', ''), posted_date=parse_date(item.get('posted_date')), deadline=parse_date(item.get('deadline')),
            reference=item.get('reference', ''), reply_to_reference=item.get('reply_to_reference', ''))
        DocumentAttribution.objects.update_or_create(document=document, defaults={
            'public_type': liaison_type(), 'authors': '\n'.join(item.get('authors', [])),
            'affiliations': '\n'.join(item.get('affiliations', [])), 'contacts': '\n'.join(item.get('contacts', []))})
        if item.get('reading_pdf'):
            pdf = bundle.read(item['reading_pdf'])
            extract_text(pdf, f'{item["name"]}.pdf')  # Same security and structure checks as the admin form.
            DocumentFormat.objects.create(document=document, revision=document.rev, kind='pdf',
                filename=f'{item["name"]}.pdf', content=pdf, sha256=hashlib.sha256(pdf).hexdigest())
        from ietf.doc.utils import save_document_in_history
        save_document_in_history(document)
        return document
