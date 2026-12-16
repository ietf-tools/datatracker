# Copyright The IETF Trust 2026, All Rights Reserved

from django.db import migrations


def forward(apps, schema_editor):
    Meeting = apps.get_model("meeting", "Meeting")
    # time_zone values used by meetings and their preferred equivalents
    timezone_replacements = {
        "PST8PDT": "America/Los_Angeles",
        "US/Pacific": "America/Los_Angeles",
        "US/Eastern": "America/New_York",
        "US/Central": "America/Chicago",
        "America/Menominee": "America/Chicago",
        "Canada/Pacific": "America/Vancouver",
    }
    for old_tz, new_tz in timezone_replacements.items():
        Meeting.objects.filter(time_zone=old_tz).update(time_zone=new_tz)


class Migration(migrations.Migration):
    dependencies = (("meeting", "0024_alter_meeting_time_zone"),)

    operations = (migrations.RunPython(forward, migrations.RunPython.noop),)
