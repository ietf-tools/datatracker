# Upstream Datatracker security merges

FG-TIDA runs a fork of the IETF Datatracker with its own patches (`patch/`,
`ietf/fgtida/`). Upstream security fixes are not applied automatically.

- Dependabot opens weekly pull requests for Python, npm, Docker and GitHub
  Actions dependencies. Review and merge them after the tests pass.
- The **Upstream Datatracker review** workflow
  (`.github/workflows/upstream-review.yml`) opens an issue on the 1st of each
  month listing the upstream releases of the previous month, marking those
  whose notes mention security or a CVE.

For each listed release:

1. Read the release notes. Identify fixes to code FG-TIDA still uses (the
   FG-TIDA middleware and routing disable most upstream IETF features).
2. Merge or cherry-pick them on a branch, re-apply any conflicting
   `patch/` file, and run `ietf.fgtida` tests.
3. Record the result below, then close the issue.

| Date | Upstream release reviewed | Merged? | Notes |
|---|---|---|---|
| | | | |
