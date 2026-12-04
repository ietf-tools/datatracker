"""Meeting photo library: safe image ingestion, album pages and cached delivery.

Received photos are never published as uploaded. Each one is decoded with
Pillow, rotated upright, stripped of all metadata (camera, serial number, GPS)
and re-encoded as two JPEG renditions: a large web image and a grid thumbnail.
Re-encoding also removes any non-image payload appended to a file.
"""
from dataclasses import dataclass
from datetime import datetime
import hashlib
import io
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Q, Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_safe

from . import core
from .page_cache import public_page
from .models import MeetingPhoto

MAX_UPLOAD_BYTES = 40 * 1024 * 1024
MAX_PIXELS = 80_000_000          # A 61 MP full-frame camera image is well inside this.
WEB_EDGE = 2048
THUMB_EDGE = 640
ACCEPTED_FORMATS = {'JPEG', 'PNG', 'WEBP'}
NEAR_DUPLICATE_BITS = 6          # of 256; catches re-saved/re-exported copies.


@dataclass
class PreparedPhoto:
    web: bytes
    thumbnail: bytes
    width: int
    height: int
    taken_at: datetime | None
    perceptual_hash: str
    source_sha256: str
    image_sha256: str


def difference_hash(image):
    from PIL import Image
    grey = image.convert('L').resize((17, 16), Image.Resampling.LANCZOS)
    pixels = grey.load()
    bits = ''.join('1' if pixels[x, y] > pixels[x + 1, y] else '0' for y in range(16) for x in range(16))
    return f'{int(bits, 2):064x}'


def hash_distance(first, second):
    if not first or not second:
        return 256
    return bin(int(first, 16) ^ int(second, 16)).count('1')


def _taken_at(image):
    try:
        value = image.getexif().get_ifd(0x8769).get(36867)  # DateTimeOriginal
        if value:
            parsed = datetime.strptime(str(value).strip('\x00 '), '%Y:%m:%d %H:%M:%S')
            return parsed
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def prepare(data, filename=''):
    """Validate and re-encode one received image. Raises ValidationError."""
    from .processing import heavy_slot
    # Decoding a 24-megapixel photo is CPU-heavy; share the processing slot
    # with document parsers so page views keep priority.
    with heavy_slot():
        return _prepare(data, filename)


def _prepare(data, filename):
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValidationError('Photos must be between 1 byte and 40 MB.')
    if Path(filename).suffix.lower() not in {'', '.jpg', '.jpeg', '.png', '.webp'}:
        raise ValidationError('Upload JPEG, PNG or WebP photos.')
    previous_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ACCEPTED_FORMATS:
                raise ValidationError('Upload JPEG, PNG or WebP photos.')
            if probe.width * probe.height > MAX_PIXELS:
                raise ValidationError('This photo has too many pixels to process safely.')
            probe.verify()
        with Image.open(io.BytesIO(data)) as source:
            taken_at = _taken_at(source)
            source.load()
            upright = ImageOps.exif_transpose(source).convert('RGB')
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as error:
        raise ValidationError('This file is not a readable photo.') from error
    finally:
        Image.MAX_IMAGE_PIXELS = previous_limit
    perceptual = difference_hash(upright)

    def encode(edge, quality):
        copy = upright.copy()
        copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        # No exif/icc arguments: the rendition carries no source metadata.
        copy.save(buffer, 'JPEG', quality=quality, optimize=True, progressive=True)
        return buffer.getvalue(), copy.size

    web, (width, height) = encode(WEB_EDGE, 82)
    thumbnail, _ = encode(THUMB_EDGE, 78)
    if taken_at is not None:
        taken_at = timezone.make_aware(taken_at, timezone.get_current_timezone()) if timezone.is_naive(taken_at) else taken_at
    return PreparedPhoto(web=web, thumbnail=thumbnail, width=width, height=height, taken_at=taken_at,
        perceptual_hash=perceptual, source_sha256=hashlib.sha256(data).hexdigest(),
        image_sha256=hashlib.sha256(web).hexdigest())


def find_duplicate(meeting, prepared):
    """Return an existing photo that is the same picture, or None."""
    existing = MeetingPhoto.objects.filter(meeting=meeting)
    exact = existing.filter(Q(source_sha256=prepared.source_sha256) | Q(image_sha256=prepared.image_sha256)).first()
    if exact:
        return exact
    for photo in existing.exclude(perceptual_hash='').only('pk', 'perceptual_hash', 'original_name', 'caption'):
        if hash_distance(photo.perceptual_hash, prepared.perceptual_hash) <= NEAR_DUPLICATE_BITS:
            return photo
    return None


@transaction.atomic
def store(meeting, prepared, *, original_name='', section='', caption='', alt_text='', credit='', order=None, is_cover=False):
    if meeting.type_id != 'tida':
        raise ValidationError('Select an FG-TIDA meeting.')
    if order is None:
        order = (MeetingPhoto.objects.filter(meeting=meeting).order_by('-order').values_list('order', flat=True).first() or 0) + 10
    photo = MeetingPhoto(meeting=meeting, original_name=Path(original_name).name[:255], source_sha256=prepared.source_sha256,
        image_sha256=prepared.image_sha256, perceptual_hash=prepared.perceptual_hash, section=section[:120],
        caption=caption[:300], alt_text=alt_text[:300], credit=credit[:200], taken_at=prepared.taken_at,
        order=order, is_cover=is_cover)
    stem = prepared.image_sha256[:20]
    photo.image.save(f'{stem}.jpg', ContentFile(prepared.web), save=False)
    photo.thumbnail.save(f'{stem}-thumb.jpg', ContentFile(prepared.thumbnail), save=False)
    photo.width, photo.height = prepared.width, prepared.height
    if is_cover:
        MeetingPhoto.objects.filter(meeting=meeting, is_cover=True).update(is_cover=False)
    photo.save()
    return photo


def published():
    return MeetingPhoto.objects.filter(published=True, meeting__in=core.meetings())


@require_safe
@public_page
def index(request):
    """Photo library: one album card per FG-TIDA meeting with published photos."""
    cover = Prefetch('tida_photos', queryset=MeetingPhoto.objects.filter(published=True).order_by('-is_cover', 'order', 'pk')
                     .only('pk', 'meeting_id', 'thumbnail', 'image_sha256', 'caption', 'alt_text', 'width', 'height'), to_attr='album_photos')
    albums = (core.meetings().annotate(photo_count=Count('tida_photos', filter=Q(tida_photos__published=True)))
              .filter(photo_count__gt=0).order_by('-date', '-pk').prefetch_related(cover))
    albums = list(albums)
    for album in albums:
        album.cover = album.album_photos[0] if album.album_photos else None
        album.previews = album.album_photos[1:4]
    return render(request, 'fgtida/photo_library.html', {'albums': albums})


@require_safe
@public_page
def album(request, num):
    meeting = get_object_or_404(core.meetings(), number=num)
    photos = list(published().filter(meeting=meeting).only(
        'pk', 'meeting_id', 'width', 'height', 'image_sha256', 'section', 'caption', 'alt_text', 'credit', 'taken_at', 'original_name'))
    sections = []
    for photo in photos:
        label = photo.section or (date_format(timezone.localtime(photo.taken_at), 'l j F Y') if photo.taken_at else 'Photos')
        if not sections or sections[-1][0] != label:
            sections.append((label, []))
        sections[-1][1].append(photo)
    credits = sorted({photo.credit for photo in photos if photo.credit})
    return render(request, 'fgtida/photo_album.html', {'meeting': meeting, 'section': 'photos', 'sections': sections,
        'photo_count': len(photos), 'credits': credits})


@require_safe
def image(request, num, pk, size, digest):
    if size not in {'thumb', 'full'}:
        raise Http404
    photo = get_object_or_404(published().select_related('meeting'), pk=pk, meeting__number=num)
    # The digest in the URL makes every rendition URL immutable. A stale or
    # guessed URL is not served, so replaced or unpublished photos disappear.
    if digest != photo.image_sha256[:20]:
        raise Http404
    field = photo.thumbnail if size == 'thumb' else photo.image
    if not field or not field.storage.exists(field.name):
        raise Http404
    download = request.GET.get('download') == '1' and size == 'full'
    stem = Path(photo.original_name).stem or f'photo-{photo.pk}'
    response = FileResponse(field.open('rb'), content_type='image/jpeg', as_attachment=download,
        filename=f'FG-TIDA-{photo.meeting.number}-{stem}.jpg' if download else None)
    response['Cache-Control'] = 'public, max-age=31536000, immutable'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cross-Origin-Resource-Policy'] = 'same-origin'
    return response
