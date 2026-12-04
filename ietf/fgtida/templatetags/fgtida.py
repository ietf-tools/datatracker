from pathlib import Path
import re
from urllib.parse import urlsplit
from django import template
from django.urls import reverse
from django.utils.html import format_html
from ietf.fgtida import workflow, core
from django.utils.html import format_html_join

register = template.Library()


@register.simple_tag
def room_label(room):
    name = room.name if room else 'To be confirmed'
    match = re.search(r'(?i)\bROOM\s+([IVXLCDM]+|\d+[A-Za-z]?)\b', name)
    if match:
        return format_html('<span class="fgtida-room-label"><span class="fgtida-room-badge">{}</span><span>{}</span></span>', match[1].upper(), name)
    return format_html('<span class="fgtida-room-label">{}</span>', name)


def fragment_key(kind, text, source_url, image_urls=()):
    import hashlib
    import json
    context = json.dumps([text, str(source_url), sorted(image_urls)], ensure_ascii=True)
    return 'fgtida:html:' + kind + ':v2:' + hashlib.sha256(context.encode()).hexdigest()


@register.filter
def public_document_name(name):
    # Only official input/output numbers are public labels. All other stored
    # names are link identifiers. Contributions have a separate public number.
    if re.fullmatch(r'FG-TIDA-[IO]-[0-9]+', name, re.IGNORECASE):
        return name.upper()
    return ''


@register.simple_tag(name='public_version')
def version_tag(document,revision):
    from ietf.fgtida.versioning import labels
    return labels(document).get(revision,'—')


@register.filter
def document_version(document):
    from ietf.fgtida.versioning import public_version
    if not document.is_dochistory():
        from ietf.fgtida.github_versions import local_version
        return local_version(document) or public_version(document)
    return public_version(document)


@register.inclusion_tag('fgtida/github_version_status.html')
def github_version_status(document, details=False):
    from ietf.fgtida.github_versions import status
    checks = [value for source in document.github_sources.all() if (value := status(source, document))]
    return {'checks': checks, 'details': details}


@register.inclusion_tag('fgtida/session_actions.html')
def session_actions(session):
    from ietf.fgtida.session_inventory import inventory
    grouped, archive_ready = inventory(session)
    slides_url = reverse('fgtida:session-materials', args=[session.pk]) + '?tab=slides'
    actions = []
    for key, label, icon, items in [
        ('notes', 'Session notes / summary', 'chat-left-text', grouped['minutes']),
        ('recording', 'Session recording', 'camera-video', grouped['recording']),
        ('pdf', 'PDF materials', 'file-earmark-pdf', [row for row in grouped['slides'] if row['format'] == '.pdf']),
        ('pptx', 'PowerPoint presentations', 'file-earmark-ppt', [row for row in grouped['slides'] if row['format'] in {'.ppt', '.pptx'}])]:
        links = [(row['title'], row['url']) for row in items if row['available']]
        if key in {'pdf', 'pptx'} and links:
            links = [('All session slides', slides_url)]
        actions.append({'key': key, 'label': label, 'icon': icon, 'links': links,
                        'slides': key in {'pdf', 'pptx'}})
    sources = [row for row in grouped['slides'] if row['format'] not in {'.pdf', '.ppt', '.pptx'}]
    if sources:
        actions.append({'key': 'source', 'label': 'Documents and source materials', 'icon': 'file-earmark-text',
            'links': [('All session documents', slides_url)] if any(row['available'] for row in sources) else [], 'slides': True})
    return {'actions': actions, 'session': session, 'archive_ready': archive_ready}

@register.simple_tag
def account_person(user):
    from django.core.exceptions import ObjectDoesNotExist
    if not getattr(user, 'is_authenticated', False):
        return None
    try:
        return user.person
    except ObjectDoesNotExist:
        return None


@register.simple_tag
def account_label(user):
    """Name shown in the user menu: never the account's e-mail address."""
    if not getattr(user, 'is_authenticated', False):
        return 'User'
    person = account_person(user)
    name = (getattr(person, 'plain_name', None) and person.plain_name()) or getattr(person, 'name', '') or user.get_full_name()
    return name or (user.username or '').split('@', 1)[0] or 'Account'


@register.simple_tag
def document_type(doc, current=None):
    from ietf.fgtida.models import PublicDocumentType
    from ..document_types import singular, source_type
    current = current or doc
    metadata = getattr(current, 'tida_attribution', None)
    if metadata:
        names = ([singular(metadata.public_type.name)] if metadata.public_type_id else [])
        names += [singular(kind.name) for kind in metadata.additional_types.all()]
        if names:
            return ', '.join(dict.fromkeys(names))
    if doc.type_id == 'tida':
        is_contribution = getattr(current, 'is_contribution', None)
        if is_contribution is None:
            is_contribution = current.contribution_set.exists()
        if is_contribution:
            return PublicDocumentType.CONTRIBUTION
        categories = {tag.slug for tag in current.tags.all()}
        if 'tida-use-cases' in categories:
            return source_type(current, 'use-cases')
        if 'tida-themes' in categories:
            return 'Theme'
    return dict(core.TYPE_LABELS).get(doc.type_id, doc.type.name)


@register.simple_tag
def session_status(session):
    status = workflow.session_status(session)
    return format_html('<span class="badge rounded-pill text-bg-{}">{}</span>', status['color'], status['label'])


@register.simple_tag
def meeting_status(meeting):
    status = workflow.meeting_status(meeting)
    return format_html('<span class="badge rounded-pill text-bg-{}">{}</span>', status['color'], status['label'])


@register.simple_tag
def document_states(doc):
    return format_html_join(' ', '<span class="badge rounded-pill text-bg-{}">{}</span>',
        ((workflow.DOCUMENT_COLORS.get(state.slug, 'secondary'), state.name) for state in doc.states.all())) or 'Not set'


@register.simple_tag
def document_recency(doc):
    label = workflow.recent_marker(doc)
    return format_html('<span class="badge text-bg-{}" title="Activity in the last 14 days">{}</span>',
        'success' if label == 'New' else 'info', label) if label else ''


@register.simple_tag
def document_categories(doc):
    return format_html_join(' ', '<a class="badge text-bg-light" href="{}">{}</a>',
        ((reverse('fgtida:documents') + '?category=' + tag.slug[5:], tag.name)
         for tag in doc.tags.all() if tag.slug.startswith('tida-') and tag.slug != 'tida-uncatalogued')) or ''


@register.filter
def rich_text(value, source_url=''):
    """Render complete Markdown blocks using Datatracker's HTML sanitizer."""
    from django.core.cache import cache
    from django.utils.safestring import mark_safe
    key = fragment_key('md', str(value or ''), source_url)
    cached = cache.get(key)
    if cached is not None:
        return format_html('<div class="fg-tida-rich-text">{}</div>', mark_safe(cached))
    # Imported prose can contain visually blank lines made of non-breaking
    # spaces. Markdown treats those as paragraph text, swallowing following tables.
    text = re.sub(r'(?m)^[^\S\r\n]+$', '', str(value or ''))
    # GitHub issues often place a table directly after a paragraph. Normalize
    # only actual table delimiters, leaving fenced examples untouched.
    lines=text.splitlines()
    normalized=[]
    fenced=False
    for index,line in enumerate(lines):
        if line.lstrip().startswith(('```','~~~')):
            fenced=not fenced
        if (not fenced and index+1<len(lines) and '|' in line
                and re.fullmatch(r'\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*',lines[index+1])
                and normalized and normalized[-1].strip()):
            normalized.append('')
        if not fenced:
            line = re.sub(r'^(\s*>\s*)\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$', lambda match: match[1] + '**' + match[2].capitalize() + '**', line)
        normalized.append(line)
    text='\n'.join(normalized)
    from ietf.fgtida.rendering import markdown_fragment
    from django.utils.safestring import mark_safe
    rendered = markdown_fragment(text, source_url)
    if len(rendered.encode()) < 500000:
        cache.set(key, rendered, 3600)
    return format_html('<div class="fg-tida-rich-text">{}</div>', mark_safe(rendered))


@register.filter
def agenda_topics(value):
    # A numbered agenda topic is its own line, even when pasted without
    # Markdown paragraph breaks.
    return rich_text(re.sub(r'(?m)(?<=\S)\n(?=\d+(?:\.\d+)+\s)', '\n\n', value))


@register.filter
def rich_rst(value, source_url=''):
    import hashlib
    import subprocess
    import sys
    from django.core.cache import cache
    from django.utils.safestring import mark_safe
    text=str(value or '')
    image_urls = ()
    if isinstance(source_url, dict):
        image_urls = source_url.get('image_urls', ())
        source_url = source_url.get('source_url', '')
    if len(text.encode())>500000:
        return format_html('<pre>{}</pre>',text)
    from ietf.fgtida.rendering import clean_fragment
    clean_key = fragment_key('rst', text, source_url, image_urls)
    cleaned = cache.get(clean_key)
    if cleaned is not None:
        return format_html('<div class="fg-tida-rich-text">{}</div>', mark_safe(cleaned))
    key='fgtida:rst:v4:'+hashlib.sha256(text.encode()).hexdigest()
    rendered=cache.get(key)
    if rendered is None:
        try:
            from ietf.fgtida.parser_process import environment
            from ..processing import run as run_isolated
            # Page views are not queued behind uploads; the renderer only runs at low priority.
            result=run_isolated([sys.executable,'-m','ietf.fgtida.rst_worker'],slot=False,input=text.encode(),
                capture_output=True,check=True,timeout=15,env=environment())
            # Cache parser output, then sanitize for this exact package context.
            # Sanitizing first would discard the image source attributes.
            rendered=result.stdout.decode()
            if len(rendered.encode())<500000:
                cache.set(key,rendered,3600)
        except (subprocess.SubprocessError,UnicodeError):
            return format_html('<pre>{}</pre>',text)
    cleaned = clean_fragment(rendered, source_url, image_urls)
    if len(cleaned.encode()) < 500000:
        cache.set(clean_key, cleaned, 3600)
    return format_html('<div class="fg-tida-rich-text">{}</div>',mark_safe(cleaned))


@register.simple_tag
def group_number(group):
    from django.core.exceptions import ObjectDoesNotExist
    try:
        return f'wg{group.tida_configuration.number}'
    except ObjectDoesNotExist:
        return ''


@register.filter
def group_label(group):
    if group.acronym == 'tida':
        return ''
    if group.acronym == 'incubation':
        return group.name
    number=group_number(group)
    if number:
        acronym = group.tida_configuration.topic_acronym.upper()
        suffix = f' ({acronym})' if acronym and not group.name.rstrip().endswith(f'({acronym})') else ''
        return f'{number.upper()}: {group.name}{suffix}'
    return group.name


@register.filter
def file_type(doc):
    extension = Path(doc.uploaded_filename or '').suffix.lower()
    return {'.docx': 'Word', '.pdf': 'PDF', '.zip': 'ZIP package'}.get(extension, extension.lstrip('.').upper() or 'Not uploaded')


@register.inclusion_tag('fgtida/formats.html')
def document_formats(doc, alternatives_only=False, plain=False):
    links = []
    unavailable_message = 'No file uploaded'
    from ietf.fgtida.file_safety import allowed_digest, snapshot_allowed
    checked = snapshot_allowed(doc)
    if doc.type_id == 'tida-template':
        from ietf.fgtida.core import template_package_url
        url = template_package_url(doc)
        if url and not alternatives_only:
            links.append(('Template package', 'folder', url))
        return {'format_links': links, 'plain': plain, 'alternatives_only': alternatives_only,
                'unavailable_message': 'No template package linked'}
    name = doc.doc.name if doc.is_dochistory() else doc.name
    original_exists = bool(doc.uploaded_filename) and Path(doc.get_file_name()).is_file()
    if doc.uploaded_filename:
        unavailable_message = ('Uploaded file is unavailable on the server' if not original_exists
            else 'File awaiting security checks or review' if not checked
            else 'Reading preview available' if doc.type_id == 'charter' and Path(doc.uploaded_filename).suffix.lower() in {'.rst', '.txt'}
            else 'File version unavailable')
    if checked and not alternatives_only and original_exists and doc.rev and not (doc.type_id == 'charter' and Path(doc.uploaded_filename).suffix.lower() in {'.rst', '.txt'}):
        extension = Path(doc.uploaded_filename).suffix.lower().lstrip('.')
        icon = {'pdf': 'file-pdf', 'txt': 'file-text', 'md': 'file-text', 'xml': 'file-code',
                'docx': 'file-word', 'pptx': 'file-slides'}.get(extension, 'file-earmark')
        from ietf.fgtida.versioning import public_version
        links.append(('Word' if extension == 'docx' else extension.upper(), icon, reverse('fgtida:download', args=[name, public_version(doc)])))
        if doc.type_id != 'charter' and extension != 'txt' and Path(doc.get_file_name()).with_suffix('.txt').is_file():
            links.append(('Text', 'file-text', reverse('fgtida:text', args=[name, public_version(doc)])))
    original = doc.doc if doc.is_dochistory() else doc
    for alternative in original.tida_formats.all():
        if not alternative.is_public:
            continue
        if alternative.revision == doc.rev and not doc.uploaded_filename:
            unavailable_message = 'File awaiting security checks or review'
        if alternative.revision == doc.rev and allowed_digest(alternative.sha256, alternative.filename):
            label = alternative.get_kind_display()
            if Path(doc.uploaded_filename or '').suffix == '.' + alternative.kind:
                label += ' (alternative)'
            links.append((label, {'pdf': 'file-pdf', 'docx': 'file-word', 'zip': 'file-earmark-zip'}[alternative.kind], reverse('fgtida:document-format', args=[alternative.pk])))
    if not alternatives_only and doc.external_url and urlsplit(doc.external_url).scheme in ('http', 'https'):
        label, icon = ('Recording', 'camera-video') if doc.type_id == 'recording' else ('Template package', 'folder') if doc.type_id == 'tida-template' else ('GitHub reference', 'box-arrow-up-right')
        links.append((label, icon, doc.external_url))
    return {'format_links': links, 'plain': plain, 'alternatives_only': alternatives_only,
            'unavailable_message': unavailable_message}


@register.simple_tag
def document_download_url(doc):
    from ietf.fgtida.file_safety import snapshot_allowed
    from ietf.fgtida.versioning import public_version
    if not snapshot_allowed(doc):
        return reverse('fgtida:document', args=[doc.name])
    return reverse('fgtida:download', args=[doc.name, public_version(doc)])


_static_versions = {}


@register.simple_tag
def versioned_static(path):
    """Static URL with a content hash, so browsers fetch a file again exactly when it changes."""
    import hashlib
    from django.conf import settings
    from django.contrib.staticfiles import finders
    from django.contrib.staticfiles.storage import staticfiles_storage
    from django.templatetags.static import static
    version = None if settings.DEBUG else _static_versions.get(path)
    if version is None:
        location = None
        try:
            candidate = staticfiles_storage.path(path)
            import os
            location = candidate if os.path.isfile(candidate) else None
        except (NotImplementedError, ValueError, OSError):
            location = None
        location = location or finders.find(path)
        if location:
            with open(location, 'rb') as source:
                version = hashlib.file_digest(source, 'sha256').hexdigest()[:12]
        else:
            version = 'missing'
        _static_versions[path] = version
    return f'{static(path)}?v={version}'
