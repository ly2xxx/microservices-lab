<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-3@cb351ca -->
## Approach
Add one smoke script, one manually dispatched workflow, and one pytest module that proves the workflow text and smoke-script behaviour; reuse every existing gco-dev platform script unchanged, keep secrets only in `env:` blocks, and split the workflow into common/down, up build/start, and summary phases so each review gate is small and testable offline.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A developer can dispatch `.github/workflows/gco-dev.yaml` with `action` (`up`/`down`, default `up`), `gco_ref` (default `main`) and `ttl_hours` (default `8`); it uses per-actor concurrency without cancellation, `contents: read`, and one `instance` job with a 30-minute timeout. | 1, 2, 3 | 2 |
| An `up` run rejects an invalid TTL or missing `GCO_DEV_ADMIN_TOKEN` before building, preflights the cluster and `gco` ECR repository before building, tags the image with the namespace and 12-character gco commit, starts only that developer's instance with owner, expiry and optional Ollama settings, waits for the endpoint, and smoke-tests it. | 4–17 | 2, 3 |
| The `up` job summary gives the URL, namespace, gco ref and commit, UTC expiry, how to use admin pages with `GCO_DEV_ADMIN_TOKEN`, and how to destroy; secret values never appear in logs or the summary. | 18, 25 | 4 |
| A `down` run deletes the developer's namespace idempotently and writes a one-line summary. | 19, 20, 21 | 2, 3 |
| `scripts/gco-dev-smoke.sh <base url>` passes only when `/_stcore/health` is `ok` and `/` is HTTP 200 within 120 seconds and fails otherwise, and tests cover the workflow inputs/defaults/order/guards/secret handling/absence of `continue-on-error`, the smoke script with a fake `curl`, and `bash -n` for new scripts. | 22–28 | 1, 2, 3, 4 |
| The existing tests still pass. | 29 | 4 (final verification) |

## Phase 1: Smoke script

<!-- phase: 1 -->
<!-- targets: scripts/gco-dev-smoke.sh, tests/test_gco_dev_workflow.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, scripts/gco-dev-namespace.sh, scripts/verify-cluster.sh, scripts/wait-for-endpoint.sh, kubernetes/gco-dev.yaml -->

**Goal:** `scripts/gco-dev-smoke.sh` exits `0` only after `/_stcore/health` is `ok` and `/` is HTTP `200`, and its offline fake-`curl` tests pass.

**Changes:**
- `scripts/gco-dev-smoke.sh`: create an executable bash script with `#!/usr/bin/env bash` and `set -euo pipefail`.
  - If `$# -lt 1` or `${1:-}` is empty, print `usage: $0 <base url>` to stderr and exit `2`.
  - Set `base_url="${1%/}"`.
  - Read `SMOKE_TIMEOUT_SECONDS="${SMOKE_TIMEOUT_SECONDS:-120}"` and `SMOKE_INTERVAL_SECONDS="${SMOKE_INTERVAL_SECONDS:-5}"`; these are test seams and the defaults implement the 120-second limit.
  - Set `deadline=$((SECONDS + SMOKE_TIMEOUT_SECONDS))`.
  - Loop: `health="$(curl -fsS --max-time 10 "${base_url}/_stcore/health" 2>/dev/null || true)"`; `code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 "${base_url}/" 2>/dev/null || true)"`; default empty `code` to `000`.
  - Track `last="health='${health}' root_status='${code}'"`.
  - Exit `0` only when `health == "ok"` and `code == "200"`.
  - If `remaining=$((deadline - SECONDS))` is `<= 0`, print `gco dev smoke test failed: ${last}` to stderr and exit `1`.
  - Sleep `SMOKE_INTERVAL_SECONDS`, capped at `remaining`, before retrying.
- `tests/test_gco_dev_workflow.py`: create the pytest module with `REPO_ROOT = Path(__file__).resolve().parent.parent`, `SMOKE = REPO_ROOT / "scripts" / "gco-dev-smoke.sh"`, and a `run_smoke(tmp_path, monkeypatch, health, root_status, args=None, timeout="0")` helper.
  - The helper writes `tmp_path / "bin" / "curl"` as an executable whose last argument is read with `url="${@: -1}"`; `*/_stcore/health` prints `FAKE_HEALTH`, `*/` prints `FAKE_ROOT_STATUS`, other URLs print `000`.
  - Prepend `tmp_path / "bin"` to `PATH` with `monkeypatch.setenv`, set `SMOKE_TIMEOUT_SECONDS`, `SMOKE_INTERVAL_SECONDS=0`, `FAKE_HEALTH`, and `FAKE_ROOT_STATUS`, then run `["bash", str(SMOKE)] + args`.
  - No background processes or servers are started; `tmp_path` and `monkeypatch` teardown automatically.

**Definition of done:**
- [ ] `tests/test_gco_dev_workflow.py`, test `test_smoke_script_passes_when_health_ok_and_root_200`: fake `curl` returns health `ok` and root `200`; assert return code `0` and stderr empty.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_smoke_script_fails_when_health_not_ok`: fake health `not-ok`, root `200`, timeout env `0`; assert non-zero and stderr contains `gco dev smoke test failed` and `health='not-ok'`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_smoke_script_fails_when_root_not_200`: fake health `ok`, root `503`, timeout env `0`; assert non-zero and stderr contains `root_status='503'`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_smoke_script_requires_base_url`: run with no argument and with `""`; assert non-zero and stderr contains `usage:`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_smoke_script_passes_bash_syntax_check`: `subprocess.run(["bash", "-n", str(SMOKE)], capture_output=True)` returns `0`.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Dispatch workflow, common steps, and down

<!-- phase: 2 -->
<!-- targets: .github/workflows/gco-dev.yaml, tests/test_gco_dev_workflow.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, scripts/gco-dev-namespace.sh, scripts/verify-cluster.sh, scripts/wait-for-endpoint.sh, kubernetes/gco-dev.yaml, .github/workflows/deploy.yaml -->

**Goal:** A manually dispatched workflow exposes the required inputs and metadata, runs the common checkout/namespace/AWS/preflight/kubeconfig steps in order, and the `down` action deletes the namespace and writes a one-line summary.

**Changes:**
- `.github/workflows/gco-dev.yaml`: create the workflow with:
  - `name: gco dev`
  - `on.workflow_dispatch.inputs`:
    - `action`: `type: choice`, `options: [up, down]`, `default: up`, `required: true`.
    - `gco_ref`: `type: string`, `default: main`, `required: true`.
    - `ttl_hours`: `type: string`, `default: "8"`, `required: false`.
  - `concurrency: { group: gco-dev-${{ github.actor }} }`; no `cancel-in-progress`.
  - `permissions: { contents: read }`.
  - Top-level `env` with exactly:
    - `AWS_REGION: ${{ vars.AWS_REGION || secrets.AWS_REGION || 'eu-west-1' }}`
    - `EKS_CLUSTER_NAME: ${{ vars.EKS_CLUSTER_NAME || secrets.EKS_CLUSTER_NAME || 'flixtube' }}`
  - One job `instance` with `runs-on: ubuntu-latest`, `timeout-minutes: 30`, and job `env`:
    - `AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}`
    - `AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}`
  - Steps in this exact order:
    1. `Checkout repository`: `uses: actions/checkout@v4`.
    2. `Resolve namespace`: `run: echo "NAMESPACE=$(bash scripts/gco-dev-namespace.sh "${{ github.actor }}")" >> "$GITHUB_ENV"`.
    3. `Configure AWS credentials`: `uses: aws-actions/configure-aws-credentials@v4` with `with: aws-access-key-id: ${{ env.AWS_ACCESS_KEY_ID }}`, `aws-secret-access-key: ${{ env.AWS_SECRET_ACCESS_KEY }}`, `aws-region: ${{ env.AWS_REGION }}`.
    4. `Preflight cluster and gco ECR repository`: `run: ECR_REPOSITORIES=gco bash scripts/verify-cluster.sh`.
    5. `Update kubeconfig`: `run: aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"`.
    6. `Destroy instance`: `if: inputs.action == 'down'`, `env: NAMESPACE: ${{ env.NAMESPACE }}`, `run: bash scripts/gco-dev-down.sh`.
    7. `Summarise destroy`: `if: inputs.action == 'down'`, `run: echo "gco dev instance destroyed: ${NAMESPACE}" >> "$GITHUB_STEP_SUMMARY"`.
  - No `continue-on-error` key anywhere.
- `tests/test_gco_dev_workflow.py`: extend with `workflow_text()`, `steps(text)` using the existing `tests/test_deploy_workflow.py` regex `^      - name: (.+)$`, and a `run_text(block)` helper that returns the step text from its `run:` line through the end of the block.

**Definition of done:**
- [ ] `tests/test_gco_dev_workflow.py`, test `test_workflow_dispatch_inputs_and_defaults`: assert `action` is `type: choice`, has both `- up` and `- down`, default `up`; `gco_ref` is `type: string`, default `main`; `ttl_hours` is `type: string`, default `"8"`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_concurrency_is_per_actor_without_cancellation`: assert `group: gco-dev-${{ github.actor }}` is present and `cancel-in-progress` is absent from the workflow text.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_permissions_single_job_and_timeout`: assert `permissions:\n  contents: read`, exactly one job key under `jobs:` named `instance`, and `timeout-minutes: 30` inside that job.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_environment_matches_deploy`: assert both exact `AWS_REGION` and `EKS_CLUSTER_NAME` expressions are present.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_common_steps_run_in_order`: assert the text positions of `name: Checkout repository`, `name: Resolve namespace`, `name: Configure AWS credentials`, `name: Preflight cluster and gco ECR repository`, and `name: Update kubeconfig` strictly increase.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_namespace_step_writes_github_env`: assert the step contains `scripts/gco-dev-namespace.sh "${{ github.actor }}"`, `NAMESPACE=`, and `>> "$GITHUB_ENV"`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_aws_credentials_and_kubeconfig_steps`: assert the job env contains both `secrets.AWS_ACCESS_KEY_ID` and `secrets.AWS_SECRET_ACCESS_KEY`; the action uses `aws-actions/configure-aws-credentials@v4` with the three `env.` inputs; the kubeconfig step runs the exact `aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER_NAME"`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_preflight_uses_gco_ecr_repository`: assert the preflight step runs exactly `ECR_REPOSITORIES=gco bash scripts/verify-cluster.sh`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_down_runs_script_and_one_line_summary`: assert the destroy step has `if: inputs.action == 'down'`, env `NAMESPACE: ${{ env.NAMESPACE }}`, and run `bash scripts/gco-dev-down.sh`; assert the summary step has `if: inputs.action == 'down'`, exactly one `echo` line, mentions `gco dev instance destroyed: ${NAMESPACE}`, writes `$GITHUB_STEP_SUMMARY`, and contains no `secrets.`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_no_continue_on_error`: assert `"continue-on-error" not in workflow_text()`.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Up build, start, wait, and smoke

<!-- phase: 3 -->
<!-- targets: .github/workflows/gco-dev.yaml, tests/test_gco_dev_workflow.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, scripts/gco-dev-namespace.sh, scripts/verify-cluster.sh, scripts/wait-for-endpoint.sh, kubernetes/gco-dev.yaml, .github/workflows/deploy.yaml -->

**Goal:** For `action: up`, the workflow validates TTL and admin token before any gco build, checks out `ly2xxx/gco`, builds and pushes the namespaced 12-character-commit image, starts that developer's instance, waits for the endpoint, and smoke-tests it.

**Changes:**
- `.github/workflows/gco-dev.yaml`: after the `Summarise destroy` step, add these `if: inputs.action == 'up'` steps in order:
  1. `Validate up inputs`:
     - `env`: `TTL_HOURS: ${{ inputs.ttl_hours }}`, `ADMIN_TOKEN: ${{ secrets.GCO_DEV_ADMIN_TOKEN }}`.
     - `run`: reject empty/non-numeric TTL with `case "${TTL_HOURS:-}" in ''|*[!0-9]*)`, reject `<1` or `>72` with `[ "${TTL_HOURS}" -lt 1 ] || [ "${TTL_HOURS}" -gt 72 ]`, and reject empty `ADMIN_TOKEN` with `[ -z "${ADMIN_TOKEN:-}" ]`. Each failure prints one error line and exits `1`; never print the token value.
  2. `Checkout gco source`: `uses: actions/checkout@v4` with `repository: ly2xxx/gco`, `ref: ${{ inputs.gco_ref }}`, `path: gco-src`.
  3. `Resolve gco commit`: `commit="$(git -C gco-src rev-parse HEAD | cut -c1-12)"` and `echo "GCO_COMMIT=${commit}" >> "$GITHUB_ENV"`.
  4. `Login to Amazon ECR`: `id: login-ecr`, `uses: aws-actions/amazon-ecr-login@v2`.
  5. `Build and push gco image`:
     - `env`: `REGISTRY: ${{ steps.login-ecr.outputs.registry }}`, `NAMESPACE: ${{ env.NAMESPACE }}`, `GCO_COMMIT: ${{ env.GCO_COMMIT }}`.
     - `run`: `image="${REGISTRY}/gco:${NAMESPACE}-${GCO_COMMIT}"; docker build -t "$image" gco-src; docker push "$image"; echo "GCO_IMAGE=${image}" >> "$GITHUB_ENV"`.
  6. `Prepare instance settings`:
     - `env`: `NAMESPACE: ${{ env.NAMESPACE }}`, `TTL_HOURS: ${{ inputs.ttl_hours }}`.
     - `run`: `owner="${NAMESPACE#gco-}"`, `expires_at="$(( $(date +%s) + TTL_HOURS * 3600 ))"`, `expires_utc="$(date -u -d "@${expires_at}" +'%Y-%m-%d %H:%M:%S UTC')"`, then write `OWNER`, `EXPIRES_AT`, and `EXPIRES_UTC` to `$GITHUB_ENV`.
  7. `Start or update gco dev instance`:
     - `env`: `NAMESPACE: ${{ env.NAMESPACE }}`, `OWNER: ${{ env.OWNER }}`, `EXPIRES_AT: ${{ env.EXPIRES_AT }}`, `GCO_IMAGE: ${{ env.GCO_IMAGE }}`, `ADMIN_TOKEN: ${{ secrets.GCO_DEV_ADMIN_TOKEN }}`, `OLLAMA_API_KEY: ${{ secrets.GCO_OLLAMA_API_KEY }}`, `OLLAMA_MODEL: ${{ vars.GCO_OLLAMA_MODEL }}`.
     - `run: bash scripts/gco-dev-up.sh`.
  8. `Wait for LoadBalancer endpoint`:
     - `env`: `SERVICE: gco`, `NAMESPACE: ${{ env.NAMESPACE }}`, `TIMEOUT_SECONDS: "600"`.
     - `run`: `url="$(bash scripts/wait-for-endpoint.sh)"; echo "INSTANCE_URL=${url}" >> "$GITHUB_ENV"`.
  9. `Smoke test instance`: `env: INSTANCE_URL: ${{ env.INSTANCE_URL }}`; `run: bash scripts/gco-dev-smoke.sh "$INSTANCE_URL"`.
  - Keep every up-only step guarded with `if: inputs.action == 'up'`; keep the down steps guarded with `if: inputs.action == 'down'`.
- `tests/test_gco_dev_workflow.py`: extend with tests for the new up-only steps.

**Definition of done:**
- [ ] `tests/test_gco_dev_workflow.py`, test `test_up_guards_run_before_gco_checkout_and_are_up_only`: assert `Validate up inputs` has `if: inputs.action == 'up'`, contains `TTL_HOURS`, `ADMIN_TOKEN`, `1 to 72`, and `GCO_DEV_ADMIN_TOKEN`; assert its position is before `Checkout gco source`, which is before `Login to Amazon ECR`, which is before `Build and push gco image`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_preflight_runs_before_gco_build`: assert `Preflight cluster and gco ECR repository` appears before `Login to Amazon ECR` and `Build and push gco image`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_up_checkout_uses_requested_ref_and_path`: assert `Checkout gco source` has `if: inputs.action == 'up'`, `repository: ly2xxx/gco`, `ref: ${{ inputs.gco_ref }}`, and `path: gco-src`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_resolve_gco_commit_uses_12_character_sha`: assert the step runs `git -C gco-src rev-parse HEAD | cut -c1-12`, writes `GCO_COMMIT=`, and appends to `$GITHUB_ENV`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_ecr_login_and_image_tag_use_registry_namespace_and_commit`: assert `id: login-ecr` and `aws-actions/amazon-ecr-login@v2`; assert the build step uses `REGISTRY: ${{ steps.login-ecr.outputs.registry }}`, `NAMESPACE: ${{ env.NAMESPACE }}`, `GCO_COMMIT: ${{ env.GCO_COMMIT }}`, and contains `image="${REGISTRY}/gco:${NAMESPACE}-${GCO_COMMIT}"`, `docker build -t "$image" gco-src`, `docker push "$image"`, and `GCO_IMAGE=${image}`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_prepare_instance_settings_computes_owner_and_expiry`: assert `owner="${NAMESPACE#gco-}"`, `expires_at="$(( $(date +%s) + TTL_HOURS * 3600 ))"`, `EXPIRES_UTC`, and writes `OWNER=`, `EXPIRES_AT=`, `EXPIRES_UTC=` to `$GITHUB_ENV`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_up_script_env_contains_required_and_optional_values`: assert the start step has `if: inputs.action == 'up'` and exact env lines for `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN` from `secrets.GCO_DEV_ADMIN_TOKEN`, `OLLAMA_API_KEY` from `secrets.GCO_OLLAMA_API_KEY`, and `OLLAMA_MODEL` from `vars.GCO_OLLAMA_MODEL`; assert run `bash scripts/gco-dev-up.sh`; assert no condition requires Ollama values.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_wait_for_endpoint_before_smoke`: assert the wait step has `SERVICE: gco`, `NAMESPACE: ${{ env.NAMESPACE }}`, `TIMEOUT_SECONDS: "600"`, runs `bash scripts/wait-for-endpoint.sh`, and writes `INSTANCE_URL=` to `$GITHUB_ENV`; assert the smoke step runs `bash scripts/gco-dev-smoke.sh "$INSTANCE_URL"` and appears after the wait step.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_up_only_steps_are_guarded_in_phase_3`: assert each of `Validate up inputs`, `Checkout gco source`, `Resolve gco commit`, `Login to Amazon ECR`, `Build and push gco image`, `Prepare instance settings`, `Start or update gco dev instance`, `Wait for LoadBalancer endpoint`, and `Smoke test instance` has `if: inputs.action == 'up'`; assert `Destroy instance` and `Summarise destroy` still have `if: inputs.action == 'down'`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_up_steps_do_not_put_secrets_in_run_text`: for every up step block, assert `secrets.` is not inside `run_text(block)`.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Up summary and secret audit

<!-- phase: 4 -->
<!-- targets: .github/workflows/gco-dev.yaml, tests/test_gco_dev_workflow.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_gco_dev_platform.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, scripts/gco-dev-namespace.sh, scripts/verify-cluster.sh, scripts/wait-for-endpoint.sh, kubernetes/gco-dev.yaml, .github/workflows/deploy.yaml -->

**Goal:** A successful `up` run writes the required non-secret job summary, and every secret expression in the workflow is confined to `env:` blocks with no secret text in run blocks or summaries.

**Changes:**
- `.github/workflows/gco-dev.yaml`: after `Smoke test instance`, add `Write job summary` with `if: inputs.action == 'up'` and `env`:
  - `NAMESPACE: ${{ env.NAMESPACE }}`
  - `INSTANCE_URL: ${{ env.INSTANCE_URL }}`
  - `GCO_REF: ${{ inputs.gco_ref }}`
  - `GCO_COMMIT: ${{ env.GCO_COMMIT }}`
  - `EXPIRES_UTC: ${{ env.EXPIRES_UTC }}`
  - `run` appends to `$GITHUB_STEP_SUMMARY`: a `## gco dev instance` heading, `- URL: ${INSTANCE_URL}`, `- Namespace: ${NAMESPACE}`, `- gco ref: ${GCO_REF}`, `- gco commit: ${GCO_COMMIT}`, `- Expires (UTC): ${EXPIRES_UTC}`, the exact line `admin pages: add ?admin= and the GCO_DEV_ADMIN_TOKEN secret`, and `Destroy this instance by dispatching this workflow with action: down.`
  - No `secrets.` expression appears in this step.
- `tests/test_gco_dev_workflow.py`: extend with the final summary and secret-placement tests.

**Definition of done:**
- [ ] `tests/test_gco_dev_workflow.py`, test `test_up_summary_contains_required_details_and_destroy_hint`: assert `Write job summary` has `if: inputs.action == 'up'`, env keys `NAMESPACE`, `INSTANCE_URL`, `GCO_REF`, `GCO_COMMIT`, `EXPIRES_UTC`, writes `$GITHUB_STEP_SUMMARY`, contains the exact hint `admin pages: add ?admin= and the GCO_DEV_ADMIN_TOKEN secret`, contains `action: down`, and contains no `secrets.`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_secrets_expressions_are_only_in_env_blocks`: parse the workflow text and step blocks; assert every line containing `secrets.` belongs to an `env:` block, including top-level `AWS_REGION`/`EKS_CLUSTER_NAME`, job-level `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`, `Validate up inputs` `ADMIN_TOKEN`, and `Start or update gco dev instance` `ADMIN_TOKEN`/`OLLAMA_API_KEY`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_no_secrets_in_any_run_text_or_summary`: for every step block, assert `secrets.` does not appear inside `run_text(block)`; assert the up and down summary blocks contain no `secrets.`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_down_summary_is_one_line_and_has_no_secret`: assert `Summarise destroy` has exactly one `echo` line, writes `$GITHUB_STEP_SUMMARY`, contains `gco dev instance destroyed: ${NAMESPACE}`, and contains no `secrets.`.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_all_up_only_steps_are_guarded_including_summary`: assert every up-only step, now including `Write job summary`, has `if: inputs.action == 'up'`; assert `Destroy instance` and `Summarise destroy` still have `if: inputs.action == 'down'`.
- [ ] Final verification outside this phase's single-file Verify block: the full pytest suite and `npm --prefix video-streaming ci && npm --prefix video-streaming test` pass with the existing tests unchanged.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- GitHub Actions context/runtime semantics for `with: ${{ env.AWS_ACCESS_KEY_ID }}` and job-level secret env can differ from text tests; Phase 4’s secret-placement test catches text regressions, but only a real workflow run proves runtime credential wiring. Keep the exact job-env plus `env.` input pattern in the plan.
- The smoke script’s 120-second default is shortened only through `SMOKE_TIMEOUT_SECONDS` in tests; if that default or retry loop changes, Phase 1’s fake-`curl` failure tests catch it.
- Step names and `if:` lines are the contract for text tests; renaming a step in Phases 2–4 breaks the corresponding `steps()` lookup immediately.
- `date -u -d "@..."` assumes GNU `date` on `ubuntu-latest`; Phase 4’s summary test checks the workflow text, while a real run is the only runtime proof.
- Existing tests are frozen and untouched; Phase 4’s final verification, not the phase PR’s single-file Verify block, is what proves the whole existing suite remains green.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/009-gco-dev-instances-piece-3-start/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/009-gco-dev-instances-piece-3-start`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

