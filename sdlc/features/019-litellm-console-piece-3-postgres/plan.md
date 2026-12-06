<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-3@b2b740b -->
## Approach
Add the `gp3` StorageClass and Postgres StatefulSet/Service/NetworkPolicy first, then make `scripts/litellm-up.sh` create or reuse the database Secret and wait for Postgres before deploying LiteLLM while both workflows pass `EKS_CLUSTER_NAME`, and finally wire LiteLLM to `DATABASE_URL` and require `/health/readiness` to report `"db":"connected"`. Tests are added in `tests/test_litellm_db.py`, and the existing call-order tests in `tests/test_litellm_gateway.py` are updated.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The `gp3` StorageClass exists with `ebs.csi.aws.com`, encryption, the cluster tag from `EKS_CLUSTER_NAME`, `Delete`, `WaitForFirstConsumer`, and expansion enabled. | 1, 2, 3, 17 | Phase 1 (manifest), Phase 2 (script substitution) |
| `litellm-db` StatefulSet, ClusterIP Service and NetworkPolicy exist: one pinned Postgres replica with uid/gid/fsGroup 70, `POSTGRES_USER=litellm`, `POSTGRES_DB=litellm`, `PGDATA` under the volume, `POSTGRES_PASSWORD` from Secret `litellm-db`, a 1Gi `gp3` claim, `pg_isready -U litellm -d litellm` readiness, safe-to-evict false, 50m/128Mi requests, a 512Mi limit, and 5432 open only from `app: litellm`. | 4, 5, 6, 7, 8, 9, 10, 11 | Phase 1 |
| The LiteLLM Deployment gets `DATABASE_URL` from Secret `litellm-db` and sets `STORE_MODEL_IN_DB: "True"`; its config sets `general_settings.database_url` from the environment. | 12, 13 | Phase 3 |
| `scripts/litellm-up.sh` requires `EKS_CLUSTER_NAME`, applies the StorageClass, creates Secret `litellm-db` only when missing with a generated password and matching `DATABASE_URL`, applies `litellm-db.yaml`, waits for the StatefulSet rollout before LiteLLM, and its smoke test requires `"db":"connected"` from `/health/readiness`. | 14, 15, 16, 17, 18, 19, 20, 21 | Phase 2 (14–18, 21), Phase 3 (19–20) |
| Both `.github/workflows/deploy.yaml` and `.github/workflows/gco-dev.yaml` pass `EKS_CLUSTER_NAME`; `tests/test_litellm_db.py` covers the new behavior and the order tests in `tests/test_litellm_gateway.py` are updated. | 22, 23, 24 | Phase 2 (22–23), Phase 2/3 (24) |
| The existing tests still pass. | 24 | Phase 1, Phase 2, Phase 3 |

## Phase 1: Durable storage resources
<!-- phase: 1 -->
<!-- targets: kubernetes/storage-class.yaml, kubernetes/litellm-db.yaml, tests/test_litellm_db.py -->
<!-- frozen: kubernetes/litellm.yaml, scripts/litellm-up.sh, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, tests/test_litellm_gateway.py, tests/test_litellm_storage.py, tests/test_gco_dev_llm.py -->

**Goal:** The repository contains a reviewable `gp3` StorageClass and a hardened one-replica Postgres StatefulSet/Service/NetworkPolicy, with tests that prove every field in the manifest.

**Changes:**
- `kubernetes/storage-class.yaml` (new): one `storage.k8s.io/v1` `StorageClass` named `gp3` with `provisioner: ebs.csi.aws.com`, `parameters.type: gp3`, `parameters.encrypted: "true"`, `parameters.tagSpecification_1: "microservices-lab/cluster=${EKS_CLUSTER_NAME}"`, `reclaimPolicy: Delete`, `volumeBindingMode: WaitForFirstConsumer`, and `allowVolumeExpansion: true`. Keep the `${EKS_CLUSTER_NAME}` placeholder literal for `envsubst`.
- `kubernetes/litellm-db.yaml` (new): three YAML documents separated by `---`.
  - `apps/v1` `StatefulSet` `litellm-db` in namespace `llm`, labels/selector `app: litellm-db`, `serviceName: litellm-db`, `replicas: 1`, pod template annotation `cluster-autoscaler.kubernetes.io/safe-to-evict: "false"`.
  - Pod security context: `runAsUser: 70`, `runAsGroup: 70`, `fsGroup: 70`, `runAsNonRoot: true`, `seccompProfile.type: RuntimeDefault`.
  - Container `postgres` with image `postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`, `containerPort: 5432`, container security context `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, and `runAsNonRoot: true`.
  - Env: `POSTGRES_USER=litellm`, `POSTGRES_DB=litellm`, `PGDATA=/var/lib/postgresql/data/pgdata`, and `POSTGRES_PASSWORD` via `secretKeyRef` to Secret `litellm-db` key `POSTGRES_PASSWORD`.
  - Readiness probe: `exec.command: ["sh", "-c", "pg_isready -U litellm -d litellm"]`.
  - Resources: requests `cpu: 50m`, `memory: 128Mi`; limits `memory: 512Mi`.
  - Mounts: `data` at `/var/lib/postgresql/data`, `postgres-run` at `/var/run/postgresql`, `tmp` at `/tmp`. Volumes: `postgres-run` and `tmp` are `emptyDir: {}`.
  - `volumeClaimTemplates`: name `data`, `accessModes: ["ReadWriteOnce"]`, `storageClassName: gp3`, resources request `storage: 1Gi`.
  - `v1` `Service` `litellm-db` in namespace `llm`, `type: ClusterIP`, selector `app: litellm-db`, port `5432` named `postgres`.
  - `networking.k8s.io/v1` `NetworkPolicy` `litellm-db` in namespace `llm`, pod selector `app: litellm-db`, `policyTypes: ["Ingress"]`, one ingress rule from `podSelector.matchLabels: app: litellm` on TCP `5432`; no other ingress.
- `tests/test_litellm_db.py` (new): pure text/manifest tests, no PyYAML, no network, no cluster. Add a private `_document(text: str, kind: str, name: str) -> str` helper that splits multi-document YAML on lines equal to `---` and returns the document containing both `kind: <kind>` and `name: <name>`.

**Definition of done:**
- [ ] `tests/test_litellm_db.py`, test `test_storage_class_has_gp3_encryption_cluster_tag_and_retention`: reads `kubernetes/storage-class.yaml` and asserts `kind: StorageClass`, `name: gp3`, `provisioner: ebs.csi.aws.com`, `type: gp3`, `encrypted: "true"`, `tagSpecification_1: "microservices-lab/cluster=${EKS_CLUSTER_NAME}"`, `reclaimPolicy: Delete`, `volumeBindingMode: WaitForFirstConsumer`, and `allowVolumeExpansion: true`. Proves spec behaviours 1–3.
- [ ] `tests/test_litellm_db.py`, test `test_database_statefulset_is_pinned_hardened_and_uses_secret`: uses `_document(..., "StatefulSet", "litellm-db")` and asserts `namespace: llm`, `replicas: 1`, the exact pinned Postgres image, `runAsUser: 70`, `runAsGroup: 70`, `fsGroup: 70`, `runAsNonRoot: true`, `type: RuntimeDefault`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `drop:`, `- ALL`, the three non-password env values, and the `secretKeyRef` for `POSTGRES_PASSWORD`. Proves spec behaviours 4–6.
- [ ] `tests/test_litellm_db.py`, test `test_database_statefulset_probe_resources_and_claim`: asserts `cluster-autoscaler.kubernetes.io/safe-to-evict: "false"`, `cpu: 50m`, `memory: 128Mi`, `memory: 512Mi`, `pg_isready -U litellm -d litellm`, `volumeClaimTemplates`, `storage: 1Gi`, `storageClassName: gp3`, `/var/lib/postgresql/data`, `/var/run/postgresql`, `/tmp`, and both `emptyDir: {}` volumes. Proves spec behaviours 7–9.
- [ ] `tests/test_litellm_db.py`, test `test_database_service_and_networkpolicy`: asserts ClusterIP Service `litellm-db` on port `5432`, and NetworkPolicy selecting `app: litellm-db` with only one ingress source `app: litellm` on TCP `5432`. Proves spec behaviours 10–11.

**Verify:**
```bash
python -m pytest tests/test_litellm_db.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Provision the database from the deploy script
<!-- phase: 2 -->
<!-- targets: scripts/litellm-up.sh, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, tests/test_litellm_db.py, tests/test_litellm_gateway.py -->
<!-- frozen: kubernetes/storage-class.yaml, kubernetes/litellm-db.yaml, kubernetes/litellm.yaml, tests/test_litellm_storage.py, tests/test_gco_dev_llm.py, tests/test_readme_personal_instances.py -->

**Goal:** Running `scripts/litellm-up.sh` requires `EKS_CLUSTER_NAME`, applies the tagged `gp3` StorageClass, creates or reuses the database Secret without printing secrets, applies the database manifest, and waits for Postgres before touching LiteLLM.

**Changes:**
- `scripts/litellm-up.sh`: add `EKS_CLUSTER_NAME` to the required-name loop, so missing or empty exits `2` and prints `set EKS_CLUSTER_NAME` before any `kubectl` call.
- `scripts/litellm-up.sh`: after the existing namespace apply and before the LiteLLM manifest, use this exact order and logic:
  ```bash
  envsubst '${EKS_CLUSTER_NAME}' < kubernetes/storage-class.yaml | kubectl apply -f -
  ```
  Keep the existing `litellm-secrets` creation/apply. Then ensure the database Secret:
  ```bash
  if ! kubectl get secret litellm-db --namespace llm >/dev/null 2>&1; then
    db_password="$(openssl rand -hex 24)"
    db_url="postgresql://litellm:${db_password}@litellm-db.llm.svc.cluster.local:5432/litellm"
    if ! kubectl create secret generic litellm-db \
        --namespace llm \
        --from-literal=POSTGRES_PASSWORD="${db_password}" \
        --from-literal=DATABASE_URL="${db_url}"; then
      kubectl get secret litellm-db --namespace llm >/dev/null
    fi
    unset db_password db_url
  fi
  ```
  Then:
  ```bash
  kubectl apply -f kubernetes/litellm-db.yaml
  kubectl rollout status statefulset/litellm-db -n llm --timeout=300s
  ```
  Only after that, keep the existing LiteLLM `envsubst … | kubectl apply -f -`, `kubectl rollout status deployment/litellm -n llm --timeout=300s`, and health-check pod flow. Do not add any `echo`, `printf`, `set -x`, or command-line printing of `db_password`, `db_url`, `LITELLM_MASTER_KEY`, or `LITELLM_OLLAMA_API_KEY`.
- `.github/workflows/deploy.yaml`: in the `Deploy LiteLLM gateway` step, add `EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}` to the step `env:` mapping; keep the existing `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, and `scripts/litellm-up.sh` run command.
- `.github/workflows/gco-dev.yaml`: in the `Deploy LiteLLM gateway` step, add `EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}` to the step `env:` mapping; keep the existing secrets and run command.
- `tests/test_litellm_gateway.py`:
  - Update `_run_litellm_up(tmp_path: Path, env: dict[str, str], fail_on: str | None = None)` to set a base env containing runtime-built fake `LITELLM_MASTER_KEY`, runtime-built fake `LITELLM_OLLAMA_API_KEY`, and `EKS_CLUSTER_NAME: "test-cluster"`, then apply `env` overrides. Keep the signature.
  - Update `test_script_requires_keys_before_kubectl` to parameterize over `("LITELLM_MASTER_KEY", "LITELLM_OLLAMA_API_KEY", "EKS_CLUSTER_NAME")`; for each case set that variable to the empty string, assert exit code `2`, stderr contains `set <name>`, and no kubectl call was recorded.
  - Update `FAKE_KUBECTL` so `get secret litellm-db` exits `1` when `DB_SECRET_EXISTS` is `0` or unset, and exits `0` when `DB_SECRET_EXISTS=1`. Keep its recording and `FAIL_ON` behavior. Set `DB_SECRET_EXISTS=0` in `_run_litellm_up` unless overridden.
  - Update `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck(tmp_path)` without changing its signature. The expected order is: namespace apply, StorageClass apply via stdin, `litellm-secrets` apply, `get secret litellm-db`, `create secret generic litellm-db`, `apply -f kubernetes/litellm-db.yaml`, `rollout status statefulset/litellm-db -n llm --timeout=300s`, LiteLLM manifest apply via `_manifest_call`, `rollout status deployment/litellm -n llm --timeout=300s`, health-check `kubectl run`.
  - Update `_run_step(tmp_path: Path, master_key: str)` to add `EKS_CLUSTER_NAME: "test-cluster"` and a runtime-built `LITELLM_OLLAMA_API_KEY` to the environment it uses when executing the workflow step, so the workflow-step tests still run the now-required script.
- `tests/test_litellm_db.py`: add private helpers for running the real script under `tmp_path` with fake executables:
  - `_write_executable(path: Path, text: str) -> None` writes and `chmod(0o755)`.
  - `_fake_script_env(tmp_path: Path) -> tuple[dict[str, str], Path]` creates `bin/kubectl`, `bin/openssl`, and `record/`, returns env with `PATH` prefixed by `bin`, `RECORD_DIR=record`, runtime-built fake master/ollama keys, and `EKS_CLUSTER_NAME=unit-test-cluster`.
  - Fake `openssl` prints 48 `a` characters for `openssl rand -hex 24`.
  - Fake `kubectl` records `$*` to `record/args-<n>.txt`; for calls containing `-f -`, records stdin to `record/stdin-<n>.yaml`; exits `1` for `get secret litellm-db` when `DB_SECRET_EXISTS=0` and `0` when `DB_SECRET_EXISTS=1`; prints `{"status":"healthy","db":"connected"}` for `curl` calls when `DB_CONNECTED=1` and `{"status":"healthy"}` when `DB_CONNECTED=0`; otherwise exits `0`.

**Definition of done:**
- [ ] `tests/test_litellm_db.py`, test `test_script_requires_eks_cluster_name_before_kubectl`: runs the script with `EKS_CLUSTER_NAME=""`; asserts return code `2`, stderr contains `set EKS_CLUSTER_NAME`, and `record/` has no `args-*.txt`. Proves spec behaviour 14.
- [ ] `tests/test_litellm_db.py`, test `test_script_applies_storage_class_with_cluster_tag`: runs with `EKS_CLUSTER_NAME=unit-test-cluster`; finds the recorded apply call whose stdin contains `kind: StorageClass`; asserts stdin contains `microservices-lab/cluster=unit-test-cluster` and does not contain `${EKS_CLUSTER_NAME}`. Proves spec behaviour 17.
- [ ] `tests/test_litellm_db.py`, test `test_script_creates_database_secret_with_generated_password_when_missing`: runs with `DB_SECRET_EXISTS=0`; finds the `create secret generic litellm-db` call; parses `POSTGRES_PASSWORD=([0-9a-f]{48})` and the `DATABASE_URL=...` argument; asserts the password is forty-eight `a` characters from the fake `openssl` and the URL is exactly `postgresql://litellm:${password}@litellm-db.llm.svc.cluster.local:5432/litellm`; asserts the password is absent from stdout and stderr. Proves spec behaviours 15 and 21.
- [ ] `tests/test_litellm_db.py`, test `test_script_reuses_existing_database_secret`: runs with `DB_SECRET_EXISTS=1`; asserts no recorded call contains `create secret generic litellm-db`, and that the script still reaches the LiteLLM rollout and health-check call. Proves spec behaviour 16.
- [ ] `tests/test_litellm_db.py`, test `test_script_orders_storage_database_and_litellm`: runs with `DB_SECRET_EXISTS=0`; asserts the recorded call indices satisfy namespace apply < StorageClass apply < `get secret litellm-db` < `create secret generic litellm-db` < `apply -f kubernetes/litellm-db.yaml` < `rollout status statefulset/litellm-db -n llm --timeout=300s` < LiteLLM manifest apply < `rollout status deployment/litellm -n llm --timeout=300s` < `kubectl run`. Proves spec behaviour 18.
- [ ] `tests/test_litellm_db.py`, test `test_deploy_workflow_litellm_step_passes_eks_cluster_name`: reads `.github/workflows/deploy.yaml`, extracts the `Deploy LiteLLM gateway` step block, and asserts `EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}` and `scripts/litellm-up.sh` are present. Proves spec behaviour 22.
- [ ] `tests/test_litellm_db.py`, test `test_gco_dev_workflow_litellm_step_passes_eks_cluster_name`: reads `.github/workflows/gco-dev.yaml`, extracts the `Deploy LiteLLM gateway` step block, and asserts `EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}` and `scripts/litellm-up.sh` are present. Proves spec behaviour 23.
- [ ] Existing `tests/test_litellm_gateway.py`, test `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` passes with the updated order, and `test_script_requires_keys_before_kubectl` covers `EKS_CLUSTER_NAME`.
- [ ] Existing `tests/test_litellm_gateway.py`, test `test_script_passes_bash_syntax_check` passes.

**Verify:**
```bash
python -m pytest tests/test_litellm_db.py tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Connect LiteLLM and require database readiness
<!-- phase: 3 -->
<!-- targets: kubernetes/litellm.yaml, scripts/litellm-up.sh, tests/test_litellm_db.py, tests/test_litellm_gateway.py -->
<!-- frozen: kubernetes/storage-class.yaml, kubernetes/litellm-db.yaml, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, tests/test_litellm_storage.py, tests/test_gco_dev_llm.py, tests/test_readme_personal_instances.py -->

**Goal:** LiteLLM reads `DATABASE_URL` from Secret `litellm-db`, stores model edits in Postgres, and the deploy script fails unless `/health/readiness` reports `"db":"connected"`.

**Changes:**
- `kubernetes/litellm.yaml`: in ConfigMap `litellm-config` under `general_settings`, keep `master_key: os.environ/LITELLM_MASTER_KEY` and add `database_url: os.environ/DATABASE_URL`.
- `kubernetes/litellm.yaml`: in Deployment `litellm` container env, add:
  ```yaml
  - name: DATABASE_URL
    valueFrom:
      secretKeyRef:
        name: litellm-db
        key: DATABASE_URL
  - name: STORE_MODEL_IN_DB
    value: "True"
  ```
  Keep existing probes, volumes, resources, and `litellm-secrets` references unchanged.
- `scripts/litellm-up.sh`: replace the final LiteLLM smoke-test `kubectl run ... /health/liveliness` invocation with a captured readiness body and explicit check:
  ```bash
  healthcheck_pod="litellm-healthcheck-$(date +%s)-${RANDOM}"
  kubectl delete pod "${healthcheck_pod}" --namespace llm --ignore-not-found >/dev/null
  readiness_body="$(
    kubectl run "${healthcheck_pod}" \
      --namespace llm \
      --image=curlimages/curl:8.11.1 \
      --restart=Never \
      --rm \
      -i \
      --command -- \
      curl -fsS http://litellm.llm.svc.cluster.local:4000/health/readiness
  )"
  if [[ "${readiness_body}" != *'"db":"connected"'* ]]; then
    echo "LiteLLM readiness did not report db connected" >&2
    exit 1
  fi
  ```
  Do not print `readiness_body`.
- `tests/test_litellm_db.py`: add tests for the manifest connection and the script smoke-test success/failure. Use the existing fake `kubectl` from Phase 2, including `DB_CONNECTED`.
- `tests/test_litellm_gateway.py`: update `FAKE_KUBECTL` so any call containing `/health/readiness` writes `{"status":"healthy","db":"connected"}\n` to stdout and exits `0`; keep `FAIL_ON` failing before output. Update any order-test assertion that names `/health/liveliness` to `/health/readiness`. Keep the existing helper signatures.

**Definition of done:**
- [ ] `tests/test_litellm_db.py`, test `test_litellm_manifest_connects_to_database_and_stores_models`: reads `kubernetes/litellm.yaml`; asserts `general_settings` contains both `master_key: os.environ/LITELLM_MASTER_KEY` and `database_url: os.environ/DATABASE_URL`; in Deployment `litellm`, asserts env `DATABASE_URL` uses `secretKeyRef` `name: litellm-db` key `DATABASE_URL`, and env `STORE_MODEL_IN_DB` has `value: "True"`. Proves spec behaviours 12–13.
- [ ] `tests/test_litellm_db.py`, test `test_script_smoke_requires_db_connected`: runs the script with `DB_CONNECTED=1` and `DB_SECRET_EXISTS=0`; asserts exit `0`, the last `kubectl run` call contains `http://litellm.llm.svc.cluster.local:4000/health/readiness`, and no recorded call or captured output contains `health/liveliness`. Proves spec behaviour 19.
- [ ] `tests/test_litellm_db.py`, test `test_script_smoke_fails_without_db_connected`: runs the script with `DB_CONNECTED=0` and `DB_SECRET_EXISTS=0`; asserts non-zero exit and stderr contains `LiteLLM readiness did not report db connected`. Proves spec behaviour 20.
- [ ] Existing `tests/test_litellm_gateway.py`, test `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` passes with the updated readiness endpoint and fake kubectl body.
- [ ] Existing `tests/test_litellm_gateway.py`, test `test_script_passes_bash_syntax_check` passes.

**Verify:**
```bash
python -m pytest tests/test_litellm_db.py tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The StorageClass tag is a literal `${EKS_CLUSTER_NAME}` until `envsubst` runs. Phase 2’s `test_script_applies_storage_class_with_cluster_tag` catches a missing or broken substitution.
- The database Secret creation could overwrite an existing password. Phase 2’s missing/existing Secret tests and the fallback `kubectl get secret` after a failed create catch that.
- Updating `scripts/litellm-up.sh` changes the pinned call order from piece 1. Phase 2’s updated `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` catches order regressions.
- If fake kubectl does not emit the readiness body, Phase 3’s script tests and the updated gateway fake will fail.
- A live cluster could still reject Postgres uid/gid 70 or the `gp3` claim. The manifest tests prove the approved fields, and the design’s spike says this image works with uid/gid 70, writable `/var/run/postgresql` and `/tmp`, and `PGDATA` in the volume subdirectory.
- The existing `tests/test_readme_personal_instances.py` still documents `/health/liveliness`; it is intentionally frozen because this piece does not ask for README changes. The script itself is proven by the new readiness tests.

## Open questions
None. The plan adopts the spec’s assumptions: `ReadWriteOnce` for the `data` claim; internal names `litellm-db`, `app: litellm-db`, container `postgres`, emptyDir volumes `postgres-run` and `tmp`; NetworkPolicy source is namespace-local; an existing `litellm-db` Secret is reused without validation; no ephemeral usage/model data is migrated.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/019-litellm-console-piece-3-postgres/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/019-litellm-console-piece-3-postgres`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

