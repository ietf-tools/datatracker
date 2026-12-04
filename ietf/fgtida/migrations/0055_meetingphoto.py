import django.db.models.deletion
import ietf.fgtida.models
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('meeting', '__first__'),
        ('fgtida', '0054_githubworkingcopy'),
    ]

    operations = [
        migrations.CreateModel(
            name='MeetingPhoto',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image', models.ImageField(editable=False, height_field='height', upload_to=ietf.fgtida.models.meeting_photo_path, width_field='width')),
                ('thumbnail', models.ImageField(editable=False, upload_to=ietf.fgtida.models.meeting_photo_path)),
                ('width', models.PositiveIntegerField(default=0, editable=False)),
                ('height', models.PositiveIntegerField(default=0, editable=False)),
                ('original_name', models.CharField(blank=True, editable=False, max_length=255)),
                ('source_sha256', models.CharField(blank=True, db_index=True, editable=False, help_text='Checksum of the received original, used to avoid duplicate imports.', max_length=64)),
                ('image_sha256', models.CharField(editable=False, max_length=64)),
                ('perceptual_hash', models.CharField(blank=True, editable=False, help_text='Difference hash used to detect near-identical copies of the same photo.', max_length=64)),
                ('section', models.CharField(blank=True, help_text='Optional album section, for example “Day 1” or “Networking dinner”.', max_length=120)),
                ('caption', models.CharField(blank=True, max_length=300)),
                ('alt_text', models.CharField(blank=True, help_text='Short description for screen readers. Defaults to the caption.', max_length=300)),
                ('credit', models.CharField(blank=True, max_length=200)),
                ('taken_at', models.DateTimeField(blank=True, null=True)),
                ('order', models.PositiveIntegerField(default=0)),
                ('is_cover', models.BooleanField(default=False, help_text='Use as the album cover on the photo library page.')),
                ('published', models.BooleanField(default=True, help_text='Unpublish to hide a photo, for example on request of a person shown.')),
                ('created', models.DateTimeField(auto_now_add=True)),
                ('meeting', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='tida_photos', to='meeting.meeting')),
            ],
            options={'ordering': ['order', 'taken_at', 'pk']},
        ),
        migrations.AddIndex(
            model_name='meetingphoto',
            index=models.Index(fields=['meeting', 'published', 'order'], name='fgtida_photo_album_idx'),
        ),
        migrations.AddConstraint(
            model_name='meetingphoto',
            constraint=models.UniqueConstraint(fields=['meeting', 'image_sha256'], name='fgtida_photo_unique_image'),
        ),
    ]
