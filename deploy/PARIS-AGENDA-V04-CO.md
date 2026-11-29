# Paris agenda v0.4

For the final agenda and Word download, follow
[PARIS-AGENDA-FINAL.md](PARIS-AGENDA-FINAL.md). The `--bundled-agenda` option now
selects the final file; this page records the earlier v0.4 schedule.

The Paris meeting agenda now follows the supplied Word document
`agenda-fg-tida-first-meeting-2026-11-30-0.4 CO.docx`. It has 31 rows, three public
columns (Time, Location, Event) and 27 clickable document references. All times
are Paris local time (CET, UTC+1). The supplied rooms and presenter lines are
retained. Monday's keynote is 17:15-17:30, working methods 17:30-18:15, conclusion
18:15-18:30 and UNESCO dinner 18:30-22:00. Tuesday ends with feedback
17:15-17:45 and dinner 17:45-22:00.

The source document is bundled unchanged as
`ietf/fgtida/paris_agenda_2026_v04.docx`. Earlier archived agenda versions are
retained. Existing sessions are matched by topic, including separate WG2 parts,
so their slides and minutes keep their original session links.

**Show meeting materials > Documents** lists the hyperlinks from each session's
agenda, preserving the Word file's labels and target URLs. The same references
remain clickable under Agenda and are listed in the checked-materials archive's
README. External files are linked, not fetched or relabelled as slide uploads.
Existing file security checks still apply to downloads hosted on Datatracker.
Editing a session's agenda in admin also updates its Documents list.

## Update the live meeting after deployment

1. Take the normal database and persistent-disk backup.
2. Deploy the code containing this update to the Datatracker web service.
3. In **Render > Datatracker web service > Shell**, preview the update:

   ```sh
   python ietf/manage.py update_paris_agenda --meeting tida-2026-11-30-first-focus-group-meeting --bundled-agenda --skip-checks
   ```

4. Apply the agenda and replace the existing Word download with version 0.4:

   ```sh
   python ietf/manage.py update_paris_agenda --meeting tida-2026-11-30-first-focus-group-meeting --bundled-agenda --apply --skip-checks
   ```

   If the command reports multiple matching agenda documents, add
   `--agenda-document agenda-fg-tida-first-meeting-2026-11-30`, after checking that
   this is the identifier in the existing agenda document's URL. Do not create
   a duplicate agenda document.

   If public version 0.4 already contains different bytes, keep it and choose
   the next increasing `--agenda-version X.Y`. Identical current bytes do not
   create another archive version. Repeating the import preserves session IDs
   and does not create extra current-agenda rows. Unmatched old sessions and
   their materials are retained off the current agenda. The replacement pauses
   GitHub source synchronization for this manually supplied agenda document.

5. Review the public agenda, Monday's keynote, both WG2 parts and the linked
   documents. Check **Show meeting materials** for existing slides/minutes and
   **Download agenda (Word)** for the revised document.

Pushing or deploying application code alone does not import these database
changes. Run the command above in the deployed web service's Shell.
