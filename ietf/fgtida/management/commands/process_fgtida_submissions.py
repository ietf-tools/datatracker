"""Process queued contribution submissions (see ietf/fgtida/submission_jobs.py)."""
import os
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections


class Command(BaseCommand):
    help = 'Check, convert and archive queued contribution submissions.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=5, help='Jobs per pass.')
        parser.add_argument('--loop', action='store_true', help='Keep running, polling every few seconds.')
        parser.add_argument('--interval', type=float, default=3.0)

    def handle(self, *args, **options):
        from ietf.fgtida.submission_jobs import run_once
        if not options['loop']:
            self.stdout.write(f'Processed {run_once(options["limit"])} submission(s).')
            return
        try:
            os.nice(10)  # Page requests take precedence.
        except (AttributeError, OSError):
            pass
        while True:
            close_old_connections()
            try:
                handled = run_once(options['limit'])
            except Exception as error:  # Database restarts etc.: wait and retry.
                self.stderr.write(f'Submission worker pass failed: {type(error).__name__}; retrying.')
                handled = 0
                time.sleep(10)
            if not handled:
                time.sleep(options['interval'])
