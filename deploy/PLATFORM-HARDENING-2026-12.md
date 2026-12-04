# Platform hardening, December 2026

Four problems found in the December 2026 design review, and what changed.

## 1. Uploads no longer starve page views

**Problem.** Each upload is scanned and parsed in child processes while the
visitor waits. With two synchronous Gunicorn workers on one CPU, two uploads at
the same time occupied both workers and the CPU; every other page waited, and
long waits ended in worker timeouts and restarts.

**Change.**

- `ietf/fgtida/processing.py` runs every parser and converter (text
  extraction, structure checks, Word conversion, GitHub archive checks,
  Markdown conversion, photo resizing) through one machine-wide queue of
  processing slots (file locks shared by all workers and maintenance jobs).
  Default: one heavy job at a time (`FGTIDA_PROCESSING_SLOTS=1`). A request
  that cannot start within 25 seconds (`FGTIDA_PROCESSING_WAIT_SECONDS`) gets
  "The server is busy checking other uploads. Nothing was saved. Please try
  again in a minute." instead of holding a worker until it times out.
- Child processes run at low CPU priority (`nice -n 10`), so page requests are
  scheduled first. RST page previews run at low priority but are not queued
  behind uploads.
- Gunicorn now defaults to 4 threads per worker (`FGTIDA_WEB_THREADS`, gthread).
  A request waiting for ClamAV or for a processing slot holds one thread, not a
  whole worker. With `WEB_CONCURRENCY=2` that is 8 request threads. Set
  `FGTIDA_WEB_THREADS=1` to return to the previous behaviour.

Antivirus scanning itself runs in the separate ClamAV service and is not
limited by the slot.

## 2. Large files moved out of PostgreSQL

**Problem.** Recordings and training videos (up to 100 MB each), Word/PDF
alternatives and private revision originals were stored as database rows,
making the database, its backups and restores large and slow, and loading
whole files into web worker memory.

**Change.** `ietf/fgtida/blobstore.py` stores them on the persistent disk under
`/data/blobs/aa/bb/<sha256>`, outside every served directory. Files are written
atomically, verified by checksum and never overwritten. The database keeps the
checksum. Downloads and video streaming read from disk in 1 MB chunks, with
HTTP range support as before. Existing rows keep working until moved.

Still in PostgreSQL (smaller, kept for a later step): contribution originals
and source ZIPs (`Contribution.content`, `source_archive`), GitHub working
copies and release archives.

## 3. Administrator uploads are antivirus-scanned

**Problem.** Files uploaded by administrators skipped ClamAV. Liaison
statements and other files from outside organizations are uploaded by
administrators, so they reached the public site unscanned.

**Change.** All uploads are scanned; derived files (for example a Word file
converted to RST) are scanned too. Administrator uploads keep an audit event.
Files accepted under the old exemption (`status = admin`) are rescanned by the
scheduled maintenance: available meanwhile, blocked if malware is found. See
[Upload security](UPLOAD-SECURITY.md#administrator-upload-policy).

## 4. External links removed from published Office files

**Problem.** Five of the seven ITU liaison Word files received in December
2026 attach a template on the author's computer
(`file:///C:/Users/.../TSB_Collective-E.dotx`). A file built the same way but
pointing to `\\server\share` would make Windows send the reader's login hash
to that server when opened.

**Change.** `ietf/fgtida/office_safety.py` cleans Office files (and Office
files inside ZIPs) before publication: attached templates are detached,
external images/frames/objects are redirected to `about:blank`, `file:` and
network-share hyperlinks are disabled, bare e-mail addresses become `mailto:`
links. Nothing else in the file changes. The received original is scanned and
kept privately in the file store; the document version records
`received_sha256` and `external_links_removed`. A side effect: those liaison
files now pass the reading-preview checks, so their text is shown on the
document page.

Already published files are not rewritten (archived revisions are never
overwritten). To clean one, upload it again as a new revision.

## Deploying

1. Back up PostgreSQL and the `/data` disk (`BACKUP-RESTORE.md`).
2. Deploy. Migrations `0055_meetingphoto` and `0056_admin_uploads_scanned` run
   in the normal pre-deploy step. `0056` only relabels a status.
3. Keep `WEB_CONCURRENCY=2`. Leave `FGTIDA_WEB_THREADS` unset (4) or set it
   explicitly. Watch Render memory for a day; each thread shares its worker's
   memory, so the increase is small.
4. In the web service Shell, move existing files to disk:

   ```bash
   python ietf/manage.py move_fgtida_files_to_disk --skip-checks          # report
   python ietf/manage.py move_fgtida_files_to_disk --apply --skip-checks  # move
   ```

   Each record is written, read back and verified before its database copy is
   cleared; it can be stopped and re-run. Then reclaim the space with a
   `VACUUM (FULL, ANALYZE)` of `fgtida_sessionresourcechunk`,
   `fgtida_trainingvideochunk`, `fgtida_documentformat` and
   `fgtida_contributionrevisionoriginal` during a quiet period (it locks those
   tables briefly), or let routine autovacuum reuse the space.
5. Scan files from the former administrator exemption now rather than waiting
   for the maintenance cycle:

   ```bash
   python ietf/manage.py scan_fgtida_files --limit 500 --skip-checks
   ```

   Check **Admin > File scans** for any record that changed to *Malware
   rejected*.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `FGTIDA_WEB_THREADS` | `4` | Gunicorn threads per worker. |
| `FGTIDA_PROCESSING_SLOTS` | `1` | Heavy file jobs allowed at once on the machine. |
| `FGTIDA_PROCESSING_WAIT_SECONDS` | `25` | Wait for a slot before "server busy". |
| `FGTIDA_PROCESSING_LOCK_DIR` | `/tmp/fgtida-processing` | Lock files shared by all workers. |
| `FGTIDA_BLOB_DIR` | `$FGTIDA_DATA_DIR/blobs` | Disk file store (must be on the persistent disk, outside media/static). |
| `FGTIDA_BACKGROUND_SUBMISSIONS` | `true` on Render | Check submissions in the background worker. |
| `FGTIDA_RATE_LIMITS` | `true` in production | Per-address request limits. |
| `FGTIDA_PUBLIC_PAGE_CACHE_SECONDS` | `60` in production | Cache public list pages for visitors. |
| `FGTIDA_PUBLIC_EMAILS` | (none) | Addresses shown on the site besides the Secretariat (comma-separated). Leave empty to show only the Secretariat. |

## Tests

`ietf.fgtida.test_platform_hardening` (slots, low priority, disk store, moving
legacy rows, Office link removal) and the updated
`ietf.fgtida.test_admin_contributions` (administrator uploads scanned, held when
the scanner is down, former exemptions rescanned and blocked on detection).

---

# Second round (December 2026)

## Security

- **Request limits on every host** (`ietf/fgtida/ratelimit.py`). Render has
  no nginx in front of Django, so limits are now applied by the application,
  shared across workers through Memcached: 10 sign-in attempts and 5 password
  reset / account creation requests per address per 15 minutes, 30 submission
  POSTs per 15 minutes, 60 searches per minute and 600 requests per minute
  overall (static files, photos and health checks excluded). Over the limit:
  HTTP 429 with `Retry-After`. On Render the client address is the last
  `X-Forwarded-For` entry, which Render's proxy adds. Settings:
  `FGTIDA_RATE_LIMITS` (on in production).
- **E-mail addresses hidden from everyone** (`email_masking.py`). No
  visitor, signed in or not, sees a personal address: in document metadata,
  liaison pages, previews, extracted text and CSV/JSON/calendar output each
  one is replaced by `(e-mail hidden)` and `mailto:` links to it are
  disabled. The Secretariat address (`tsbfgtida@itu.int`) and any in
  `FGTIDA_PUBLIC_EMAILS` are the only ones shown. The user menu shows the
  person's name rather than the account address. Form fields (sign-in,
  password reset, the person's own account settings) keep what the person
  typed, and the Django administration at `/admin/` is unchanged so staff can
  manage accounts. Downloadable original files are not changed: addresses
  printed inside a PDF or Word document stay in that document.
- **Private originals cleaned on download**: contribution originals, revision
  originals, Word/ZIP alternatives and documents archived before the first
  round now have external Office links removed when they are downloaded. The
  archived bytes are unchanged.
- **Upstream security merges**: `.github/workflows/upstream-review.yml` opens
  a monthly issue listing new IETF Datatracker releases (security ones
  marked); the procedure is in `UPSTREAM-MERGES.md`. Dependabot no longer
  requests reviews from an upstream IETF developer.

## Performance

- **Submissions in the background** (`submission_jobs.py`). On Render the
  submit form now only checks its fields, stores the request and returns at
  once. A low-priority worker (`process_fgtida_submissions --loop`, started
  by `render_start.py`) fetches, scans, converts and archives the source with
  exactly the same checks as before. The visitor sees a status page that
  refreshes until the contribution is created, or lists the problems with a
  pre-filled form to correct them. The submission deadline is judged at the
  time the submission was received. Interrupted jobs are retried once.
  `FGTIDA_BACKGROUND_SUBMISSIONS=false` restores in-request processing.
- **All remaining large files on disk**: contribution originals and source
  ZIPs, GitHub working copies, release archives and working PDFs now use
  `DiskBinaryField` (the column holds a short checksum reference; code sees
  the bytes as before). `move_fgtida_files_to_disk --apply` also moves the
  existing rows.
- **Caching**: the FG-TIDA group tree is cached and cleared when a group
  changes. Public list pages (home, documents, meetings, liaison statements,
  photos) are cached for 60 seconds for visitors who are not signed in
  (`FGTIDA_PUBLIC_PAGE_CACHE_SECONDS`; never for members).
- **Static files**: CSS and JavaScript links carry a content hash
  (`{% versioned_static %}`), so browsers reload a file exactly when it
  changes; no more hand-edited `?v=` numbers.

## Design

- Home page dashboard: next (or latest) meeting with submission deadline,
  registration and agenda; latest documents; liaison statements awaiting a
  reply and the latest received or sent.
- Dedicated liaison statement page: sender, recipients, date, reply deadline
  with days left, reference, reply threading (**In reply to** / **Replies**),
  contacts, files with package contents and the PDF reading copy. Liaison
  references and threads can be edited in the document admin form.
- The Meetings menu names the meeting its Agenda/Participants/Floor plan
  shortcuts open.
- Dashes in page text are no longer rewritten in the browser.
- Inter and Noto Sans Mono are served from this site (SIL OFL licence files in
  `ietf/static/fonts/`); the CSP no longer allows static.ietf.org.
- "Submit NWI (New Work Item)" spacing.
- Data: migration `0058` marks the interregnum preparation meetings as
  Virtual (per their minutes) when no location was entered. The liaison list
  and pages show the sender's reference (for example FGEAI-LS004) rather than
  the internal identifier, so the `gf-eai-ls001` typo is no longer shown.

## Not changed in code (hosting decisions)

- **Zero-downtime deploys / a second instance** and a **separate worker
  service** need all files in shared object storage (for example Cloudflare
  R2 or S3): a Render persistent disk belongs to one service and causes a
  short interruption on each deploy. The native document archive
  (`/data/documents`, `/data/proceedings`) still lives on that disk.
- **CDN**: photo, static and font URLs are now content-addressed and safe to
  cache; putting Cloudflare (or similar) in front of the domain needs only
  DNS and proxy settings, plus `FGTIDA_CLIENT_IP_FROM_FORWARDED_FOR`
  adjusted to the CDN's client-address header.

## Deploying the second round

Migrations `0057` (submission jobs, liaison references and threads, disk
fields) and `0058` (preparation meeting locations) run with the deploy. Then:

```bash
python ietf/manage.py move_fgtida_files_to_disk --skip-checks           # report
python ietf/manage.py move_fgtida_files_to_disk --apply --skip-checks   # move
```

Check after deploying that the Render logs show the submission worker
running (`process_fgtida_submissions`) and submit one test contribution.
