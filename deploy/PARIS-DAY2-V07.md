# Paris Tuesday agenda and Dispatch Committee report 2

Tuesday **1 December 2026** follows the supplied Day 2 Word agenda v0.7.
Times are Paris local time (CET, UTC+1). The public table retains Time,
Location and Event. No editing or rescheduling notice is added to the agenda.

The four WG0 presentations (WG0-057, WG0-035, WG0-034 and WG0-027) are removed
from Monday's presentation notes and appear in Tuesday Session 20, 16:30-17:10.
Working methods moves from Monday Session 9 to Tuesday Session 21,
17:10-17:40. Feedback is Session 22, 17:40-18:00; dinner starts at 18:00.
WG8 is Session 19, 15:15-16:00. Other Tuesday times, speakers and document
references follow the supplied file, including the two WG1 contributions.

The consolidated downloadable Word agenda is bundled as
`ietf/fgtida/paris_agenda_2026_v08.docx`. It retains the remaining Monday
programme and contains the new Tuesday programme and both dispatch references.
It uses archive version **0.8**, preserving the different existing archive 0.7.
The two tables contain 30 timetable rows and 42 active document links.

## Apply to the live database after deployment

Deploying code alone does not update the live meeting records. After your normal
database/files backup, use the **Datatracker web service's Render Shell**.
Preview the targeted update first:

```bash
python ietf/manage.py update_paris_agenda --meeting tida-2026-11-30-first-focus-group-meeting --tuesday-update --bundled-agenda --skip-checks
```

Then apply it:

```bash
python ietf/manage.py update_paris_agenda --meeting tida-2026-11-30-first-focus-group-meeting --tuesday-update --bundled-agenda --apply --skip-checks
```

`--tuesday-update` protects other live Monday agenda edits and times. It removes
only the four numbered presentation blocks from the live Monday notes and
reschedules the existing Working methods session, retaining that session's ID,
slides, resources and minutes. The WG8 and Feedback sessions likewise retain
their existing records while their session numbers and times change.

The four WG0 document references are included in Tuesday's agenda and Documents
panel. Existing native material associations for those contributions and their
explicit supporting-material relations move to Tuesday. The verified WG0-035
deck (`session7parismeeting`) also moves. Resource uploads identified by the
four contribution references move by association, preserving file chunks,
checksums and security verdicts. Duncan Sparrell's terminology and separate
supply-chain/human-approval slide decks remain with their Monday sessions.
No document, contribution, version archive or uploaded file is deleted.

The import prints the number of document/resource associations moved. Review
Monday's remaining WG0 materials, Tuesday WG0 and Working methods, all source
Word links, and the Word download. Repeat imports do not create extra sessions,
material associations or an identical extra Word version. Unknown or conflicting
pinned material revisions require review rather than silently replacing them.

If the agenda document lookup is ambiguous, add
`--agenda-document agenda-fg-tida-first-meeting-2026-11-30` after checking its
existing identifier. If archive 0.8 is already occupied by different content,
select the next greater `--agenda-version X.Y`.

## Dispatch Committee report 2

The report is published beside report 1 in the existing meetings repository:

[Report 2 - Working Groups to discuss](https://github.com/FG-TIDA/meetings/blob/main/dispatch/2026-11-30-paris-dispatch-report-2-working-groups-v0.7.md)

Its supplied body is unchanged; the first heading includes the meeting dates,
following report 1's naming convention. Tuesday Session 13 links to it in the
agenda and Show meeting materials > Documents. The folder index lists both
reports. Publishing the report does not apply its proposed WG classifications,
contribution dispatch decisions or approvals to the database.

To import the full Report 2 as a native reading document and attach it to
Session 13 for Arnaud Taddei, run after deployment:

```bash
python ietf/manage.py import_paris_dispatch_report --apply --skip-checks
```

Omit `--apply` for a plan. The command downloads the reviewed immutable GitHub
snapshot, verifies its checksum, applies the usual file security checks, and
reuses an existing matching report. It creates no NWI/contribution or GitHub
writes and does not reschedule sessions. Repeat runs do not duplicate its
document, archive or material association. An existing different archive is
preserved for manual review.

The report appears in both **Show meeting materials > Documents** and **Slides**,
with a document/source icon in the session's agenda row. Clicking it opens the
full Markdown reading preview on Datatracker. It is not labelled as PDF or
PowerPoint; its original Markdown source remains scan-gated.
