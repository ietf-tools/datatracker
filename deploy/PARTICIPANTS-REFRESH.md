# Refresh a meeting participant list privately

The public table uses the supplied registration headings: **First name**,
**Last name**, **Organization**, **Country**, and **Reg. type**. All participants
remain on one sortable page. Onsite and Online totals use the published records.
On mobile, scroll the table horizontally to view all five columns.

## Prepare the authorized CSV

Keep the Excel workbook, participant CSV and database backups out of GitHub.
Use the privately prepared CSV, or export the registration worksheet as CSV
UTF-8 after reviewing duplicate entries and conflicting attendance choices.
Include these columns:

```csv
First name,Last name,Organization,Country,Reg. type
```

Registration type accepts Onsite, Online or Remote. A blank preserves existing
known attendance; new participants with a blank type remain unspecified.
Identical participant entries are deduplicated. Conflicting registration types
for the same identity stop the import with CSV row numbers for private review.
Additional columns, including email addresses, are ignored. No user accounts or
emails are created. Logs contain counts and row numbers, not participant names.

Earlier Full Name exports still work. The importer uses explicit first/last
names to match an earlier First Last or Last First record when organization and
country also match. Ambiguous matches stop and roll back the import. Names in
older records are never split by guessing.

## Deploy and transfer

1. Deploy the code containing the five-column table and updated importer.
2. Take the normal production database backup.
3. From the local checkout in PowerShell, transfer the reviewed CSV privately:

   ```powershell
   python deploy/upload_render_import.py --destination "RENDER_USER@ssh.frankfurt.render.com" --identity-file "$env:USERPROFILE\.ssh\fgtida_render_ed25519" --participants "C:\path\participants.csv"
   ```

   Replace the destination with only the `user@host` shown under Render >
   Connect > SSH, and select the existing SSH key and private CSV path.
   The helper checks file permissions and SHA-256 after transfer. The remote
   file is `/tmp/fgtida-import/participants.csv`. Re-upload after a deployment
   or restart if that temporary file no longer exists.

## Preview and apply the complete roster

In Render > Datatracker web service > Shell:

```sh
python ietf/manage.py import_fgtida_participants --meeting tida-2026-11-30-first-focus-group-meeting --csv /tmp/fgtida-import/participants.csv --publish --replace-public --skip-checks
```

Review the aggregate counts. With `--replace-public`, the CSV is the complete
public roster for this meeting: older participants absent from it are
unpublished, with their backend records retained. Other meetings are unchanged.
For a partial/additional list, omit `--replace-public`.

Apply the same reviewed plan:

```sh
python ietf/manage.py import_fgtida_participants --meeting tida-2026-11-30-first-focus-group-meeting --csv /tmp/fgtida-import/participants.csv --publish --replace-public --apply --skip-checks
```

Re-importing the same file retains matched record IDs and does not create
duplicate registrations. Verify the public headings, Onsite/Online totals,
sorting and attendance filters. Admin > Meeting participants can edit the
names, organization, country, attendance and publication status later.
