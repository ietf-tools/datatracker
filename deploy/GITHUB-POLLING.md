# Two-hour public GitHub synchronization

The existing Datatracker maintenance process pulls enabled public repositories
every two hours, plus the time taken by the preceding run. It shares the web
service's persistent disk. No extra Render service, Redis instance or cron
container is needed. GitHub webhook jobs continue to be processed every minute.
This change does not enable writes to GitHub.

Automatic Datatracker-to-GitHub pull requests are deferred. Keep
`FGTIDA_GITHUB_WRITE_ENABLED=false` for this read-only GitHub polling setup.

## What updates and what is preserved

- **Files / charters / templates:** a strictly higher declared X.Y version creates
  an immutable archive. Older and equal GitHub versions keep Datatracker's files
  and reading preview. A missing GitHub version keeps the existing Datatracker
  copy and flags it for review. A newly discovered, unversioned document can have
  its initial 0.0 archive; later unversioned edits need review.
- **Decimal order:** X.Y is compared as an exact decimal, never a float or text.
  For example, 0.90 > 0.3, 0.10 < 0.9, 0.90 = 0.9 and 1.0 > 0.90. Versions come from the document's
  History or explicit version field, never commit dates or filename guesses.
  An explicit report Version field takes precedence over version columns for
  other documents listed inside that report. Dispatch Report 1 is 0.10; a
  listed contribution's 1.1 does not make the report version 1.1. Decimal 0.1
  and 0.10 compare equal, even though their displayed precision differs.
  Numerically equal labels cannot create distinct new revisions. For automatic
  version increments, the previous precision is retained: 0.9 -> 1.0,
  0.90 -> 0.91 and 0.99 -> 1.00. Existing archives are never renumbered silently.
- **Ahead of GitHub:** after verifying the mapped public source, a newer tracker
  version receives this label on its page and in search results. The owner can
  update GitHub manually. The label is calculated from the last successful source
  observation and current tracker version; pages make no GitHub requests.
  Unlinked, excluded, disabled or unverified sources receive no ahead label.
- **Versioned work items:** polling updates the reading source working copy only
  when its declared version is strictly newer than the accepted tracker copy.
  The existing authenticated GitHub Actions publisher still supplies working PDFs
  and tagged PDF/source releases. Unversioned, older or equal branch builds cannot
  replace the working PDF. Polling does not run repository build scripts.
- **Issues:** the same numeric comparison applies. A missing version in the raw
  issue is flagged for review; a template adapter's default 0.0 is not evidence
  that the author declared that version. Existing template packages remain intact.
- **Admin overrides:** manual sources may be checked read-only for version
  differences, but their files, metadata overrides and workflow stay unchanged.
  Excluded sources and work items stay paused.
  Deliberate credit overrides remain authoritative. Disabled repositories/accounts
  and editor-deleted source records are not re-enabled or recreated.
- **Removed GitHub files:** the last good tracker archive remains available.
  Missing paths produce an error for review rather than deleting documents.
- **Security:** downloads and previews remain gated by file validation/scanning.
  A source that fails validation cannot replace the last good content.
- **Meeting storage:** agenda/minutes files are linked to an existing meeting
  session before archiving under the persistent proceedings directory. Meeting
  folder dates such as `2026-11-4` also match `2026-11-04` in existing identifiers.
  Missing/ambiguous meetings are held for review; no meeting is invented and no
  file falls back to the read-only application directory. Retrying a partial
  import can attach reusable slides without moving files or adding revisions.
- **Identity:** a rename/transfer can retain the mapping only when its stored
  GitHub numeric ID matches and its new owner is an enabled registered account.
  Unambiguous exact source URLs (including encoded spaces) can reuse existing
  records. Title similarity is never used to merge documents.

Only one current source working copy is retained per document. Identical source
trees skip downloads/parsing and do not create new archives. Changed chapter
blobs and `.tracker/metadata.json` also invalidate that shortcut. API conditional
reads revalidate against GitHub; public-read caching is bounded. Shared advisory
locks prevent concurrent polling/webhook imports for the same repository.

## 1. Deploy and inspect before applying

Deploy this code with the normal pre-deploy migration command:

```bash
python ietf/manage.py migrate --noinput --skip-checks
```

In the **Datatracker web service's Render Shell**, run:

```bash
python ietf/manage.py audit_fgtida_github_sync --check-public --skip-checks
python ietf/manage.py sync_fgtida_github --discover --skip-checks
```

Both commands are read-only plans for tracker content. The public audit reports
configured WG owners, paths, manual/excluded sources, missing local archives,
changed entry points, canonical repository names, tracker links without mappings, and unmapped document entry
points. It does not include submitter contacts or credentials. It may populate
the disposable HTTP cache. Do not run repeated public audits if rate limited.
Check `version_order_review` for historic labels that decrease or compare equal
under decimal ordering (for example 0.9 followed by 0.10, or 0.9 and 0.90).
Review such labels in admin before applying imports. Do not delete archives to
make the report empty; preserve their history and review the intended labels.
Imports hold documents with these non-increasing labels for review, preserving
their content until the numbering is corrected.
After the first applied sync, `version_comparison` reports each verified source's
tracker/GitHub versions, comparison state and check time. In admin, open
**GitHub sources → the source → GitHub version comparison** to review unknown
versions or a newer GitHub version held by an admin override. Equal versions are
kept even when their bytes differ: increase the source's declared version after
review rather than replacing an existing numbered archive.

If legacy archives still show an incorrect label (for example 0.0 although their
History states 0.9), check those labels before applying source updates:

```bash
python ietf/manage.py reconcile_fgtida_versions --skip-checks
```

This command is a plan by default. Review its proposed corrections and deliberate
admin version overrides first. Apply only the reviewed corrections with the same
command plus `--apply`. To correct the current archive individually, open
**Admin → Documents → the document → Current archive version** and provide a
history note; leave the upload empty. Historic archive-label conflicts need
separate review rather than changing the current label to bypass them.
Release labels and archive order remain protected. Source comparison uses the
accepted tracker version labels, so those labels must accurately represent the
document before the first sync. Imports also check the existing archive's bounded
extracted text: if it declares a newer version than its label, that source is
held for label review and its contents cannot be replaced. The repository's
Last error identifies the need to review the label; other valid sources continue.

## 2. Register every relevant WG organization once

Open **Admin → FG-TIDA → GitHub accounts**. Add or verify each official public
organization, enabled. Use the exact owner shown on GitHub. An installation ID
is optional for public reads, but a read-capable GitHub App installation is
recommended to avoid the much lower anonymous API limit.

The public owners checked on 30 November 2026 were:

| Group | GitHub owner |
|---|---|
| Parent | `FG-TIDA` |
| WG0 | `fg-tida-wg0` |
| WG1 | `fg-tida-wg1` |
| WG2 | `fg-tida-wg2` |
| WG3 | `fg-tida-wg-3` (note the extra hyphen) |
| WG4 | `fg-tida-wg4` |
| WG5 | `fg-tida-wg5` |
| WG6 | `fg-tida-wg6` |
| WG7 | `fg-tida-wg7` |
| WG8 | `fg-tida-wg8` (no charter entry point was present at that check) |

Under **Working group configurations**, associate each existing approved group
with its number and that GitHub account. This association is explicit ownership
evidence; the poller does not invent or activate working groups. Register only
the groups approved for your platform. For a future WG, repeat these two steps.

Discovery checks public, non-fork, non-archived repositories in these configured
WG owners. It recognizes charter entry files `charter.md` or `src/doc/index.rst`,
and other work items with `src/doc/index.rst`, including uppercase repository names
and names without a `wgN-` prefix. `.github` support repositories are excluded.
Other layouts require an explicit repository mapping.

## 3. Review existing mappings and overrides

In **GitHub repositories**, check enabled, branch, mode, group evidence and paths.
Keep existing document links; do not create duplicates to repair a renamed source.
`FG-TIDA/marketing` now resolves to `FG-TIDA/presentations`. A verified matching
numeric GitHub ID permits the existing mapping to be renamed during apply.

Expected charter paths at the public check were:

| Repository | Entry document |
|---|---|
| `fg-tida-wg0/wg0-uct-charter` | `charter.md` |
| `fg-tida-wg1/wg1-cdra-charter` | `charter.md` |
| `fg-tida-wg2/wg2-ibea-charter` | `src/doc/index.rst` |
| `fg-tida-wg-3/wg3-adxt-charter` | `src/doc/index.rst` |
| `fg-tida-wg4/wg4-trustmgt-charter` | `src/doc/index.rst` |
| `fg-tida-wg5/wg5-icap-charter` | `src/doc/index.rst` |
| `fg-tida-wg6/WG6-ATHENA-charter` | `src/doc/index.rst` |
| `fg-tida-wg7/WG7-COP-charter` | `src/doc/index.rst` |

WG4's `trustmgt-registries` also has a supported work-item entry point. The old
`FG-TIDA/wg1-ra-aai` repository moved to `fg-tida-wg1/wg1-cdra-ra-aai`; a deliberately
disabled mapping remains disabled until you review it.

For documents already in Datatracker without a GitHub source mapping, link the
**existing document** under **GitHub sources** using its repository and exact
`file:<path>` or `issue:<number>` source key. For versioned work items, also verify
the existing **Work items** document/repository link. Do this before importing
newly configured repositories. The poller does not guess links from titles.

Keep deliberate manual/excluded entries as they are. To deliberately resume a
source, change its GitHub source mode to **Sync from GitHub**; if applicable,
also resume its Work item mode. Review the next plan before applying it.

Parent-repository mappings remain explicit: issues for themes, files for meetings,
presentations and templates. If you want dispatch reports included, add the
specific `dispatch/*.md` path to the meetings mapping after reviewing the existing
dispatch document's source link. Never use `*` to import an entire code repository.

## 4. Apply once and verify

Take your normal production database/files backup, then run in the web Shell:

```bash
python ietf/manage.py sync_fgtida_github --discover --apply --skip-checks
python ietf/manage.py audit_fgtida_github_sync --check-public --skip-checks
```

Check **GitHub repositories → Last sync / Last error**, then open representative
charters and issue documents. Verify the current text, declared version, working
copy notice if present, archived versions, and scan-gated downloads. Check a
deliberate admin override stayed unchanged. A source label or tag does not confer
WG approval. Existing Actions release setup remains necessary for tagged PDFs.

## 5. Enable the two-hour schedule

In **Render → Datatracker web service → Environment**, set:

```ini
FGTIDA_GITHUB_SCHEDULE_ENABLED=true
FGTIDA_GITHUB_POLL_SECONDS=7200
```

Save and redeploy. Keep your working mail and ClamAV variables unchanged.
Keep the existing start command that runs `deploy/render_start.py`; a custom
Gunicorn-only start command does not launch this maintenance process.

The first catalog poll starts about 90 seconds after startup. Queued jobs are
checked every minute. Later full polls run two hours after the previous poll
finishes, so they cannot overlap. Watch Render Logs for repository summaries and
`Maintenance sync_fgtida_github duration=...`, then check Last sync advances.

Missing App credentials allow public reads to fall back to anonymous access,
with a warning. Authenticated writes retain their existing strict requirements.
GitHub rate limits stop a batch without hammering the remaining repositories;
configure read-capable App installations for reliable coverage in every cycle.
The oldest checked repositories are processed first so a limited batch does not
always leave the same sources behind. A failed file
or unavailable scanner leaves the last good archive intact; inspect Last error
and retry after fixing the cause. The next scheduled run also retries.

To pause this polling, set `FGTIDA_GITHUB_SCHEDULE_ENABLED=false` and redeploy.
Set `FGTIDA_MAIL_SCHEDULE_ENABLED=true` explicitly if mail scheduling previously
inherited the GitHub flag. No stored content needs to be rolled back.

This schedule is for the existing single-instance disk arrangement. Horizontal
scaling needs shared file storage and a separately coordinated job runtime.

GitHub references: [API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) and [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api).
