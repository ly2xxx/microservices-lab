<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-2@e855b8f -->
## Approach
Add only the platform pieces: Terraform defaults and node variables with a `gco` ECR lifecycle policy, a parameterized `verify-cluster.sh`, a namespace normalizer, an `envsubst` manifest, and up/down scripts; prove them in one new pytest module using text assertions and fake `aws`/`kubectl` executables, leaving existing flixtube deploy behaviour and tests untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Terraform declares the `gco` ECR repository by default, expires `gco` images beyond the newest 30, and uses configurable node instance type/count with defaults `t3.medium` and `1`. | 1, 2, 3, 4 | Phase 1 |
| `scripts/verify-cluster.sh` keeps existing callers working and verifies a configurable space-separated `ECR_REPOSITORIES` list; `scripts/gco-dev-namespace.sh` prints the lowercased/dash-normalized namespace capped at 63 characters with no trailing `-`, and exits 2 for an empty argument. | 5, 6, 7, 8, 9, 10, 29 | Phase 1 (verify-cluster); Phase 2 (namespace) |
| Rendering `kubernetes/gco-dev.yaml` with `NAMESPACE`, `OWNER`, `EXPIRES_AT`, and `GCO_IMAGE` produces the required Namespace labels, the `gco` Deployment with the specified security context, image, port, resources, probes, Secret mount, and `emptyDir`, plus the `gco` LoadBalancer Service on port 80 → 8501. | 11, 12, 13, 14, 15, 16, 17, 18 | Phase 2 |
| `scripts/gco-dev-up.sh` fails before any kubectl call when required env is missing or values contain `"` or `\`, applies/updates the manifest and `gco-secrets` with only `ADMIN_TOKEN` and the Ollama keys that are set, then waits for rollout; `scripts/gco-dev-down.sh` deletes the namespace idempotently with the required timeout. | 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29 | Phase 3 |
| `tests/test_gco_dev_platform.py` covers the Terraform text, manifest labels/probes/mounts/resources and absence of `GITHUB_`, the namespace rule, and up/down with a fake `kubectl` recording arguments/stdin, including no `GITHUB_` in the secret, missing-env failure before kubectl, and `bash -n` for new scripts; the tests run without AWS, network, or docker. | 30, 31 | Phase 1, Phase 2, Phase 3 |
| The existing tests still pass. | 32 | Phase 3 (existing pytest regression command in Verify) |

## Phase 1: Terraform platform settings and verify-cluster parameterization
<!-- phase: 1 -->
<!-- targets: terraform/variables.tf, terraform/kubernetes-cluster.tf, terraform/container-registry.tf, scripts/verify-cluster.sh, tests/test_gco_dev_platform.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, .github/workflows/deploy.yaml, kubernetes/deploy.yaml, scripts/build-images.sh, scripts/delete.sh, scripts/deploy.sh, scripts/push-images.sh, scripts/seed-db.sh, scripts/wait-for-endpoint.sh -->

**Goal:** Terraform creates the `gco` repository with 30-image cleanup, node size/count are variables, and `verify-cluster.sh` checks `ECR_REPOSITORIES` while keeping its default.

**Changes:**
- `terraform/variables.tf`: change `ecr_repositories` default to `["video-streaming", "s3-storage", "gco"]`. Add:
  ```hcl
  variable "node_instance_type" {
    description = "EC2 instance type for the EKS default node group."
    type        = string
    default     = "t3.medium"
  }

  variable "node_count" {
    description = "Desired/minimum/maximum node count for the EKS default node group."
    type        = number
    default     = 1
  }
  ```
- `terraform/kubernetes-cluster.tf`: in `aws_eks_node_group.default`, set `instance_types = [var.node_instance_type]`; set `scaling_config.desired_size`, `min_size`, and `max_size` to `var.node_count`.
- `terraform/container-registry.tf`: add:
  ```hcl
  resource "aws_ecr_lifecycle_policy" "gco" {
    repository = aws_ecr_repository.app["gco"].name

    policy = jsonencode({
      rules = [
        {
          rulePriority = 1
          description  = "Keep only the newest 30 gco images"
          selection = {
            tagStatus   = "any"
            countType   = "imageCountMoreThan"
            countNumber = 30
          }
          action = {
            type = "expire"
          }
        }
      ]
    })
  }
  ```
- `scripts/verify-cluster.sh`: keep existing required env checks. Add `ECR_REPOSITORIES="${ECR_REPOSITORIES:-video-streaming s3-storage}"` after the `AWS_REGION`/`EKS_CLUSTER_NAME` checks. Replace `for repo in video-streaming s3-storage; do` with `for repo in ${ECR_REPOSITORIES}; do`. Keep the existing `aws ecr describe-repositories --repository-names "${repo}" --region "${AWS_REGION}"` call and exit-1-on-missing behavior.
- `tests/test_gco_dev_platform.py`: create the module with `from pathlib import Path`, `import os`, `import re`, `import subprocess`, `REPO_ROOT = Path(__file__).resolve().parent.parent`, and `def read(path: str) -> str: return (REPO_ROOT / path).read_text(encoding="utf-8")`. Add a fake-`aws` helper `def run_verify_cluster(tmp_path: Path, env: dict[str, str]) -> tuple[subprocess.CompletedProcess[str], list[str]]` that writes an executable `tmp_path/bin/aws` containing `#!/usr/bin/env bash` and `printf '%s\n' "$*" >> "$AWS_LOG"`, prepends `tmp_path/bin` to `PATH`, sets `AWS_LOG`, clears inherited `ECR_REPOSITORIES`, runs `["bash", "scripts/verify-cluster.sh"]` with `cwd=REPO_ROOT`, and returns the process plus split log lines.

**Definition of done:**
- [ ] `tests/test_gco_dev_platform.py`, `test_terraform_ecr_repositories_default_includes_gco`: regex-extracts the `ecr_repositories` default from `terraform/variables.tf` and asserts `"video-streaming"`, `"s3-storage"`, and `"gco"` are present. Proves spec 1.
- [ ] `tests/test_gco_dev_platform.py`, `test_terraform_gco_ecr_lifecycle_keeps_newest_30`: reads `terraform/container-registry.tf`, asserts `resource "aws_ecr_lifecycle_policy"`, `aws_ecr_repository.app["gco"]`, `imageCountMoreThan`, `countNumber = 30`, and `type = "expire"`. Proves spec 2.
- [ ] `tests/test_gco_dev_platform.py`, `test_terraform_node_instance_type_and_count_variables`: asserts `node_instance_type` is `type = string` with default `"t3.medium"` and `node_count` is `type = number` with default `1`. Proves spec 3.
- [ ] `tests/test_gco_dev_platform.py`, `test_terraform_node_group_uses_node_variables`: reads `terraform/kubernetes-cluster.tf`, asserts `instance_types = [var.node_instance_type]`, and asserts `desired_size = var.node_count`, `min_size = var.node_count`, `max_size = var.node_count`. Proves spec 4.
- [ ] `tests/test_gco_dev_platform.py`, `test_verify_cluster_defaults_to_existing_repositories`: runs `run_verify_cluster` with `AWS_REGION=eu-west-1`, `EKS_CLUSTER_NAME=flixtube`, and no `ECR_REPOSITORIES`; asserts exit 0, an `ecr describe-repositories --repository-names video-streaming` call, an `ecr describe-repositories --repository-names s3-storage` call, and no `--repository-names gco` call. Proves spec 5.
- [ ] `tests/test_gco_dev_platform.py`, `test_verify_cluster_checks_ecr_repositories_env`: runs `run_verify_cluster` with `ECR_REPOSITORIES="gco custom-repo"`; asserts exit 0, describe calls for `gco` and `custom-repo`, and no describe calls for `video-streaming` or `s3-storage`. Proves spec 6.
- [ ] No background processes are started; fake `aws` lives under pytest `tmp_path` and is cleaned up by pytest.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_platform.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Namespace helper and parameterized gco manifest
<!-- phase: 2 -->
<!-- targets: scripts/gco-dev-namespace.sh, kubernetes/gco-dev.yaml, tests/test_gco_dev_platform.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, .github/workflows/deploy.yaml, kubernetes/deploy.yaml, scripts/build-images.sh, scripts/delete.sh, scripts/deploy.sh, scripts/push-images.sh, scripts/seed-db.sh, scripts/wait-for-endpoint.sh, terraform/variables.tf, terraform/kubernetes-cluster.tf, terraform/container-registry.tf, scripts/verify-cluster.sh -->

**Goal:** The namespace helper prints the required normalized name, and the manifest renders to the required `gco` Namespace, Deployment, and Service.

**Changes:**
- `scripts/gco-dev-namespace.sh`: create executable Bash script:
  ```bash
  #!/usr/bin/env bash
  set -euo pipefail

  if [ "$#" -lt 1 ] || [ -z "${1:-}" ]; then
    echo "usage: $0 <github user>" >&2
    exit 2
  fi

  normalized="$(printf '%s' "$1" | LC_ALL=C tr '[:upper:]' '[:lower:]' | LC_ALL=C sed 's/[^a-z0-9-]/-/g')"
  namespace="gco-${normalized}"
  namespace="${namespace:0:63}"
  while [[ "${namespace}" == *- ]]; do
    namespace="${namespace%-}"
  done
  printf '%s\n' "${namespace}"
  ```
  Run `chmod 755 scripts/gco-dev-namespace.sh`.
- `kubernetes/gco-dev.yaml`: create the `envsubst` template with exactly these documents and fields:
  ```yaml
  ---
  apiVersion: v1
  kind: Namespace
  metadata:
    name: ${NAMESPACE}
    labels:
      app.kubernetes.io/part-of: gco-dev
      gco-dev/owner: ${OWNER}
      gco-dev/expires-at: "${EXPIRES_AT}"
  ---
  apiVersion: apps/v1
  kind: Deployment
  metadata:
    name: gco
    namespace: ${NAMESPACE}
    labels:
      app: gco
  spec:
    replicas: 1
    strategy:
      type: Recreate
    selector:
      matchLabels:
        app: gco
    template:
      metadata:
        labels:
          app: gco
      spec:
        securityContext:
          runAsUser: 1000
          runAsGroup: 1000
          fsGroup: 1000
        containers:
          - name: gco
            image: ${GCO_IMAGE}
            imagePullPolicy: Always
            ports:
              - name: http
                containerPort: 8501
            resources:
              requests:
                cpu: 100m
                memory: 320Mi
              limits:
                memory: 768Mi
            readinessProbe:
              httpGet:
                path: /_stcore/health
                port: 8501
            livenessProbe:
              httpGet:
                path: /_stcore/health
                port: 8501
            volumeMounts:
              - name: gco-secrets
                mountPath: /app/.streamlit/secrets.toml
                subPath: secrets.toml
                readOnly: true
              - name: gco-data
                mountPath: /app/data
        volumes:
          - name: gco-secrets
            secret:
              secretName: gco-secrets
          - name: gco-data
            emptyDir: {}
  ---
  apiVersion: v1
  kind: Service
  metadata:
    name: gco
    namespace: ${NAMESPACE}
    labels:
      app: gco
  spec:
    type: LoadBalancer
    selector:
      app: gco
    ports:
      - port: 80
        targetPort: 8501
  ```
- `tests/test_gco_dev_platform.py`: extend with `def manifest_documents(rendered: str) -> list[str]: return [doc for doc in rendered.split("---") if doc.strip()]` and `def render_gco_manifest() -> str`. The renderer copies `os.environ`, sets `NAMESPACE="gco-alice-smith"`, `OWNER="Alice_Smith"`, `EXPIRES_AT="1893456000"`, `GCO_IMAGE="registry.example.com/gco:gco-alice-smith-abcdef123456"`, and runs `subprocess.run(["envsubst", "${NAMESPACE} ${OWNER} ${EXPIRES_AT} ${GCO_IMAGE}"], input=read("kubernetes/gco-dev.yaml"), text=True, capture_output=True, check=True, cwd=REPO_ROOT, env=env)`.

**Definition of done:**
- [ ] `tests/test_gco_dev_platform.py`, `test_namespace_script_normalizes_alice_smith`: runs `bash scripts/gco-dev-namespace.sh Alice_Smith`; asserts exit 0 and stdout `gco-alice-smith\n`. Proves spec 7.
- [ ] `tests/test_gco_dev_platform.py`, `test_namespace_script_caps_length_at_63`: runs the script with `"a" * 100`; asserts exit 0 and `len(stdout.strip()) <= 63`. Proves spec 8.
- [ ] `tests/test_gco_dev_platform.py`, `test_namespace_script_removes_trailing_dash_after_truncation`: runs the script with `"a" * 58 + "_" + "b" * 10`; asserts exit 0, `len(stdout.strip()) <= 63`, and `not stdout.strip().endswith("-")`. Proves spec 9.
- [ ] `tests/test_gco_dev_platform.py`, `test_namespace_script_empty_argument_exits_2`: runs the script with `""`; asserts exit code `2`, empty stdout, and non-empty stderr. Proves spec 10.
- [ ] `tests/test_gco_dev_platform.py`, `test_namespace_script_passes_bash_syntax_check`: runs `bash -n scripts/gco-dev-namespace.sh`; asserts exit 0. Proves spec 29 for the namespace script.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_namespace_labels`: splits rendered manifest docs, finds `kind: Namespace`, asserts `name: gco-alice-smith`, `app.kubernetes.io/part-of: gco-dev`, `gco-dev/owner: Alice_Smith`, and `gco-dev/expires-at: "1893456000"`. Proves spec 11.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_deployment_strategy_and_pod_security_context`: finds `kind: Deployment`, asserts `name: gco`, `replicas: 1`, `type: Recreate`, `runAsUser: 1000`, `runAsGroup: 1000`, `fsGroup: 1000`. Proves spec 12.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_container_image_port_and_resources`: finds Deployment doc, asserts `image: registry.example.com/gco:gco-alice-smith-abcdef123456`, `imagePullPolicy: Always`, `containerPort: 8501`, `cpu: 100m`, `memory: 320Mi`, `memory: 768Mi`. Proves spec 13 and 14.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_readiness_and_liveness_probes`: finds Deployment doc, asserts `readinessProbe:` and `livenessProbe:` are present and `path: /_stcore/health` occurs exactly twice. Proves spec 15.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_secret_and_empty_dir_mounts`: finds Deployment doc, asserts `secretName: gco-secrets`, `mountPath: /app/.streamlit/secrets.toml`, `subPath: secrets.toml`, `readOnly: true`, `emptyDir: {}`, and `mountPath: /app/data`. Proves spec 16.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_service_is_load_balancer_on_port_80`: finds `kind: Service`, asserts `name: gco`, `type: LoadBalancer`, `port: 80`, `targetPort: 8501`. Proves spec 17.
- [ ] `tests/test_gco_dev_platform.py`, `test_rendered_manifest_contains_no_github_string`: asserts `"GITHUB_" not in render_gco_manifest()`. Proves spec 18.
- [ ] No server, network, or docker fixture is needed; `envsubst` runs in-process via `subprocess` and temp files are not left behind.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_platform.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Up/down scripts and fake-kubectl coverage
<!-- phase: 3 -->
<!-- targets: scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, tests/test_gco_dev_platform.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_demo.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, .github/workflows/deploy.yaml, kubernetes/deploy.yaml, scripts/build-images.sh, scripts/delete.sh, scripts/deploy.sh, scripts/push-images.sh, scripts/seed-db.sh, scripts/wait-for-endpoint.sh, terraform/variables.tf, terraform/kubernetes-cluster.tf, terraform/container-registry.tf, scripts/verify-cluster.sh, scripts/gco-dev-namespace.sh, kubernetes/gco-dev.yaml -->

**Goal:** Up applies the rendered manifest and the `gco-secrets` Secret, waits for rollout, never prints secrets, and down deletes the namespace idempotently with the required timeout.

**Changes:**
- `scripts/gco-dev-up.sh`: create executable Bash script:
  ```bash
  #!/usr/bin/env bash
  set -euo pipefail

  required=(NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN)
  for name in "${required[@]}"; do
    if [ -z "${!name:-}" ]; then
      echo "set ${name}" >&2
      exit 2
    fi
  done

  for name in NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN OLLAMA_API_KEY OLLAMA_MODEL; do
    if [ -v "${name}" ]; then
      value="${!name}"
      case "${value}" in
        *\"* | *\\*) echo "${name} must not contain a double quote or backslash" >&2; exit 2 ;;
      esac
    fi
  done

  secrets_toml="ADMIN_TOKEN = \"${ADMIN_TOKEN}\""
  if [ -n "${OLLAMA_API_KEY:-}" ]; then
    secrets_toml="${secrets_toml}"$'\n'"OLLAMA_API_KEY = \"${OLLAMA_API_KEY}\""
  fi
  if [ -n "${OLLAMA_MODEL:-}" ]; then
    secrets_toml="${secrets_toml}"$'\n'"OLLAMA_MODEL = \"${OLLAMA_MODEL}\""
  fi

  envsubst '${NAMESPACE} ${OWNER} ${EXPIRES_AT} ${GCO_IMAGE}' < kubernetes/gco-dev.yaml | kubectl apply -f -

  printf '%s\n' "${secrets_toml}" | kubectl create secret generic gco-secrets \
    --namespace "${NAMESPACE}" \
    --from-file=secrets.toml=/dev/stdin \
    --dry-run=client -o yaml | kubectl apply -f -

  kubectl rollout status deployment/gco -n "${NAMESPACE}" --timeout=300s
  ```
  Run `chmod 755 scripts/gco-dev-up.sh`.
- `scripts/gco-dev-down.sh`: create executable Bash script:
  ```bash
  #!/usr/bin/env bash
  set -euo pipefail

  if [ -z "${NAMESPACE:-}" ]; then
    echo "set NAMESPACE" >&2
    exit 2
  fi

  kubectl delete namespace "${NAMESPACE}" --ignore-not-found --wait=true --timeout=300s
  ```
  Run `chmod 755 scripts/gco-dev-down.sh`.
- `tests/test_gco_dev_platform.py`: extend with a fake `kubectl` helper. `run_script_with_fake_kubectl(tmp_path: Path, script: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]` creates `tmp_path/bin/kubectl` as an executable Python script that records `{"index": n, "args": sys.argv[1:]}` as JSON lines in `tmp_path/kubectl-record/calls.jsonl`, writes each call's stdin bytes to `tmp_path/kubectl-record/stdin-{n}.txt`, and, for `create secret generic` with `--dry-run=client -o yaml`, writes a minimal YAML Secret to stdout containing `stringData: { secrets.toml: | ... }` built from the recorded stdin. The helper clears inherited `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN`, `OLLAMA_API_KEY`, `OLLAMA_MODEL`, `ECR_REPOSITORIES`, `AWS_REGION`, and `EKS_CLUSTER_NAME`, applies `env`, prepends `tmp_path/bin` to `PATH`, sets `KUBECTL_RECORD_DIR`, and runs `["bash", script]` with `cwd=REPO_ROOT`. Also add `read_kubectl_calls(tmp_path) -> list[dict]` and `read_kubectl_stdin(tmp_path, index: int) -> str`.

**Definition of done:**
- [ ] `tests/test_gco_dev_platform.py`, `test_up_requires_all_required_env_before_kubectl`: for each of `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN`, runs up with that variable removed; asserts non-zero exit and `read_kubectl_calls(tmp_path) == []`. Proves spec 19.
- [ ] `tests/test_gco_dev_platform.py`, `test_up_rejects_quote_or_backslash_before_kubectl`: for each provided up variable, runs with a value containing `"` and with a value containing `\`; asserts non-zero exit and no recorded kubectl call. Proves spec 20.
- [ ] `tests/test_gco_dev_platform.py`, `test_up_applies_manifest_secret_and_rollout_in_order`: runs up with all required env; asserts exactly four calls: first `["apply", "-f", "-"]` whose stdin contains `kind: Deployment`; second `["create", "secret", "generic", ...]` containing `--dry-run=client`, `-o`, `yaml`, and `--from-file=secrets.toml=/dev/stdin`; third `["apply", "-f", "-"]` whose stdin contains `kind: Secret` and `name: gco-secrets`; fourth `["rollout", "status", "deployment/gco", "-n", "gco-alice-smith", "--timeout=300s"]`. Proves spec 23.
- [ ] `tests/test_gco_dev_platform.py`, `test_up_secret_includes_only_set_ollama_keys`: parametrizes no Ollama, only `OLLAMA_API_KEY`, only `OLLAMA_MODEL`, and both. For each, finds the `create secret` call, reads its stdin, asserts `ADMIN_TOKEN` and the admin value are present, asserts `GITHUB_` is absent, and asserts each Ollama key is present exactly when set and absent when not set. Proves spec 21 and 22.
- [ ] `tests/test_gco_dev_platform.py`, `test_up_does_not_print_secret_values`: runs up with unique `ADMIN_TOKEN`, `OLLAMA_API_KEY`, and `OLLAMA_MODEL` values; asserts none of those values appear in combined stdout and stderr. Proves spec 25.
- [ ] `tests/test_gco_dev_platform.py`, `test_up_updates_manifest_image_and_expiry`: runs up twice in separate `tmp_path` subdirectories with different `GCO_IMAGE` and `EXPIRES_AT`; asserts the first manifest apply stdin contains the first image and `gco-dev/expires-at: "<first>"`, and the second contains the second image and `gco-dev/expires-at: "<second>"`. Proves spec 24.
- [ ] `tests/test_gco_dev_platform.py`, `test_down_requires_namespace_before_kubectl`: runs down with no `NAMESPACE`; asserts non-zero exit and no recorded kubectl call. Proves spec 26.
- [ ] `tests/test_gco_dev_platform.py`, `test_down_deletes_namespace_idempotently`: runs down with `NAMESPACE=gco-alice-smith`; asserts exit 0 and exactly one call `["delete", "namespace", "gco-alice-smith", "--ignore-not-found", "--wait=true", "--timeout=300s"]`. The fake kubectl returns 0, proving the already-absent namespace case. Proves spec 27 and 28.
- [ ] `tests/test_gco_dev_platform.py`, `test_new_scripts_pass_bash_syntax_check`: runs `bash -n scripts/gco-dev-namespace.sh`, `bash -n scripts/gco-dev-up.sh`, and `bash -n scripts/gco-dev-down.sh`; asserts each exit 0. Proves spec 29.
- [ ] Existing pytest files are unchanged and the second Verify command below exits 0. Proves spec 32.
- [ ] Fake `kubectl` lives under pytest `tmp_path`; no background processes or cleanup traps are needed.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_platform.py -v
python -m pytest tests/test_deploy_workflow.py tests/test_e2e_harness.py tests/test_s3_storage_circuit_breaker.py tests/test_s3_storage_demo.py tests/test_s3_storage_dockerfile.py tests/test_s3_storage_entrypoint.py tests/test_s3_storage_typescript.py tests/test_wait_for_endpoint.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Terraform text drift (variable names, lifecycle policy keys): Phase 1 tests read the files and assert the exact defaults, node group references, and lifecycle policy fields.
- `verify-cluster.sh` accidentally drops its defaults or ignores `ECR_REPOSITORIES`: Phase 1 fake-`aws` tests assert both default and configured repository calls.
- `envsubst` misses or substitutes an unintended variable: Phase 2 renders only `NAMESPACE`, `OWNER`, `EXPIRES_AT`, and `GCO_IMAGE` and asserts the rendered Namespace/Deployment/Service documents.
- Manifest accidentally contains `GITHUB_`, wrong probe path, wrong mounts, or wrong resources: Phase 2 manifest tests assert labels, probes, mounts, resources, and absence of `GITHUB_`.
- Up script leaks a secret to stdout/stderr or calls kubectl before validation: Phase 3 tests assert validation order, recorded calls, and secret-value absence from output.
- Up script sends the wrong Secret shape or includes unset Ollama keys: Phase 3 fake-`kubectl` tests inspect the recorded `create secret` stdin and the piped apply stdin.
- Down script loses idempotency or timeout flags: Phase 3 asserts the exact `kubectl delete namespace ... --ignore-not-found --wait=true --timeout=300s` call.
- Existing flixtube behaviour breaks: Phase 3’s existing-pytest command and the final whole-suite verification catch regressions.

## Open questions
- The spec does not fix exit codes for `gco-dev-up.sh` or `gco-dev-down.sh` validation failures; assume exit `2` for missing/invalid env, matching `gco-dev-namespace.sh`.
- The spec leaves the container name and the Terraform lifecycle-policy label open; assume container name `gco` and resource label `gco`.
- Optional Ollama keys are included when non-empty; assume “set” means a non-empty environment value for this piece.
- `EXPIRES_AT` calculation and the 1–72 hour range remain outside this piece; the caller supplies a valid value.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/008-gco-dev-instances-piece-2-platform/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/008-gco-dev-instances-piece-2-platform`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

