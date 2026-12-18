# Copyright The IETF Trust 2026, All Rights Reserved

from django.db import migrations


def forward(apps, schema_editor):
    DocumentURL = apps.get_model("doc", "DocumentURL")
    DocUrlTagName = apps.get_model("name", "DocUrlTagName")
    DocumentURL.objects.filter(tag_id="auth48").delete()
    DocUrlTagName.objects.filter(slug="auth48").update(used=False)


def reverse(apps, schema_editor):
    # The deleted DocumentURLs are not restored
    DocUrlTagName = apps.get_model("name", "DocUrlTagName")
    DocUrlTagName.objects.filter(slug="auth48").update(used=True)


class Migration(migrations.Migration):
    dependencies = [
        ("doc", "0038_rpcactionholderopenentry"),
        ("name", "0022_proceedingsmaterialtypename_rfc_editor_report"),
    ]

    operations = [migrations.RunPython(forward, reverse)]
