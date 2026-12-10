<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-5@12d9084 -->
## Summary
The AWS assist tutor’s `aws_assist` history is backed up to S3 before a destroy and restored into the next empty deploy database before the app starts. The change adds `backup.sh` and `restore.sh` under `aws-assist-ui/deploy`, wires them into `up.sh` and the deploy/destroy workflows, and covers the behaviour with offline tests and README documentation. It does not change the tutor’s schema, API, UI, authentication, or storage model.

## Behaviour
1. Given `S3_BUCKET` and `S3_AWS_REGION` are set and StatefulSet `litellm-db` with database `aws_assist` exists, when `aws-assist-ui/deploy/backup.sh` runs, then it streams a custom-format `pg_dump -U litellm -d aws_assist --format=custom --no-owner` from the `litellm-db` pod to `s3://<S3_BUCKET>/aws-assist-backups/aws_assist-<UTC %Y%m%dT%H%M%SZ>.dump` using `S3_AWS_REGION`.
2. Given the timestamped dump from criterion 1 is written, when `backup.sh` finishes, then it copies that same dump object to `s3://<S3_BUCKET>/aws-assist-backups/latest.dump`.
3. Given `backup.sh` successfully writes a timestamped dump and `latest.dump`, when it finishes, then its stdout contains only the two written object keys `aws-assist-backups/aws_assist-<UTC %Y%m%dT%H%M%SZ>.dump` and `aws-assist-backups/latest.dump`, one per line, and no other text.
4. Given `aws-assist-backups/` contains more than 10 timestamped `aws_assist-*.dump` objects, when `backup.sh` succeeds, then it deletes the oldest timestamped dumps so only the 10 newest remain and leaves `latest.dump` in place.
5. Given `aws-assist-backups/` contains 10 or fewer timestamped dumps, when `backup.sh` succeeds, then it deletes no timestamped dump.
6. Given `S3_BUCKET` or `S3_AWS_REGION` is missing or empty, when `backup.sh` runs, then it exits 2.
7. Given StatefulSet `litellm-db` is absent in namespace `llm`, when `backup.sh` runs, then it prints `nothing to back up` and exits 0.
8. Given StatefulSet `litellm-db` exists but database `aws_assist` is absent, when `backup.sh` runs, then it prints `nothing to back up` and exits 0.
9. Given `S3_BUCKET` and `S3_AWS_REGION` are set, `aws_assist` has no `learners` table (`SELECT to_regclass('public.learners') IS NULL`), and `s3://<S3_BUCKET>/aws-assist-backups/latest.dump` exists, when `aws-assist-ui/deploy/restore.sh` runs, then it pipes that object to `pg_restore -U litellm -d aws_assist --no-owner --role=aws_assist --exit-on-error` in the `litellm-db` pod.
10. Given the restore in criterion 9, when it runs, then it passes the `latest.dump` bytes unmodified to `pg_restore` with `--no-owner --role=aws_assist --exit-on-error`, preserving the dump’s object ownership and row-level-security statements.
11. Given `aws_assist` already has a `learners` table, when `restore.sh` runs, then it prints a non-empty reason that the `learners` table exists and exits 0 without invoking `pg_restore`.
12. Given `s3://<S3_BUCKET>/aws-assist-backups/latest.dump` does not exist, when `restore.sh` runs, then it prints a non-empty reason that no backup exists and exits 0 without invoking `pg_restore`.
13. Given `S3_BUCKET` is set, when `aws-assist-ui/deploy/up.sh` runs, then it executes `bash aws-assist-ui/deploy/restore.sh` after `aws-assist-ui/deploy/db.sh create` and before applying the Deployment.
14. Given `S3_BUCKET` is not set, when `up.sh` runs, then it does not execute `aws-assist-ui/deploy/restore.sh`.
15. Given `.github/workflows/deploy.yaml` is parsed, when the destroy job is inspected, then step `Back up AWS assist history` appears directly after `Update kubeconfig for EKS (tolerate a missing cluster)`.
16. Given the `Back up AWS assist history` step, when inspected, then it has `S3_BUCKET: ${{ env.S3_BUCKET }}`, `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}`, and run `bash aws-assist-ui/deploy/backup.sh || echo "::warning::AWS assist history was not backed up"`.
17. Given `backup.sh` exits non-zero in the destroy job, when the `Back up AWS assist history` step runs, then it emits `::warning::AWS assist history was not backed up` and does not fail the destroy job.
18. Given the `Back up AWS assist history` step is inserted, when the destroy job is inspected, then all existing destroy steps keep their relative order, and the step previously directly after `Update kubeconfig for EKS (tolerate a missing cluster)` is directly after `Back up AWS assist history`; in particular `Delete application resources …` remains directly followed by `Delete LiteLLM …`.
19. Given `.github/workflows/deploy.yaml` is parsed, when the deploy job is inspected, then the existing `Deploy AWS assist UI` step has `S3_BUCKET: ${{ env.S3_BUCKET }}` and `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}` in its `env`.
20. Given `aws-assist-ui/README.md` is read, when the suite checks it, then it contains a backup-and-restore section naming `aws-assist-ui/deploy/backup.sh`, `aws-assist-ui/deploy/restore.sh`, `S3_BUCKET`, and `S3_AWS_REGION`.
21. Given the offline test suite, when it runs, then it tests `backup.sh` and `restore.sh` with fake `kubectl` and fake `aws` that record arguments and stdin.
22. Given the offline test suite, when it runs, then it tests the deploy workflow’s step order and env additions from criteria 15–19.
23. Given the offline test suite, when it runs, then all pre-existing tests still pass.

## Interfaces
- `aws-assist-ui/deploy/backup.sh` — new executable shell script. Positional parameters: none. Environment: `S3_BUCKET` (string, required), `S3_AWS_REGION` (string, required). Process exit: `0` for a successful backup or `nothing to back up`, `2` when either required env var is missing or empty. Writes `aws-assist-backups/aws_assist-<UTC %Y%m%dT%H%M%SZ>.dump` and `aws-assist-backups/latest.dump`; on success stdout is only those two object keys.
- `aws-assist-ui/deploy/restore.sh` — new executable shell script. Positional parameters: none. Environment: `S3_BUCKET` and `S3_AWS_REGION`, the same names used by `backup.sh`. Process exit: `0` when it restores or skips. Checks `SELECT to_regclass('public.learners') IS NULL` and the existence of `aws-assist-backups/latest.dump`; runs `pg_restore -U litellm -d aws_assist --no-owner --role=aws_assist --exit-on-error` only when both conditions hold.
- `aws-assist-ui/deploy/up.sh` — changed executable shell script. No new positional parameters. New call `bash aws-assist-ui/deploy/restore.sh` when `S3_BUCKET` is set, placed after `aws-assist-ui/deploy/db.sh create` and before applying the Deployment.
- `.github/workflows/deploy.yaml` — destroy job new step `Back up AWS assist history`, directly after `Update kubeconfig for EKS (tolerate a missing cluster)`, with env `S3_BUCKET: ${{ env.S3_BUCKET }}`, `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}`, and run `bash aws-assist-ui/deploy/backup.sh || echo "::warning::AWS assist history was not backed up"`.
- `.github/workflows/deploy.yaml` — existing step `Deploy AWS assist UI` gains env `S3_BUCKET: ${{ env.S3_BUCKET }}` and `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}`.
- `aws-assist-ui/README.md` — new backup-and-restore section naming `aws-assist-ui/deploy/backup.sh`, `aws-assist-ui/deploy/restore.sh`, `S3_BUCKET`, and `S3_AWS_REGION`.
- New offline tests under `tests/` for `backup.sh` and `restore.sh` using fake `kubectl` and fake `aws` that record arguments and stdin; update `tests/test_gco_dev_sweep.py`, specifically `test_destroy_job_has_gco_dev_step_between_existing_steps`, for the new step after `Update kubeconfig for EKS (tolerate a missing cluster)`.

## Out of scope
- Backing up LiteLLM’s own data, other databases, or other namespaces.
- Scheduled or continuous backups beyond the pre-destroy backup and restore-on-deploy.
- Restoring into a non-empty tutor database or merging histories.
- Changing the tutor’s schema, API, UI, authentication, or storage model.
- New GitHub secrets or variables; the existing `S3_BUCKET` and `S3_AWS_REGION` settings are reused.
- Any web framework or package changes.

## Open questions
None.
