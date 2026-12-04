<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-4@f8aadbd -->
## Approach
Add one small Bash sweeper that lists labelled namespaces and deletes expired, invalid, missing-expiry, or `ALL=1` namespaces; add an hourly workflow around it; insert one destroy-job step; append the README section; and prove it all with a single pytest file extended across three reviewable phases, leaving production Python and existing tests untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `bash scripts/gco-dev-sweep.sh` lists namespaces labeled `app.kubernetes.io/part-of=gco-dev` and deletes those whose `gco-dev/expires-at` is missing, non-numeric, or at or before `NOW` (default `date +%s`), deletes every such namespace when `ALL=1`, prints one `deleted`/`kept` line per namespace with the reason, and exits 0 when there are none. | 1–9 | 1 |
| `.github/workflows/gco-dev-sweep.yaml` runs hourly on cron `17 * * * *` and by `workflow_dispatch`, uses `concurrency: gco-dev-sweep`, checks out and configures AWS credentials, treats a missing EKS cluster as a notice and success, and otherwise updates kubeconfig and runs the sweep. | 10–13, 16 | 2 |
| In `deploy.yaml`’s destroy job, a step named `Delete gco dev instances (releases their load balancers)` sits between `Update kubeconfig for EKS (tolerate a missing cluster)` and `Delete application resources (releases the LoadBalancer)` and runs `ALL=1 bash ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."`. | 14 | 3 |
| README has a `Personal gco instances` section covering up/down, `gco_ref`, `ttl_hours`, required `GCO_DEV_ADMIN_TOKEN`, optional `GCO_OLLAMA_API_KEY` and `GCO_OLLAMA_MODEL`, the need for the cluster to be up, the hourly sweep, and rough cost (each instance has its own load balancer, about $0.03/hour). | 15 | 3 |
| `tests/test_gco_dev_sweep.py` covers the sweep with a fake `kubectl` for expired, future, missing and non-numeric expiry, `ALL=1`, and no namespaces; covers the sweep workflow text; covers the destroy step’s position; and `tests/test_deploy_workflow.py` is unchanged. | 1–17 | 1, 2, 3 |
| `tests/test_deploy_workflow.py` is unchanged. | 18 | 1, 2, 3 |
| The existing tests still pass. | 19 | 3 |

## Phase 1: Sweep script and fake-kubectl tests
<!-- phase: 1 -->
<!-- targets: scripts/gco-dev-sweep.sh, tests/test_gco_dev_sweep.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, video-streaming/src/index.test.js -->

**Goal:** A reviewer can run `bash scripts/gco-dev-sweep.sh` against a fake `kubectl` and see exactly one correct `deleted`/`kept` line per namespace for expiry, `ALL=1`, and empty input.

**Changes:**
- `scripts/gco-dev-sweep.sh`: create an executable Bash script with `set -euo pipefail` and this exact body:
```bash
#!/usr/bin/env bash
#
# Deletes gco dev namespaces whose gco-dev/expires-at label is missing,
# non-numeric, or at or before NOW. ALL=1 deletes every listed namespace.
# Prints one line per listed namespace. Never prints Secret values.
#
set -euo pipefail

NOW="${NOW:-$(date +%s)}"
ALL="${ALL:-}"

namespaces="$(kubectl get namespaces -l app.kubernetes.io/part-of=gco-dev -o go-template='{{range .items}}{{.metadata.name}}{{"\t"}}{{index .metadata.labels "gco-dev/expires-at"}}{{"\n"}}{{end}}')"

if [ -z "${namespaces}" ]; then
  exit 0
fi

while IFS=$'\t' read -r namespace expires_at; do
  [ -n "${namespace}" ] || continue

  if [ "${ALL}" = "1" ]; then
    reason="ALL=1"
  elif [ -z "${expires_at}" ] || [ "${expires_at}" = "<no value>" ]; then
    reason="expiry is missing"
  elif ! [[ "${expires_at}" =~ ^[0-9]+$ ]]; then
    reason="expiry is non-numeric"
  elif [ "$((10#${expires_at}))" -le "$((10#${NOW}))" ]; then
    reason="expired at ${expires_at} (now ${NOW})"
  else
    printf '%s kept: expires at %s (now %s)\n' "${namespace}" "${expires_at}" "${NOW}"
    continue
  fi

  kubectl delete namespace "${namespace}" --ignore-not-found --wait=true --timeout=300s >/dev/null
  printf '%s deleted: %s\n' "${namespace}" "${reason}"
done <<< "${namespaces}"
```
- `tests/test_gco_dev_sweep.py`: create pytest helpers:
  - `repo_root() -> pathlib.Path` returning `Path(__file__).resolve().parents[1]`.
  - `read(path: str) -> str` returning `(repo_root() / path).read_text()`.
  - `run_sweep(tmp_path: Path, namespace_lines: list[str], env: dict[str, str] | None = None, now: str | None = None) -> subprocess.CompletedProcess`. It creates `tmp_path/bin/kubectl` executable, which appends `"$*"` to `FAKE_KUBECTL_LOG` and, for `$1 == get`, `cat`s `FAKE_KUBECTL_NAMESPACES`; for `$1 == delete`, exits 0; otherwise exits 1. It creates `tmp_path/bin/date` executable printing `FAKE_DATE_NOW` or `2000`. It prepends `tmp_path/bin` to `PATH`, writes `"\n".join(namespace_lines)` to the namespaces file, unsets `NOW` when `now is None`, sets `NOW` when provided, merges `env`, and runs `["bash", "scripts/gco-dev-sweep.sh"]` from `repo_root()` with `text=True`, `capture_output=True`, `check=False`.
  - No background processes are started; `tmp_path` owns all fake executables and files.

**Definition of done:**
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_deletes_expired_namespace`: proves spec 1 and 2. Input line `gco-expired\t2000`, `NOW=2000`; assert return code 0, stdout exactly `gco-expired deleted: expired at 2000 (now 2000)`, and the fake kubectl log contains `delete namespace gco-expired`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_keeps_future_namespace`: proves spec 1 and 3. Input line `gco-future\t3000`, `NOW=2000`; assert return code 0, stdout exactly `gco-future kept: expires at 3000 (now 2000)`, and the log does not contain `delete`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_deletes_namespace_with_missing_expiry`: proves spec 1 and 4. Input line `gco-missing\t<no value>`, `NOW=2000`; assert stdout exactly `gco-missing deleted: expiry is missing` and the log contains `delete namespace gco-missing`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_deletes_namespace_with_non_numeric_expiry`: proves spec 1 and 5. Input line `gco-bad\tsoon`, `NOW=2000`; assert stdout exactly `gco-bad deleted: expiry is non-numeric` and the log contains `delete namespace gco-bad`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_all_deletes_every_namespace`: proves spec 1 and 6. Input lines `gco-a\t1000` and `gco-b\t3000`, `ALL=1`, `NOW=2000`; assert both stdout lines contain `deleted: ALL=1` and the log contains both delete calls.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_no_namespaces_exits_zero`: proves spec 7. Empty namespace file; assert return code 0, stdout `""`, and no `delete` in the log.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_default_now_uses_date_plus_s`: proves spec 8. No `NOW`; `FAKE_DATE_NOW=2000`; input lines `gco-past\t1999` and `gco-future\t2001`; assert `gco-past deleted: expired at 1999 (now 2000)` and `gco-future kept: expires at 2001 (now 2000)`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_script_passes_bash_syntax_check`: proves spec 9. Run `subprocess.run(["bash", "-n", "scripts/gco-dev-sweep.sh"], cwd=repo_root(), check=True)`.
- [ ] Any other observable check: `git diff --exit-code sdlc/010-gco-dev-instances-piece-4-sweeper/approved -- tests/test_deploy_workflow.py` exits 0, proving spec 18 for this phase.

**Verify:**
```bash
git diff --exit-code sdlc/010-gco-dev-instances-piece-4-sweeper/approved -- tests/test_deploy_workflow.py
python -m pytest tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Hourly sweep workflow
<!-- phase: 2 -->
<!-- targets: .github/workflows/gco-dev-sweep.yaml, tests/test_gco_dev_sweep.py -->
<!-- frozen: scripts/gco-dev-sweep.sh, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, video-streaming/src/index.test.js -->

**Goal:** A reviewer can read the new workflow and see the required triggers, concurrency, AWS setup, missing-cluster notice/success path, and kubeconfig-plus-sweep success path, with no AWS secrets in `run:` blocks.

**Changes:**
- `.github/workflows/gco-dev-sweep.yaml`: create this exact workflow:
```yaml
name: gco dev sweep

on:
  schedule:
    - cron: '17 * * * *'
  workflow_dispatch:

concurrency: gco-dev-sweep

permissions:
  contents: read

env:
  AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}
  EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}

jobs:
  sweep:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Check EKS cluster
        id: cluster
        run: |
          if aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
            echo "exists=true" >> "$GITHUB_OUTPUT"
          else
            echo "::notice::EKS cluster '$EKS_CLUSTER_NAME' not found; skipping gco dev sweep."
            echo "exists=false" >> "$GITHUB_OUTPUT"
            exit 0
          fi

      - name: Update kubeconfig
        if: steps.cluster.outputs.exists == 'true'
        run: |
          aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"

      - name: Run gco dev sweep
        if: steps.cluster.outputs.exists == 'true'
        run: |
          bash ./scripts/gco-dev-sweep.sh
```
- `tests/test_gco_dev_sweep.py`: extend with helpers:
  - `workflow_text() -> str` returning `read(".github/workflows/gco-dev-sweep.yaml")`.
  - `run_blocks(text: str) -> list[str]`: iterate `text.splitlines()`; when a line matches `r"^\s+run: \|\s*$"`, start collecting the following lines whose indentation is greater than the `run:` line indentation; append each collected block. This extracts only `run: |` blocks.
  - Add the tests listed below.

**Definition of done:**
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_workflow_has_schedule_and_dispatch`: proves spec 10. Assert the workflow text contains `schedule:`, `cron: '17 * * * *'`, and `workflow_dispatch:`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_workflow_uses_concurrency`: proves spec 11. Assert `concurrency: gco-dev-sweep` is present.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_workflow_env_and_credentials`: proves spec 12. Assert the text contains `AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}`, `EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}`, `uses: actions/checkout@v4`, `uses: aws-actions/configure-aws-credentials@v4`, `aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}`, and `aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_workflow_missing_cluster_notice_and_success`: proves spec 13. Assert the text contains `aws eks describe-cluster --name "$EKS_CLUSTER_NAME" --region "$AWS_REGION"`, `::notice::`, and `exit 0`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_workflow_success_path_updates_kubeconfig_and_runs_sweep`: proves spec 13. Assert the text contains `aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"` and `bash ./scripts/gco-dev-sweep.sh`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_sweep_workflow_has_no_secret_expressions_in_run_blocks`: proves spec 16. Assert `run_blocks(workflow_text())` is non-empty and every block lacks `secrets.AWS_ACCESS_KEY_ID` and `secrets.AWS_SECRET_ACCESS_KEY`.
- [ ] Any other observable check: `git diff --exit-code sdlc/010-gco-dev-instances-piece-4-sweeper/approved -- tests/test_deploy_workflow.py` exits 0, proving spec 18 for this phase.

**Verify:**
```bash
git diff --exit-code sdlc/010-gco-dev-instances-piece-4-sweeper/approved -- tests/test_deploy_workflow.py
python -m pytest tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Destroy step, README, and full coverage
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, README.md, tests/test_gco_dev_sweep.py -->
<!-- frozen: scripts/gco-dev-sweep.sh, .github/workflows/gco-dev-sweep.yaml, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, video-streaming/src/index.test.js -->

**Goal:** A reviewer can see the destroy job deleting gco dev instances immediately before application resources, the README documenting personal instances, and the full pytest suite passing with `tests/test_deploy_workflow.py` unchanged.

**Changes:**
- `.github/workflows/deploy.yaml`: in the destroy job, insert exactly this step immediately after the step named `Update kubeconfig for EKS (tolerate a missing cluster)` and immediately before the step named `Delete application resources (releases the LoadBalancer)`:
```yaml
      - name: Delete gco dev instances (releases their load balancers)
        run: ALL=1 bash ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."
```
  Do not change any other deploy job or step.
- `README.md`: append this exact section at the end:
```markdown
## Personal gco instances

Run the **gco dev instance** workflow from the Actions tab to start or stop a
personal gco instance. Use `action: up` with a `gco_ref` (the gco commit or
branch to run) and `ttl_hours` (1-72, default 8) to create it, and
`action: down` to delete it.

The workflow requires the repository secret `GCO_DEV_ADMIN_TOKEN`. It can
optionally use the repository secret `GCO_OLLAMA_API_KEY` and the repository
variable `GCO_OLLAMA_MODEL`.

The EKS cluster must be up before you start an instance. An hourly sweep
deletes expired instances (and instances whose expiry label is missing or
invalid), so a forgotten instance does not keep its load balancer.

Each personal instance gets its own load balancer, so it costs roughly
$0.03/hour while it exists.
```
- `tests/test_gco_dev_sweep.py`: extend with helpers:
  - `step_names(text: str) -> list[str]` returning `re.findall(r"^\s*- name: (.+)$", text, re.MULTILINE)`.
  - `step_run_line(text: str, name: str) -> str`: find the block starting at `- name: <name>`, collect following lines indented at least 8 spaces, find the first stripped line starting with `run:`, and return the text after `run:` stripped. Raise `AssertionError` if no such run line exists.
  - `readme_section(text: str) -> str` returning `text[text.index("## Personal gco instances"):].split("\n## ", 1)[0]`.
  - Add the tests listed below.

**Definition of done:**
- [ ] `tests/test_gco_dev_sweep.py`, test `test_destroy_job_has_gco_dev_step_between_existing_steps`: proves spec 14. Read `.github/workflows/deploy.yaml`, get `step_names`, find index of `Update kubeconfig for EKS (tolerate a missing cluster)`, assert the next name is `Delete gco dev instances (releases their load balancers)` and the one after is `Delete application resources (releases the LoadBalancer)`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_destroy_gco_dev_step_has_exact_run_text`: proves spec 14. Assert `step_run_line(deploy_text, "Delete gco dev instances (releases their load balancers)") == 'ALL=1 bash ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."'`.
- [ ] `tests/test_gco_dev_sweep.py`, test `test_readme_has_personal_gco_instances_section`: proves spec 15. Extract the README section and assert it contains `**gco dev instance**`, `` `action: up` ``, `` `action: down` ``, `` `gco_ref` ``, `` `ttl_hours` ``, `` `GCO_DEV_ADMIN_TOKEN` ``, `` `GCO_OLLAMA_API_KEY` ``, `` `GCO_OLLAMA_MODEL` ``, `The EKS cluster must be up`, `hourly sweep`, `own load balancer`, and `$0.03/hour`.
- [ ] Any other observable check: `git diff --exit-code sdlc/010-gco-dev-instances-piece-4-sweeper/approved -- tests/test_deploy_workflow.py` exits 0, proving spec 18.
- [ ] Any other observable check: `python -m pytest tests -v` exits 0, proving spec 19 that the existing pytest suite still passes.

**Verify:**
```bash
git diff --exit-code sdlc/010-gco-dev-instances-piece-4-sweeper/approved -- tests/test_deploy_workflow.py
python -m pytest tests -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The real `kubectl` go-template may render a missing label as empty string or `<no value>`; Phase 1 handles both and its missing-expiry test uses `<no value>` to catch that path.
- YAML indentation could place the new destroy step in the wrong job or wrong order; Phase 3’s step-order and exact-run tests catch this.
- AWS secret expressions could accidentally land in a `run:` block; Phase 2’s `run_blocks` test catches this.
- The README section could miss a required term or the cost/load-balancer wording; Phase 3’s README section test catches this.
- `tests/test_deploy_workflow.py` could be edited accidentally; every phase’s `git diff --exit-code` check catches it.
- Other existing pytest tests could break due to the new file or environment assumptions; Phase 3’s `python -m pytest tests -v` catches this.

## Open questions
None. The plan fixes the previously open line wording, notice wording, and README cost wording as shown above.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/010-gco-dev-instances-piece-4-sweeper/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/010-gco-dev-instances-piece-4-sweeper`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

