"""Bulk-import meeting photos from a folder or ZIP file, skipping duplicates.

Preview (default) reports what would change; --apply stores the photos.
An optional manifest.json beside the photos sets sections, captions, order
and the album cover:

    {"photos": [{"file": "DSC05671.jpg", "section": "Day 1", "caption": "Group photo",
                 "cover": true, "order": 10}], "credit": "ITU/..."}
"""
import json
from pathlib import Path, PurePosixPath
import zipfile

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ietf.fgtida import core
from ietf.fgtida.photos import MAX_UPLOAD_BYTES, prepare, find_duplicate, hash_distance, NEAR_DUPLICATE_BITS, store

IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_ENTRIES = 1000


def read_source(source):
    """Yield (name, bytes). ZIP members are read in memory, never extracted to disk."""
    path = Path(source)
    if path.is_dir():
        for item in sorted(path.iterdir()):
            if item.is_file() and not item.is_symlink():
                yield item.name, item.read_bytes() if item.stat().st_size <= MAX_UPLOAD_BYTES else b''
        return
    if path.suffix.lower() != '.zip' or not path.is_file():
        raise CommandError('Give a folder or a .zip file of photos.')
    with zipfile.ZipFile(path) as archive:
        members = [info for info in archive.infolist() if not info.is_dir()]
        if len(members) > MAX_ENTRIES:
            raise CommandError('The ZIP file contains too many entries.')
        for info in members:
            name = PurePosixPath(info.filename).name
            if name.startswith('.') or info.file_size > MAX_UPLOAD_BYTES or info.compress_size == 0:
                yield name, b''
                continue
            yield name, archive.read(info)


def read_manifest(source):
    path = Path(source)
    try:
        if path.is_dir():
            candidate = path / 'manifest.json'
            raw = candidate.read_bytes() if candidate.is_file() and candidate.stat().st_size < 1024 * 1024 else None
        else:
            with zipfile.ZipFile(path) as archive:
                info = next((item for item in archive.infolist() if PurePosixPath(item.filename).name == 'manifest.json'), None)
                raw = archive.read(info) if info and info.file_size < 1024 * 1024 else None
    except (OSError, zipfile.BadZipFile):
        raise CommandError('Cannot read the photo source. No changes saved.') from None
    if raw is None:
        return {}
    try:
        manifest = json.loads(raw.decode('utf-8'))
    except (UnicodeError, ValueError):
        raise CommandError('manifest.json is not valid JSON. No changes saved.') from None
    return manifest if isinstance(manifest, dict) else {}


class Command(BaseCommand):
    help = 'Import photos into an FG-TIDA meeting album. Duplicates (exact or near-identical) are skipped.'

    def add_arguments(self, parser):
        parser.add_argument('source', help='Folder or ZIP file with JPEG/PNG/WebP photos and an optional manifest.json.')
        parser.add_argument('--meeting', required=True, help='Meeting number, for example tida-2026-11-30-first-focus-group-meeting.')
        parser.add_argument('--credit', default='', help='Photo credit applied when the manifest gives none.')
        parser.add_argument('--apply', action='store_true', help='Store the photos. Without it, only report the plan.')

    def handle(self, *args, **options):
        meeting = core.meetings().filter(number=options['meeting']).first()
        if not meeting:
            raise CommandError('No FG-TIDA meeting has that number. No changes saved.')
        # Photos are decoded one at a time so memory stays bounded on small instances.
        manifest = read_manifest(options['source'])
        details = {row['file']: row for row in manifest.get('photos', []) if isinstance(row, dict) and row.get('file')}
        credit = options['credit'] or str(manifest.get('credit', ''))[:200]
        planned, seen_hashes = [], []
        skipped = rejected = 0
        for name, data in read_source(options['source']):
            if Path(name).suffix.lower() not in IMAGE_SUFFIXES:
                continue
            try:
                prepared = prepare(data, name)
            except ValidationError as error:
                rejected += 1
                self.stderr.write(f'Rejected {name}: {error.messages[0]}')
                continue
            duplicate = find_duplicate(meeting, prepared)
            if duplicate:
                skipped += 1
                self.stdout.write(f'Skip {name}: already in the album as {duplicate.original_name or duplicate.pk}.')
                continue
            twin = next((other for other, value in seen_hashes if hash_distance(value, prepared.perceptual_hash) <= NEAR_DUPLICATE_BITS), None)
            if twin:
                skipped += 1
                self.stdout.write(f'Skip {name}: same picture as {twin} in this import.')
                continue
            seen_hashes.append((name, prepared.perceptual_hash))
            planned.append((name, prepared, details.get(name, {})))
        planned.sort(key=lambda row: (row[2].get('order', 10**9), row[1].taken_at.isoformat() if row[1].taken_at else '', row[0]))
        self.stdout.write(f'{len(planned)} new photo(s), {skipped} duplicate(s) skipped, {rejected} rejected for {meeting.display_title}.')
        if not options['apply']:
            self.stdout.write('Plan only. Re-run with --apply to publish these photos.')
            return
        with transaction.atomic():
            for name, prepared, row in planned:
                store(meeting, prepared, original_name=name, section=str(row.get('section', '')), caption=str(row.get('caption', '')),
                      alt_text=str(row.get('alt', '')), credit=str(row.get('credit', credit)),
                      order=int(row['order']) if 'order' in row else None, is_cover=bool(row.get('cover')))
        self.stdout.write(self.style.SUCCESS(f'Published {len(planned)} photo(s). Album: /meeting/{meeting.number}/photos/'))
