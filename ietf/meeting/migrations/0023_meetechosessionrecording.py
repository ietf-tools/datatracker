# Copyright The IETF Trust 2026, All Rights Reserved

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import OuterRef, Subquery


def forward(apps, schema_editor):
    MeetechoSessionRecording = apps.get_model("meeting", "MeetechoSessionRecording")
    Session = apps.get_model("meeting", "Session")
    sessions_with_recording_names = Session.objects.exclude(meetecho_recording_name="")
    MeetechoSessionRecording.objects.bulk_create(
        [
            MeetechoSessionRecording(
                session=session, streaming_name=session.meetecho_recording_name
            )
            for session in sessions_with_recording_names
        ]
    )
    # update timestamps to match session last-update, it's the best guess we have
    MeetechoSessionRecording.objects.update(
        modified=Subquery(
            Session.objects.filter(pk=OuterRef("session_id")).values("modified")[:1]
        )
    )


def reverse(apps, schema_editor):
    MeetechoSessionRecording = apps.get_model("meeting", "MeetechoSessionRecording")
    Session = apps.get_model("meeting", "Session")
    if MeetechoSessionRecording.objects.exclude(audio_url="", video_url="").count() > 0:
        raise RuntimeError(
            "MeetechoSessionRecording(s) with audio or video URLs set exist, reverse "
            "migration will lose data. Remove these before migrating if you really "
            "mean to do this."
        )
    sessions = []
    for msr in MeetechoSessionRecording.objects.select_related("session"):
        msr.session.meetecho_recording_name = msr.streaming_name
        sessions.append(msr.session)
    Session.objects.bulk_update(sessions, ["meetecho_recording_name"])


class Migration(migrations.Migration):
    dependencies = (("meeting", "0022_alter_meeting_country"),)

    operations = (
        migrations.CreateModel(
            name="MeetechoSessionRecording",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "streaming_name",
                    models.CharField(
                        help_text="Name of the recording stream",
                        max_length=64,
                    ),
                ),
                (
                    "audio_url",
                    models.URLField(
                        blank=True, help_text="Audio recording URL, if any"
                    ),
                ),
                (
                    "video_url",
                    models.URLField(
                        blank=True, help_text="Video recording URL, if any"
                    ),
                ),
                (
                    "modified",
                    models.DateTimeField(auto_now=True),
                ),
                (
                    "session",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="meetecho_recording",
                        to="meeting.session",
                    ),
                ),
            ],
        ),
        migrations.RunPython(forward, reverse),
        migrations.RemoveField(model_name="session", name="meetecho_recording_name"),
    )
