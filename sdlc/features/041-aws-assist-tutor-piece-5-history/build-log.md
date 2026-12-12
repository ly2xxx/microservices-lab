# Build log: 041-aws-assist-tutor-piece-5-history

## Phase 1: backup script

- Files: `aws-assist-ui/deploy/backup.sh`, `tests/test_aws_assist_ui_backup.py` (PR #325).
- Verify: `python -m pytest tests/test_aws_assist_ui_backup.py -v` — passed (7). Whole suite: 1049.
- Deviations: `aws s3 ls s3://<bucket>/aws-assist-backups/` prints bare names in field 4, so retention matches
  `aws_assist-….dump` (the plan's regex included the prefix and would never delete); the fake `aws` lists like the
  real CLI. The header names "the restore script beside this one" (naming its path before phase 2 failed the path
  guard). Real check: Postgres 17 through a `kubectl` shim and a folder as S3 — stdout the two keys, 3 of 13 old dumps
  removed, `pg_restore --list` on `latest.dump` shows the 4 tables' data.

## Phase 2: restore script

- Files: `aws-assist-ui/deploy/restore.sh`, `tests/test_aws_assist_ui_restore.py` (PR #326).
- Verify: `python -m pytest tests/test_aws_assist_ui_restore.py -v` — passed (5). Whole suite: 1054.
- Deviations: `aws s3 ls` of a missing object exits 1, tolerated (`|| true`) so the script reaches its skip message.
  Real check: skips with tables present; after the database was dropped and re-created it restored and the store
  listed `alice`; skips without `S3_BUCKET`.

## Phase 3: restore during up.sh

- Files: `aws-assist-ui/deploy/up.sh`, `tests/test_aws_assist_ui_up_restore.py` (PR #327).
- Verify: the plan's block — passed (47). Whole suite: 1057.
- Deviations: none (one extra test: no restore without the LiteLLM Postgres).

## Phase 4: workflow, docs and pinned order test

- Files: `.github/workflows/deploy.yaml`, `aws-assist-ui/README.md`, `tests/test_aws_assist_ui_history.py`,
  `tests/test_gco_dev_sweep.py` (PR #328).
- Verify: the plan's block — passed (139). Whole suite: 1060.
- Deviations: none.
- Review follow-up (PRs #331, #332, #333): `backup.sh` tells "absent" (`--ignore-not-found -o name` empty: nothing to
  back up) from a failed probe (exit 1, so the destroy step warns) instead of skipping silently; `restore.sh` adds
  `--single-transaction` (checked on Postgres 17: a truncated dump fails and leaves the database empty, so the next
  deploy retries); the retention test's seeds are dated 2000 (clock-independent); the README says where the backup
  runs. Whole suite: 1061.
- Second review follow-up (PRs #335, #336): `restore.sh` stops (exit 1, so the deploy fails) when `aws s3 ls` fails
  with an error on stderr, instead of treating it as "no backup" (which would let the app create empty tables and
  every later deploy skip the restore); `backup.sh`'s retention listing is best effort once both objects are written.
  Whole suite: 1063.
- Not testable here: a real Destroy writing to the S3 bucket and the next Deploy restoring — closing checklist.
