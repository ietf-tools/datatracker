import io
import json
import tempfile
import zipfile
from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ietf.meeting.models import Meeting
from . import tests as native_tests
from .models import MeetingPhoto
from .photos import prepare, find_duplicate, store, hash_distance


def photo_bytes(colour=(20, 120, 200), size=(1200, 800), fmt='JPEG', exif_gps=False, pattern=0):
    from PIL import Image, ImageDraw
    image = Image.new('RGB', size, colour)
    draw = ImageDraw.Draw(image)
    for step in range(0, size[0], 80):
        draw.rectangle([step, (step * 3 + pattern * 97) % size[1], step + 40, size[1]], fill=((step + pattern * 50) % 255, 60, 90))
    buffer = io.BytesIO()
    kwargs = {}
    if exif_gps and fmt == 'JPEG':
        exif = Image.Exif()
        exif[0x010F] = 'Camera maker'
        exif.get_ifd(0x8825)[2] = (48.0, 51.0, 0.0)   # GPSLatitude
        exif.get_ifd(0x8769)[36867] = '2026:11:30 09:18:18'
        kwargs['exif'] = exif
    image.save(buffer, fmt, **kwargs)
    return buffer.getvalue()


class PhotoProcessingTests(SimpleTestCase):
    def test_renditions_are_reencoded_without_location_or_camera_metadata(self):
        from PIL import Image
        prepared = prepare(photo_bytes(size=(4000, 2667), exif_gps=True), 'DSC1.jpg')
        web = Image.open(io.BytesIO(prepared.web))
        self.assertEqual(max(web.size), 2048)
        self.assertFalse(web.getexif())
        self.assertNotIn(b'Camera maker', prepared.web)
        self.assertEqual(max(Image.open(io.BytesIO(prepared.thumbnail)).size), 640)
        self.assertEqual(prepared.taken_at.date().isoformat(), '2026-11-30')

    def test_non_images_and_disguised_files_are_rejected(self):
        for data, name in [(b'%PDF-1.7 not a photo', 'photo.jpg'), (b'MZ\x90\x00', 'setup.exe'), (b'', 'empty.jpg'),
                           (photo_bytes(fmt='GIF'), 'animated.gif')]:
            with self.subTest(name=name), self.assertRaises(ValidationError):
                prepare(data, name)

    def test_resaved_copy_has_a_near_identical_perceptual_hash(self):
        from PIL import Image
        original = photo_bytes()
        buffer = io.BytesIO()
        Image.open(io.BytesIO(original)).save(buffer, 'JPEG', quality=60)
        self.assertLessEqual(hash_distance(prepare(original).perceptual_hash, prepare(buffer.getvalue()).perceptual_hash), 6)
        self.assertGreater(hash_distance(prepare(photo_bytes(pattern=0)).perceptual_hash,
                                         prepare(photo_bytes(colour=(200, 40, 10), pattern=3)).perceptual_hash), 6)


@override_settings(FGTIDA_REQUIRE_ADMIN_MFA=False, FGTIDA_UPLOAD_SCAN_REQUIRED=False)
class PhotoLibraryTests(TestCase):
    def setUp(self):
        native_tests.NativeDatatrackerTests.setUp(self)
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        override = self.settings(MEDIA_ROOT=self.media.name)
        override.enable()
        self.addCleanup(override.disable)
        self.meeting = Meeting.objects.create(number='paris-photos', title='1st FG-TIDA meeting', type_id='tida',
            date=timezone.localdate() - timedelta(days=4), days=2, time_zone='Europe/Paris', city='Paris')

    def add(self, **kwargs):
        return store(self.meeting, prepare(photo_bytes(**kwargs), 'DSC.jpg'), original_name='DSC.jpg', section='Day 1')

    def test_library_album_and_cached_image_delivery(self):
        photo = self.add()
        library = self.client.get(reverse('fgtida:photo-library'))
        self.assertContains(library, '1st FG-TIDA meeting')
        self.assertContains(library, '1 photo')
        album = self.client.get(reverse('fgtida:photo-album', args=[self.meeting.number]))
        self.assertContains(album, 'data-fg-gallery')
        self.assertContains(album, 'Day 1')
        url = reverse('fgtida:photo-image', args=[self.meeting.number, photo.pk, photo.image_sha256[:20], 'thumb'])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/jpeg')
        self.assertIn('immutable', response['Cache-Control'])
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        download = self.client.get(reverse('fgtida:photo-image', args=[self.meeting.number, photo.pk, photo.image_sha256[:20], 'full']) + '?download=1')
        self.assertIn('attachment', download['Content-Disposition'])

    def test_unpublished_stale_or_foreign_photos_are_not_served(self):
        photo = self.add()
        stale = reverse('fgtida:photo-image', args=[self.meeting.number, photo.pk, '0' * 20, 'full'])
        self.assertEqual(self.client.get(stale).status_code, 404)
        bad_size = reverse('fgtida:photo-image', args=[self.meeting.number, photo.pk, photo.image_sha256[:20], 'original'])
        self.assertEqual(self.client.get(bad_size).status_code, 404)
        photo.published = False
        photo.save()
        live = reverse('fgtida:photo-image', args=[self.meeting.number, photo.pk, photo.image_sha256[:20], 'full'])
        self.assertEqual(self.client.get(live).status_code, 404)
        self.assertNotContains(self.client.get(reverse('fgtida:photo-library')), '1st FG-TIDA meeting')
        other = Meeting.objects.create(number='ietf-999', type_id='ietf', date=timezone.localdate(), days=1)
        self.assertEqual(self.client.get(reverse('fgtida:photo-album', args=[other.number])).status_code, 404)

    def test_exact_and_near_duplicates_are_detected(self):
        self.add()
        self.assertIsNotNone(find_duplicate(self.meeting, prepare(photo_bytes(), 'copy.jpg')))
        self.assertIsNone(find_duplicate(self.meeting, prepare(photo_bytes(colour=(200, 40, 10), pattern=3), 'other.jpg')))

    def test_import_command_plans_then_applies_and_skips_duplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'a.jpg').write_bytes(photo_bytes())
            Path(folder, 'a-2.jpg').write_bytes(photo_bytes())           # identical copy
            Path(folder, 'b.jpg').write_bytes(photo_bytes(colour=(200, 40, 10), pattern=3))
            Path(folder, 'notes.txt').write_text('ignored')
            Path(folder, 'manifest.json').write_text(json.dumps({'photos': [{'file': 'b.jpg', 'section': 'Dinner', 'caption': 'Group', 'cover': True}]}))
            out = StringIO()
            call_command('import_meeting_photos', folder, meeting=self.meeting.number, stdout=out)
            self.assertIn('Plan only', out.getvalue())
            self.assertFalse(MeetingPhoto.objects.exists())
            call_command('import_meeting_photos', folder, meeting=self.meeting.number, apply=True, stdout=StringIO())
            self.assertEqual(MeetingPhoto.objects.count(), 2)
            cover = MeetingPhoto.objects.get(is_cover=True)
            self.assertEqual((cover.section, cover.caption), ('Dinner', 'Group'))
            call_command('import_meeting_photos', folder, meeting=self.meeting.number, apply=True, stdout=StringIO())
            self.assertEqual(MeetingPhoto.objects.count(), 2)

    def test_import_reads_zip_members_without_extracting_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder, 'photos.zip')
            with zipfile.ZipFile(bundle, 'w') as archive:
                archive.writestr('album/../../evil.jpg', photo_bytes())
            call_command('import_meeting_photos', str(bundle), meeting=self.meeting.number, apply=True, stdout=StringIO())
            self.assertEqual(MeetingPhoto.objects.get().original_name, 'evil.jpg')
            self.assertFalse(Path(folder).parent.joinpath('evil.jpg').exists())

    def test_navigation_links_to_the_photo_library(self):
        response = self.client.get(reverse('fgtida:photo-library'))
        self.assertContains(response, reverse('fgtida:photo-library'))
        self.assertContains(self.client.get(reverse('fgtida:meeting', args=[self.meeting.number])),
                            reverse('fgtida:photo-album', args=[self.meeting.number]))
