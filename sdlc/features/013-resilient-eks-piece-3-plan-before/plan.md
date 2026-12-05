<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-3@017e034 -->
## Approach
Add a non-environment `plan` job that runs the existing pre-plan checks, writes and uploads `terraform/tfplan`, and makes `setup` download and apply only that artifact; pin Terraform to `1.10.5`, enable S3 state locking, and prove the workflow/backend changes with offline pytest checks plus the existing suite.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The workflow has a `plan` job named `Plan cluster (Terraform)` that runs before `setup` and only when the action is not `destroy`, has no environment, publishes the planned file as artifact `tfplan`, and reports diagnostics on failure. | 1, 2, 3, 4, 5, 6 | 1 |
| The `setup` job keeps its id and name and `environment: aws-setup`, requires `plan`, applies only the downloaded `tfplan`, and no longer plans. | 11, 12, 13, 14, 15 | 1 |
| The plan summary contains the full `terraform show -no-color tfplan` output under `### Terraform plan` and a `**Will be replaced (disruptive):** <address>` line for every resource whose planned actions include both delete and create. | 7, 8, 9, 10 | 1 |
| Terraform is pinned to 1.10.5 everywhere and `terraform/backend.hcl` sets `use_lockfile = true`. | 16, 17 | 1 |
| `tests/test_eks_plan_apply.py` verifies the job order and conditions (`plan` → `setup` → `deploy`), setup applying only the downloaded plan, the replacement filter on sample plan JSON, artifact names, version and lockfile. | 18 | 1 |
| The existing tests still pass. | 19 | 1 |

## Phase 1: Plan-before-apply workflow
<!-- phase: 1 -->
<!-- targets: .github/workflows/deploy.yaml, terraform/backend.hcl, tests/test_eks_plan_apply.py, tests/test_eks_preflight.py, tests/test_eks_cleanup.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_*.py, tests/test_wait_for_endpoint.py, scripts/**, .github/workflows/gco-dev*.yaml, kubernetes/**, video-streaming/**, s3-storage/**, terraform/*.tf -->

**Goal:** Add the `plan` job and make `setup` apply only its uploaded `tfplan`, with Terraform 1.10.5 and S3 state locking proven by offline tests.

**Changes:**
- `.github/workflows/deploy.yaml`: add a new job `plan` before `setup` with:
  - `name: Plan cluster (Terraform)`
  - `if: inputs.action != 'destroy'`
  - no `environment:` key
  - `defaults.run.working-directory: terraform`
  - steps in this exact order: `Checkout`, `Configure AWS credentials`, `Set up Terraform`, `Terraform init`, `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, `Reconcile node groups outside state`, `Terraform plan`, `Write Terraform plan summary`, `Upload Terraform plan`, `Diagnostics`.
- `.github/workflows/deploy.yaml`: for the `plan` job, copy the existing `Checkout`, `Configure AWS credentials`, `Terraform init`, `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, and `Reconcile node groups outside state` step definitions from the current `setup` job unchanged, preserving `uses`, `with`, `env`, `run`, `shell`, and any `id`. Move the `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, and `Reconcile node groups outside state` step definitions out of `setup` so they are not duplicated.
- `.github/workflows/deploy.yaml`: in the `plan` job, `Set up Terraform` uses `hashicorp/setup-terraform@v3` with `terraform_version: 1.10.5`; keep `terraform_wrapper: false` if it is present in the copied step. `Terraform init` runs `terraform init -backend-config=backend.hcl`. `Terraform plan` runs exactly `terraform plan -out=tfplan`.
- `.github/workflows/deploy.yaml`: add `Write Terraform plan summary` in the `plan` job with this exact `run` block, which writes the full untruncated show output and the replacement lines to the step summary:
```bash
{
  echo "### Terraform plan"
  echo
  terraform show -no-color tfplan
  terraform show -json tfplan | jq -r '(.resource_changes // [])[]? | select(((.change.actions // []) | index("delete")) != null and ((.change.actions // []) | index("create")) != null) | "**Will be replaced (disruptive):** \(.address)"'
} >> "$GITHUB_STEP_SUMMARY"
```
- `.github/workflows/deploy.yaml`: add `Upload Terraform plan` in the `plan` job with `uses: actions/upload-artifact@v4`, `with.name: tfplan`, `with.path: terraform/tfplan`, and `with.if-no-files-found: error`.
- `.github/workflows/deploy.yaml`: add `Diagnostics` as the last `plan` step with `run: bash ../scripts/eks-diagnostics.sh` and `if: failure()`. Do not use `cancelled()` in this job.
- `.github/workflows/deploy.yaml`: change `setup` to keep `name: Setup cluster (Terraform)`, `if: inputs.action != 'destroy'`, `timeout-minutes: 60`, and `environment: aws-setup`; add `needs: [plan]`; keep its `defaults.run.working-directory: terraform`.
- `.github/workflows/deploy.yaml`: set `setup` steps to exactly: `Checkout`, `Configure AWS credentials`, `Set up Terraform`, `Terraform init`, `Download Terraform plan`, `Terraform apply`, `Summary`, `Diagnostics`.
- `.github/workflows/deploy.yaml`: in `setup`, `Set up Terraform` uses `terraform_version: 1.10.5`; `Terraform init` runs `terraform init -backend-config=backend.hcl`; add `Download Terraform plan` with `uses: actions/download-artifact@v4`, `with.name: tfplan`, `with.path: terraform/`; keep `Terraform apply` as exactly `terraform apply -auto-approve tfplan`; keep `Summary` and keep the existing `Diagnostics` step last with its existing failure/cancelled condition.
- `.github/workflows/deploy.yaml`: remove `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, `Reconcile node groups outside state`, and `Terraform plan` from `setup`. `setup` must contain no `terraform plan` command.
- `.github/workflows/deploy.yaml`: keep `deploy: needs: [setup]` and `destroy: needs: [deploy]`; in `destroy`, change only `Set up Terraform` to `hashicorp/setup-terraform@v3` with `terraform_version: 1.10.5`. Leave all other destroy steps unchanged.
- `terraform/backend.hcl`: add `use_lockfile = true`; keep the existing `bucket`, `key`, `region`, and `encrypt` settings unchanged.
- `tests/test_eks_plan_apply.py`: create a pytest module with these helpers and no network, AWS, secrets, servers, threads, or manual steps:
  - `REPO_ROOT = Path(__file__).resolve().parents[1]`
  - `REPLACEMENT_JQ = r'(.resource_changes // [])[]? | select(((.change.actions // []) | index("delete")) != null and ((.change.actions // []) | index("create")) != null) | "**Will be replaced (disruptive):** \(.address)"'`
  - `def read(path: str) -> str` returning `(REPO_ROOT / path).read_text()`
  - `def workflow_text() -> str` returning `read(".github/workflows/deploy.yaml")`
  - `def job_block(text: str, job: str) -> str` using the same text-parsing pattern as `tests/test_eks_cleanup.py`
  - `def steps(block: str) -> list[str]` splitting on `^      - name: `
  - `def step_names(block: str) -> list[str]`
  - `def step_block(block: str, name: str) -> str`
  - `def step_containing(block: str, needle: str) -> str`
  - `def run_replacement_filter(plan: dict) -> str` calling `subprocess.run(["jq", "-r", REPLACEMENT_JQ], input=json.dumps(plan), text=True, capture_output=True, check=True).stdout`
- `tests/test_eks_plan_apply.py`: add tests `test_plan_job_has_name_condition_and_no_environment`, `test_job_dependencies_are_plan_setup_deploy`, `test_plan_job_steps_are_in_order_and_run_in_terraform`, `test_plan_writes_uploads_and_diagnoses`, `test_plan_summary_uses_full_show_and_replacement_filter`, `test_replacement_filter_reports_delete_create_in_any_order`, `test_replacement_filter_handles_no_replacements_and_empty_plan`, `test_setup_job_keeps_identity_needs_plan_and_exact_steps`, `test_setup_downloads_tfplan_and_applies_only_it`, `test_terraform_version_is_1105_everywhere`, and `test_backend_has_lockfile_and_keeps_existing_settings`.
- `tests/test_eks_preflight.py`: update `test_setup_preflight_steps_run_before_terraform_plan`, `test_resolve_node_instance_type_step_writes_github_env`, `test_resolve_node_instance_type_strips_console_quotes`, and `test_preflight_step_run_and_free_tier_env` to inspect `job_block(text, "plan")` instead of `job_block(text, "setup")`; keep their existing assertions about step order, `$GITHUB_ENV`, console quote stripping, `run`, and `FREE_TIER_ONLY`. Do not remove these tests.
- `tests/test_eks_cleanup.py`: update `test_setup_reconcile_step_runs_before_terraform_plan` and `test_state_nodegroups_jq_expression` to inspect `job_block(text, "plan")` for the `Reconcile node groups outside state` step; keep the existing jq-expression assertions. Leave `test_setup_diagnostics_is_last_and_conditional` unchanged because `setup` still has `Diagnostics` last.
- No dependency file changes: tests use only Python stdlib plus the `jq` executable already used by the workflow and CI image.

**Definition of done:**
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_job_has_name_condition_and_no_environment`: asserts `job_block(workflow_text(), "plan")` contains `name: Plan cluster (Terraform)`, `if: inputs.action != 'destroy'`, and no line matching `^    environment:`; no fixtures or teardown.
- [ ] `tests/test_eks_plan_apply.py`, test `test_job_dependencies_are_plan_setup_deploy`: asserts the `plan`, `setup`, and `deploy` job blocks appear in that order in the workflow text, `setup` contains `needs: [plan]`, `deploy` contains `needs: [setup]`, and `destroy` contains `needs: [deploy]`; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_job_steps_are_in_order_and_run_in_terraform`: asserts the `plan` job contains `defaults:\n      run:\n        working-directory: terraform`; `step_names(plan_block)[:9]` equals `["Checkout", "Configure AWS credentials", "Set up Terraform", "Terraform init", "Terraform validate", "Resolve node instance type", "Preflight node instance type", "Reconcile node groups outside state", "Terraform plan"]`; `len(step_names(plan_block)) == 12`; the last name is `Diagnostics`; and `step_block(plan_block, "Terraform plan")` contains `run: terraform plan -out=tfplan`; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_writes_uploads_and_diagnoses`: asserts `steps(plan_block)[9]` contains `terraform show -no-color tfplan`; `steps(plan_block)[10]` contains `uses: actions/upload-artifact@v4`, `name: tfplan`, and `path: terraform/tfplan`; and `step_block(plan_block, "Diagnostics")` contains `run: bash ../scripts/eks-diagnostics.sh` and `if: failure()`; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_summary_uses_full_show_and_replacement_filter`: finds the step containing `terraform show -no-color tfplan`, asserts it contains `### Terraform plan`, `terraform show -no-color tfplan` as an unpiped command, `terraform show -json tfplan | jq`, `REPLACEMENT_JQ`, and `$GITHUB_STEP_SUMMARY`; asserts it does not pipe `terraform show -no-color tfplan` to `head`, `tail`, or `cut`; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_replacement_filter_reports_delete_create_in_any_order`: runs `run_replacement_filter` with `resource_changes` containing actions `["delete", "create"]` and `["create", "delete"]` plus non-replacement entries; asserts output lines exactly `**Will be replaced (disruptive):** <address>` for the two replacement addresses in input order; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_replacement_filter_handles_no_replacements_and_empty_plan`: parametrizes over a plan with only `["update"]` actions, `{"resource_changes": []}`, and `{}`; asserts `run_replacement_filter(plan) == ""` and `jq` exits successfully; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_setup_job_keeps_identity_needs_plan_and_exact_steps`: asserts `setup` contains `name: Setup cluster (Terraform)`, `if: inputs.action != 'destroy'`, `timeout-minutes: 60`, `environment: aws-setup`, and `needs: [plan]`; `step_names(setup)` has length 8 with names `[:4] == ["Checkout", "Configure AWS credentials", "Set up Terraform", "Terraform init"]`, `names[5] == "Terraform apply"`, `names[6] == "Summary"`, `names[7] == "Diagnostics"`; `steps(setup)[4]` contains `uses: actions/download-artifact@v4`, `name: tfplan`, `path: terraform/`; and `setup` contains no `terraform plan` command; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_setup_downloads_tfplan_and_applies_only_it`: asserts `step_block(setup, "Terraform init")` contains `run: terraform init -backend-config=backend.hcl`, `step_block(setup, "Terraform apply")` contains `run: terraform apply -auto-approve tfplan`, and the `setup` block contains exactly one occurrence of `terraform apply`; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_terraform_version_is_1105_everywhere`: reads the workflow, asserts `len(re.findall(r"name: Set up Terraform", text)) == 3`, and `re.findall(r"terraform_version:\s*([^\s#]+)", text) == ["1.10.5"] * 3`; no fixtures.
- [ ] `tests/test_eks_plan_apply.py`, test `test_backend_has_lockfile_and_keeps_existing_settings`: reads `terraform/backend.hcl`, asserts `re.search(r"^use_lockfile\s*=\s*true\s*$", backend, re.MULTILINE)` matches, and asserts keys `bucket`, `key`, `region`, `encrypt` are still present with `^key\s*=` matches; no fixtures.
- [ ] `tests/test_eks_preflight.py`, tests `test_setup_preflight_steps_run_before_terraform_plan`, `test_resolve_node_instance_type_step_writes_github_env`, `test_resolve_node_instance_type_strips_console_quotes`, and `test_preflight_step_run_and_free_tier_env`: now inspect the `plan` job; keep the same assertions for order, GitHub env output, quote stripping, run text, and `FREE_TIER_ONLY`; no fixtures.
- [ ] `tests/test_eks_cleanup.py`, tests `test_setup_reconcile_step_runs_before_terraform_plan` and `test_state_nodegroups_jq_expression`: now inspect the `plan` job; keep the same reconcile-order and jq-expression assertions; no fixtures.
- [ ] Any other observable check: run the Verify command below from the repository root with no AWS, network, secrets, or running services.

**Verify:**
```bash
python -m pytest tests/ -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Moving `Terraform validate`, preflight, and reconcile steps from `setup` to `plan` breaks existing tests that still inspect `setup`; `tests/test_eks_preflight.py` and `tests/test_eks_cleanup.py` updates are required, and the Verify command runs them.
- Artifact paths are relative to the repository root for `actions/upload-artifact` and `actions/download-artifact`, not to `defaults.run.working-directory`; the tests assert `terraform/tfplan` and `terraform/`.
- A wrong or permissive jq filter could miss replacements or emit a bare header; the sample-plan and empty-plan tests prove the exact filter and empty output.
- The summary step could truncate output accidentally; the test asserts an unpiped `terraform show -no-color tfplan` and no `head`/`tail`/`cut` truncation.
- Terraform 1.10.5 and `use_lockfile = true` must agree; the version and backend tests catch a missed pin or missing lockfile.
- Existing destroy and deploy tests are pinned; the phase does not change those job structures except the destroy Terraform version, and the Verify command runs the pinned workflow tests.

## Open questions
None. Assumptions adopted from the spec: the plan-summary and artifact steps are identified by content/`uses` rather than step name; the jq filter uses the standard `terraform show -json` shape (`resource_changes[].change.actions` and `.address`); “everywhere” means every `Set up Terraform` step in `.github/workflows/deploy.yaml`; and existing tests that asserted `setup`’s moved pre-plan steps are updated to assert the same steps in the new `plan` job, without removing those tests.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/013-resilient-eks-piece-3-plan-before/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/013-resilient-eks-piece-3-plan-before`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

