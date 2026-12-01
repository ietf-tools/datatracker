"""Explicit document discovery: no source code, HOWTOs or changelogs in the catalog."""
import fnmatch
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlsplit, unquote
import requests
from datetime import date
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify
from ietf.doc.models import Document, State
from ietf.name.models import DocTagName
from . import core
from .github_client import GitHubClient, GitHubRateLimit
from .github_attribution import document_attribution, rst_table_attribution, structured_attribution
from .models import GitHubSource, WorkItem, GitHubWorkingCopy

SUFFIXES = {'.md','.rst','.pdf','.pptx','.docx','.txt','.xml'}
SUPPORT = {'readme.md','changelog.md','howto.md','contributing.md','wg-onboarding.md','minutes-template.md','charter-template.md','license'}


def source_identity(value):
    """Exact public source identity; encoding and owner case do not create copies."""
    parsed = urlsplit(value or '')
    parts = unquote(parsed.path).strip('/').split('/')
    if parsed.scheme != 'https' or parsed.netloc.lower() != 'github.com' or len(parts) < 2:
        return None
    return (parts[0].casefold(), parts[1].casefold(), *parts[2:])


def existing_document(urls):
    identities = {source_identity(url) for url in urls} - {None}
    # URL matching only, never author/title similarity. Include percent-encoded
    # spaces in legacy meeting material links while preserving case in paths.
    matches = [doc for doc in core.documents(include_uncatalogued=True).filter(
        Q(external_url__icontains='github.com/') | Q(external_url__in=urls)).only('pk', 'external_url')
        if doc.external_url in urls or source_identity(doc.external_url) in identities]
    if len(matches) > 1:
        raise ValidationError('Multiple tracker documents reference this exact GitHub source. Review their source mappings before importing; no additional duplicate was created.')
    return matches[0] if matches else None


def eligible(path, patterns):
    name = PurePosixPath(path)
    return (name.suffix.lower() in SUFFIXES and name.name.lower() not in SUPPORT
        and not any(part.startswith('.') for part in name.parts)
        and any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns))


def title_for(data, path):
    if PurePosixPath(path).suffix.lower() in {'.md','.rst','.txt'}:
        lines = data.decode('utf-8-sig').splitlines()
        for index, line in enumerate(lines[:70]):
            if line.startswith('# '):
                return line[2:].strip()[:255]
            if index+1 < len(lines) and line.strip() and re.fullmatch(r'[=\-~*]{3,}', lines[index+1].strip()):
                return line.strip()[:255]
    return PurePosixPath(path).stem.replace('_',' ')[:255]


def existing_issue(repository, key, source_url):
    """Include removed/manual mappings and pre-transfer, unlinked records."""
    from django.db.models import Q
    from .classification import USE_CASES_URL, LEGACY_USE_CASES_URL
    urls = [source_url, source_url.rstrip('/') + '/']
    if source_url.lower().startswith(USE_CASES_URL + '/issues/'):
        legacy = LEGACY_USE_CASES_URL + source_url[len(USE_CASES_URL):]
        urls += [legacy, legacy + '/']
    mappings = Q(repository=repository, source_key=key)
    documents = Q()
    for url in urls:
        mappings |= Q(source_url__iexact=url)
        documents |= Q(external_url__iexact=url)
    if repository.full_name.lower() == 'fg-tida-wg0/use-cases':
        mappings |= Q(repository__name='use-cases', repository__account__organization__iexact='FG-TIDA', source_key=key)
    return GitHubSource.objects.filter(mappings).exists() or Document.objects.filter(documents).exists()


def meeting_session_for_source(repository, key, document, *, create=True):
    """Resolve existing meeting identity before its archive path is calculated.

    Runs within store_source's transaction, after manual/version guards. Never
    create meetings or move a meeting-bound document between different meetings.
    """
    if repository.full_name.casefold() != 'fg-tida/meetings' or not key.startswith('file:'):
        return None
    folder = PurePosixPath(key.removeprefix('file:')).parts[0]
    candidates = {'tida-'+folder}
    match = re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})(-.+)', folder)
    if match:
        try:
            candidates.add('tida-'+date(*map(int, match.groups()[:3])).isoformat()+match[4])
        except ValueError:
            raise ValidationError('The meeting folder has an invalid date. Review the source path.') from None
    meetings = core.meetings().filter(number__in=candidates)
    if meetings.count() > 1:
        raise ValidationError('Multiple meetings match this source folder. Review the existing meeting identifiers; no material was moved.')
    meeting = meetings.first()
    if meeting is None:
        if document.type_id in {'agenda', 'minutes', 'narrativeminutes', 'bluesheets', 'procmaterials', 'chatlog', 'polls'}:
            raise ValidationError('No existing FG-TIDA meeting matches this agenda/minutes folder. Review the meeting identifier and source path before importing.')
        return None
    if document.pk and document.meeting_related():
        existing = document.get_related_meeting()
        if existing and existing.pk != meeting.pk:
            raise ValidationError('This document already belongs to a different meeting. Preserve its archive and review the source mapping.')
    session = document.session_set.filter(meeting=meeting).first() if document.pk else None
    if session is None:
        session = meeting.session_set.filter(group=repository.group).first()
    if session is None and create:
        from ietf.meeting.models import Session
        session = Session.objects.create(meeting=meeting, group=repository.group,
            name='Meeting materials', type_id='session', purpose_id='regular')
    return session


@transaction.atomic
def link_existing_meeting_material(source, repository):
    """Repair reusable material links left by a partial earlier import.

    Meeting-bound files must already have a meeting: attaching them now would
    change their physical archive path without moving their historic files.
    """
    if repository.full_name.casefold() != 'fg-tida/meetings' or not source or not source.document_id or source.sync_mode != 'automatic':
        return
    document = Document.objects.select_for_update().get(pk=source.document_id)
    source = GitHubSource.objects.select_for_update().get(pk=source.pk)
    if source.document_id != document.pk or source.repository_id != repository.pk or source.sync_mode != 'automatic':
        return
    if WorkItem.objects.filter(document=document).exclude(sync_mode='automatic').exists():
        return
    if document.meeting_related() and document.get_related_meeting() is None:
        return  # Needs a reviewed archive relocation, not a silent relink.
    session = meeting_session_for_source(repository, source.source_key, document)
    if session:
        from ietf.meeting.models import SessionPresentation
        SessionPresentation.objects.get_or_create(session=session, document=document)


@transaction.atomic
def store_source(repository, key, data, filename, title, source_url, sha, category=None, kind=None, dry_run=False, source_metadata=None, new_only=False, template_issue=False, client=None, verified_public=False):
    if new_only and existing_issue(repository, key, source_url):
        return 'existing; skipped'
    source = GitHubSource.objects.filter(repository=repository, source_key=key).first()
    digest = hashlib.sha256(data).hexdigest()
    if source and (source.sync_mode == 'excluded' or (not source.document_id and source.sha)):
        return 'manual/excluded'
    if source and source.document_id and source.document.uploaded_filename and not Path(source.document.get_file_name()).is_file():
        raise ValidationError('An existing archive is missing on disk. Restore its file backup before resuming synchronization; no archived version was replaced.')
    from .classification import resolve, refresh, USE_CASES_URL, LEGACY_USE_CASES_URL
    assigned_group, selected_category, observed = resolve(repository, key, source_url,
        source_metadata if source_metadata is not None else (source.source_metadata if source else {}))
    if source and source.source_metadata.get('issue_template'):
        observed = {**observed, 'issue_template': True}
        if source.source_metadata.get('template_adaptation'):
            observed['template_adaptation'] = source.source_metadata['template_adaptation']
    urls=[source_url]
    if key.startswith('issue:') and source_url.lower().startswith(USE_CASES_URL + '/issues/'):
        urls.append(LEGACY_USE_CASES_URL + source_url[len(USE_CASES_URL):])
    if key=='file:src/doc/index.rst' and (repository.mode=='workitem' or repository.document_type in {'tida-template','charter'}):
        urls.extend([repository.url,repository.url+'/',f'https://{repository.account.organization.lower()}.github.io/{repository.name}/'])
    linked_item = WorkItem.objects.filter(repository=repository).select_related('document').first() if repository.mode == 'workitem' else None
    if linked_item and not linked_item.document_id:
        return 'manual/excluded'
    linked_doc = linked_item.document if linked_item and key == 'file:src/doc/index.rst' else None
    doc = source.document if source else linked_doc or existing_document(urls)
    if new_only and doc:
        return 'existing; skipped'
    from .source_versions import declared_version
    from .github_versions import CHECK_KEY, local_version, compare, observation, validate_archive_label
    validate_archive_label(doc)
    if PurePosixPath(filename).suffix.lower() in {'.md', '.rst', '.txt'}:
        stated_version = declared_version(data.decode('utf-8-sig'))
    else:
        from .files import extract_text
        stated_version = declared_version(extract_text(data, filename))
    decision = compare(local_version(doc), stated_version) if doc and doc.uploaded_filename else None
    if dry_run:
        if (source and source.sync_mode != 'automatic') or (doc and WorkItem.objects.filter(document=doc).exclude(sync_mode='automatic').exists()):
            return 'manual override preserved; version check only'
        if decision and decision != 'github_ahead':
            return {'tracker_ahead': 'Datatracker ahead; keep', 'equal': 'equal version; keep',
                    'review': 'GitHub version not declared or local version unavailable; review'}[decision]
        meeting_session_for_source(repository, key, doc or Document(type_id=kind or repository.document_type), create=False)
        return 'update' if doc else 'create'
    if doc:
        doc = Document.objects.select_for_update().get(pk=doc.pk)
    if not source:
        source,created = GitHubSource.objects.get_or_create(repository=repository, source_key=key, defaults={'document':doc})
        if new_only and not created:
            return 'existing; skipped'
        if created and doc and not linked_doc and doc.docevent_set.filter(by__user__isnull=False).exists():
            source.sync_mode='manual'
            source.source_url=source_url
            source.sha=sha
            source.save()
    source=GitHubSource.objects.select_for_update().get(pk=source.pk)
    if source.sync_mode=='excluded':
        return 'manual/excluded'
    if source.document_id and not doc:
        doc=Document.objects.select_for_update().get(pk=source.document_id)
    validate_archive_label(doc)
    # This observation is generated by the verified reader, never taken from
    # repository-provided metadata. Manual sources may be compared, not imported.
    check = observation(repository, key, source_url, stated_version, digest, observed, verified_public)
    observed[CHECK_KEY] = check
    manual = source.sync_mode != 'automatic' or (doc and WorkItem.objects.filter(document=doc).exclude(sync_mode='automatic').exists())
    decision = compare(local_version(doc), stated_version) if doc and doc.uploaded_filename else None
    if manual or (decision and decision != 'github_ahead'):
        if not manual:
            link_existing_meeting_material(source, repository)
        if not manual and source.checksum == digest:
            # Identical bytes can repair an evidenced mapping without replacing
            # content. Changed equal/older sources must not replace metadata.
            refresh(source, assigned_group, selected_category, observed, source_url)
        else:
            observed = {**source.source_metadata, CHECK_KEY: check}
        source.source_metadata, source.source_url = observed, source_url
        source.last_sync = timezone.now()
        source.save(update_fields=['source_metadata', 'source_url', 'last_sync'])
        if manual:
            return 'manual/excluded'  # Version observation only; override unchanged.
        return {'tracker_ahead': 'Datatracker ahead; kept', 'equal': 'equal version; kept',
                'review': 'version requires review; kept'}[decision]
    publication, publication_name, archive_metadata = data, filename, None
    if key.startswith('issue:') and (template_issue or source.source_metadata.get('issue_template')):
        from .issue_packages import prepare_issue
        publication, archive_metadata = prepare_issue(data, title=title, credits=source_metadata or {}, client=client)
        publication_name = 'issue-source.zip'
        # Abstract is already part of the prepared reading content; do not
        # repeat the first 2,000 characters of raw Markdown above that preview.
        observed = {**observed, 'issue_template': True}
        observed['template_adaptation'] = archive_metadata['template_adaptation']
        from .github_attribution import CREDIT_FIELDS
        observed.update({field: archive_metadata[field] for field in CREDIT_FIELDS})
    if doc and doc.uploaded_filename and repository.mode == 'workitem':
        from .github_working import store
        store(source, doc, publication, publication_name, title, stated_version, observed)
        refresh(source, assigned_group, selected_category, observed, source_url)
        # Only a strictly newer declared branch version can become the preview.
        # Versioned work items are finalized only by the authenticated release flow.
        source.document = doc
        source.source_metadata, source.source_url = observed, source_url
        source.sha,source.checksum,source.last_sync=sha,digest,timezone.now()
        source.save(update_fields=['document','source_metadata','source_url','sha','checksum','last_sync'])
        return 'working source updated; archive unchanged'
    if not doc:
        name = 'fg-tida-'+slugify(repository.full_name+'-'+key)[:175]+'-'+hashlib.sha256((repository.full_name+':'+key).encode()).hexdigest()[:10]
        doc = Document(name=name, group=assigned_group, type_id=kind or repository.document_type)
    doc.title = {'fg-tida/spec-template': 'New Work Item Template (NWI)',
        'fg-tida/wg-charter-template': 'Charter Template'}.get(repository.full_name.lower(), title)
    doc.group=assigned_group
    doc.abstract = data.decode('utf-8-sig')[:2000] if PurePosixPath(filename).suffix.lower() in {'.md','.txt'} else ''
    doc.external_url = source_url
    initial = 'draft' if repository.mode == 'workitem' or doc.type_id=='charter' else 'submitted'
    state = None if doc.pk and doc.states.exists() else State.objects.filter(type_id=doc.type_id, slug=initial if doc.type_id in {'tida','charter'} else 'active').first()
    if archive_metadata:
        doc.abstract = ''
    session = meeting_session_for_source(repository, key, doc)
    core.save_document(doc, core.actor_for(), f'Synchronized {repository.full_name}: {key} ({sha}).',
        data=publication, filename=publication_name, state=state, session=session,
        version=stated_version or '0.0', source_metadata={**observed, **(archive_metadata or {})})
    GitHubWorkingCopy.objects.filter(document=doc).delete()
    doc.tags.remove(*doc.tags.filter(slug__in=['tida-'+slug for slug, _ in core.categories()]))
    if selected_category in dict(core.categories()):
        doc.tags.add('tida-'+selected_category)
    from .document_types import assign_source_type
    assign_source_type(doc, selected_category)
    # Update the native snapshot after source type assignment.
    from ietf.doc.utils import save_document_in_history
    save_document_in_history(doc)
    source.document, source.sha, source.checksum = doc, sha, digest
    source.source_url, source.last_sync = source_url, timezone.now()
    source.source_metadata = observed
    source.save()
    if repository.mode == 'workitem':
        WorkItem.objects.get_or_create(document=doc, defaults={'repository':repository, 'short_name':slugify(title)[:48] or repository.name[:48]})
    if repository.document_type=='charter' and assigned_group.pk == repository.group_id and assigned_group.acronym != 'tida' and not repository.group.charter_id:
        repository.group.charter=doc
        repository.group.save(update_fields=['charter'])
    return 'updated' if doc.rev != '00' else 'created'


def sync_repository(repository, dry_run=False, client=None, metadata=None, *, new_only=False, template_issues=False):
    # Webhook jobs and scheduled polls share the same lock. Do not let an older
    # branch read overwrite a newer working copy or race repository discovery.
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(746433, %s)', [repository.pk])
        acquired = cursor.fetchone()[0]
    if not acquired:
        return ['another sync is running; skipped']
    try:
        return _sync_repository(repository, dry_run, client, metadata,
            new_only=new_only, template_issues=template_issues)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_unlock(746433, %s)', [repository.pk])


def _sync_repository(repository, dry_run=False, client=None, metadata=None, *, new_only=False, template_issues=False):
    client = client or GitHubClient(repository.account, public_read=True)
    results = []
    failures = []
    def checked_store(*args, **kwargs):
        try:
            return store_source(*args, **kwargs, verified_public=True)
        except GitHubRateLimit:
            raise
        except ValidationError:
            failures.append(args[1])
            return 'source validation failed; previous content preserved'
    def require_complete():
        if failures:
            # Source keys are public paths/issue numbers, never document bodies.
            raise ValidationError(f'{len(failures)} source(s) failed validation: '+', '.join(failures[:5])+'. Review file scans, archive version labels and source version configuration. Other valid sources were processed.')
    if not repository.enabled or not repository.account.enabled:
        return ['disabled']
    # Enforce the public-source boundary for webhook jobs as well as CLI imports.
    metadata=metadata if metadata is not None else client.request('GET','/repos/'+repository.full_name)
    if not metadata or metadata.get('private') or metadata.get('visibility','public')!='public':
        raise ValidationError('Only public repositories may feed the public tracker catalog.')
    if repository.github_id and metadata.get('id')!=repository.github_id:
        raise ValidationError('Repository identity changed; administrator review is required.')
    canonical = metadata.get('full_name', repository.full_name)
    if canonical.casefold() != repository.full_name.casefold():
        from .models import GitHubAccount, GitHubRepository
        from .github_client import repository_name
        owner, name = repository_name('https://github.com/'+canonical).split('/')
        account = GitHubAccount.objects.filter(organization__iexact=owner, enabled=True).first()
        if not repository.github_id or not account or GitHubRepository.objects.filter(account=account, name__iexact=name).exclude(pk=repository.pk).exists():
            raise ValidationError('Repository moved outside a configured organization or conflicts with another mapping. Administrator review is required.')
        if dry_run:
            return ['repository renamed; apply to retain the existing mapping and document identities']
        repository.account, repository.name = account, name
        repository.save(update_fields=['account', 'name'])
    if not dry_run and not repository.github_id:
        repository.github_id=metadata['id']
        repository.save(update_fields=['github_id'])
    if repository.mode == 'issues':
        ordering = '&sort=created&direction=asc' if repository.full_name.lower() == 'fg-tida-wg0/use-cases' else ''
        for issue in client.pages(f'/repos/{repository.full_name}/issues?state=all' + ordering):
            if 'pull_request' in issue:
                continue
            key = 'issue:' + str(issue['number'])
            if new_only and existing_issue(repository, key, issue['html_url']):
                results.append(f'issue #{issue["number"]}: existing; skipped')
                continue
            issue_body = issue.get('body') or ''
            body = ('# '+issue['title']+'\n\n'+issue_body+'\n').encode()
            attribution = document_attribution(issue_body)
            outcome = checked_store(repository, key, body, f'issue-{issue["number"]}.md',
                issue['title'][:255], issue['html_url'], issue['updated_at'], dry_run=dry_run,
                new_only=new_only, template_issue=template_issues, client=client,
                source_metadata={'labels':[label['name'] for label in issue.get('labels',[])], 'state':issue.get('state',''),
                    'created_at':issue.get('created_at',''), 'updated_at':issue['updated_at'], **attribution})
            results.append(f'issue #{issue["number"]}: {outcome}' if new_only else outcome)
            if new_only:
                # One new catalogue entry per issue. Do not add attachment-only
                # documents or revisit existing issues during this targeted import.
                continue
            # Only explicitly linked GitHub-hosted document attachments are catalogued.
            for url in sorted(set(re.findall(r'https://github\.com/(?:user-attachments/files|[^\s/]+/[^\s/]+/files)/[^\s)<>\"\\]+',issue.get('body') or ''))):
                path=urlsplit(url).path
                filename=PurePosixPath(unquote(path)).name
                if PurePosixPath(filename).suffix.lower() not in SUFFIXES:
                    continue
                try:
                    data=client.attachment(url)
                except (ValidationError, requests.RequestException):
                    results.append('unavailable issue attachment skipped')
                    continue
                key='attachment:'+hashlib.sha256(url.encode()).hexdigest()
                results.append(checked_store(repository,key,data,filename,issue['title'][:200]+' — '+filename[:50],
                    url,issue['updated_at'],dry_run=dry_run,source_metadata={'labels':[label['name'] for label in issue.get('labels',[])],
                        'state':issue.get('state',''), 'parent_issue':issue['html_url'], **attribution}))
                if not dry_run:
                    from ietf.doc.models import RelatedDocument
                    from ietf.name.models import DocRelationshipName
                    parent=GitHubSource.objects.filter(repository=repository,source_key='issue:'+str(issue['number']),document__isnull=False).first()
                    attachment=GitHubSource.objects.filter(repository=repository,source_key=key,document__isnull=False).first()
                    if parent and attachment:
                        relation,_=DocRelationshipName.objects.get_or_create(slug='tida-material',defaults={'name':'Supporting material'})
                        RelatedDocument.objects.get_or_create(source=parent.document,target=attachment.document,relationship=relation)
        require_complete()
        if not dry_run and not new_only:
            repository.last_sync,repository.last_error=timezone.now(),''
            repository.save(update_fields=['last_sync','last_error'])
        return results
    commit = client.request('GET', f'/repos/{repository.full_name}/commits/{repository.branch}')
    if not commit:
        raise ValidationError('The configured public branch is unavailable. Check the repository branch in administration.')
    sha = commit['sha']
    tree = client.request('GET', f'/repos/{repository.full_name}/git/trees/{sha}?recursive=1')
    if not tree or tree.get('truncated'):
        raise ValueError('Repository tree is unavailable or truncated; narrow the document source.')
    files = [row for row in tree['tree'] if row['type']=='blob' and eligible(row['path'], repository.paths)]
    if not files:
        raise ValidationError('No document files match the configured paths. Check the repository branch and document paths in GitHub repositories administration.')
    attribution = {}
    metadata_path = '.tracker/metadata.json'
    if any(row['type'] == 'blob' and row['path'] == metadata_path for row in tree['tree']):
        try:
            declared = json.loads(client.blob(repository, sha, metadata_path, limit=65536))
        except (ValueError, UnicodeError):
            declared = None
        if isinstance(declared, dict):
            attribution = structured_attribution(declared)
    for row in files:
        path = row['path']
        source_url = repository.url+'/blob/'+repository.branch+'/'+path
        if row.get('size',0) > 10*1024*1024:
            results.append('oversized file skipped')
            failures.append('file:'+path)
            continue
        base = str(PurePosixPath(path).parent)
        chapters = [part for part in tree['tree'] if part['type']=='blob' and part['path'].startswith(base+'/chapters/') and part['path'].endswith('.rst')] if path.endswith('/index.rst') and '/chapters/' not in path else []
        if len(chapters) > 80:
            raise ValueError('Too many specification chapters.')
        dependencies = [row, *chapters, *[part for part in tree['tree'] if part['path'] == metadata_path]]
        fingerprint = hashlib.sha256(json.dumps(sorted((part['path'], part['sha']) for part in dependencies)).encode()).hexdigest()
        source = GitHubSource.objects.filter(repository=repository, source_key='file:'+path).select_related('document').first()
        if source and (source.sync_mode == 'excluded' or (not source.document_id and source.sha)):
            results.append('manual/excluded')
            continue
        from .github_versions import CHECK_KEY, valid_check, status
        check = valid_check(source) if source else None
        comparison = status(source) if check else None
        if (check and (source.checksum or comparison['manual']) and check.get('tree_fingerprint') == fingerprint and source.source_url == source_url
                and source.document_id and source.document.uploaded_filename and Path(source.document.get_file_name()).is_file()
                and (comparison['state'] != 'github_ahead' or comparison['manual'])):
            if not dry_run:
                link_existing_meeting_material(source, repository)
                metadata = {**source.source_metadata, CHECK_KEY: {**check, 'checked_at': timezone.now().isoformat(), 'commit': sha}}
                GitHubSource.objects.filter(pk=source.pk).update(last_sync=timezone.now(), source_metadata=metadata)
            results.append('unchanged; '+comparison['state'])
            continue
        data = client.blob(repository, sha, path)
        suffix = PurePosixPath(path).suffix.lower()
        source_metadata = attribution.copy() if len(files) == 1 or path == 'src/doc/index.rst' else {}
        source_metadata.update(github_commit=sha, tree_fingerprint=fingerprint)
        if suffix in {'.md', '.rst'}:
            try:
                text = data.decode('utf-8-sig')
            except UnicodeDecodeError:
                failures.append('file:'+path)
                results.append('non-UTF-8 text skipped; previous content preserved')
                continue
            declared = document_attribution(text)
            if suffix == '.rst':
                declared.update({key: values for key, values in rst_table_attribution(text).items() if values})
            source_metadata.update({key: values for key, values in declared.items() if values})
        # A Sphinx specification is one document, not one catalog entry per chapter.
        if path.endswith('/index.rst') and '/chapters/' not in path:
            combined = bytearray(data)
            for part in sorted(chapters, key=lambda part: part['path']):
                if part.get('size', 0) + len(combined) + 2 > 10*1024*1024:
                    raise ValidationError('Specification exceeds the document size limit.')
                chapter = client.blob(repository, sha, part['path'], limit=10*1024*1024-len(combined)-2)
                combined.extend(b'\n\n'+chapter)
                if len(combined) > 10*1024*1024:
                    raise ValidationError('Specification exceeds the document size limit.')
            data = bytes(combined)
        kind='minutes' if PurePosixPath(path).name.lower()=='minutes.md' else 'agenda' if PurePosixPath(path).name.lower()=='agenda.md' else repository.document_type
        result=checked_store(repository, 'file:'+path, data, PurePosixPath(path).name,
            title_for(data,path), source_url, row['sha'],
            kind=kind,dry_run=dry_run,source_metadata=source_metadata)
        results.append(result)
    require_complete()
    if not dry_run:
        repository.last_sync, repository.last_error = timezone.now(), ''
        repository.save(update_fields=['last_sync','last_error'])
    return results


def preserve_manual_document(document):
    GitHubSource.objects.filter(document=document).update(sync_mode='manual')
    WorkItem.objects.filter(document=document).update(sync_mode='manual')


def preserve_deletion(sender, instance, **kwargs):
    GitHubSource.objects.filter(document=instance).update(sync_mode='excluded')
    WorkItem.objects.filter(document=instance).update(sync_mode='excluded')
