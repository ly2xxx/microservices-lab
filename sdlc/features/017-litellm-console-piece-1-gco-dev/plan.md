<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#piece-1@ab43a5a -->
## Approach
Make the existing LiteLLM apply path deterministic and self-verifying first, then wire the gco dev gateway route around it, then document the route. The script and manifest gain namespace/Secret-first ordering, checksum rollout, unique smoke pod, startup probe, and tests; the workflow gains early secret/source checks, gateway deployment, and instance reachability; README gains the personal-instance gateway documentation.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A gateway-route `gco dev` run blocks early with the specified missing-secret guidance when either repository secret is empty, and with the specified unsupported-source guidance when the selected `gco` source has no `llm_route.py`. | 1, 2, 3, 4 | Phase 2 |
| A gateway-route run deploys or updates the gateway after checkout and, after the instance smoke test, verifies the instance can reach the gateway; failure exits 1 with the specified instance-cannot-reach error. | 5, 6, 14, 15, 16 | Phase 2 |
| The gateway apply path creates the `llm` namespace, applies the Secret before the manifest, uses a unique healthcheck pod per run, and waits for rollout; a changed key or model changes the config checksum and rolls the pods. | 7, 8, 9, 10, 13 | Phase 1 |
| The gateway Deployment has the required startup probe and checksum/config annotation, and the README’s personal gco instances section documents the `llm` input, gateway deployment, and two repository secrets. | 11, 12, 17 | Phase 1 (probe/annotation), Phase 3 (README) |
| The gateway tests cover the new apply order, unique healthcheck pod, checksum behavior, startup probe, replacement workflow checks, and allowed `LITELLM_OLLAMA_API_KEY` secret. | 18, 19, 20 | Phase 1 (script/manifest tests), Phase 2 (workflow replacement and allowed secret) |
| The existing tests still pass. | 21 | Phase 1, Phase 2, Phase 3 |

## Phase 1: Gateway apply path and manifest
<!-- phase: 1 -->
<!-- targets: scripts/litellm-up.sh, kubernetes/litellm.yaml, tests/test_litellm_gateway.py -->
<!-- frozen: tests/test_gco_dev_llm.py, tests/test_gco_dev_workflow.py, tests/test_deploy_workflow.py, .github/workflows/gco-dev.yaml, .github/workflows/deploy.yaml, README.md -->

**Goal:** The LiteLLM script applies namespace, Secret, manifest, rollout, and a unique healthcheck pod in that order, and the Deployment carries the checksum annotation and startup probe.

**Changes:**
- `scripts/litellm-up.sh`: keep the existing required-variable loop, model defaults, and `bash` strict mode. After the defaults, compute and export the checksum exactly as:
  ```bash
  : "${LITELLM_SCORECARD_MODEL:=gemma4:31b-cloud}"
  : "${LITELLM_SUMMARY_MODEL:=gemma4:31b-cloud}"
  export LITELLM_SCORECARD_MODEL LITELLM_SUMMARY_MODEL

  LITELLM_CONFIG_CHECKSUM="$(
    printf '%s\n%s\n%s\n%s\n' \
      "${LITELLM_SCORECARD_MODEL}" \
      "${LITELLM_SUMMARY_MODEL}" \
      "${LITELLM_MASTER_KEY}" \
      "${LITELLM_OLLAMA_API_KEY}" | sha256sum | cut -c1-16
  )"
  export LITELLM_CONFIG_CHECKSUM
  ```
  Replace the apply block, in this exact order, with:
  ```bash
  kubectl create namespace llm --dry-run=client -o yaml | kubectl apply -f -

  kubectl create secret generic litellm-secrets \
    --namespace llm \
    --from-literal=LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY}" \
    --from-literal=OLLAMA_API_KEY="${LITELLM_OLLAMA_API_KEY}" \
    --dry-run=client -o yaml | kubectl apply -f -

  envsubst '${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL} ${LITELLM_CONFIG_CHECKSUM}' < kubernetes/litellm.yaml | kubectl apply -f -

  kubectl rollout status deployment/litellm -n llm --timeout=300s

  healthcheck_pod="litellm-healthcheck-$(date +%s)-${RANDOM}"
  kubectl run "${healthcheck_pod}" \
    --namespace llm \
    --image=curlimages/curl:8.11.1 \
    --restart=Never \
    --rm \
    -i \
    --command -- curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness
  ```
  Remove the `kubectl delete pod litellm-healthcheck ...` line entirely. Keep the existing `set <name>` stderr + exit 2 behavior before any `kubectl` call.
- `kubernetes/litellm.yaml`: add the pod-template annotation under `Deployment/litellm` `.spec.template.metadata`:
  ```yaml
      annotations:
        checksum/config: "${LITELLM_CONFIG_CHECKSUM}"
  ```
  Add this `startupProbe` to the `litellm` container before `readinessProbe`:
  ```yaml
          startupProbe:
            httpGet:
              path: /health/liveliness
              port: 4000
            periodSeconds: 5
            failureThreshold: 60
  ```
  Keep the existing readiness/liveness probes, image digest, security context, resources, Service, and NetworkPolicy unchanged.
- `tests/test_litellm_gateway.py`: update the existing fake-`kubectl` tests. Rename/replace `test_script_defaults_models_and_applies_manifest_then_secret` with `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck`; add `test_script_secret_has_llm_namespace_and_expected_keys`; add `test_script_uses_unique_healthcheck_pod_names`; add `test_script_checksum_changes_with_model_or_key`; extend `test_manifest_deployment_probes` to assert `startupProbe`; add `test_manifest_deployment_has_checksum_annotation`. Use the existing `_run_litellm_up`, `_recorded_calls`, `document`, `deployment`, and `KEYS` helpers.

**Definition of done:**
- [ ] `tests/test_litellm_gateway.py`, test `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck`: run `_run_litellm_up(tmp_path, KEYS)` and assert recorded `kubectl` calls appear in this order: `create namespace llm --dry-run=client -o yaml`, namespace `apply -f -`, `create secret generic litellm-secrets --namespace llm ...`, Secret `apply -f -`, manifest `apply -f -`, `rollout status deployment/litellm -n llm --timeout=300s`, then `run litellm-healthcheck-...`; assert no call contains `delete pod litellm-healthcheck`. Proves spec 7 and 13.
- [ ] `tests/test_litellm_gateway.py`, test `test_script_secret_has_llm_namespace_and_expected_keys`: inspect the recorded `create secret generic litellm-secrets` args and assert `--namespace llm`, `--from-literal=LITELLM_MASTER_KEY=...`, and `--from-literal=OLLAMA_API_KEY=...`. Proves spec 8.
- [ ] `tests/test_litellm_gateway.py`, test `test_script_does_not_print_secret_values`: capture `stdout` and `stderr` from `_run_litellm_up` with non-empty fake keys and assert neither key value is present. Proves spec 9.
- [ ] `tests/test_litellm_gateway.py`, test `test_script_checksum_changes_with_model_or_key`: run twice with one changed model or key, read the recorded manifest stdin containing `checksum/config`, and assert the annotation value differs and equals `hashlib.sha256(f"{scorecard}\n{summary}\n{master}\n{ollama}\n".encode()).hexdigest()[:16]` for each run. Proves spec 10.
- [ ] `tests/test_litellm_gateway.py`, test `test_manifest_deployment_has_checksum_annotation`: parse `deployment()` and assert `checksum/config: "${LITELLM_CONFIG_CHECKSUM}"` is in the pod template metadata. Proves spec 11.
- [ ] `tests/test_litellm_gateway.py`, test `test_manifest_deployment_probes`: parse `deployment()` and assert the `litellm` container contains `startupProbe`, `httpGet.path: /health/liveliness`, `httpGet.port: 4000`, `periodSeconds: 5`, and `failureThreshold: 60`, while existing readiness/liveness probes remain. Proves spec 12.
- [ ] `tests/test_litellm_gateway.py`, test `test_script_passes_bash_syntax_check`: run `bash -n scripts/litellm-up.sh` and assert exit 0. Proves the script stays syntactically valid.
- [ ] All test processes use `tmp_path` and fake `kubectl` files only; no background threads, no cluster, no network, and no cleanup beyond pytest `tmp_path`.

**Verify:**
```bash
python -m pytest tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: gco dev gateway route
<!-- phase: 2 -->
<!-- targets: .github/workflows/gco-dev.yaml, tests/test_gco_dev_llm.py, tests/test_gco_dev_workflow.py -->
<!-- frozen: scripts/litellm-up.sh, kubernetes/litellm.yaml, tests/test_litellm_gateway.py, tests/test_deploy_workflow.py, .github/workflows/deploy.yaml, README.md -->

**Goal:** The gco dev gateway route validates secrets and source support early, deploys the gateway after checkout, and checks instance reachability after the smoke test with exact errors.

**Changes:**
- `.github/workflows/gco-dev.yaml`:
  - In `Validate up inputs`, keep the existing step condition and run-block validation. Add these env entries:
    ```yaml
        env:
          LLM_ROUTE: ${{ inputs.llm }}
          LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}
          LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}
    ```
    Prepend this one-line guard to the existing `run` block:
    ```bash
    if [ "${LLM_ROUTE}" != "direct" ] && { [ -z "${LITELLM_MASTER_KEY}" ] || [ -z "${LITELLM_OLLAMA_API_KEY}" ]; }; then echo "::error::Add the LITELLM_MASTER_KEY and LITELLM_OLLAMA_API_KEY repository secrets, or use llm: direct."; exit 1; fi
    ```
    Do not print secret values.
  - Delete the existing `Preflight LiteLLM gateway` step.
  - Insert this step immediately after `Checkout gco source`:
    ```yaml
          - name: Check gco supports LiteLLM
            if: inputs.action == 'up' && inputs.llm != 'direct'
            env:
              GCO_REF: ${{ inputs.gco_ref }}
            run: |
              if [ ! -f gco-src/llm_route.py ]; then
                echo "::error::gco ref ${GCO_REF} has no llm_route.py, so it cannot use LiteLLM; build a newer ref or use llm: direct."
                exit 1
              fi
    ```
  - Insert this step immediately after `Check gco supports LiteLLM`:
    ```yaml
          - name: Deploy LiteLLM gateway
            if: inputs.action == 'up' && inputs.llm != 'direct'
            env:
              LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}
              LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}
            run: bash ./scripts/litellm-up.sh
    ```
  - Insert this step immediately after `Smoke test instance`:
    ```yaml
          - name: Check instance reaches LiteLLM
            if: inputs.action == 'up' && inputs.llm != 'direct'
            run: |
              if ! kubectl exec -n "$NAMESPACE" deploy/gco -- python -c '
    import urllib.request
    urllib.request.urlopen("http://litellm.llm.svc.cluster.local:4000/health/liveliness", timeout=10)
    '; then
                echo "::error::The instance cannot reach the LiteLLM gateway."
                exit 1
              fi
    ```
    Keep `Write job summary` last and unchanged otherwise.
- `tests/test_gco_dev_llm.py`: remove `test_litellm_preflight_checks_deployment_and_has_failure_message`, `test_litellm_preflight_fails_only_without_the_deployment`, `test_direct_skips_litellm_preflight`, and `test_litellm_preflight_runs_after_kubeconfig_before_litellm_start`. Add a local `_step_names(text: str) -> list[str]` helper using `re.findall(r"(?m)^      - name: (.+)$", text)`. Add a local `_fake_kubectl(tmp_path: Path, exit_code: int = 0) -> tuple[Path, Path]` helper that writes an executable `kubectl` script recording `$*` to `$RECORD_FILE` and exiting with `exit_code`; return `(bin_dir, record_file)`. Add tests `test_validate_up_inputs_litellm_secret_guard`, `test_check_gco_supports_litellm_requires_file`, `test_gateway_steps_are_in_required_order`, `test_deploy_litellm_gateway_step_env_and_run`, `test_check_instance_reaches_litellm_succeeds_and_fails`, and `test_new_gateway_steps_are_up_and_litellm_only`.
- `tests/test_gco_dev_workflow.py`: in `test_secrets_expressions_are_only_in_env_blocks`, add `"LITELLM_OLLAMA_API_KEY"` to the allowed secrets set. Do not change the other tests in this file.

**Definition of done:**
- [ ] `tests/test_gco_dev_llm.py`, test `test_validate_up_inputs_litellm_secret_guard`: extract the actual one-line guard from `Validate up inputs` that contains `LLM_ROUTE` and `LITELLM_MASTER_KEY`, run it with `bash -c` under `LLM_ROUTE=litellm` for each missing-secret case and under `LLM_ROUTE=direct` with both empty. Assert gateway cases exit non-zero and print exactly `::error::Add the LITELLM_MASTER_KEY and LITELLM_OLLAMA_API_KEY repository secrets, or use llm: direct.`, and direct exits 0. Proves spec 1 and 2.
- [ ] `tests/test_gco_dev_llm.py`, test `test_check_gco_supports_litellm_requires_file`: extract and run the `Check gco supports LiteLLM` run block in `tmp_path` with `GCO_REF=feature/test`; with no `gco-src/llm_route.py` assert non-zero and exactly `::error::gco ref feature/test has no llm_route.py, so it cannot use LiteLLM; build a newer ref or use llm: direct.`; after creating `gco-src/llm_route.py` assert exit 0 and no error text. Proves spec 3 and 4.
- [ ] `tests/test_gco_dev_llm.py`, test `test_gateway_steps_are_in_required_order`: use `_step_names` and assert `Check gco supports LiteLLM` is immediately after `Checkout gco source`, `Deploy LiteLLM gateway` is immediately after `Check gco supports LiteLLM`, both precede `Start or update gco dev instance with LiteLLM`, `Check instance reaches LiteLLM` is immediately after `Smoke test instance`, `Preflight LiteLLM gateway` is absent, and `Write job summary` is last. Proves spec 5 and 14 ordering.
- [ ] `tests/test_gco_dev_llm.py`, test `test_deploy_litellm_gateway_step_env_and_run`: assert the step block contains `inputs.action == 'up'`, `inputs.llm != 'direct'`, `LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}`, `LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}`, and run text exactly `bash ./scripts/litellm-up.sh`. Proves spec 6.
- [ ] `tests/test_gco_dev_llm.py`, test `test_check_instance_reaches_litellm_succeeds_and_fails`: extract and run the `Check instance reaches LiteLLM` run block with a fake `kubectl` on `PATH` and `NAMESPACE=test-ns`; fake exit 0 asserts step exit 0; fake exit 1 asserts step exit 1 and exactly `::error::The instance cannot reach the LiteLLM gateway.`; assert recorded args contain `exec -n test-ns deploy/gco -- python -c`, `http://litellm.llm.svc.cluster.local:4000/health/liveliness`, and `timeout=10`. Proves spec 14, 15, and 16.
- [ ] `tests/test_gco_dev_llm.py`, test `test_new_gateway_steps_are_up_and_litellm_only`: for `Check gco supports LiteLLM`, `Deploy LiteLLM gateway`, and `Check instance reaches LiteLLM`, assert each block contains both `inputs.action == 'up'` and `inputs.llm != 'direct'`, so the direct route skips them.
- [ ] `tests/test_gco_dev_workflow.py`, test `test_secrets_expressions_are_only_in_env_blocks`: allowed set includes `LITELLM_OLLAMA_API_KEY`. Proves spec 20.
- [ ] Fake `kubectl` and temporary directories live under `tmp_path`; subprocesses are completed in-test; no background servers or network.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_llm.py tests/test_gco_dev_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Personal instance documentation
<!-- phase: 3 -->
<!-- targets: README.md, tests/test_readme_personal_instances.py -->
<!-- frozen: scripts/litellm-up.sh, kubernetes/litellm.yaml, .github/workflows/gco-dev.yaml, tests/test_litellm_gateway.py, tests/test_gco_dev_llm.py, tests/test_gco_dev_workflow.py -->

**Goal:** README’s `## Personal gco instances` section documents the `llm` input, gateway deployment, and the two repository secrets.

**Changes:**
- `README.md`: under `## Personal gco instances`, add exactly these bullets:
  ```markdown
  - `llm`: set to `direct` (default) or `litellm`. With `litellm`, the run deploys the LiteLLM gateway before starting the instance.
  - A `litellm` run deploys or updates the gateway with `scripts/litellm-up.sh` after checking out the `gco` source, then checks the instance can reach `http://litellm.llm.svc.cluster.local:4000/health/liveliness`.
  - Gateway runs require the repository secrets `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`; a missing secret fails the run with actionable guidance.
  ```
- `tests/test_readme_personal_instances.py`: new pytest file with `def read(path: Path) -> str`, `def personal_instances_section() -> str` that reads `README.md`, splits on `## Personal gco instances`, takes the text after it, and stops before the next `\n## ` heading. Add `test_readme_personal_instances_documents_litellm_route`.

**Definition of done:**
- [ ] `tests/test_readme_personal_instances.py`, test `test_readme_personal_instances_documents_litellm_route`: assert the `## Personal gco instances` section contains `` `llm` ``, `` `litellm` ``, `deploys the LiteLLM gateway`, `` `scripts/litellm-up.sh` ``, `http://litellm.llm.svc.cluster.local:4000/health/liveliness`, `` `LITELLM_MASTER_KEY` ``, and `` `LITELLM_OLLAMA_API_KEY` ``. Proves spec 17.
- [ ] The test reads only `README.md` from the repository root; no network, secrets, cluster, or background processes.

**Verify:**
```bash
python -m pytest tests/test_readme_personal_instances.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The checksum formula is easy to disagree on (newline separators, argument order). Phase 1’s `test_script_checksum_changes_with_model_or_key` and `test_manifest_deployment_has_checksum_annotation` catch a mismatch.
- `envsubst` omissions would leave literal `${LITELLM_CONFIG_CHECKSUM}` in the manifest. Phase 1’s manifest-stdin checksum assertion catches it.
- Unique healthcheck naming could regress to a fixed name. Phase 1’s order/name test and the no-fixed-delete assertion catch it.
- Workflow step adjacency can be broken by later edits. Phase 2’s `test_gateway_steps_are_in_required_order` catches it.
- Secrets could leak into `run` text while wiring the workflow. Phase 2’s `test_secrets_expressions_are_only_in_env_blocks` plus existing secret-text tests catch it.
- The `Check instance reaches LiteLLM` shell quoting could break the `python -c` argument. Phase 2’s fake-`kubectl` reachability tests catch it by inspecting recorded args.
- Existing generic workflow tests may pin step lists. Phase 2 Verify runs `tests/test_gco_dev_workflow.py` and would fail immediately if the workflow change conflicts.
- README text could be added outside the required section. Phase 3’s section-scoped test catches it.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/017-litellm-console-piece-1-gco-dev/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/017-litellm-console-piece-1-gco-dev`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

