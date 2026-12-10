<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-5@10cdf8f -->
# Intent: AWS assist tutor history survives a destroy

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Learners and admins using the AWS assist tutor lose every conversation, answer and quiz-progress record when the cluster is destroyed, because the tutor's history lives only in the `aws_assist` database in the shared `litellm-db` Postgres. That makes destroy-and-redeploy cycles unsafe for real study history and forces learners to start over. The cost is lost learning continuity and a database that cannot be safely torn down without data loss.

## Outcome
Tutor history is preserved across a destroy and redeploy: before a destroy, the `aws_assist` database is backed up to S3, and on the next deploy the latest backup is restored into the newly empty database before the app starts and creates empty tables. The deploy area under `aws-assist-ui/deploy` provides this backup and restore behavior, and the deploy/destroy workflows invoke it using the existing S3 settings.

## Done when
- With required `S3_BUCKET` and `S3_AWS_REGION`, `backup.sh` writes a timestamped custom-format dump and `latest.dump` for `aws_assist` to S3, keeps only the newest 10 timestamped dumps, and prints only the object names; missing env exits 2, and a missing `litellm-db` or `aws_assist` database prints “nothing to back up” and exits 0.
- `restore.sh` restores `latest.dump` into `aws_assist` only when the `learners` table is absent and the object exists, otherwise prints why it skipped and exits 0; restored tables are owned by `aws_assist` with row-level security enabled and forced.
- `up.sh` runs the restore after `db.sh create` and before the Deployment when `S3_BUCKET` is set.
- The destroy job runs the backup directly after the kubeconfig step and treats failure as a warning, while the existing destroy-step order remains; the deploy job’s `Deploy AWS assist UI` step receives `S3_BUCKET` and `S3_AWS_REGION`.
- Tests cover both scripts with fake `kubectl` and `aws`, the workflow step order, and the README section.
- The existing tests still pass.

## Not in scope
- Backing up LiteLLM’s own data, other databases, or other namespaces.
- Scheduled or continuous backups beyond the pre-destroy backup and restore-on-deploy.
- Restoring into a non-empty tutor database or merging histories.
- Changing the tutor’s schema, API, UI, authentication, or storage model.
- New GitHub secrets or variables; the existing S3 settings are reused.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor.md#rules-for-every-piece`
- `docs/aws-assist-tutor.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-tutor.md#done`
- `docs/aws-assist-tutor.md#piece-5`

