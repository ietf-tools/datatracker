"""Discover document entry points only within explicitly registered WG owners."""
from .models import GitHubRepository, WorkingGroupConfiguration


def discover(client_for, apply, report):
    for config in WorkingGroupConfiguration.objects.filter(github_account__enabled=True).select_related('github_account', 'group'):
        client = client_for(config.github_account)
        for repo in client.pages('/orgs/'+config.github_account.organization+'/repos?type=public'):
            if repo.get('private') or repo.get('visibility', 'public') != 'public' or repo.get('fork') or repo.get('archived') or repo['name'].startswith('.'):
                continue
            # Include disabled/manual mappings. Discovery must never re-enable them.
            if GitHubRepository.objects.filter(github_id=repo['id']).exists() or GitHubRepository.objects.filter(account=config.github_account, name__iexact=repo['name']).exists():
                continue
            tree = client.request('GET', '/repos/'+repo['full_name']+'/git/trees/'+repo['default_branch']+'?recursive=1')
            if not tree or tree.get('truncated'):
                report('Cannot inspect document entry points: '+repo['full_name'])
                continue
            available = {row['path'] for row in tree.get('tree', []) if row['type'] == 'blob'}
            charter = repo['name'].lower().endswith('-charter')
            candidates = ['charter.md', 'src/doc/index.rst'] if charter else ['src/doc/index.rst']
            path = next((path for path in candidates if path in available), None)
            if not path:
                continue
            report('Discovered '+repo['full_name']+' ('+path+')')
            if apply:
                GitHubRepository.objects.create(account=config.github_account, name=repo['name'], github_id=repo['id'],
                    group=config.group, branch=repo['default_branch'], mode='files' if charter else 'workitem', paths=[path],
                    document_type='charter' if charter else 'tida', group_evidence=repo['html_url'])
