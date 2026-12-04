"""Content-addressed file storage on the persistent disk.

Large uploads (recordings, training videos, Word/PDF alternatives, private
revision originals) used to be stored inside PostgreSQL. They now live on the
``/data`` disk as files named by their SHA-256 checksum::

    <FGTIDA_BLOB_DIR>/ab/cd/abcd...ef

* Files are written to a temporary name, verified, then atomically renamed,
  so a reader never sees a partial file.
* A checksum names exactly one content, so files are never overwritten and a
  stored file can be verified at any time.
* The directory is outside every served path (``MEDIA_ROOT``, ``STATIC_ROOT``).
  Files are only delivered by views that check permissions and scan status.

The database keeps the checksum; existing rows that still hold bytes keep
working and can be moved with ``manage.py move_fgtida_files_to_disk``.
"""
import hashlib
import os
from pathlib import Path
import re
import tempfile

from django.conf import settings
from django.db import models

CHUNK = 1024 * 1024
_DIGEST = re.compile(r'[0-9a-f]{64}')


class BlobMissing(FileNotFoundError):
    pass


def root():
    configured = getattr(settings, 'FGTIDA_BLOB_DIR', '') or os.environ.get('FGTIDA_BLOB_DIR', '')
    if not configured:
        data_dir = getattr(settings, 'FGTIDA_DATA_DIR', '') or os.environ.get('FGTIDA_DATA_DIR', '')
        if data_dir:
            configured = os.path.join(data_dir, 'blobs')
        else:
            # Development: next to the media directory, on the same persistent volume.
            configured = os.path.join(os.path.dirname(str(settings.MEDIA_ROOT).rstrip('/')), 'fgtida-blobs')
    path = Path(configured).resolve()
    for setting in ('STATIC_ROOT', 'MEDIA_ROOT'):
        exposed = getattr(settings, setting, '')
        if exposed and path.is_relative_to(Path(exposed).resolve()):
            raise OSError('The file store must be outside served file directories.')
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def path_for(digest):
    if not _DIGEST.fullmatch(digest or ''):
        raise ValueError('Invalid file checksum.')
    return root() / digest[:2] / digest[2:4] / digest


def exists(digest):
    try:
        return path_for(digest).is_file()
    except ValueError:
        return False


def put(data):
    """Store bytes; return their SHA-256. Idempotent."""
    return put_stream([data])


def put_stream(chunks, expected=None):
    """Store an iterable of byte chunks, verifying ``expected`` when given."""
    base = root()
    incoming = base / 'incoming'
    incoming.mkdir(mode=0o700, exist_ok=True)
    digest = hashlib.sha256()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=incoming, delete=False) as handle:
            temporary = Path(handle.name)
            for chunk in chunks:
                handle.write(chunk)
                digest.update(chunk)
            handle.flush()
            os.fsync(handle.fileno())
        value = digest.hexdigest()
        if expected and value != expected:
            raise ValueError('Stored bytes do not match the expected checksum.')
        target = path_for(value)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if target.is_file():
            temporary.unlink()
        else:
            temporary.chmod(0o600)
            temporary.replace(target)
        temporary = None
        return value
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def read(digest):
    target = path_for(digest)
    if not target.is_file():
        raise BlobMissing(digest)
    return target.read_bytes()


def open_blob(digest):
    target = path_for(digest)
    if not target.is_file():
        raise BlobMissing(digest)
    return target.open('rb')


def iter_range(digest, start, end):
    """Yield bytes ``start``..``end`` (inclusive) in bounded chunks."""
    with open_blob(digest) as handle:
        handle.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            block = handle.read(min(CHUNK, remaining))
            if not block:
                break
            remaining -= len(block)
            yield block


def verify(digest):
    try:
        with open_blob(digest) as handle:
            return hashlib.file_digest(handle, 'sha256').hexdigest() == digest
    except (BlobMissing, ValueError):
        return False


class DiskBackedContent:
    """Mixin for models with a ``content`` BinaryField and a ``sha256`` field.

    New content is written to the disk store and the database column is left
    empty. ``data`` returns the bytes from disk, or from the database for rows
    that have not been moved yet.
    """

    @property
    def data(self):
        if self.sha256 and exists(self.sha256):
            return read(self.sha256)
        content = bytes(self.content or b'')
        if not content and self.sha256:
            raise BlobMissing(self.sha256)
        return content

    def move_content_to_disk(self):
        if 'content' in self.get_deferred_fields():
            return False
        content = bytes(self.content or b'')
        if not content:
            return False
        digest = put(content)
        if self.sha256 and self.sha256 != digest:
            raise ValueError('Stored content does not match its recorded checksum.')
        self.sha256 = digest
        self.content = b''
        return True

    def save(self, *args, **kwargs):
        moved = self.move_content_to_disk()
        update_fields = kwargs.get('update_fields')
        if moved and update_fields is not None:
            kwargs['update_fields'] = list(dict.fromkeys([*update_fields, 'content', 'sha256']))
        super().save(*args, **kwargs)


MARKER = b'\x00FGTIDA-BLOB:sha256:'


def is_reference(raw):
    return bool(raw) and bytes(raw[:len(MARKER)]) == MARKER


class DiskBinaryField(models.BinaryField):
    """A BinaryField whose bytes are kept in the disk file store.

    The database column holds a short reference (``MARKER`` + SHA-256). Code
    reading or assigning the attribute still sees plain bytes. Rows written
    before this field was introduced keep their bytes in the column and are
    returned unchanged until ``move_fgtida_files_to_disk`` rewrites them.
    Equality lookups keep working because identical bytes have the same
    reference.
    """

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        raw = bytes(value)
        if is_reference(raw):
            return read(raw[len(MARKER):].decode('ascii'))
        return value

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None:
            return value
        raw = bytes(value)
        if not raw or is_reference(raw):
            return raw
        return MARKER + put(raw).encode('ascii')
