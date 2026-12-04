"""Move attachments stored inside PostgreSQL to the disk file store.

    manage.py move_fgtida_files_to_disk            # report only
    manage.py move_fgtida_files_to_disk --apply    # move, verify, then clear database copies

For each record the bytes are written to the disk store, read back and
checked against their SHA-256 before the database copy is removed, one
record per transaction. The command can be stopped and re-run at any time.
Take a database and disk backup first. Afterwards, ``VACUUM FULL`` on the
affected tables (or a routine ``VACUUM``) returns the space to the database.
"""
import hashlib

from django.core.management.base import BaseCommand
from django.db import transaction

from ietf.fgtida import blobstore
from ietf.fgtida.models import (ContributionRevisionOriginal, DocumentFormat, SessionResource,
                                SessionResourceChunk, TrainingVideo, TrainingVideoChunk)


class Command(BaseCommand):
    help = 'Move session/training attachments, Word/PDF alternatives and revision originals from PostgreSQL to the disk file store.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Move the files. Without it, only report.')

    def handle(self, *args, **options):
        apply = options['apply']
        moved = skipped = failed = 0
        total_bytes = 0
        for model, chunk_model in ((SessionResource, SessionResourceChunk), (TrainingVideo, TrainingVideoChunk)):
            for resource_id in chunk_model.objects.values_list('resource_id', flat=True).distinct().order_by('resource_id'):
                resource = model.objects.get(pk=resource_id)
                size = sum(len(bytes(part)) for part in chunk_model.objects.filter(resource=resource).values_list('content', flat=True).iterator(chunk_size=1))
                label = f'{model._meta.verbose_name} {resource.pk} ({resource.filename}, {size} bytes)'
                if not apply:
                    self.stdout.write(f'Would move {label}')
                    moved += 1
                    total_bytes += size
                    continue
                with transaction.atomic():
                    locked = model.objects.select_for_update().get(pk=resource.pk)
                    chunks = chunk_model.objects.filter(resource=locked).order_by('position').values_list('content', flat=True)
                    try:
                        digest = blobstore.put_stream(bytes(part) for part in chunks.iterator(chunk_size=1))
                    except OSError as error:
                        failed += 1
                        self.stderr.write(f'Not moved {label}: {error}')
                        continue
                    if (locked.sha256 and digest != locked.sha256) or not blobstore.verify(digest):
                        failed += 1
                        self.stderr.write(f'Not moved {label}: checksum mismatch; database copy kept.')
                        continue
                    chunk_model.objects.filter(resource=locked).delete()
                    model.objects.filter(pk=locked.pk).update(sha256=digest)
                moved += 1
                total_bytes += size
                self.stdout.write(f'Moved {label}')
        for model in (DocumentFormat, ContributionRevisionOriginal):
            for pk in model.objects.exclude(content=b'').values_list('pk', flat=True).order_by('pk'):
                with transaction.atomic():
                    record = model.objects.select_for_update().get(pk=pk)
                    content = bytes(record.content)
                    label = f'{model._meta.verbose_name} {record.pk} ({record.filename}, {len(content)} bytes)'
                    digest = hashlib.sha256(content).hexdigest()
                    if record.sha256 and record.sha256 != digest:
                        skipped += 1
                        self.stderr.write(f'Skipped {label}: recorded checksum differs from stored bytes; review it.')
                        continue
                    if not apply:
                        self.stdout.write(f'Would move {label}')
                        moved += 1
                        total_bytes += len(content)
                        continue
                    stored = blobstore.put(content)
                    if stored != digest or not blobstore.verify(stored):
                        failed += 1
                        self.stderr.write(f'Not moved {label}: verification failed; database copy kept.')
                        continue
                    model.objects.filter(pk=record.pk).update(content=b'', sha256=digest)
                moved += 1
                total_bytes += len(content)
                self.stdout.write(f'Moved {label}')
        verb = 'Moved' if apply else 'Would move'
        self.stdout.write(self.style.SUCCESS(f'{verb} {moved} record(s), {total_bytes / 1048576:.1f} MB; {skipped} skipped; {failed} failed.'))
        if not apply:
            self.stdout.write('Report only. Back up the database and /data, then re-run with --apply.')
