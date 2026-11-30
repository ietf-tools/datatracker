"""A single checked catalogue for session buttons and the materials dialog."""
from pathlib import Path
from functools import lru_cache
from html.parser import HTMLParser
from urllib.parse import urlsplit
from django.urls import reverse
from . import core


def _parse_agenda_links(text):
    from .rendering import markdown_fragment

    class References(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.links, self.seen, self.href, self.label = [], set(), '', []

        def handle_starttag(self, tag, attrs):
            if tag == 'a':
                self.href = dict(attrs).get('href', '')
                self.label = []

        def handle_data(self, data):
            if self.href:
                self.label.append(data)

        def handle_endtag(self, tag):
            if tag != 'a':
                return
            href = self.href
            self.href = ''
            try:
                parts = urlsplit(href)
            except ValueError:
                return
            if not ((parts.scheme in {'http', 'https'} and parts.netloc)
                    or (not parts.scheme and not parts.netloc and parts.path.startswith('/'))):
                return
            if href not in self.seen:
                self.seen.add(href)
                self.links.append((' '.join(''.join(self.label).split()) or href, href))

    parser = References()
    # Reuse the reading preview's Markdown parser and URL sanitizer; never
    # fetch linked documents or interpret references as uploaded slide files.
    parser.feed(markdown_fragment(text))
    parser.close()
    return tuple(parser.links)


_cached_agenda_links = lru_cache(maxsize=64)(_parse_agenda_links)


def agenda_references(note):
    text = str(note or '')
    if not text:
        return []
    # Keep large pasted agendas out of the process cache. Content is the key,
    # so admin edits take effect immediately without cache invalidation.
    pairs = _cached_agenda_links(text) if len(text) <= 65536 else _parse_agenda_links(text)
    return [{'title': title, 'url': url, 'available': True,
             'format': Path(urlsplit(url).path).suffix.lower()} for title, url in pairs]


def inventory(session):
    if hasattr(session, '_materials_inventory'):
        return session._materials_inventory
    from .file_safety import allowed_digest, format_key, required
    from .models import FileScan
    docs = getattr(session, 'public_materials', None)
    if docs is None:
        docs = core.documents().filter(session=session).prefetch_related('tida_versions').distinct()
    docs = list(docs)
    resources = list(session.tida_resources.all())
    digests = {}
    for doc in docs:
        current = next((row for row in doc.tida_versions.all() if row.revision == doc.rev), None)
        digests[doc.pk] = current.source_metadata.get('file_sha256', '') if current else ''
    hashes = set(digests.values()) | {row.sha256 for row in resources if row.file_size}
    hashes.update(row.sha256 for doc in docs for row in doc.tida_formats.all() if row.revision == doc.rev and row.is_public)
    scans = {row.sha256: row for row in FileScan.objects.filter(sha256__in=hashes)} if required() else {}

    def checked(digest, filename):
        if not required():
            return True
        row, kind = scans.get(digest), format_key(filename)
        if row and row.status in {'clean', 'admin'} and kind in row.formats and kind not in row.rejected_formats:
            return True
        return allowed_digest(digest, filename) if row else False

    grouped = {'agenda': [], 'documents': agenda_references(session.agenda_note),
               'slides': [], 'minutes': [], 'recording': []}
    ready = True
    for doc in docs:
        available = not doc.uploaded_filename or (checked(digests[doc.pk], doc.uploaded_filename) and Path(doc.get_file_name()).is_file())
        ready = ready and available
        key = 'agenda' if doc.type_id == 'agenda' else 'minutes' if doc.type_id in {'minutes', 'narrativeminutes'} else 'recording' if doc.type_id == 'recording' else 'slides'
        grouped[key].append({'title': doc.title, 'url': reverse('fgtida:document', args=[doc.name]),
            'available': available, 'format': Path(doc.uploaded_filename or '').suffix.lower()})
        if key == 'slides' and Path(doc.uploaded_filename or '').suffix.lower() in {'.md', '.markdown', '.rst', '.txt'}:
            # Reading documents can also be the presentation material. Show the
            # same checked native record in both panels, without copying files.
            item = grouped[key][-1]
            if not any(row['url'] == item['url'] for row in grouped['documents']):
                grouped['documents'].append(item)
        if key == 'slides':
            for alternative in doc.tida_formats.all():
                if alternative.revision == doc.rev and alternative.is_public and alternative.kind in {'pdf', 'pptx'}:
                    grouped[key].append({'title': f'{doc.title} ({alternative.kind.upper()})',
                        'url': reverse('fgtida:document-format', args=[alternative.pk]),
                        'available': checked(alternative.sha256, alternative.filename), 'format': '.' + alternative.kind})
    for resource in resources:
        if resource.kind == 'login':
            continue
        available = not resource.file_size or checked(resource.sha256, resource.filename)
        ready = ready and available
        key = 'agenda' if resource.kind == 'agenda' else 'minutes' if resource.kind in {'minutes', 'notes'} else 'recording' if resource.kind == 'recording' else 'slides'
        grouped[key].append({'title': resource.title, 'url': resource.resource_url, 'available': available,
            'format': Path(resource.filename or urlsplit(resource.url).path).suffix.lower()})
    session._materials_inventory = grouped, ready
    return grouped, ready
