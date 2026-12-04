from django.db import migrations, models


class Migration(migrations.Migration):
    """Administrator uploads are now antivirus-scanned; relabel the former exemption."""

    dependencies = [('fgtida', '0055_meetingphoto')]

    operations = [
        migrations.AlterField(
            model_name='filescan',
            name='status',
            field=models.CharField(choices=[('pending', 'Quarantined'), ('clean', 'Passed checks'), ('rejected', 'Malware rejected'),
                ('blocked', 'File limits or unsupported media'), ('error', 'Scanner unavailable'),
                ('admin', 'Former administrator exemption — antivirus rescan pending')], default='pending', max_length=12),
        ),
    ]
