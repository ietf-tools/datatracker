"""Read-only operational coverage report; never disclose credentials or contacts."""
import json
from pathlib import Path
from urllib.parse import urlsplit
from django.core.management.base import BaseCommand, CommandError
from ietf.fgtida import core
from ietf.fgtida.models import GitHubAccount, GitHubRepository, GitHubWorkingCopy, WorkingGroupConfiguration
from ietf.fgtida.github_client import GitHubClient, GitHubRateLimit
from ietf.fgtida.github_discovery import discover
from ietf.fgtida.github_catalog import eligible
from ietf.fgtida.github_versions import status
from ietf.fgtida.versioning import number
from django.core.exceptions import ValidationError


class Command(BaseCommand):
    help = 'Read-only GitHub coverage, overrides, last checks and public source drift. No personal contact data.'

    def add_arguments(self, parser):
        parser.add_argument('--check-public', action='store_true', help='Check public repository identities, document paths and new WG entry points.')

    def handle(self, *args, **options):
        clients = {}
        def client_for(account):
            if account.pk not in clients:
                clients[account.pk] = GitHubClient(account, public_read=True)
            return clients[account.pk]
        report = {'read_only': True, 'configured_wg_organizations': list(
            WorkingGroupConfiguration.objects.values('number', 'github_account__organization', 'github_account__enabled')),
            'repositories': [], 'discovered_unmapped_documents': [], 'unmapped_tracker_documents': [],
            'version_order_review': []}
        for document in core.documents(include_uncatalogued=True).filter(tida_versions__isnull=False).distinct():
            rows = sorted(document.tida_versions.all(), key=lambda row: int(row.revision))
            try:
                values = [number(row.version) for row in rows]
                bad_order = any(previous >= current for previous, current in zip(values, values[1:]))
            except ValidationError:
                bad_order = True
            if bad_order:
                report['version_order_review'].append({'document': document.name,
                    'archives': [{'revision': row.revision, 'version': row.version} for row in rows],
                    'action': 'Review decimal version order in Document versions; existing archives were preserved.'})
        working_versions = dict(GitHubWorkingCopy.objects.values_list('source_id', 'declared_version'))
        owners = {owner.casefold() for owner in GitHubAccount.objects.filter(enabled=True).values_list('organization', flat=True)}
        for document in core.documents(include_uncatalogued=True).exclude(external_url='').prefetch_related('github_sources'):
            url = urlsplit(document.external_url)
            parts = url.path.strip('/').split('/')
            if url.scheme == 'https' and url.netloc == 'github.com' and len(parts) >= 2 and parts[0].casefold() in owners and not document.github_sources.all():
                report['unmapped_tracker_documents'].append({'document': document.name,
                    'repository': '/'.join(parts[:2]), 'source_url': url._replace(query='', fragment='').geturl()})
        limited = False
        for repo in GitHubRepository.objects.select_related('account').order_by('pk'):
            sources = list(repo.githubsource_set.select_related('document').prefetch_related('document__tida_versions'))
            row = {'repository': repo.full_name, 'enabled': repo.enabled and repo.account.enabled,
                'mode': repo.mode, 'paths': repo.paths, 'last_sync': repo.last_sync.isoformat() if repo.last_sync else None,
                'has_error': bool(repo.last_error),
                'sources': [{'key': source.source_key, 'sync_mode': source.sync_mode,
                    'document': source.document.name if source.document_id else None,
                    'archived_version': next((version.version for version in source.document.tida_versions.all()
                        if version.revision == source.document.rev), None) if source.document_id else None,
                    'missing_archive': bool(source.document_id and source.document.uploaded_filename and not Path(source.document.get_file_name()).is_file()),
                    'working_version': working_versions.get(source.pk),
                    'version_comparison': status(source),
                } for source in sources]}
            if options['check_public'] and row['enabled'] and not limited:
                try:
                    client = client_for(repo.account)
                    metadata = client.request('GET', '/repos/'+repo.full_name)
                    if not metadata or metadata.get('private') or metadata.get('visibility', 'public') != 'public':
                        row['public_status'] = 'Unavailable or not public'
                    elif repo.github_id and repo.github_id != metadata.get('id'):
                        row['public_status'] = 'Identity mismatch: administrator review required'
                    else:
                        row['canonical_repository'] = metadata.get('full_name', repo.full_name)
                        row['public_status'] = 'Public identity verified'
                        if repo.mode != 'issues':
                            commit = client.request('GET', '/repos/'+row['canonical_repository']+'/commits/'+repo.branch)
                            tree = client.request('GET', '/repos/'+row['canonical_repository']+'/git/trees/'+commit['sha']+'?recursive=1') if commit else None
                            row['matching_paths'] = [item['path'] for item in (tree or {}).get('tree', [])
                                if item['type'] == 'blob' and eligible(item['path'], repo.paths)]
                            row['branch_commit'] = commit['sha'] if commit else None
                            row['tree_truncated'] = bool(tree and tree.get('truncated'))
                            row['changed_entry_points'] = [item['path'] for item in (tree or {}).get('tree', [])
                                if item['type'] == 'blob' and eligible(item['path'], repo.paths)
                                and not any(source.source_key == 'file:'+item['path'] and source.sha == item['sha'] for source in sources)]
                except GitHubRateLimit:
                    row['public_status'] = 'Rate limited; remaining network checks deferred'
                    limited = True
                except Exception:
                    row['public_status'] = 'Check failed; inspect repository configuration and connectivity'
            report['repositories'].append(row)
        if options['check_public'] and not limited:
            try:
                discover(client_for, False, report['discovered_unmapped_documents'].append)
            except GitHubRateLimit:
                limited = True
            except Exception:
                report['discovery_error'] = 'Check registered organizations and connectivity'
        report['rate_limited'] = limited
        self.stdout.write(json.dumps(report, indent=2))
        if limited:
            raise CommandError('GitHub rate limit reached; retry the public audit after the limit resets.')
