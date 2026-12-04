"""Keep heavy file processing from starving page views on a small instance.

Document parsing, structure checks and conversions run in child processes.
Two measures keep them from blocking the rest of the website:

* ``heavy_slot()`` is a cross-process limit (file locks, so it covers every
  Gunicorn worker and the maintenance jobs on the same machine). By default
  only one heavy job runs at a time; others wait briefly in line. A request
  that cannot get a slot in time gets a "server busy, retry" message instead
  of holding a worker for minutes.
* ``run()`` starts the child process at low CPU priority (``nice``), so page
  requests running in the web workers are scheduled first.

Waiting for a slot does not use CPU. With Gunicorn threads enabled
(``FGTIDA_WEB_THREADS``), other visitors continue to be served meanwhile.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

from django.conf import settings
from django.core.exceptions import ValidationError

BUSY_MESSAGE = ('The server is busy checking other uploads. Nothing was saved. '
                'Please try again in a minute.')
_held = threading.local()


class ProcessingBusy(ValidationError):
    """No processing slot became free in time. The caller saved nothing."""


def slot_count():
    try:
        return max(1, int(getattr(settings, 'FGTIDA_PROCESSING_SLOTS', None) or os.environ.get('FGTIDA_PROCESSING_SLOTS', '1')))
    except ValueError:
        return 1


def wait_seconds():
    try:
        return max(0.0, float(getattr(settings, 'FGTIDA_PROCESSING_WAIT_SECONDS', None) or os.environ.get('FGTIDA_PROCESSING_WAIT_SECONDS', '25')))
    except ValueError:
        return 25.0


def lock_directory():
    configured = getattr(settings, 'FGTIDA_PROCESSING_LOCK_DIR', '') or os.environ.get('FGTIDA_PROCESSING_LOCK_DIR', '')
    path = Path(configured or os.path.join(tempfile.gettempdir(), 'fgtida-processing'))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


@contextmanager
def heavy_slot(wait=None):
    """Hold one of the machine-wide processing slots. Re-entrant per thread."""
    if getattr(_held, 'depth', 0):
        _held.depth += 1
        try:
            yield
        finally:
            _held.depth -= 1
        return
    try:
        import fcntl
    except ImportError:  # Windows development: no cross-process limit.
        _held.depth = 1
        try:
            yield
        finally:
            _held.depth = 0
        return
    root = lock_directory()
    deadline = time.monotonic() + (wait_seconds() if wait is None else wait)
    handle = None
    while handle is None:
        for number in range(slot_count()):
            candidate = (root / f'slot-{number}.lock').open('a+b')
            try:
                fcntl.flock(candidate.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                candidate.close()
                continue
            handle = candidate
            break
        if handle is None:
            if time.monotonic() >= deadline:
                raise ProcessingBusy(BUSY_MESSAGE, code='busy')
            time.sleep(0.2)
    _held.depth = 1
    try:
        yield
    finally:
        _held.depth = 0
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def low_priority(args):
    """Prefix a command with ``nice`` (thread-safe, unlike ``preexec_fn``)."""
    nice = shutil.which('nice') if os.name == 'posix' else None
    return [nice, '-n', '10', *args] if nice else list(args)


def run(args, *, slot=True, **kwargs):
    """``subprocess.run`` for parsers and converters: low priority, bounded concurrency."""
    args = low_priority(args)
    if not slot:
        return subprocess.run(args, **kwargs)
    with heavy_slot():
        return subprocess.run(args, **kwargs)
