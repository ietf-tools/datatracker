# Paris Session 5 dispatch report

Report 2 and its Tuesday Session 13 link are described in
[the Tuesday agenda update](PARIS-DAY2-V07.md).

Report 1, version v0.10, is published in the FG-TIDA meetings repository:

[2026-11-30 Paris dispatch report 1 - contributions](https://github.com/FG-TIDA/meetings/blob/main/dispatch/2026-11-30-paris-dispatch-report-1-contributions-v0.10.md).

The filename includes the meeting's opening date; the heading includes both
30 November and 1 December 2026. The report body, authorship, version and
proposed dispatch decisions are retained as supplied. Publishing the report
does not apply contribution routing, adoption or approval decisions.

The report still quotes 11:30-12:00 for Session 5. The latest supplied agenda
schedules it at 11:15-11:45. The report's body is retained, and no session times
are changed by the linking command.

## Add the link on the live platform

After deploying this update, preview in Render > Datatracker web service > Shell:

```sh
python ietf/manage.py link_paris_dispatch_report --skip-checks
```

Apply:

```sh
python ietf/manage.py link_paris_dispatch_report --apply --skip-checks
```

This only appends the report link to the current Session 5 agenda note. It
preserves admin edits, scheduled times, slides, minutes and all other sessions.
Repeating it does not create duplicate references. The report appears under
the Session 5 agenda and **Show meeting materials > Documents**.

The reusable `update_paris_agenda` import also includes this reference, but a
full agenda import is not required to add this single report during the meeting.
The supplied v0.6 Word programme remains unchanged.
