"""Numeric source comparisons, recorded by sync and never fetched by a page view."""
from django.core.exceptions import ValidationError
from django.utils import timezone
from .versioning import number

CHECK_KEY = 'github_version_check'


def numeric(value):
    try:
        return number(value)
    except ValidationError:
        return None


def archive_version(document):
    values = [row.version for row in document.tida_versions.all()]
    return max((value for value in values if numeric(value) is not None), key=numeric, default=None)


def validate_archive_label(document):
    """Never mistake a legacy 0.0 label for proof that its source is older.

    Used only by background imports, not page views. Read bounded, already
    extracted inert text; do not convert files or execute source directives.
    """
    if not document or not document.uploaded_filename:
        return
    rows = sorted(document.tida_versions.all(), key=lambda row: int(row.revision))
    values = [numeric(row.version) for row in rows]
    if any(value is None for value in values) or any(previous >= current for previous, current in zip(values, values[1:])):
        raise ValidationError('The Datatracker archive labels do not increase in decimal order. Current content was kept. '
            'Review version_order_review in audit_fgtida_github_sync and Document versions before synchronizing this document.')
    from .source_versions import declared_version
    stated = declared_version(document.text(size=65536) or '')
    labelled = archive_version(document)
    if numeric(stated) is not None and (numeric(labelled) is None or numeric(stated) > numeric(labelled)):
        raise ValidationError('The Datatracker archive declares version '+stated+' but its label is '
            +(labelled or 'missing')+'. Current content was kept. Review Document versions or run '
            'reconcile_fgtida_versions before synchronizing this document.')


def local_version(document):
    """Include a newer accepted working source, but never a stale legacy preview."""
    version = archive_version(document)
    item = getattr(document, 'tida_work_item', None)
    if item and item.sync_mode != 'automatic':
        return version
    built_version = working_pdf_version(item)
    if numeric(built_version) is not None and (version is None or numeric(built_version) > numeric(version)):
        version = built_version
    copy = getattr(document, 'github_working_copy', None)
    if (copy and copy.source.document_id == document.pk and copy.source.sync_mode == 'automatic' and copy.source.repository.enabled
            and copy.source.repository.account.enabled and numeric(copy.declared_version) is not None
            and (version is None or numeric(copy.declared_version) > numeric(version))):
        return copy.declared_version
    return version


def working_pdf_version(item):
    if not item or item.sync_mode != 'automatic' or not item.repository_id or not item.repository.enabled or not item.repository.account.enabled:
        return None
    declared = item.working_manifest.get('tracker_declared_version')
    return declared if numeric(declared) is not None and item.working_checksum and item.working_sha else None


def working_pdf_visible(item):
    declared = working_pdf_version(item)
    if declared is None:
        return False
    archived = archive_version(item.document)
    return (archived is None or numeric(declared) > numeric(archived)) and declared == local_version(item.document)


def compare(local, remote):
    if numeric(remote) is None or numeric(local) is None:
        return 'review'
    return 'tracker_ahead' if numeric(local) > numeric(remote) else 'github_ahead' if numeric(remote) > numeric(local) else 'equal'


def observation(repository, key, url, version, digest, metadata, verified):
    return {'version': version, 'checksum': digest, 'checked_at': timezone.now().isoformat(),
        'verified_public': bool(verified and repository.github_id), 'repository_id': repository.pk,
        'github_id': repository.github_id, 'repository_name': repository.full_name, 'source_key': key, 'source_url': url,
        'branch': repository.branch, 'tree_fingerprint': metadata.get('tree_fingerprint'),
        'commit': metadata.get('github_commit', '')}


def valid_check(source):
    check = source.source_metadata.get(CHECK_KEY, {})
    repo = source.repository
    if (not isinstance(check, dict) or not check.get('verified_public') or not repo.enabled
            or not repo.account.enabled or source.sync_mode == 'excluded'
            or check.get('repository_id') != repo.pk or check.get('github_id') != repo.github_id
            or check.get('repository_name', '').casefold() != repo.full_name.casefold()
            or check.get('source_key') != source.source_key or check.get('source_url') != source.source_url
            or check.get('branch') != repo.branch):
        return None
    return check


def status(source, document=None):
    check = valid_check(source)
    if not check or not source.document_id:
        return None
    local = local_version(document or source.document)
    return {'state': compare(local, check.get('version')), 'tracker_version': local,
        'github_version': check.get('version'), 'checked_at': check['checked_at'],
        'source_url': source.source_url, 'repository': source.repository.full_name,
        'manual': source.sync_mode == 'manual' or bool(getattr(document or source.document, 'tida_work_item', None)
            and (document or source.document).tida_work_item.sync_mode != 'automatic')}
