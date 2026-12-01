"""Safe public source previews independent of immutable release archives."""
import hashlib
import io
from pathlib import Path
import re
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_safe
from . import core
from .models import GitHubWorkingCopy


def store(source, document, data, filename, title, version, metadata):
    from .files import extract_text
    extract_text(data, filename)  # Same structural, size and antivirus gate as archives.
    commit = metadata.get('github_commit', '')
    if not re.fullmatch('[0-9a-f]{40}', commit):
        commit = ''
    GitHubWorkingCopy.objects.update_or_create(document=document, defaults={
        'source': source, 'data': data, 'filename': Path(filename).name, 'title': title,
        'declared_version': version or '', 'commit_sha': commit,
        'checksum': hashlib.sha256(data).hexdigest(),
    })
    from ietf.doc.models import DocEvent
    DocEvent.objects.create(doc=document, by=core.actor_for(), type='changed_document', rev=document.rev,
        desc=f'Public GitHub working source updated from {source.repository.full_name}: {source.source_key}'
             + (f' at commit {commit}.' if commit else '.')
             + ' Archived versions and lifecycle state are unchanged.')


def current(document):
    item = getattr(document, 'tida_work_item', None)
    if item and item.sync_mode != 'automatic':
        return None
    copy = GitHubWorkingCopy.objects.filter(document=document, source__document=document,
        source__sync_mode='automatic', source__repository__enabled=True,
        source__repository__account__enabled=True).select_related('source__repository__account').first()
    from .github_versions import archive_version, numeric, working_pdf_version
    archived = archive_version(document)
    built = working_pdf_version(item)
    if (copy and numeric(copy.declared_version) is not None
            and (archived is None or numeric(copy.declared_version) > numeric(archived))
            and (built is None or numeric(copy.declared_version) >= numeric(built))):
        return copy
    return None


@require_safe
def download(request, name):
    document = get_object_or_404(core.documents(), name=name)
    copy = current(document)
    if copy is None:
        raise Http404
    from .file_safety import require_clean
    data = bytes(copy.data)
    require_clean(data, copy.filename)
    return FileResponse(io.BytesIO(data), as_attachment=True,
        filename=copy.filename, content_type='application/octet-stream',
        headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})


@require_safe
def image(request, name, path):
    document = get_object_or_404(core.documents(), name=name)
    copy = current(document)
    if copy is None or Path(copy.filename).suffix.lower() != '.zip':
        raise Http404
    from .file_safety import require_clean
    from .package_previews import image_response
    data = bytes(copy.data)
    require_clean(data, copy.filename)
    return image_response(data, path)
