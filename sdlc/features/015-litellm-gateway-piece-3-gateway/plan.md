<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-3@7aeaebf -->
## Approach
Add the private gateway in three reviewable steps: first the static Kubernetes manifest and text-based manifest tests, then the apply/smoke-test script with fake-`kubectl` tests, then the optional deploy-workflow step with workflow tests. No application code or existing tests change.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `kubernetes/litellm.yaml` defines the `llm` Namespace; a ConfigMap with the `scorecard-vision` and `summary` aliases; a one-replica Deployment using the pinned LiteLLM image with args `--config /app/config.yaml --port 4000`; a ClusterIP Service on port 4000; and a NetworkPolicy allowing ingress on 4000 only from namespaces labelled `app.kubernetes.io/part-of: gco-dev` and from `llm` itself. | 1, 2, 3, 8, 9 | Phase 1 |
| The LiteLLM Deployment mounts `litellm-config` read-only at `/app/config.yaml`, uses an emptyDir at `/tmp`, runs the pod as non-root, sets the container to a read-only root filesystem without privilege escalation, requests 100m/1Gi, limits memory to 1536Mi, and defines readiness and liveness probes. | 4, 5, 6, 7 | Phase 1 |
| `scripts/litellm-up.sh` requires `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`, applies the Secret and manifest with model aliases defaulting to `gemma4:31b-cloud`, waits for rollout, smoke-tests `/health/liveliness` from a short-lived pod in `llm`, and never prints the keys. | 10, 11, 12, 13, 14, 15 | Phase 2 |
| `.github/workflows/deploy.yaml` has a `Deploy LiteLLM gateway` step after `Deploy to EKS`, passes the two repo secrets in `env:`, and when `LITELLM_MASTER_KEY` is empty prints a notice and skips. | 16, 17 | Phase 3 |
| `tests/test_litellm_gateway.py` passes. | 18 | Phase 3 |
| The existing tests still pass. | 19 | Phase 3 |

## Phase 1: LiteLLM manifest and manifest tests
<!-- phase: 1 -->
<!-- targets: kubernetes/litellm.yaml, tests/test_litellm_gateway.py -->
<!-- frozen: .github/workflows/deploy.yaml, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_eks_cleanup.py, tests/test_eks_plan_apply.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py -->

**Goal:** `kubernetes/litellm.yaml` contains the complete, static private gateway objects and a pytest module proves every required field without needing a cluster.

**Changes:**
- `kubernetes/litellm.yaml`: create exactly these five documents. Use `app: litellm` as the Deployment/Service/NetworkPolicy pod label and NetworkPolicy name `litellm`. Keep `${LITELLM_SCORECARD_MODEL}` and `${LITELLM_SUMMARY_MODEL}` unexpanded in the ConfigMap so `scripts/litellm-up.sh` can render them.

```yaml
---
apiVersion: v1
kind: Namespace
metadata:
  name: llm
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: litellm-config
  namespace: llm
data:
  config.yaml: |
    model_list:
      - model_name: scorecard-vision
        litellm_params:
          model: ollama_chat/${LITELLM_SCORECARD_MODEL}
          api_base: https://ollama.com
          api_key: os.environ/OLLAMA_API_KEY
      - model_name: summary
        litellm_params:
          model: ollama_chat/${LITELLM_SUMMARY_MODEL}
          api_base: https://ollama.com
          api_key: os.environ/OLLAMA_API_KEY
    general_settings:
      master_key: os.environ/LITELLM_MASTER_KEY
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: litellm
  namespace: llm
  labels:
    app: litellm
spec:
  replicas: 1
  selector:
    matchLabels:
      app: litellm
  template:
    metadata:
      labels:
        app: litellm
    spec:
      securityContext:
        runAsNonRoot: true
      containers:
        - name: litellm
          image: ghcr.io/berriai/litellm@sha256:3c608333c550304e7fbfa2bcfc0cb9d6a901bba99d9b797d0ea1e3dcb268ed6f
          args:
            - --config
            - /app/config.yaml
            - --port
            - "4000"
          ports:
            - name: http
              containerPort: 4000
          envFrom:
            - secretRef:
                name: litellm-secrets
          securityContext:
            readOnlyRootFilesystem: true
            allowPrivilegeEscalation: false
          resources:
            requests:
              cpu: 100m
              memory: 1Gi
            limits:
              memory: 1536Mi
          readinessProbe:
            httpGet:
              path: /health/readiness
              port: 4000
          livenessProbe:
            httpGet:
              path: /health/liveliness
              port: 4000
          volumeMounts:
            - name: litellm-config
              mountPath: /app/config.yaml
              subPath: config.yaml
              readOnly: true
            - name: litellm-tmp
              mountPath: /tmp
      volumes:
        - name: litellm-config
          configMap:
            name: litellm-config
            items:
              - key: config.yaml
                path: config.yaml
        - name: litellm-tmp
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: litellm
  namespace: llm
  labels:
    app: litellm
spec:
  type: ClusterIP
  selector:
    app: litellm
  ports:
    - name: http
      port: 4000
      targetPort: 4000
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: litellm
  namespace: llm
spec:
  podSelector:
    matchLabels:
      app: litellm
  policyTypes:
    - Ingress
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              app.kubernetes.io/part-of: gco-dev
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: llm
      ports:
        - protocol: TCP
          port: 4000
```

- `tests/test_litellm_gateway.py`: create the pytest module with imports `re`, `subprocess`, `Path`, `pytest`. Define:
  - `REPO_ROOT = Path(__file__).resolve().parent.parent`
  - `MANIFEST = REPO_ROOT / "kubernetes" / "litellm.yaml"`
  - `def read(path: Path) -> str: return path.read_text(encoding="utf-8")`
  - `def manifest_documents(text: str) -> list[str]: return [part.strip() for part in re.split(r"(?m)^---\s*$", text) if part.strip()]`
  - `def document(text: str, kind: str, name: str) -> str` returning the first split document whose lines match `^kind: <kind>$` and `^  name: <name>$`, else raising `AssertionError(f"missing {kind}/{name}")`.
- Use textual assertions only; do not add PyYAML or any dependency.

**Definition of done:**
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_has_llm_namespace`: proves behaviour 1. Call `document(read(MANIFEST), "Namespace", "llm")` and assert `apiVersion: v1` and `name: llm` are present.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_configmap_aliases_and_master_key`: proves behaviour 2. Extract `ConfigMap/litellm-config`, assert `config.yaml: |` is present, exactly two `model_name:` lines, both `model_name: scorecard-vision` and `model_name: summary`, both `model: ollama_chat/${LITELLM_SCORECARD_MODEL}` / `${LITELLM_SUMMARY_MODEL}`, exactly two `api_base: https://ollama.com`, exactly two `api_key: os.environ/OLLAMA_API_KEY`, and `master_key: os.environ/LITELLM_MASTER_KEY`.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_deployment_replicas_image_args_and_secret`: proves behaviour 3. Extract `Deployment/litellm`, assert `replicas: 1`, the exact pinned image digest, the four args in order, `envFrom:`, `secretRef:`, and `name: litellm-secrets`.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_deployment_volumes_and_mounts`: proves behaviour 4. In `Deployment/litellm`, assert `mountPath: /app/config.yaml`, `subPath: config.yaml`, `readOnly: true`, ConfigMap volume `name: litellm-config`, `key: config.yaml`, `emptyDir: {}`, and `mountPath: /tmp`.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_deployment_security_contexts`: proves behaviour 5. Assert `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, and `allowPrivilegeEscalation: false`.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_deployment_resources`: proves behaviour 6. Assert regex `requests:\n\s+cpu: 100m\n\s+memory: 1Gi` and regex `limits:\n\s+memory: 1536Mi` in `Deployment/litellm`; assert no CPU limit line.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_deployment_probes`: proves behaviour 7. Assert readiness `httpGet`, `path: /health/readiness`, `port: 4000`; liveness `httpGet`, `path: /health/liveliness`, `port: 4000`.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_service_cluster_ip_and_selector`: proves behaviour 8. Extract `Service/litellm`, assert `type: ClusterIP`, selector `app: litellm`, `port: 4000`, `targetPort: 4000`.
- [ ] `tests/test_litellm_gateway.py`, `test_manifest_networkpolicy_ingress_rules`: proves behaviour 9. Extract `NetworkPolicy/litellm`, assert `podSelector` with `app: litellm`, `policyTypes` contains `Ingress`, exactly one `port:` line valued `4000`, `protocol: TCP`, `app.kubernetes.io/part-of: gco-dev`, and `kubernetes.io/metadata.name: llm`, with two `namespaceSelector:` entries.
- [ ] No test fixture teardown is needed; all tests read files only.

**Verify:**
```bash
python -m pytest tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: LiteLLM apply script and script tests
<!-- phase: 2 -->
<!-- targets: scripts/litellm-up.sh, tests/test_litellm_gateway.py -->
<!-- frozen: kubernetes/litellm.yaml, .github/workflows/deploy.yaml, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_eks_cleanup.py, tests/test_eks_plan_apply.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py -->

**Goal:** `scripts/litellm-up.sh` validates its two required keys, renders and applies the manifest and Secret, waits for rollout, smoke-tests health, never prints secrets, and is covered by fake-`kubectl` tests.

**Changes:**
- `scripts/litellm-up.sh`: create this exact executable shell script.

```bash
#!/usr/bin/env bash
#
# Applies the private LiteLLM gateway manifest and Secret, waits for rollout,
# then smoke-tests /health/liveliness from a short-lived pod. Never prints secrets.
#
# Required env: LITELLM_MASTER_KEY, LITELLM_OLLAMA_API_KEY
# Optional env: LITELLM_SCORECARD_MODEL, LITELLM_SUMMARY_MODEL
# Model defaults: gemma4:31b-cloud
#
set -euo pipefail

for name in LITELLM_MASTER_KEY LITELLM_OLLAMA_API_KEY; do
  if [ -z "${!name:-}" ]; then
    echo "set ${name}" >&2
    exit 2
  fi
done

: "${LITELLM_SCORECARD_MODEL:=gemma4:31b-cloud}"
: "${LITELLM_SUMMARY_MODEL:=gemma4:31b-cloud}"
export LITELLM_SCORECARD_MODEL LITELLM_SUMMARY_MODEL

envsubst '${LITELLM_SCORECARD_MODEL} ${LITELLM_SUMMARY_MODEL}' < kubernetes/litellm.yaml | kubectl apply -f -

kubectl create secret generic litellm-secrets \
  --namespace llm \
  --from-literal=LITELLM_MASTER_KEY="${LITELLM_MASTER_KEY}" \
  --from-literal=OLLAMA_API_KEY="${LITELLM_OLLAMA_API_KEY}" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl rollout status deployment/litellm -n llm --timeout=300s

kubectl run litellm-healthcheck \
  --namespace llm \
  --image=curlimages/curl \
  --restart=Never \
  --rm \
  -i \
  --command -- curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness
```

- `tests/test_litellm_gateway.py`: extend the module with imports `os` and `subprocess`. Add:
  - `SCRIPT = REPO_ROOT / "scripts" / "litellm-up.sh"`
  - `def _write_fake_kubectl(tmp_path: Path) -> Path` creating `tmp_path/bin/kubectl`, chmod `0o755`, with this body: record each call to `$RECORD_DIR/args-<n>.txt` using `printf '%s\n' "$*"`, store stdin for `apply -f -` in `$RECORD_DIR/stdin-<n>.yaml`, exit `1` when `${FAIL_ON:-}` is a grep `-F` match in `$*`, and for `create secret` print a minimal `apiVersion: v1 / kind: Secret / metadata: name: litellm-secrets` document before exiting `0`.
  - `def _run_litellm_up(tmp_path: Path, env: dict[str, str], fail_on: str | None = None) -> tuple[subprocess.CompletedProcess, Path]`: make `record_dir = tmp_path / "record"`, prepend fake kubectl dir to `PATH`, remove `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, `LITELLM_SCORECARD_MODEL`, `LITELLM_SUMMARY_MODEL` from the inherited env, inject `RECORD_DIR`, optional `FAIL_ON`, then run `subprocess.run(["bash", str(SCRIPT)], cwd=REPO_ROOT, env=env, text=True, capture_output=True)`. Return `(completed_process, record_dir)`.
  - `def _recorded_calls(record_dir: Path) -> list[dict[str, str]]`: read `count`, then return list entries with keys `args` and `stdin`.

**Definition of done:**
- [ ] `tests/test_litellm_gateway.py`, `test_script_requires_keys_before_kubectl` parametrized with `missing` in `("LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY")`: proves behaviour 10. Start from both keys set, delete `missing`, run `_run_litellm_up`, assert non-zero exit and `not (record_dir / "count").exists()`.
- [ ] `tests/test_litellm_gateway.py`, `test_script_defaults_models_and_applies_manifest_then_secret`: proves behaviours 11, 12, 14, 15. Run with `LITELLM_MASTER_KEY="master-secret"` and `LITELLM_OLLAMA_API_KEY="ollama-secret"`. Assert exit `0`; `len(_recorded_calls(record_dir)) == 5`; call 1 args contains `apply -f -`, stdin contains `kind: Namespace`, `name: llm`, and exactly two `model: ollama_chat/gemma4:31b-cloud`; no `${LITELLM_SCORECARD_MODEL}` or `${LITELLM_SUMMARY_MODEL}` remains. Call 2 args contains `create secret generic litellm-secrets`, `--namespace llm`, `--from-literal=LITELLM_MASTER_KEY=master-secret`, `--from-literal=OLLAMA_API_KEY=ollama-secret`, `--dry-run=client`, `-o yaml`. Call 3 args contains `apply -f -` and stdin contains `kind: Secret` and `name: litellm-secrets`. Call 4 args contains `rollout status deployment/litellm -n llm --timeout=300s`. Call 5 args contains `run litellm-healthcheck`, `--namespace llm`, `--image=curlimages/curl`, `--restart=Never`, `--rm`, `-i`, `curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness`.
- [ ] `tests/test_litellm_gateway.py`, `test_script_model_overrides` parametrized over `{"LITELLM_SCORECARD_MODEL": "score-only"}` and `{"LITELLM_SUMMARY_MODEL": "summary-only"}`: proves behaviour 11 for one override at a time. Assert call 1 stdin contains `ollama_chat/score-only` plus `ollama_chat/gemma4:31b-cloud`, or `ollama_chat/summary-only` plus `ollama_chat/gemma4:31b-cloud`, and no placeholder remains.
- [ ] `tests/test_litellm_gateway.py`, `test_script_does_not_print_secret_values`: proves behaviour 13. Run with unique values `master-unique-123` and `ollama-unique-456`; assert both are absent from `proc.stdout + proc.stderr`.
- [ ] `tests/test_litellm_gateway.py`, `test_script_fails_when_rollout_fails`: proves behaviour 14 failure path. Run with `fail_on="rollout status"`; assert non-zero exit.
- [ ] `tests/test_litellm_gateway.py`, `test_script_fails_when_smoke_test_fails`: proves behaviour 15 failure path. Run with `fail_on="litellm-healthcheck"`; assert non-zero exit.
- [ ] `tests/test_litellm_gateway.py`, `test_script_passes_bash_syntax_check`: proves script syntax. Run `subprocess.run(["bash", "-n", str(SCRIPT)], check=True)`.
- [ ] Fixture cleanup: all fake binaries and recordings live under pytest `tmp_path`; no background processes or servers are started.

**Verify:**
```bash
python -m pytest tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Deploy workflow step and workflow tests
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_litellm_gateway.py -->
<!-- frozen: kubernetes/litellm.yaml, scripts/litellm-up.sh, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_eks_cleanup.py, tests/test_eks_plan_apply.py, tests/test_eks_preflight.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py -->

**Goal:** The deploy job has an optional `Deploy LiteLLM gateway` step immediately after `Deploy to EKS`, passing both repo secrets and running the script only when the master key is non-empty.

**Changes:**
- `.github/workflows/deploy.yaml`: insert this step immediately after the complete existing `Deploy to EKS` step and before the next deploy-job step. Use six-space indentation for `- name:` to match the existing deploy-job steps.

```yaml
      - name: Deploy LiteLLM gateway
        env:
          LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}
          LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}
        run: |
          if [ -z "${LITELLM_MASTER_KEY:-}" ]; then
            echo "LITELLM_MASTER_KEY is empty; skipping LiteLLM gateway deployment."
            exit 0
          fi
          bash ./scripts/litellm-up.sh
```

- `tests/test_litellm_gateway.py`: add `WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy.yaml"`, `def _workflow_steps(text: str) -> dict[str, str]` using `re.finditer(r"^      - name: (.+)$", text, re.M)` and slicing to the next step, and `def _run_block(step: str) -> str` that finds the `run: |` line, computes the body indent, strips that indent from following lines, and stops at the next less-indented non-empty line.

**Definition of done:**
- [ ] `tests/test_litellm_gateway.py`, `test_deploy_workflow_has_litellm_step_after_eks`: proves behaviour 16. Read `WORKFLOW`, assert `"Deploy LiteLLM gateway" in _workflow_steps(text)`, assert `text.index("name: Deploy to EKS") < text.index("name: Deploy LiteLLM gateway")`, and assert the step block contains `LITELLM_MASTER_KEY: ${{ secrets.LITELLM_MASTER_KEY }}`, `LITELLM_OLLAMA_API_KEY: ${{ secrets.LITELLM_OLLAMA_API_KEY }}`, and `bash ./scripts/litellm-up.sh`.
- [ ] `tests/test_litellm_gateway.py`, `test_deploy_workflow_litellm_step_skips_when_master_key_empty`: proves behaviour 17. Extract the step run block with `_run_block`. Create `tmp_path/scripts/litellm-up.sh` as a fake executable that runs `touch "${MARKER}"`. Run `subprocess.run(["bash", "-c", run_block], cwd=tmp_path, env={**os.environ, "LITELLM_MASTER_KEY": "", "MARKER": str(marker)}, text=True, capture_output=True)`; assert exit `0`, stdout contains `skipping LiteLLM gateway`, and `marker.exists()` is false.
- [ ] `tests/test_litellm_gateway.py`, `test_deploy_workflow_litellm_step_invokes_script_when_master_key_set`: proves behaviour 17 positive path and the script invocation in behaviour 16. Reuse the fake script and set `LITELLM_MASTER_KEY="fake-master"`; assert exit `0`, `marker.exists()` is true, and the fake script was invoked exactly once by checking its marker file.
- [ ] `tests/test_litellm_gateway.py`, `test_existing_tests_are_not_modified`: no existing test file is in the phase targets, and this module only reads frozen files. The final pipeline verification runs the existing suite unchanged; this phase must not add any production Python API changes.
- [ ] Fixture cleanup: fake workflow script, marker, and subprocess runs live under pytest `tmp_path`; no background processes or servers are started.

**Verify:**
```bash
python -m pytest tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Text-based YAML assertions can break if indentation changes; Phase 1’s exact-snippet tests catch accidental shape changes.
- The script pipes `kubectl create secret ... --dry-run=client -o yaml | kubectl apply -f -`; a fake-`kubectl` that does not emit a Secret document could make the pipeline fail under `pipefail`. Phase 2’s fake kubectl outputs a minimal Secret.
- Secret values must not appear in output. Phase 2’s `test_script_does_not_print_secret_values` catches accidental `set -x` or `echo`.
- `kubectl run --rm -i` must propagate command failure; Phase 2’s smoke-test failure test uses `FAIL_ON="litellm-healthcheck"` to catch a non-propagating smoke check.
- Workflow step order and skip behaviour are easy to get subtly wrong; Phase 3 reads the step blocks and executes the skip/invoke shell block with a fake script.
- NetworkPolicy namespaceSelector semantics are object-shape-sensitive; Phase 1 checks two `namespaceSelector` entries and exactly one port `4000`.
- Rollout timeout and health URL are assumptions from the spec; Phase 2 locks them to `300s` and `http://litellm.llm.svc.cluster.local:4000/health/liveliness`.

## Open questions
None. The plan uses the spec’s assumptions: Deployment/Service/NetworkPolicy pod label `app: litellm`; NetworkPolicy name `litellm`; smoke-test pod image `curlimages/curl`; rollout timeout `300s`; repo secrets `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`; optional model variables default to `gemma4:31b-cloud`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/015-litellm-gateway-piece-3-gateway/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/015-litellm-gateway-piece-3-gateway`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

