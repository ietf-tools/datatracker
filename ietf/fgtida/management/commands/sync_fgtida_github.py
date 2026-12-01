from collections import Counter
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import F
from django.core.exceptions import ValidationError
from ietf.fgtida.models import GitHubRepository
from ietf.fgtida.github_client import GitHubClient, GitHubRateLimit
from ietf.fgtida.github_catalog import sync_repository


class Command(BaseCommand):
    help = 'Plan or apply document synchronization from explicitly enabled GitHub repositories.'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Write changes; default is a read-only plan.')
        parser.add_argument('--repository', help='Limit to owner/repository.')
        parser.add_argument('--new-only', action='store_true', help='Import only unmapped WG0 use-case issues; preserve every existing record and deliberate exclusion.')
        parser.add_argument('--template-issues', action='store_true', help='Publish new WG0 issues as specification-template RST packages, retaining original Markdown.')
        parser.add_argument('--discover', action='store_true', help='Discover supported document entry points inside administrator-configured WG organizations.')

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_try_advisory_lock(746432, 2)')
            acquired=cursor.fetchone()[0]
        if not acquired:
            self.stdout.write('Another catalog sync is running; skipped.')
            return
        try:
            self.synchronize(options)
        finally:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_unlock(746432, 2)')

    def synchronize(self, options):
        if options.get('new_only') or options.get('template_issues'):
            if (options['repository'] or '').lower() != 'fg-tida-wg0/use-cases' or options['discover']:
                raise CommandError('Use --repository fg-tida-wg0/use-cases without --discover for this targeted issue import.')
            if options.get('template_issues') and not options.get('new_only'):
                raise CommandError('--template-issues requires --new-only; existing records must not be reformatted by this import.')
        clients = {}
        def client_for(account):
            if account.pk not in clients:
                clients[account.pk] = GitHubClient(account, public_read=True)
            return clients[account.pk]
        discovery_failed = False
        if options['discover']:
            from ietf.fgtida.github_discovery import discover
            try:
                discover(client_for, options['apply'], self.stdout.write)
            except GitHubRateLimit as error:
                raise CommandError('; '.join(error.messages)) from None
            except Exception:
                # Existing mappings can still update if one discovery request fails.
                self.stderr.write('Discovery was incomplete. Check registered WG organizations and public API access, then retry --discover.')
                discovery_failed = True
        records = GitHubRepository.objects.filter(enabled=True, account__enabled=True).select_related('account','group').order_by(F('last_sync').asc(nulls_first=True), 'pk')
        if options['repository']:
            owner, separator, name = options['repository'].partition('/')
            if not separator or not owner or not name:
                raise CommandError('Specify --repository as OWNER/NAME.')
            records = records.filter(account__organization__iexact=owner, name__iexact=name)
            if not records.exists():
                raise CommandError('No enabled mapping matches this repository. Check GitHub repositories and GitHub accounts in admin.')
        failures = int(discovery_failed)
        for repository in records:
            try:
                client = client_for(repository.account)
                metadata = client.request('GET', '/repos/'+repository.full_name)
                if not metadata or metadata.get('private'):
                    raise ValueError('Only public repositories are imported into the public catalog.')
                if repository.github_id and repository.github_id != metadata['id']:
                    raise ValidationError('Repository identity changed; administrator review is required.')
                if GitHubRepository.objects.filter(github_id=metadata['id']).exclude(pk=repository.pk).exists():
                    raise ValidationError('This GitHub ID already belongs to another mapping. Review the existing mapping before importing a transferred repository.')
                if options.get('new_only') and (repository.mode != 'issues' or repository.group.acronym != 'tidawg0'):
                    raise ValidationError('The use-case mapping must use Issues mode and working group wg0.')
                result = Counter(sync_repository(repository, dry_run=not options['apply'], client=client,metadata=metadata,
                    new_only=options.get('new_only', False), template_issues=options.get('template_issues', False)))
                self.stdout.write(f'{repository}: {dict(result)}')
            except GitHubRateLimit as error:
                detail = '; '.join(error.messages)
                if options['apply']:
                    GitHubRepository.objects.filter(pk=repository.pk).update(last_error=detail[:200])
                raise CommandError(detail) from None
            except Exception as error:
                # Never print tokens, request bodies or upstream response contents.
                if isinstance(error, ValidationError):
                    detail = '; '.join(error.messages)
                elif isinstance(error, PermissionError):
                    detail = 'Filesystem access was denied during import. Check the meeting/session archive path and persistent-disk ownership. This is not a GitHub API permission response.'
                else:
                    detail = 'Check source configuration, GitHub permissions or rate limits.'
                message = f'Synchronization failed for {repository}. {type(error).__name__}: {detail}'
                if options['apply']:
                    GitHubRepository.objects.filter(pk=repository.pk).update(last_error=detail[:200])
                if options['repository']:
                    raise CommandError(message) from None
                self.stderr.write(message)
                failures += 1
        if failures:
            raise CommandError(f'{failures} synchronization step(s) failed. Other enabled repositories were processed.')
