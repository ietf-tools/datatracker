# Final Paris agenda

The Paris meeting agenda follows the supplied
`agenda-fg-tida-first-meeting-2026-11-30-final.docx`. It contains 30 timetable
rows and 41 document links used in those rows. Times are Paris local time
(CET, UTC+1). The public table retains Time, Location and Event columns.

The updated WG0 and WG2 programmes, presenters, rooms and document links are
transcribed from the final Word file. Monday's keynote is 17:15-17:35, working
methods 17:35-18:05, and UNESCO dinner 18:05-22:00. The separate Monday
conclusion session is no longer on the current agenda. Tuesday's feedback
session is 17:15-17:45, followed by dinner 17:45-22:00. The source's session
numbers are preserved, including the jump from Session 9 to Session 11.

The supplied Word file is bundled unchanged as
`ietf/fgtida/paris_agenda_2026_final.docx`. Its introduction still says
"Version 0.4"; the tracker archives the replacement as version 0.6 to preserve
earlier archives. This import does not change that wording inside the file.

Existing sessions are matched by topic, including both WG2 parts, to retain
their slides and minutes. Old unmatched sessions remain off the current
agenda with their documents retained. All 41 active Word hyperlinks appear
in the corresponding session agenda and **Show meeting materials > Documents**.
Unused hyperlink relationships left inside Word are not shown as materials.

## Apply after deployment

Application deployment alone does not update the production meeting database.
After the usual database and persistent-disk backup, deploy the updated code.
In Render > Datatracker web service > Shell, preview:

```sh
python ietf/manage.py update_paris_agenda --meeting tida-2026-11-30-first-focus-group-meeting --bundled-agenda --skip-checks
```

Then apply the schedule and update the existing Word download:

```sh
python ietf/manage.py update_paris_agenda --meeting tida-2026-11-30-first-focus-group-meeting --bundled-agenda --apply --skip-checks
```

If more than one agenda document is found, add
`--agenda-document agenda-fg-tida-first-meeting-2026-11-30` after confirming
that identifier in the existing agenda URL. Do not create another document.
If version 0.6 is already occupied by different content, choose the next
increasing `--agenda-version X.Y`. Repeating an import of identical current
Word bytes does not create another archive version.

Review both days, the WG0 and WG2 links, each session's materials and the Word
download. Manually supplied agenda content is protected from automatic GitHub
source replacement by the existing import command.
