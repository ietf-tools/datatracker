"""Remove links to outside resources from published Office files.

A Word, PowerPoint or Excel file can tell Office to load something from
outside the file when it is opened: an attached template, an image, a frame
or an embedded object. If such a link points to a network share
(``\\\\server\\share``) or a web address, opening the file can make Windows send
the reader's login hash to that server. Files received from outside
organizations (liaison statements in particular) often carry such links,
usually harmless paths to the author's own computer.

Before a file is published, ``neutralize`` removes these links:

* an attached template is detached (relationship and ``attachedTemplate``
  setting removed): Word then uses its Normal template;
* other automatically loaded external parts (images, frames, objects,
  sub-documents...) are redirected to ``about:blank``;
* clickable hyperlinks are kept when they use ``http``, ``https`` or
  ``mailto``; bare e-mail addresses become ``mailto:`` links; other
  hyperlink targets (``file:``, network shares, local paths) are redirected
  to ``about:blank``.

Text, formatting, images inside the file and every other part are unchanged,
byte for byte. ZIP packages are processed member by member. The received
original is kept privately (see ``core.save_document``).
"""
import html
import io
import re
from urllib.parse import urlsplit
import zipfile


OFFICE_SUFFIXES = ('.docx', '.pptx', '.xlsx', '.docm', '.dotx', '.pptm', '.xlsm')
SAFE_LINK_SCHEMES = {'http', 'https', 'mailto'}
NEUTRAL_TARGET = 'about:blank'
_RELATIONSHIP = re.compile(rb'<Relationship\b[^>]*?/>|<Relationship\b[^>]*?>.*?</Relationship>', re.DOTALL)
_ATTACHED_TEMPLATE = re.compile(rb'<(?:[A-Za-z_][\w.-]*:)?attachedTemplate\b[^>]*/>')
_TARGET = re.compile(rb'''(\bTarget\s*=\s*)(["'])(.*?)\2''', re.DOTALL)
_EMAIL = re.compile(r'[^@\s/\\:]+@[^@\s/\\]+\.[^@\s/\\]+')


_ATTRIBUTE = re.compile(rb'''([A-Za-z_][\w:.-]*)\s*=\s*(["'])(.*?)\2''', re.DOTALL)


def _attributes(element):
    start = element.split(b'>', 1)[0]
    values = {}
    for name, _, value in _ATTRIBUTE.findall(start):
        values[name.decode('ascii', 'replace').rsplit(':', 1)[-1]] = html.unescape(value.decode('utf-8', 'replace'))
    return values


def _set_target(element, value):
    escaped = value.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;').encode('utf-8')
    return _TARGET.sub(lambda match: match.group(1) + b'"' + escaped + b'"', element, count=1)


def _clean_relationships(xml, part, findings):
    """Return (new xml, removed template relationship ids)."""
    removed_templates = set()

    def replace(match):
        element = match.group(0)
        attributes = _attributes(element)
        if not attributes or attributes.get('TargetMode', '').casefold() != 'external':
            return element
        kind = attributes.get('Type', '').rsplit('/', 1)[-1]
        target = attributes.get('Target', '')
        if kind.casefold() == 'hyperlink':
            scheme = urlsplit(target).scheme.casefold()
            if scheme in SAFE_LINK_SCHEMES:
                return element
            if not scheme and _EMAIL.fullmatch(target):
                findings.append({'part': part, 'type': kind, 'target': target[:200], 'action': 'mailto link'})
                return _set_target(element, 'mailto:' + target)
            findings.append({'part': part, 'type': kind, 'target': target[:200], 'action': 'link disabled'})
            return _set_target(element, NEUTRAL_TARGET)
        if kind.casefold() == 'attachedtemplate':
            removed_templates.add(attributes.get('Id', ''))
            findings.append({'part': part, 'type': kind, 'target': target[:200], 'action': 'template detached'})
            return b''
        findings.append({'part': part, 'type': kind, 'target': target[:200], 'action': 'external part disabled'})
        return _set_target(element, NEUTRAL_TARGET)

    return _RELATIONSHIP.sub(replace, xml), removed_templates


def _neutralize_office(data, findings, prefix=''):
    try:
        source = zipfile.ZipFile(io.BytesIO(data))
        names = source.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return data
    if '[Content_Types].xml' not in names:
        return data
    changed = {}
    template_parts = []
    for name in names:
        if name.casefold().endswith('.rels'):
            original = source.read(name)
            cleaned, removed = _clean_relationships(original, prefix + name, findings)
            if cleaned != original:
                changed[name] = cleaned
            if removed:
                # word/_rels/settings.xml.rels describes word/settings.xml.
                folder, _, rels = name.rpartition('_rels/')
                template_parts.append(folder + rels[:-len('.rels')])
    for part in template_parts:
        if part in names:
            original = changed.get(part, source.read(part))
            cleaned = _ATTACHED_TEMPLATE.sub(b'', original)
            if cleaned != original:
                changed[part] = cleaned
    if not changed:
        return data
    return _rewrite(source, changed)


def _rewrite(source, replacements):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as target:
        for info in source.infolist():
            content = replacements.get(info.filename)
            if content is None:
                target.writestr(info, source.read(info), compress_type=info.compress_type)
            else:
                target.writestr(info, content, compress_type=info.compress_type)
    return output.getvalue()


def neutralize(data, filename):
    """Return (bytes to publish, findings). Unchanged bytes when nothing was found."""
    findings = []
    lower = (filename or '').casefold()
    if lower.endswith(OFFICE_SUFFIXES):
        return _neutralize_office(data, findings), findings
    if lower.endswith('.zip'):
        try:
            package = zipfile.ZipFile(io.BytesIO(data))
            members = [info for info in package.infolist() if info.filename.casefold().endswith(OFFICE_SUFFIXES)]
        except (zipfile.BadZipFile, OSError, ValueError):
            return data, findings
        replacements = {}
        for info in members:
            original = package.read(info)
            cleaned = _neutralize_office(original, findings, prefix=info.filename + ':')
            if cleaned != original:
                replacements[info.filename] = cleaned
        if replacements:
            return _rewrite(package, replacements), findings
    return data, findings
