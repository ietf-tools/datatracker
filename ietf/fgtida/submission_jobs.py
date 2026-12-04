"""Background processing of public contribution submissions.

The submit form checks its fields at once and stores the request as a
``SubmissionJob``. The submission worker (``process_fgtida_submissions
--loop``) then fetches, scans, converts and archives the source exactly as the
form did before, one job at a time at low priority. The visitor sees a status
page that refreshes until the contribution is created or problems are listed.

Background processing is on when ``FGTIDA_BACKGROUND_SUBMISSIONS`` is true
(the Render profile enables it and starts the worker). Otherwise submissions
are processed in the request, as before.
"""
from datetime import timedelta
import logging

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, transaction
from django.http import Http404, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.html import conditional_escape
from django.views.decorators.http import require_safe

from .models import SubmissionJob

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 2
STALE_AFTER = timedelta(minutes=10)
KEEP_FINISHED = timedelta(days=30)


def enabled():
    return bool(getattr(settings, 'FGTIDA_BACKGROUND_SUBMISSIONS', False))


def queue(request, form):
    data = {key: request.POST.getlist(key) for key in request.POST if key != 'csrfmiddlewaretoken'}
    upload = form.cleaned_data.get('upload')
    content = b''
    if upload:
        upload.seek(0)
        content = upload.read()
    return SubmissionJob.objects.create(user=request.user, form_data=data, upload_name=upload.name if upload else '',
                                        upload=content)


def recent(user):
    if not user.is_authenticated:
        return []
    return list(SubmissionJob.objects.filter(user=user, created__gte=timezone.now() - timedelta(days=2))
                .exclude(status='done').defer('upload', 'form_data').order_by('-created')[:5])


def initial_from_job(user, pk):
    job = SubmissionJob.objects.filter(user=user, pk=pk if str(pk).isdigit() else 0).defer('upload').first()
    if not job:
        return None
    values = {}
    for key, items in job.form_data.items():
        if key in {'upload', 'publication_consent'} or not items:
            continue
        values[key] = items if len(items) > 1 else items[0]
    return values


def _messages(form):
    messages = []
    for field, errors in form.errors.items():
        label = '' if field == '__all__' else str(form.fields[field].label if field in form.fields else field)
        for error in errors:
            messages.append({'field': label, 'html': str(conditional_escape(error))})
    return messages or [{'field': '', 'html': 'The submission could not be completed.'}]


def process(job):
    """Run the full submission checks for one claimed job."""
    from .contributions import ContributionForm, complete_submission
    from .meeting_submissions import received_at
    data = QueryDict(mutable=True)
    for key, items in job.form_data.items():
        data.setlist(key, items)
    files = {}
    if job.upload_name:
        files['upload'] = SimpleUploadedFile(job.upload_name, bytes(job.upload))
    token = received_at.set(job.created)
    try:
        form = ContributionForm(data, files)
        item = complete_submission(form, job.user) if form.is_valid() else None
    finally:
        received_at.reset(token)
    job.finished = timezone.now()
    if item:
        job.status, job.contribution, job.errors = 'done', item, []
    else:
        job.status, job.errors = 'failed', _messages(form)
    job.upload = b''  # The archived contribution keeps the file; drop the queued copy.
    job.save(update_fields=['status', 'contribution', 'errors', 'finished', 'upload'])
    return job


def claim():
    """Take the oldest waiting job, or None. Safe with several workers."""
    with transaction.atomic():
        job = (SubmissionJob.objects.select_for_update(skip_locked=True)
               .filter(status='queued').order_by('created', 'pk').first())
        if job is None:
            return None
        job.status, job.started, job.attempts = 'processing', timezone.now(), job.attempts + 1
        job.save(update_fields=['status', 'started', 'attempts'])
        return job


def recover_stale():
    """Requeue jobs interrupted by a restart; give up after repeated failures."""
    cutoff = timezone.now() - STALE_AFTER
    stale = SubmissionJob.objects.filter(status='processing', started__lt=cutoff)
    stale.filter(attempts__lt=MAX_ATTEMPTS).update(status='queued')
    stale.filter(attempts__gte=MAX_ATTEMPTS).update(status='failed', finished=timezone.now(), upload=b'', errors=[
        {'field': '', 'html': 'Processing was interrupted. Nothing was published. Please submit again.'}])
    SubmissionJob.objects.filter(status__in=['done', 'failed'], finished__lt=timezone.now() - KEEP_FINISHED).delete()


def run_once(limit=5):
    recover_stale()
    handled = 0
    while handled < limit:
        job = claim()
        if job is None:
            break
        try:
            process(job)
        except Exception:  # A broken job must not stop the worker.
            log.exception('Submission job %s failed', job.pk)
            close_old_connections()
            SubmissionJob.objects.filter(pk=job.pk).update(status='failed', finished=timezone.now(), upload=b'', errors=[
                {'field': '', 'html': 'An unexpected error stopped the checks. Nothing was published. Please try again or contact the Secretariat.'}])
        handled += 1
    return handled


@login_required
@require_safe
def status(request, pk):
    job = get_object_or_404(SubmissionJob.objects.defer('upload'), pk=pk)
    if job.user_id != request.user.pk:
        raise Http404
    if job.status == 'done' and job.contribution_id:
        return redirect('fgtida:contribution', pk=job.contribution_id)
    position = None
    if job.status == 'queued':
        position = SubmissionJob.objects.filter(status='queued', created__lt=job.created).count() + 1
    return render(request, 'fgtida/submission_job.html', {'job': job, 'position': position,
        'refresh': job.status in {'queued', 'processing'}})
