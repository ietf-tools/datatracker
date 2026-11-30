# Paris agenda from the supplied v0.6 Word file

The later [Tuesday 1 December update](PARIS-DAY2-V07.md) supersedes this
programme. Use its targeted import instructions to preserve other live Monday edits.

The Paris meeting agenda follows the supplied
`agenda-fg-tida-first-meeting-2026-11-30-0.6.docx`. It contains 30 timetable
rows and 44 document links used in those rows. Times are Paris local time
(CET, UTC+1). The public table retains Time, Location and Event columns.

The programmes, presenters, rooms and document links are transcribed from the
supplied Word file. On Monday, Session 2 is 09:30-10:00, Session 3 is
10:00-10:15, Session 4 is 10:15-10:45, the morning break is 10:45-11:15,
Session 5 is 11:15-11:45, and WG2 part 1 is 11:45-12:45. The revised WG2
programme includes the additional contributions and updated speaker names.
Monday's keynote is 17:15-17:35, working
methods 17:35-18:05, and UNESCO dinner 18:05-22:00. The separate Monday
conclusion session is no longer on the current agenda. Tuesday's feedback
session is 17:15-17:45, followed by dinner 17:45-22:00. The source's session
numbers are preserved, including the jump from Session 9 to Session 11.

The supplied Word file is bundled unchanged as
`ietf/fgtida/paris_agenda_2026_v06.docx`. Its introduction says "Version 0.6".
The tracker archives this replacement as version 0.7 because the previous,
different Word file was already assigned archive version 0.6. Earlier files
and archives are preserved. The supplied file's contents are not changed.

Existing sessions are matched by topic, including both WG2 parts, to retain
their slides and minutes. Old unmatched sessions remain off the current
agenda with their documents retained. All 44 active Word hyperlinks appear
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
If version 0.7 is already occupied by different content, choose the next
increasing `--agenda-version X.Y`. Repeating an import of identical current
Word bytes does not create another archive version.

Review both days, the WG0 and WG2 links, each session's materials and the Word
download. Manually supplied agenda content is protected from automatic GitHub
source replacement by the existing import command.
