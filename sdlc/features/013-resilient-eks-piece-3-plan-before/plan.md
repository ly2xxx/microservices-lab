<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/resilient-eks.md#rules-for-every-piece,docs/resilient-eks.md#facts-the-plan-must-not-guess,docs/resilient-eks.md#done,docs/resilient-eks.md#piece-3@93eda2c -->
## Approach
The smallest change is to pin Terraform to `1.10.5`, enable S3 native state locking, add a non-environment `plan` job that produces/uploads `tfplan` and writes the summary, then make `setup` wait for that plan and apply only the downloaded `tfplan`. The only existing tests that need updating are the ones that assert preflight/reconcile steps belong to `setup`; they move to the new `plan` job.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The workflow has a `plan` job named `Plan cluster (Terraform)` that runs before `setup` and only when the action is not `destroy`, has no environment, publishes the planned file as artifact `tfplan`, and reports diagnostics on failure. | 1, 2, 3, 4, 5, 6, 12 | Phase 2 |
| The `setup` job keeps its id and name and `environment: aws-setup`, requires `plan`, applies only the downloaded `tfplan`, and no longer plans. | 11, 13, 14, 15 | Phase 3 |
| The plan summary contains the full `terraform show -no-color tfplan` output under `### Terraform plan` and a `**Will be replaced (disruptive):** <address>` line for every resource whose planned actions include both delete and create. | 7, 8, 9, 10 | Phase 2 |
| Terraform is pinned to 1.10.5 everywhere and `terraform/backend.hcl` sets `use_lockfile = true`. | 16, 17 | Phase 1 |
| `tests/test_eks_plan_apply.py` verifies the job order and conditions (`plan` → `setup` → `deploy`), setup applying only the downloaded plan, the replacement filter on sample plan JSON, artifact names, version and lockfile. | 18 | Phase 3 |
| The existing tests still pass. | 19 | Phase 3 |

## Phase 1: Pin Terraform and enable state locking
<!-- phase: 1 -->
<!-- targets: .github/workflows/deploy.yaml, terraform/backend.hcl, tests/test_eks_plan_apply.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_eks_preflight.py, tests/test_gco_dev_sweep.py -->

**Goal:** Every existing `Set up Terraform` step in `deploy.yaml` uses `1.10.5`, and `backend.hcl` enables S3 state locking without changing the existing backend settings.

**Changes:**
- `.github/workflows/deploy.yaml`: in the existing `setup` and `destroy` jobs, change each `hashicorp/setup-terraform@v3` step’s `terraform_version` value to `1.10.5`. Keep `terraform_wrapper: false` and every other field unchanged. Do not add the `plan` job yet.
- `terraform/backend.hcl`: add `use_lockfile = true` after `encrypt = true`. Keep `bucket`, `key`, `region`, and `encrypt` exactly as they are.
- `tests/test_eks_plan_apply.py`: create the new pytest module with `from pathlib import Path`, `import re`, and a helper:
  ```python
  def read(path: str) -> str:
      return Path(path).read_text()
  ```
  Add the two tests listed in Definition of done. No production Python functions are added.

**Definition of done:**
- [ ] `tests/test_eks_plan_apply.py`, test `test_terraform_version_is_pinned_to_1_10_5`: proves spec behaviour 16. It reads `.github/workflows/deploy.yaml`, collects every `terraform_version:` value with `re.findall(r"terraform_version:\s*([^\s]+)", text)`, asserts at least two values exist at this phase, and asserts `set(versions) == {"1.10.5"}`. No teardown fixture is needed.
- [ ] `tests/test_eks_plan_apply.py`, test `test_backend_hcl_enables_s3_lockfile`: proves spec behaviour 17. It reads `terraform/backend.hcl`, asserts `"use_lockfile = true" in text`, and asserts a regex `^bucket\s*=`, `^key\s*=`, `^region\s*=`, and `^encrypt\s*=` match under `re.MULTILINE`. No teardown fixture is needed.
- [ ] Any other observable check: `python -m pytest tests/test_eks_plan_apply.py -v` collects and runs the new module.

**Verify:**
```bash
python -m pytest tests/test_eks_plan_apply.py::test_terraform_version_is_pinned_to_1_10_5 tests/test_eks_plan_apply.py::test_backend_hcl_enables_s3_lockfile -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Add the plan job and publish the plan
<!-- phase: 2 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_eks_plan_apply.py -->
<!-- frozen: terraform/backend.hcl, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_eks_preflight.py, tests/test_gco_dev_sweep.py -->

**Goal:** A new `plan` job runs before `setup`, checks out and configures Terraform, plans into `terraform/tfplan`, writes the full plan and replacement lines to the summary, uploads artifact `tfplan`, and runs diagnostics on failure.

**Changes:**
- `.github/workflows/deploy.yaml`: add a new `plan` job before `setup` under `jobs:` with exactly this shape. Copy the existing `Configure AWS credentials`, `Resolve node instance type`, `Preflight node instance type`, and `Reconcile node groups outside state` step blocks verbatim from the current `setup` job, including their `with:`, `env:`, and `run:` bodies.

```yaml
  plan:
    name: Plan cluster (Terraform)
    if: inputs.action != 'destroy'
    defaults:
      run:
        working-directory: terraform
    steps:
      - name: Checkout
        uses: actions/checkout@v4
      - name: Configure AWS credentials
        # copy the existing setup step block verbatim
      - name: Set up Terraform
        uses: hashicorp/setup-terraform@v3
        with:
          terraform_version: 1.10.5
          terraform_wrapper: false
      - name: Terraform init
        run: terraform init -backend-config=backend.hcl
      - name: Terraform validate
        run: terraform validate
      - name: Resolve node instance type
        # copy the existing setup step block verbatim
      - name: Preflight node instance type
        # copy the existing setup step block verbatim
      - name: Reconcile node groups outside state
        # copy the existing setup step block verbatim
      - name: Terraform plan
        run: terraform plan -out=tfplan
      - name: Publish plan summary
        run: |
          set -euo pipefail
          {
            echo "### Terraform plan"
            echo ""
            echo '```'
            terraform show -no-color tfplan
            echo '```'
            echo ""
            terraform show -json tfplan | jq -r '
              [(.resource_changes // [])[]
                | select(((.change.actions // []) | index("delete")) != null and ((.change.actions // []) | index("create")) != null)
                | "**Will be replaced (disruptive):** \(.address)"
              ][]'
          } >> "$GITHUB_STEP_SUMMARY"
      - name: Upload plan artifact
        uses: actions/upload-artifact@v4
        with:
          name: tfplan
          path: terraform/tfplan
      - name: Diagnostics
        if: failure()
        run: bash ../scripts/eks-diagnostics.sh
```

- `.github/workflows/deploy.yaml`: add `needs: [plan]` to the existing `setup` job. Do not remove any `setup` steps in this phase; Phase 3 removes the old planning steps.
- `tests/test_eks_plan_apply.py`: add line-based helpers copied or adapted from `tests/test_eks_cleanup.py`:
  ```python
  def job_block(text: str, job: str) -> str
  def step_names(block: str) -> list[str]
  def step_block(block: str, name: str) -> str
  def find_step_with(block: str, needle: str) -> str
  def run_script(step: str) -> str
  def write_fake_terraform(tmp_path: Path, plan_text: str, plan_json: dict) -> Path
  def run_plan_summary_step(tmp_path: Path, workflow: str, plan_text: str, plan_json: dict) -> str
  ```
  `job_block` finds a two-space jobs key such as `  plan:` and stops at the next two-space jobs key. `step_block` finds `      - name: <name>` and stops at the next `      - name:`. `find_step_with` returns the first step block containing `needle`. `run_script` extracts the body of `run: |` or an inline `run:`. `write_fake_terraform` writes an executable `terraform` that prints `$FAKE_PLAN_TEXT` for `show -no-color tfplan` and `$FAKE_PLAN_JSON` for `show -json tfplan`, and exits 1 for other arguments. `run_plan_summary_step` runs the extracted summary script with `subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=tmp_path, env=env, check=True, text=True, capture_output=True)`, with `PATH` prepended with the fake Terraform directory and `GITHUB_STEP_SUMMARY` pointing at a temp file; return that file’s text.

**Definition of done:**
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_job_condition_name_and_no_environment`: proves spec behaviours 1 and 2. It reads `plan = job_block(workflow_text(), "plan")`, asserts `"name: Plan cluster (Terraform)" in plan`, asserts `"if: inputs.action != 'destroy'" in plan`, and asserts `"environment:" not in plan`.
- [ ] `tests/test_eks_plan_apply.py`, test `test_job_order_plan_setup_deploy`: proves spec behaviour 12. It asserts `"needs: [plan]" in job_block(text, "setup")`, `"needs: [setup]" in job_block(text, "deploy")`, and `text.index("\n  plan:") < text.index("\n  setup:") < text.index("\n  deploy:")`.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_job_steps_in_order`: proves spec behaviour 3. It asserts `step_names(plan)` equals exactly `["Checkout", "Configure AWS credentials", "Set up Terraform", "Terraform init", "Terraform validate", "Resolve node instance type", "Preflight node instance type", "Reconcile node groups outside state", "Terraform plan", "Publish plan summary", "Upload plan artifact", "Diagnostics"]`.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_job_commands_and_artifact`: proves spec behaviours 4, 5, and 6. It asserts `run_script(step_block(plan, "Terraform plan")).strip() == "terraform plan -out=tfplan"`; uses `find_step_with(plan, "actions/upload-artifact@v4")` and asserts it contains `name: tfplan` and `path: terraform/tfplan`; and asserts the `Diagnostics` step contains `if: failure()` and `run: bash ../scripts/eks-diagnostics.sh`.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_summary_contains_full_plan_and_replacements`: proves spec behaviours 7 and 8. It uses sample `plan_text = "Plan: 2 to add, 0 to change, 2 to destroy."` and sample JSON containing two resources with actions `["delete", "create"]` and `["create", "delete"]`, plus non-matching resources. It extracts the summary step via `find_step_with(plan, "### Terraform plan")`, runs it through `run_plan_summary_step`, and asserts the summary contains `### Terraform plan`, contains the full `plan_text`, and contains exactly the two lines `**Will be replaced (disruptive):** <address>` in sample order.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_summary_replacement_filter_ignores_non_replacements`: proves spec behaviour 9. It uses resources whose `change.actions` are only `["create"]`, only `["delete"]`, `["update"]`, or `["no-op"]`; asserts no line starts with `**Will be replaced (disruptive):**` and the summary step exits successfully.
- [ ] `tests/test_eks_plan_apply.py`, test `test_plan_summary_handles_empty_resource_changes`: proves spec behaviour 10. It is parametrized with `{}` and `{"resource_changes": []}`; for both, asserts the summary step exits successfully and emits no `**Will be replaced (disruptive):**` line. Uses `tmp_path` fixtures only; no background processes or servers need teardown.
- [ ] `jq` is required by the summary step and its tests; it must be present on `PATH` in the verification environment.

**Verify:**
```bash
python -m pytest tests/test_eks_plan_apply.py tests/test_eks_preflight.py tests/test_eks_cleanup.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Apply only the downloaded plan in setup
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_eks_plan_apply.py, tests/test_eks_preflight.py, tests/test_eks_cleanup.py -->
<!-- frozen: terraform/backend.hcl, tests/test_deploy_workflow.py, tests/test_gco_dev_sweep.py -->

**Goal:** `setup` keeps its approval environment and id, waits for `plan`, downloads artifact `tfplan`, applies only `terraform apply -auto-approve tfplan`, and no longer validates, preflights, reconciles, or plans.

**Changes:**
- `.github/workflows/deploy.yaml`: keep the `setup` job’s `id: setup`, `name: Setup cluster (Terraform)`, `if: inputs.action != 'destroy'`, `timeout-minutes: 60`, `environment: aws-setup`, and `needs: [plan]`. Change its `steps:` list to exactly this order. Keep the existing `Configure AWS credentials` and `Summary` step blocks unchanged.
  ```yaml
        steps:
          - name: Checkout
            uses: actions/checkout@v4
          - name: Configure AWS credentials
            # keep the existing step block unchanged
          - name: Set up Terraform
            uses: hashicorp/setup-terraform@v3
            with:
              terraform_version: 1.10.5
              terraform_wrapper: false
          - name: Terraform init
            run: terraform init -backend-config=backend.hcl
          - name: Download plan artifact
            uses: actions/download-artifact@v4
            with:
              name: tfplan
              path: terraform/
          - name: Terraform apply
            run: terraform apply -auto-approve tfplan
          - name: Summary
            # keep the existing step block unchanged
          - name: Diagnostics
            if: failure() || cancelled()
            run: bash ../scripts/eks-diagnostics.sh
  ```
  Remove `Terraform validate`, `Resolve node instance type`, `Preflight node instance type`, `Reconcile node groups outside state`, and `Terraform plan` from `setup`. Ensure the setup block contains no `terraform plan` command.
- `tests/test_eks_plan_apply.py`: add the three setup tests listed in Definition of done.
- `tests/test_eks_preflight.py`: in `test_setup_preflight_steps_run_before_terraform_plan`, change the job selected with `job_block(text, "setup")` to `job_block(text, "plan")`, and assert `Resolve node instance type` and `Preflight node instance type` still appear before `Terraform plan`. If any other test in this file fetches `Resolve node instance type` or `Preflight node instance type` from the `setup` block, change it to fetch from the `plan` block. Keep `test_setup_job_timeout_is_60` checking `setup`.
- `tests/test_eks_cleanup.py`: in `test_setup_reconcile_step_runs_before_terraform_plan`, change the job selected with `job_block(text, "setup")` to `job_block(text, "plan")`. In `test_state_nodegroups_jq_expression`, ensure the `Reconcile node groups outside state` step is read from the `plan` job rather than `setup`. Keep `test_setup_diagnostics_is_last_and_conditional` checking `setup`, and keep all destroy tests unchanged.

**Definition of done:**
- [ ] `tests/test_eks_plan_apply.py`, test `test_setup_job_keeps_id_name_environment_and_needs_plan`: proves spec behaviour 11. It asserts the `setup` job block contains `name: Setup cluster (Terraform)`, `environment: aws-setup`, `needs: [plan]`, and `timeout-minutes: 60`.
- [ ] `tests/test_eks_plan_apply.py`, test `test_setup_job_steps_in_order_and_no_plan`: proves spec behaviours 13 and 15. It asserts `step_names(setup)` equals exactly `["Checkout", "Configure AWS credentials", "Set up Terraform", "Terraform init", "Download plan artifact", "Terraform apply", "Summary", "Diagnostics"]`, and asserts `"terraform plan" not in setup.lower()`.
- [ ] `tests/test_eks_plan_apply.py`, test `test_setup_downloads_and_applies_only_tfplan`: proves spec behaviours 14 and 15. It finds the download step via `find_step_with(setup, "actions/download-artifact@v4")` and asserts `name: tfplan` and `path: terraform/`; asserts `run_script(step_block(setup, "Terraform apply")).strip() == "terraform apply -auto-approve tfplan"`; and asserts there is no `Terraform plan` step.
- [ ] `tests/test_eks_preflight.py::test_setup_preflight_steps_run_before_terraform_plan` still passes after reading the `plan` job, proving the moved preflight steps remain before `Terraform plan`.
- [ ] `tests/test_eks_cleanup.py::test_setup_reconcile_step_runs_before_terraform_plan` and `tests/test_eks_cleanup.py::test_state_nodegroups_jq_expression` still pass after reading the reconcile step from the `plan` job.
- [ ] No fixture needs to start a server or background process; all workflow and Terraform assertions are text reads, and the summary test uses only `tmp_path` files and a short-lived subprocess.

**Verify:**
```bash
python -m pytest tests/test_eks_plan_apply.py tests/test_eks_preflight.py tests/test_eks_cleanup.py tests/test_deploy_workflow.py tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The plan-summary jq expression could fail on missing `resource_changes` or missing `change.actions`. Phase 2’s empty-input and non-replacement tests catch this.
- The artifact path could be wrong because `actions/upload-artifact` paths are relative to the workspace while the job defaults to `terraform/`. Phase 2 and Phase 3 assert upload `terraform/tfplan` and download into `terraform/`.
- S3 locking requires Terraform 1.10 or later. Phase 1 pins `1.10.5` and asserts every `terraform_version` value in `deploy.yaml`.
- Moving preflight and reconcile from `setup` can break existing tests that assert the old job location. Phase 3 updates only those assertions and its Verify block runs the affected existing test files.
- The `plan` job has no environment, so its `Configure AWS credentials` step must work with repository-level credentials/role. This is the approved design assumption; Phase 2 does not change the credentials step itself.

## Open questions
- The approved design does not name the plan-summary and artifact steps. Assumption: tests identify them by `run`/`uses` content and artifact name `tfplan`, not by step name.
- The approved design does not name the Terraform plan JSON field path. Assumption: use the standard `terraform show -json` shape, `resource_changes[].change.actions` and `resource_changes[].address`, and treat action order as irrelevant.
- “Terraform is pinned to 1.10.5 everywhere” is assumed to mean every `Set up Terraform` step in `.github/workflows/deploy.yaml`, not documentation or local examples.
- The piece intentionally moves preflight and reconcile from `setup` to `plan`, so existing tests that assert the old location are updated to read the `plan` job while keeping their other assertions. Assumption: this is the intended meaning of “existing tests still pass” after the intended workflow change.
- The no-environment `plan` job assumes its AWS credentials step can use repository-level secrets or role configuration. If those credentials are environment-scoped, the plan job would need a design change outside this approved scope.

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

