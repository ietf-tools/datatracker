# Meeting photo library and liaison statement imports

Added 4 December 2026. Migration `0055_meetingphoto` must be applied before the
new pages work. It only adds a table; it does not change existing records.

## What changed

- **Meetings > Photos > Photo library** (`/meeting/photos/`) lists one album per
  meeting. Each meeting also has a **Photos** tab (`/meeting/<number>/photos/`).
- Albums are grouped in sections (for example Day 1, Networking dinner, Day 2),
  open in a full-screen viewer (arrow keys, swipe, Escape) and offer a download
  of the web-size photo. Without JavaScript the thumbnails link to the photos.
- Uploaded photos are decoded and re-encoded (2048 px web size, 640 px
  thumbnail). Camera, serial-number and GPS metadata are removed. Exact and
  near-identical duplicates (re-saved or renamed copies) are skipped.
- Photo URLs contain a content digest and are served with a one-year
  `immutable` cache header. Unpublishing a photo removes it immediately.
- **Liaison Statements** has a new layout: totals, Incoming/Outgoing tabs,
  sort order, a card per statement with sender, recipients, purpose, reply
  deadline (with days left) and file type. Search and filters are unchanged.

## Adding photos

Small batches (up to 20 at a time): Administration > Meeting photos > Add, or
the **Add photos** button on an album page when signed in as an editor.

Large batches: use the management command. It previews by default.

```bash
python ietf/manage.py import_meeting_photos <folder-or-zip> --meeting <meeting-number>
python ietf/manage.py import_meeting_photos <folder-or-zip> --meeting <meeting-number> --apply
```

An optional `manifest.json` in the folder or ZIP sets section, caption, `alt`
text, credit, order and the album cover (see the command help).

To hide a photo (for example at the request of a person shown), untick
**Published** in Administration > Meeting photos.

## Paris meeting photos (prepared bundle)

`tmp/import-bundles/paris-2026-photos.zip` (74 MB, not in Git) holds the 140
unique photos received on 2 December 2026 (142 files; `DSC05622` and
`DSC05626` were duplicates). They are resized to 2048 px and grouped as:
Day 1 - Monday 30 November (67), Networking dinner (37), Day 2 - Tuesday
1 December (36). The group photo (`DSC05671`) is the album cover. Add a photo
credit with `--credit "..."` if the photographer should be named.

Local Docker (the project folder is mounted at `/workspace`):

```bash
docker exec fg-tida-datatracker-app-1 python ietf/manage.py migrate fgtida
docker exec fg-tida-datatracker-app-1 python ietf/manage.py import_meeting_photos /workspace/tmp/import-bundles/paris-2026-photos.zip --meeting tida-2026-11-30-first-focus-group-meeting
docker exec fg-tida-datatracker-app-1 python ietf/manage.py import_meeting_photos /workspace/tmp/import-bundles/paris-2026-photos.zip --meeting tida-2026-11-30-first-focus-group-meeting --apply
```

Render (after deploying this code, which runs the migration):

```powershell
python deploy/upload_render_import.py --destination <user@host from Render Connect > SSH> --photos tmp/import-bundles/paris-2026-photos.zip
```

then in the Render service Shell:

```bash
python ietf/manage.py import_meeting_photos /tmp/fgtida-import/meeting-photos.zip --meeting tida-2026-11-30-first-focus-group-meeting
python ietf/manage.py import_meeting_photos /tmp/fgtida-import/meeting-photos.zip --meeting tida-2026-11-30-first-focus-group-meeting --apply
rm /tmp/fgtida-import/meeting-photos.zip
```

Photos are written under `/data/media/meeting-photos/` and are covered by the
existing `/data` disk backups. About 50 MB are needed for this album.

## Liaison statements (prepared bundle)

`tmp/import-bundles/liaisons-2026-12.zip` contains 7 new incoming statements
and metadata corrections for the 2 already published:

| Name | Reference | From | Date | Purpose |
|---|---|---|---|---|
| sp18-sg13-00273 | SG13-LS273 | ITU-T SG13 | 2026-07-02 | For information |
| sp18-sg13-00280 | SG13-LS280 | ITU-T SG13 | 2026-07-02 | For information |
| sp18-sg21-00220 | SG21-LS220 | ITU-T SG21 | 2026-07-17 | For information |
| sp18-sg21-00229 | SG21-LS229 | ITU-T SG21 | 2026-07-17 | For action |
| sp18-sg21-00268 | SG21-LS268 | ITU-T SG21 | 2026-07-17 | For information |
| sp18-jca-ai-00014 | JCA-AI-LS14 | ITU-T JCA-AI | 2026-11-05 | For action, reply by 2027-04-15 |
| sp18-sg5-00102 | SG5-LS102 | ITU-T SG5 | 2026-10-29 | For information |

Not re-imported (already published): `sp18-etsitcsai-00006` (ETSI TC SAI) and
`gf-eai-ls001` (FG-EAI LS004). The import only fills their missing list data
(sender, recipients, purpose, summary) and corrects the ETSI sender, which is
recorded as "ITU". The FG-EAI identifier `gf-eai-ls001` looks like a typo for
`fg-eai`; identifiers are permanent, so it is left unchanged.

Received packages are archived unchanged, except `sp18-jca-ai-00014`: its
attachment was a ZIP inside the ZIP (rejected by the liaison package policy),
so it was flattened and its spreadsheet `JCA-AI-Doc-151_att.xlsx` is included
as a PDF. The received package is kept in `originals/` and its SHA-256 is
recorded on the document version.

Each new statement also gets a PDF reading copy of its cover letter as a
Word/PDF alternative. Several received Word files reference their authors'
local Word templates (`attachedTemplate` to a `file:///C:/Users/...` path).
The tracker's structural check rejects those for text extraction, so without
the PDF the page would show no reading preview. On a local install without
antivirus scanning (`FGTIDA_UPLOAD_SCAN_REQUIRED=false`) such originals are
rejected; the command reports them and continues with the others.

Duplicate protection: before creating a statement the command checks the
document name, the file SHA-256, the liaison reference (for example
`SG13-LS273`, also matching `SG13 LS273` in a title) and the title. Running it
twice changes nothing.

```bash
docker exec fg-tida-datatracker-app-1 python ietf/manage.py import_fgtida_liaisons /workspace/tmp/import-bundles/liaisons-2026-12.zip
docker exec fg-tida-datatracker-app-1 python ietf/manage.py import_fgtida_liaisons /workspace/tmp/import-bundles/liaisons-2026-12.zip --apply
```

On Render, transfer with `upload_render_import.py --liaisons ...` and run the
same command against `/tmp/fgtida-import/liaisons.zip`. Add
`--meeting tida-2026-11-30-first-focus-group-meeting` to associate the new
statements with the Paris meeting.

## Tests

```bash
ietf/manage.py test --settings=settings_test ietf.fgtida.test_meeting_photos ietf.fgtida.test_liaison_import ietf.fgtida.test_navigation ietf.fgtida.test_meeting_refresh
```
