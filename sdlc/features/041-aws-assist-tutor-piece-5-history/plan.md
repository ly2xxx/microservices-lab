<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-5@42087d2 -->
## Approach
Add two offline-tested shell scripts under `aws-assist-ui/deploy`, call restore from `up.sh` only when `S3_BUCKET` is set, insert the backup-warning step into the destroy workflow while preserving step order, pass the S3 env into `Deploy AWS assist UI`, document the flow, and update the one existing regression test that pins the kubeconfig successor.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With required `S3_BUCKET` and `S3_AWS_REGION`, `backup.sh` writes a timestamped custom-format dump and `latest.dump` for `aws_assist` to S3, keeps only the newest 10 timestamped dumps, and prints only the object names; missing env exits 2, and a missing `litellm-db` or `aws_assist` database prints “nothing to back up” and exits 0. | 1–8 | 1 |
| `restore.sh` restores `latest.dump` into `aws_assist` only when the `learners` table is absent and the object exists, otherwise prints why it skipped and exits 0; restored tables are owned by `aws_assist` with row-level security enabled and forced. | 9–12 | 2 |
| `up.sh` runs the restore after `db.sh create` and before the Deployment when `S3_BUCKET` is set. | 13–14 | 3 |
| The destroy job runs the backup directly after the kubeconfig step and treats failure as a warning, while the existing destroy-step order remains; the deploy job’s `Deploy AWS assist UI` step receives `S3_BUCKET` and `S3_AWS_REGION`. | 15–19 | 4 |
| Tests cover both scripts with fake `kubectl` and `aws`, the workflow step order, and the README section. | 20–22 | 1, 2, 3, 4 |
| The existing tests still pass. | 23 | 1, 2, 3, 4 |

## Phase 1: backup script
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/deploy/backup.sh, tests/test_aws_assist_ui_backup.py -->
<!-- frozen: aws-assist-ui/deploy/up.sh, .github/workflows/deploy.yaml, aws-assist-ui/README.md, tests/test_aws_assist_ui_deploy.py, tests/test_gco_dev_sweep.py, tests/test_litellm_storage.py, tests/test_pod_inspector_deploy.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py -->

**Goal:** A reviewer can run `aws-assist-ui/deploy/backup.sh` with fake `kubectl` and `aws` and see the exact S3 keys, retention rule, exit codes and “nothing to back up” paths.

**Changes:**
- `aws-assist-ui/deploy/backup.sh`: create executable Bash script with `#!/usr/bin/env bash`, `set -euo pipefail`, no positional parameters.
  - Require non-empty `S3_BUCKET` and `S3_AWS_REGION`; if either is empty, write an error to stderr and `exit 2`.
  - Check `kubectl get statefulset litellm-db -n llm >/dev/null 2>&1`; on failure print exactly `nothing to back up` to stdout and `exit 0`.
  - Check database existence with `kubectl exec -n llm statefulset/litellm-db -c postgres -- psql -U litellm -d postgres -tA -c "SELECT 1 FROM pg_database WHERE datname = 'aws_assist'"`; if the trimmed output is not `1`, print exactly `nothing to back up` and `exit 0`.
  - Set `timestamp=$(date -u +%Y%m%dT%H%M%SZ)` and `key="aws-assist-backups/aws_assist-${timestamp}.dump"`.
  - Stream the dump with `kubectl exec -i -n llm statefulset/litellm-db -c postgres -- pg_dump -U litellm -d aws_assist --format=custom --no-owner | aws s3 cp - "s3://${S3_BUCKET}/${key}" --region "$S3_AWS_REGION" --quiet`.
  - Copy the same object to `s3://${S3_BUCKET}/aws-assist-backups/latest.dump` with `aws s3 cp "s3://${S3_BUCKET}/${key}" "s3://${S3_BUCKET}/aws-assist-backups/latest.dump" --region "$S3_AWS_REGION" --quiet`.
  - List with `listing=$(aws s3 ls "s3://${S3_BUCKET}/aws-assist-backups/" --region "$S3_AWS_REGION")`; parse only field 4 matching `^aws-assist-backups/aws_assist-[0-9]{8}T[0-9]{6}Z\.dump$`, sort ascending, and if count is greater than 10, delete the first `count - 10` keys with `aws s3 rm "s3://${S3_BUCKET}/${key}" --region "$S3_AWS_REGION" --quiet`. Never delete `latest.dump`.
  - On success, print only these two stdout lines, in this order: `$key` and `aws-assist-backups/latest.dump`. Redirect all `aws`/`kubectl` operational output away from stdout so the script’s stdout is exactly those two object keys on success.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_backup.py`, `test_backup_requires_bucket_and_region`: runs the script with `S3_BUCKET=""` and with `S3_AWS_REGION=""`; asserts return code `2` and no successful S3 upload.
- [ ] `tests/test_aws_assist_ui_backup.py`, `test_backup_prints_nothing_to_back_up_when_statefulset_missing`: fake `kubectl get statefulset litellm-db -n llm` exits 1; asserts return code `0`, stdout exactly `nothing to back up\n`, and no `aws s3 cp`.
- [ ] `tests/test_aws_assist_ui_backup.py`, `test_backup_prints_nothing_to_back_up_when_database_missing`: fake statefulset exists but the `pg_database` query prints nothing; asserts return code `0`, stdout exactly `nothing to back up\n`, and no `aws s3 cp`.
- [ ] `tests/test_aws_assist_ui_backup.py`, `test_backup_streams_custom_format_dump_copies_latest_and_prints_only_keys`: fake `kubectl` records the `pg_dump -U litellm -d aws_assist --format=custom --no-owner` arguments and writes fixture bytes `FAKE-DUMP` to stdout; fake `aws` records upload args, records upload stdin to `AWS_UPLOAD_STDIN`, and appends uploaded keys to its listing state. Assert return code `0`; stdout has exactly two lines matching `^aws-assist-backups/aws_assist-[0-9]{8}T[0-9]{6}Z\.dump$` and `^aws-assist-backups/latest\.dump$`; `AWS_UPLOAD_STDIN` equals `FAKE-DUMP`; AWS log contains the timestamped upload and the `latest.dump` copy with `--region eu-west-1`.
- [ ] `tests/test_aws_assist_ui_backup.py`, `test_backup_deletes_only_oldest_dumps_above_ten`: seed fake AWS listing with 12 old timestamped keys plus `latest.dump`; the upload appends the new timestamped key and `latest.dump`; assert `aws s3 rm` is called for the three oldest timestamped keys, never for the new key and never for `latest.dump`.
- [ ] `tests/test_aws_assist_ui_backup.py`, `test_backup_keeps_all_dumps_at_ten_or_fewer`: seed fake AWS listing with 9 old timestamped keys plus `latest.dump`; the upload makes 10 timestamped keys; assert no `aws s3 rm` occurs.
- [ ] Test teardown: no background processes; each test uses `tmp_path`, writes fake `kubectl` and `aws` as `0o755` files under `tmp_path/bin`, runs the script with `subprocess.run([...], cwd=repo_root, env=env, capture_output=True, text=True)`, and relies on pytest `tmp_path` cleanup. No network, no real AWS, no real Kubernetes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_backup.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: restore script
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/deploy/restore.sh, tests/test_aws_assist_ui_restore.py -->
<!-- frozen: aws-assist-ui/deploy/backup.sh, aws-assist-ui/deploy/up.sh, .github/workflows/deploy.yaml, aws-assist-ui/README.md, tests/test_aws_assist_ui_backup.py, tests/test_aws_assist_ui_deploy.py, tests/test_gco_dev_sweep.py, tests/test_litellm_storage.py, tests/test_pod_inspector_deploy.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py -->

**Goal:** A reviewer can run `aws-assist-ui/deploy/restore.sh` with fake `kubectl` and `aws` and see restore only in the empty-tutor case, with the exact `pg_restore` flags and unmodified dump bytes.

**Changes:**
- `aws-assist-ui/deploy/restore.sh`: create executable Bash script with `#!/usr/bin/env bash`, `set -euo pipefail`, no positional parameters.
  - If `S3_BUCKET` or `S3_AWS_REGION` is empty, print `S3_BUCKET and S3_AWS_REGION are required; skipping restore` and `exit 0`.
  - Check the learner table absence with `kubectl exec -n llm statefulset/litellm-db -c postgres -- psql -U litellm -d aws_assist -tA -c "SELECT to_regclass('public.learners') IS NULL"`. Capture stdout; only trimmed output `t` means restore is allowed. Otherwise print `learners table exists; skipping restore` and `exit 0`.
  - Check object existence with `aws s3 ls "s3://${S3_BUCKET}/aws-assist-backups/latest.dump" --region "$S3_AWS_REGION"`. If the output is empty, print `no backup at aws-assist-backups/latest.dump; skipping restore` and `exit 0`.
  - Restore with exactly: `aws s3 cp "s3://${S3_BUCKET}/aws-assist-backups/latest.dump" - --region "$S3_AWS_REGION" --quiet | kubectl exec -i -n llm statefulset/litellm-db -c postgres -- pg_restore -U litellm -d aws_assist --no-owner --role=aws_assist --exit-on-error`.
  - On success, print `restored aws-assist-backups/latest.dump` to stdout. Do not add transforms, filters or newline changes to the streamed dump bytes.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_restore.py`, `test_restore_pipes_latest_dump_unmodified_to_pg_restore_with_owner_and_rls_flags`: fake `kubectl` returns `t` for the `to_regclass` query, captures `pg_restore` stdin to `PG_RESTORE_STDIN`, and logs args; fake `aws s3 ls` returns a non-empty `latest.dump` line; fake `aws s3 cp ... -` writes exactly `RESTORE-BYTES`. Assert return code `0`; `PG_RESTORE_STDIN == "RESTORE-BYTES"`; kubectl log contains `pg_restore -U litellm -d aws_assist --no-owner --role=aws_assist --exit-on-error`; stdout contains `restored aws-assist-backups/latest.dump`.
- [ ] `tests/test_aws_assist_ui_restore.py`, `test_restore_skips_when_learners_table_exists`: fake `kubectl` returns `f`; assert return code `0`, stdout contains `learners table exists; skipping restore`, no `pg_restore`, and no `aws s3 cp`.
- [ ] `tests/test_aws_assist_ui_restore.py`, `test_restore_skips_when_latest_dump_missing`: fake `kubectl` returns `t`; fake `aws s3 ls` returns empty; assert return code `0`, stdout contains `no backup at aws-assist-backups/latest.dump; skipping restore`, no `pg_restore`.
- [ ] `tests/test_aws_assist_ui_restore.py`, `test_restore_skips_when_required_env_missing`: run with `S3_BUCKET=""`; assert return code `0`, a non-empty skip reason, and no `pg_restore`.
- [ ] Test teardown: same `tmp_path/bin` fake-command pattern as Phase 1; use `subprocess.run` with no background threads, no network, no real Postgres, no real AWS.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_restore.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: restore during up.sh
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/deploy/up.sh, tests/test_aws_assist_ui_up_restore.py -->
<!-- frozen: aws-assist-ui/deploy/backup.sh, aws-assist-ui/deploy/restore.sh, .github/workflows/deploy.yaml, aws-assist-ui/README.md, tests/test_aws_assist_ui_backup.py, tests/test_aws_assist_ui_restore.py, tests/test_aws_assist_ui_deploy.py, tests/test_gco_dev_sweep.py, tests/test_litellm_storage.py, tests/test_pod_inspector_deploy.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py -->

**Goal:** A reviewer can see `up.sh` invoke `restore.sh` after `db.sh create` and before the Deployment apply only when `S3_BUCKET` is non-empty.

**Changes:**
- `aws-assist-ui/deploy/up.sh`: after the existing `aws-assist-ui/deploy/db.sh create` invocation and before the first apply/envsubst step that creates the `aws-assist-ui` Deployment, insert exactly:
  ```bash
  if [ -n "${S3_BUCKET:-}" ]; then
    bash aws-assist-ui/deploy/restore.sh
  fi
  ```
  Do not change any existing argument, image, ConfigMap, Secret or rollout command. Do not move existing deploy steps.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_up_restore.py`, `test_up_runs_restore_after_db_create_and_before_deployment_when_bucket_set`: create fake `kubectl` and `aws` under `tmp_path/bin`; run `bash aws-assist-ui/deploy/up.sh` from repo root with `cwd=repo_root`, `PATH=tmp_path/bin:$PATH`, `AWS_ASSIST_UI_IMAGE=example.com/aws-assist-ui:test`, `LITELLM_MASTER_KEY=test-master-key`, `S3_BUCKET=test-bucket`, `S3_AWS_REGION=eu-west-1`, `REGIONS=eu-west-1`, `LITELLM_DB_EXISTS=1`, `KUBECTL_LOG`, `AWS_LOG` and `PG_RESTORE_STDIN` path env vars. Fake `kubectl` logs args, drains non-`pg_restore` stdin, returns `t` for `SELECT to_regclass`, captures `pg_restore` stdin, and exits 0 for applies/rollouts. Fake `aws` returns a non-empty `latest.dump` listing and writes `RESTORE-BYTES` for `s3 cp ... -`. Assert return code `0`; log order shows a db-create `kubectl exec ... psql` line before the restore `to_regclass` line, then `pg_restore`, then at least one `apply` line after `pg_restore`; `PG_RESTORE_STDIN == "RESTORE-BYTES"`.
- [ ] `tests/test_aws_assist_ui_up_restore.py`, `test_up_skips_restore_when_bucket_unset`: run the same `up.sh` setup with `S3_BUCKET=""`; assert return code `0`, no `pg_restore` in the kubectl log, and no `aws s3 cp` restore call.
- [ ] Test teardown: fake commands are plain files under `tmp_path/bin`; no servers, no background processes, no network; `subprocess.run` waits for `up.sh` to finish.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_up_restore.py tests/test_aws_assist_ui_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: workflow, docs and pinned order test
<!-- phase: 4 -->
<!-- targets: .github/workflows/deploy.yaml, aws-assist-ui/README.md, tests/test_aws_assist_ui_history.py, tests/test_gco_dev_sweep.py -->
<!-- frozen: aws-assist-ui/deploy/backup.sh, aws-assist-ui/deploy/restore.sh, aws-assist-ui/deploy/up.sh, tests/test_aws_assist_ui_backup.py, tests/test_aws_assist_ui_restore.py, tests/test_aws_assist_ui_up_restore.py, tests/test_aws_assist_ui_deploy.py, tests/test_litellm_storage.py, tests/test_pod_inspector_deploy.py, tests/test_eks_cleanup.py, tests/test_deploy_workflow.py -->

**Goal:** The repository’s deploy/destroy workflows and README visibly document and invoke the backup/restore behaviour without changing existing step names or step order.

**Changes:**
- `.github/workflows/deploy.yaml`: in the `destroy` job, directly after the step named `Update kubeconfig for EKS (tolerate a missing cluster)`, insert the step:
  ```yaml
  - name: Back up AWS assist history
    env:
      S3_BUCKET: ${{ env.S3_BUCKET }}
      S3_AWS_REGION: ${{ env.S3_AWS_REGION }}
    run: bash aws-assist-ui/deploy/backup.sh || echo "::warning::AWS assist history was not backed up"
  ```
  Use the same indentation as adjacent destroy steps. Do not rename or reorder existing steps; the step previously directly after the kubeconfig step must now be directly after `Back up AWS assist history`.
- `.github/workflows/deploy.yaml`: in the deploy job’s existing `Deploy AWS assist UI` step, add to its `env:` block:
  ```yaml
  S3_BUCKET: ${{ env.S3_BUCKET }}
  S3_AWS_REGION: ${{ env.S3_AWS_REGION }}
  ```
- `aws-assist-ui/README.md`: add a section headed `## Backup and restore history` containing the literal strings `aws-assist-ui/deploy/backup.sh`, `aws-assist-ui/deploy/restore.sh`, `S3_BUCKET`, and `S3_AWS_REGION`, and explaining that the backup runs before destroy and restore runs before the Deployment when `S3_BUCKET` is set.
- `tests/test_gco_dev_sweep.py`: update `test_destroy_job_has_gco_dev_step_between_existing_steps` so the step directly after `Update kubeconfig for EKS (tolerate a missing cluster)` is `Back up AWS assist history`, and the step directly after `Back up AWS assist history` is the existing `Delete gco dev instances …` step. Keep the existing assertion that `Delete application resources …` follows the gco dev step.
- `tests/test_aws_assist_ui_history.py`: add text-based workflow tests using a helper that finds a job block by `^  <job>:` and a step block by `^\s{6}- name:`. Do not add PyYAML; scan the workflow text. Add README assertions.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_history.py`, `test_destroy_job_backs_up_history_after_kubeconfig_and_warns_on_failure`: parse `.github/workflows/deploy.yaml` as text; assert the destroy step order contains `Update kubeconfig for EKS (tolerate a missing cluster)` immediately followed by `Back up AWS assist history`, immediately followed by the existing step whose name starts with `Delete gco dev instances`; assert `Back up AWS assist history` block contains `S3_BUCKET: ${{ env.S3_BUCKET }}`, `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}`, `bash aws-assist-ui/deploy/backup.sh`, and `::warning::AWS assist history was not backed up`; assert the existing chain `Delete application resources …` directly followed by `Delete LiteLLM …` remains.
- [ ] `tests/test_aws_assist_ui_history.py`, `test_deploy_job_passes_s3_env_to_aws_assist_ui_step`: parse the deploy job; find the existing `Deploy AWS assist UI` step; assert its block contains `S3_BUCKET: ${{ env.S3_BUCKET }}` and `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}`.
- [ ] `tests/test_aws_assist_ui_history.py`, `test_readme_documents_backup_and_restore`: read `aws-assist-ui/README.md` from the working tree; assert it contains `## Backup and restore history`, `aws-assist-ui/deploy/backup.sh`, `aws-assist-ui/deploy/restore.sh`, `S3_BUCKET`, and `S3_AWS_REGION`.
- [ ] `tests/test_gco_dev_sweep.py`, `test_destroy_job_has_gco_dev_step_between_existing_steps`: updated expected order passes with `Back up AWS assist history` between the kubeconfig step and the gco dev deletion step.
- [ ] No new dependencies, no `yaml` import requirement, no network. Tests read only the working tree.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_history.py tests/test_gco_dev_sweep.py tests/test_litellm_storage.py tests/test_pod_inspector_deploy.py tests/test_eks_cleanup.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `backup.sh` stdout could be polluted by AWS CLI or kubectl progress, breaking “prints only the object names”. Phase 1’s exact-stdout test catches this.
- Retention parsing could delete the newest dump or `latest.dump`, or off-by-one at exactly 10. Phase 1’s >10 and <=10 tests catch both.
- `restore.sh` could corrupt dump bytes or omit `--no-owner --role=aws_assist --exit-on-error`; Phase 2 asserts exact stdin bytes and exact `pg_restore` arguments. Actual ownership/RLS is produced by the dump plus these flags; the offline tests lock the flags and byte-preserving pipe.
- `up.sh` could call restore before `db.sh create`, after the Deployment, or not at all without `S3_BUCKET`; Phase 3’s fake-command log order and unset-bucket test catch this.
- Inserting the workflow step could break the pinned `Update kubeconfig...` → `Delete gco dev instances` adjacency or the `Delete application resources` → `Delete LiteLLM` chain. Phase 4 and the existing pinned tests catch this.
- Text-based workflow tests depend on the current GitHub Actions indentation; if the file is reformatted, Phase 4 tests may need the same helper updated, not weakened.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/041-aws-assist-tutor-piece-5-history/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/041-aws-assist-tutor-piece-5-history`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

