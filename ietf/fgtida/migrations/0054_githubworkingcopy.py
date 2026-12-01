import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('fgtida', '0053_contribution_duplicate_of')]

    operations = [migrations.CreateModel(
        name='GitHubWorkingCopy',
        fields=[
            ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('data', models.BinaryField(editable=False)),
            ('filename', models.CharField(max_length=255)),
            ('title', models.CharField(max_length=255)),
            ('declared_version', models.CharField(blank=True, max_length=32)),
            ('commit_sha', models.CharField(blank=True, max_length=40)),
            ('checksum', models.CharField(max_length=64)),
            ('updated', models.DateTimeField(auto_now=True)),
            ('document', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='github_working_copy', to='doc.document')),
            ('source', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='working_copy', to='fgtida.githubsource')),
        ],
    )]
