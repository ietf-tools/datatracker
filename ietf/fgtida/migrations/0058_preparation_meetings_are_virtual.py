from django.db import migrations


def mark_virtual(apps, schema_editor):
    # The interregnum preparation meetings (July-November 2026) were all held
    # online (see the official minutes in FG-TIDA/meetings). Only empty
    # locations are filled; nothing entered by an administrator changes.
    Meeting = apps.get_model('meeting', 'Meeting')
    Meeting.objects.filter(type_id='tida', city='', number__regex=r'^tida-2026-[0-9-]+-preparation-meeting-[0-9]+$').update(city='Virtual')


class Migration(migrations.Migration):
    dependencies = [('fgtida', '0057_background_submissions_liaison_threads_disk_fields'), ('meeting', '__first__')]
    operations = [migrations.RunPython(mark_virtual, migrations.RunPython.noop)]
