import io
import os
import zipfile
import subprocess
import sys
from defusedxml import ElementTree
from django.core.exceptions import ValidationError

MAX_BYTES = 10 * 1024 * 1024
EXTENSIONS = {'.txt', '.md', '.rst', '.xml', '.pdf', '.docx', '.pptx', '.zip'}


def extract_text(data, filename):
    if len(data) > MAX_BYTES or os.path.splitext(filename)[1].lower() not in EXTENSIONS:
        raise ValidationError('Use a PDF, DOCX, PPTX, TXT, Markdown, RST, XML or RST ZIP file up to 10 MB.')
    from .file_safety import validate_file
    validate_file(data, filename)
    # Compressed PDF/Office data may expand far beyond upload size. Parsing is
    # bounded in a separate process so a malformed file cannot exhaust a worker.
    if os.path.splitext(filename)[1].lower() in {'.pdf', '.docx', '.pptx', '.xml', '.zip'}:
        try:
            from .parser_process import environment
            from .processing import run as run_isolated
            result = run_isolated([sys.executable, '-m', 'ietf.fgtida.extract_worker',
                                     os.path.splitext(filename)[1].lower()],
                                    input=data, capture_output=True, timeout=15, check=True, env=environment())
            return result.stdout.decode('utf-8')[:2_000_000]
        except (subprocess.SubprocessError, UnicodeError) as error:
            from .file_safety import required, allowed
            if required() and allowed(data, filename):
                # An optional reading preview must not prevent archiving an
                # antivirus-clean original. The parser remains isolated/strict.
                return ''
            raise ValidationError('Cannot safely read this file. Choose a valid, unencrypted document.') from error
    try:
        return _extract_text(data, filename)
    except ValidationError:
        from .file_safety import required, allowed
        if required() and allowed(data, filename):
            return ''
        raise


def _extract_text(data, filename):
    if len(data) > MAX_BYTES or os.path.splitext(filename)[1].lower() not in EXTENSIONS:
        raise ValidationError('Use a PDF, DOCX, PPTX, TXT, Markdown, RST, XML or RST ZIP file up to 10 MB.')
    extension = os.path.splitext(filename)[1].lower()
    try:
        if extension == '.zip':
            from .source_packages import unpack, package_text
            files = unpack(data)
            if any(name.endswith('.rst') for name in files):
                return package_text(data)
            # Liaison packages retain their original bytes; extract a reading
            # aid only. Do not convert institutional correspondence into RST.
            permitted = {'.pdf', '.docx', '.txt', '.png', '.jpg', '.jpeg', '.gif', '.svg'}
            if not any(os.path.splitext(name)[1].lower() in {'.pdf', '.docx'} for name in files):
                raise ValueError('Liaison ZIP needs a PDF or Word document')
            if any(os.path.splitext(name)[1].lower() not in permitted for name in files):
                raise ValueError('Unsupported liaison attachment')
            chunks = []
            for name, content in sorted(files.items()):
                if os.path.splitext(name)[1].lower() in {'.pdf', '.docx', '.txt'}:
                    chunks.append(name + '\n' + _extract_text(content, name))
            text = '\n\n'.join(chunks)
        elif extension in {'.txt', '.md', '.rst'}:
            text = data.decode('utf-8-sig')
        elif extension == '.xml':
            text = ' '.join(ElementTree.fromstring(data).itertext())
        elif extension in {'.docx', '.pptx'}:
            from .file_validation import validate_office
            validate_office(data, extension)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if len(archive.infolist()) > 5000 or sum(item.file_size for item in archive.infolist()) > 30 * 1024 * 1024:
                    raise ValueError('Oversized Office archive')
                entries = [item for item in archive.infolist() if (
                    item.filename == 'word/document.xml' if extension == '.docx' else
                    item.filename.startswith('ppt/slides/slide') and item.filename.endswith('.xml'))]
                if not entries or sum(item.file_size for item in entries) > 30 * 1024 * 1024:
                    raise ValueError('Invalid Office file')
                text = '\n'.join(' '.join(ElementTree.fromstring(archive.read(item)).itertext()) for item in entries)
        else:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data), strict=False)
            if reader.is_encrypted or len(reader.pages) > 1000:
                raise ValueError('Encrypted or oversized PDF')
            from .file_validation import validate_passive_pdf
            validate_passive_pdf(reader)
            text = '\n'.join(page.extract_text() or '' for page in reader.pages)
    except Exception as error:
        raise ValidationError('Cannot read this file. Choose a valid, unencrypted document.') from error
    return text.replace('\x00', '')[:2_000_000]
