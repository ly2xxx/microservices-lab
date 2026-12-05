<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-2@17a4307 -->
## Approach
Make the default EKS managed node group elastic with two new Terraform bounds, pod-identity plumbing, a Cluster Autoscaler manifest and apply script, a deploy step immediately after kubeconfig, and autoscaler-friendly workload requests/annotation. Prove each piece with text/subprocess pytest checks plus the updated existing Terraform node-group test, leaving all existing tests unchanged and passing.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Terraform exposes `node_min_count` (default 1) and `node_max_count` (default 3, validation `>= 1`), uses `var.node_count` for desired size, the new variables for min/max, ignores desired-size drift, and updates the node-group test. | 1, 2, 3, 4, 5, 6 | 1 |
| The `eks-pod-identity-agent` addon and the Cluster Autoscaler IAM role/pod identity association exist with the autoscaler permissions named in the approved design. | 7, 8, 9, 10 | 1 |
| `kubernetes/cluster-autoscaler.yaml` follows the upstream example with image `v1.37.0`, `${EKS_CLUSTER_NAME}` substitution, and no IRSA annotation; `scripts/cluster-autoscaler-up.sh` requires `EKS_CLUSTER_NAME`, applies it, and waits for rollout. | 11, 12, 13, 14, 15, 16 | 2 |
| The deploy job has a `Deploy cluster autoscaler` step immediately after `Update kubeconfig for EKS`. | 17 | 3 |
| `kubernetes/deploy.yaml` requests are `db` 100m/256Mi and `s3-storage`/`video-streaming` 50m/128Mi; the `gco-dev` pod template carries `cluster-autoscaler.kubernetes.io/safe-to-evict: "true"`; `tests/test_cluster_autoscaler.py` covers the change. | 18, 19, 20, 21 | 1, 2, 3 |
| The existing tests still pass. | 22 | 1, 2, 3 |

## Phase 1: Terraform elastic node group and autoscaler identity
<!-- phase: 1 -->
<!-- targets: terraform/variables.tf, terraform/kubernetes-cluster.tf, terraform/iam.tf, tests/test_gco_dev_platform.py, tests/test_cluster_autoscaler.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_eks_*.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_workflow.py, tests/test_s3_storage_*.py, tests/test_wait_for_endpoint.py -->

**Goal:** Terraform bounds the default managed node group with the new min/max variables, ignores desired-size drift, adds the pod-identity agent addon and autoscaler role/association, and the tests prove each shape.

**Changes:**
- `terraform/variables.tf`: change `variable "node_count"`’s description to describe only the desired count. Append exactly:
  ```hcl
  variable "node_min_count" {
    description = "Minimum number of nodes in the EKS default node group."
    type        = number
    default     = 1
  }

  variable "node_max_count" {
    description = "Maximum number of nodes in the EKS default node group."
    type        = number
    default     = 3

    validation {
      condition     = var.node_max_count >= 1
      error_message = "node_max_count must be greater than or equal to 1."
    }
  }
  ```
- `terraform/kubernetes-cluster.tf`: in `resource "aws_eks_node_group" "default"`, replace the `scaling_config` block with:
  ```hcl
  scaling_config {
    desired_size = var.node_count
    min_size     = var.node_min_count
    max_size     = var.node_max_count
  }
  ```
  Add to the same resource:
  ```hcl
  lifecycle {
    ignore_changes = [scaling_config[0].desired_size]
  }
  ```
  After `aws_eks_addon.vpc_cni`, add:
  ```hcl
  resource "aws_eks_addon" "pod_identity" {
    cluster_name                = aws_eks_cluster.cluster.name
    addon_name                  = "eks-pod-identity-agent"
    resolve_conflicts_on_create = "OVERWRITE"
    resolve_conflicts_on_update = "OVERWRITE"
  }
  ```
- `terraform/iam.tf`: append:
  ```hcl
  resource "aws_iam_role" "cluster_autoscaler" {
    name = "${var.app_name}-cluster-autoscaler-role"

    assume_role_policy = jsonencode({
      Version = "2012-10-17"
      Statement = [{
        Effect = "Allow"
        Action = [
          "sts:AssumeRole",
          "sts:TagSession",
        ]
        Principal = {
          Service = "pods.eks.amazonaws.com"
        }
      }]
    })
  }

  resource "aws_iam_role_policy" "cluster_autoscaler" {
    name = "${var.app_name}-cluster-autoscaler-policy"
    role = aws_iam_role.cluster_autoscaler.id

    policy = jsonencode({
      Version = "2012-10-17"
      Statement = [{
        Effect = "Allow"
        Action = [
          "autoscaling:Describe*",
          "autoscaling:SetDesiredCapacity",
          "autoscaling:TerminateInstanceInAutoScalingGroup",
          "ec2:DescribeLaunchTemplateVersions",
          "ec2:DescribeInstanceTypes",
          "ec2:DescribeImages",
          "ec2:GetInstanceTypesFromInstanceRequirements",
          "eks:DescribeNodegroup",
        ]
        Resource = "*"
      }]
    })
  }

  resource "aws_eks_pod_identity_association" "cluster_autoscaler" {
    cluster_name    = aws_eks_cluster.cluster.name
    namespace       = "kube-system"
    service_account = "cluster-autoscaler"
    role_arn        = aws_iam_role.cluster_autoscaler.arn

    depends_on = [aws_eks_addon.pod_identity]
  }
  ```
- `tests/test_gco_dev_platform.py`: update `test_terraform_node_group_uses_node_variables` only. Keep its `read("terraform/kubernetes-cluster.tf")` style, locate the `aws_eks_node_group.default` block, and assert `desired_size = var.node_count`, `min_size = var.node_min_count`, `max_size = var.node_max_count`, and `ignore_changes = [scaling_config[0].desired_size]`. Remove the old assertions that min/max use `var.node_count`.
- `tests/test_cluster_autoscaler.py`: create with `REPO_ROOT = Path(__file__).resolve().parent.parent` and `def read(path: str) -> str:`. Add these tests:
  - `test_terraform_node_min_and_max_variables`: asserts `variable "node_min_count"` has `type = number` and `default = 1`; asserts `variable "node_max_count"` has `type = number`, `default = 3`, and contains `var.node_max_count >= 1`.
  - `test_terraform_node_group_scaling_uses_new_variables`: regex/locate `resource "aws_eks_node_group" "default"` and assert the three scaling lines and the lifecycle ignore line above.
  - `test_terraform_pod_identity_addon_exists`: locate `resource "aws_eks_addon" "pod_identity"` and assert `addon_name = "eks-pod-identity-agent"` and `cluster_name = aws_eks_cluster.cluster.name`.
  - `test_terraform_cluster_autoscaler_iam_role_and_policy`: locate `resource "aws_iam_role" "cluster_autoscaler"`; assert it contains `pods.eks.amazonaws.com`, `sts:AssumeRole`, `sts:TagSession`; assert `terraform/iam.tf` contains all eight action strings from the policy above.
  - `test_terraform_cluster_autoscaler_pod_identity_association`: locate `resource "aws_eks_pod_identity_association" "cluster_autoscaler"`; assert `namespace = "kube-system"`, `service_account = "cluster-autoscaler"`, `role_arn = aws_iam_role.cluster_autoscaler.arn`.

**Definition of done:**
- [ ] `tests/test_cluster_autoscaler.py`, `test_terraform_node_min_and_max_variables`: proves spec behaviours 1–3 by reading `terraform/variables.tf`; no teardown needed.
- [ ] `tests/test_cluster_autoscaler.py`, `test_terraform_node_group_scaling_uses_new_variables`: proves spec behaviours 4–5 by reading `terraform/kubernetes-cluster.tf`; no teardown needed.
- [ ] `tests/test_cluster_autoscaler.py`, `test_terraform_pod_identity_addon_exists`: proves spec behaviour 7 by reading `terraform/kubernetes-cluster.tf`; no teardown needed.
- [ ] `tests/test_cluster_autoscaler.py`, `test_terraform_cluster_autoscaler_iam_role_and_policy`: proves spec behaviours 8–9 by reading `terraform/iam.tf`; no teardown needed.
- [ ] `tests/test_cluster_autoscaler.py`, `test_terraform_cluster_autoscaler_pod_identity_association`: proves spec behaviour 10 by reading `terraform/iam.tf`; no teardown needed.
- [ ] `tests/test_gco_dev_platform.py`, `test_terraform_node_group_uses_node_variables`: proves spec behaviour 6 by reading the updated Terraform; no teardown needed.

**Verify:**
```bash
python -m pytest tests/test_cluster_autoscaler.py tests/test_gco_dev_platform.py::test_terraform_node_group_uses_node_variables -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Cluster Autoscaler manifest and apply script
<!-- phase: 2 -->
<!-- targets: kubernetes/cluster-autoscaler.yaml, scripts/cluster-autoscaler-up.sh, tests/test_cluster_autoscaler.py -->
<!-- frozen: terraform/variables.tf, terraform/kubernetes-cluster.tf, terraform/iam.tf, tests/test_gco_dev_platform.py, tests/test_deploy_workflow.py, kubernetes/deploy.yaml, kubernetes/gco-dev.yaml, .github/workflows/deploy.yaml -->

**Goal:** Add the autoscaler manifest and apply/rollout script, with tests proving image, RBAC object set, no IRSA annotation, required env handling, substitution/apply/rollout order, and bash syntax.

**Changes:**
- `kubernetes/cluster-autoscaler.yaml`: create exactly this manifest. It uses the upstream autodiscover object set, the required image and flags, and no `eks.amazonaws.com/role-arn` annotation anywhere.
  ```yaml
  ---
  apiVersion: v1
  kind: ServiceAccount
  metadata:
    name: cluster-autoscaler
    namespace: kube-system
    labels:
      app: cluster-autoscaler
  ---
  apiVersion: rbac.authorization.k8s.io/v1
  kind: ClusterRole
  metadata:
    name: cluster-autoscaler
    labels:
      app: cluster-autoscaler
  rules:
    - apiGroups: [""]
      resources: ["events", "endpoints"]
      verbs: ["get", "list", "watch", "create", "patch", "update"]
    - apiGroups: [""]
      resources: ["pods/eviction"]
      verbs: ["create"]
    - apiGroups: [""]
      resources: ["pods/status"]
      verbs: ["update"]
    - apiGroups: [""]
      resources: ["endpoints"]
      resourceNames: ["cluster-autoscaler"]
      verbs: ["get", "update"]
    - apiGroups: [""]
      resources: ["nodes"]
      verbs: ["watch", "list", "get", "update"]
    - apiGroups: [""]
      resources:
        - "namespaces"
        - "pods"
        - "services"
        - "replicationcontrollers"
        - "persistentvolumeclaims"
        - "persistentvolumes"
      verbs: ["watch", "list", "get"]
    - apiGroups: ["storage.k8s.io"]
      resources: ["storageclasses", "csinodes", "csidrivers", "csistoragecapacities"]
      verbs: ["watch", "list", "get"]
    - apiGroups: ["batch", "extensions"]
      resources: ["jobs", "cronjobs"]
      verbs: ["get", "list", "watch", "patch"]
    - apiGroups: ["apps", "extensions"]
      resources: ["daemonsets", "replicasets", "statefulsets"]
      verbs: ["watch", "list", "get"]
    - apiGroups: ["policy"]
      resources: ["poddisruptionbudgets"]
      verbs: ["watch", "list"]
    - apiGroups: ["coordination.k8s.io"]
      resources: ["leases"]
      verbs: ["create"]
    - apiGroups: ["coordination.k8s.io"]
      resources: ["leases"]
      resourceNames: ["cluster-autoscaler"]
      verbs: ["get", "update"]
    - apiGroups: ["autoscaling.k8s.io"]
      resources: ["verticalpodautoscalers"]
      verbs: ["get", "list", "watch"]
    - apiGroups: ["autoscaling"]
      resources: ["horizontalpodautoscalers"]
      verbs: ["watch", "list", "get"]
  ---
  apiVersion: rbac.authorization.k8s.io/v1
  kind: ClusterRoleBinding
  metadata:
    name: cluster-autoscaler
    labels:
      app: cluster-autoscaler
  roleRef:
    apiGroup: rbac.authorization.k8s.io
    kind: ClusterRole
    name: cluster-autoscaler
  subjects:
    - kind: ServiceAccount
      name: cluster-autoscaler
      namespace: kube-system
  ---
  apiVersion: rbac.authorization.k8s.io/v1
  kind: Role
  metadata:
    name: cluster-autoscaler
    namespace: kube-system
    labels:
      app: cluster-autoscaler
  rules:
    - apiGroups: [""]
      resources: ["configmaps"]
      verbs: ["create", "list", "watch"]
    - apiGroups: [""]
      resources: ["configmaps"]
      resourceNames: ["cluster-autoscaler-status", "cluster-autoscaler-priority-expander"]
      verbs: ["get", "update", "delete"]
    - apiGroups: ["coordination.k8s.io"]
      resources: ["leases"]
      verbs: ["create"]
    - apiGroups: ["coordination.k8s.io"]
      resources: ["leases"]
      resourceNames: ["cluster-autoscaler"]
      verbs: ["get", "update"]
  ---
  apiVersion: rbac.authorization.k8s.io/v1
  kind: RoleBinding
  metadata:
    name: cluster-autoscaler
    namespace: kube-system
    labels:
      app: cluster-autoscaler
  roleRef:
    apiGroup: rbac.authorization.k8s.io
    kind: Role
    name: cluster-autoscaler
  subjects:
    - kind: ServiceAccount
      name: cluster-autoscaler
      namespace: kube-system
  ---
  apiVersion: apps/v1
  kind: Deployment
  metadata:
    name: cluster-autoscaler
    namespace: kube-system
    labels:
      app: cluster-autoscaler
  spec:
    replicas: 1
    selector:
      matchLabels:
        app: cluster-autoscaler
    template:
      metadata:
        labels:
          app: cluster-autoscaler
      spec:
        priorityClassName: system-cluster-critical
        securityContext:
          runAsNonRoot: true
          runAsUser: 65534
          fsGroup: 65534
        serviceAccountName: cluster-autoscaler
        containers:
          - image: registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0
            name: cluster-autoscaler
            resources:
              limits:
                cpu: 100m
                memory: 600Mi
              requests:
                cpu: 100m
                memory: 600Mi
            command:
              - ./cluster-autoscaler
              - --v=4
              - --stderrthreshold=info
              - --cloud-provider=aws
              - --skip-nodes-with-local-storage=false
              - --expander=least-waste
              - --node-group-auto-discovery=asg:tag=k8s.io/cluster-autoscaler/enabled,k8s.io/cluster-autoscaler/${EKS_CLUSTER_NAME}
            volumeMounts:
              - name: ssl-certs
                mountPath: /etc/ssl/certs/ca-certificates.crt
                readOnly: true
            imagePullPolicy: "Always"
        volumes:
          - name: ssl-certs
            hostPath:
              path: /etc/ssl/certs/ca-certificates.crt
  ```
- `scripts/cluster-autoscaler-up.sh`: create executable script:
  ```bash
  #!/usr/bin/env bash
  #
  # Applies the Cluster Autoscaler manifest with EKS_CLUSTER_NAME substituted and
  # waits for the Deployment rollout. Required env: EKS_CLUSTER_NAME.
  #
  set -euo pipefail

  if [ -z "${EKS_CLUSTER_NAME:-}" ]; then
    echo "set EKS_CLUSTER_NAME" >&2
    exit 2
  fi

  envsubst '${EKS_CLUSTER_NAME}' < kubernetes/cluster-autoscaler.yaml | kubectl apply -f -

  kubectl rollout status deployment/cluster-autoscaler -n kube-system --timeout=300s
  ```
- `tests/test_cluster_autoscaler.py`: append `import os`, `import subprocess`, and a fake-kubectl helper:
  - `def _fake_kubectl(tmp_path: Path) -> tuple[Path, Path]`: create `tmp_path/bin/kubectl` executable, append `"$*"` to `${KUBECTL_CALLS}/calls`, exit 1 when `$1 == ${FAKE_FAIL_ON:-}`, and for `apply` save stdin to `${KUBECTL_CALLS}/stdin`. Return `(bin_dir, call_dir)`.
  - `def _run_script(tmp_path: Path, env_overrides: dict[str, str]) -> subprocess.CompletedProcess`: copy `os.environ`, remove `EKS_CLUSTER_NAME`, apply `env_overrides`, prepend `bin_dir` to `PATH`, set `KUBECTL_CALLS`, and run `["bash", "scripts/cluster-autoscaler-up.sh"]` with `cwd=REPO_ROOT`, `text=True`, `capture_output=True`.
  Add tests:
  - `test_cluster_autoscaler_manifest_upstream_objects_and_image`: read `kubernetes/cluster-autoscaler.yaml`; assert kinds `ServiceAccount`, `ClusterRole`, `ClusterRoleBinding`, `Role`, `RoleBinding`, `Deployment`; assert `name: cluster-autoscaler`, `namespace: kube-system`, image `registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0`, and the three required flags including the literal `k8s.io/cluster-autoscaler/${EKS_CLUSTER_NAME}`.
  - `test_cluster_autoscaler_manifest_has_no_irsa_annotation`: assert `eks.amazonaws.com/role-arn` not in the manifest.
  - `test_cluster_autoscaler_script_requires_cluster_name`: run `_run_script` without `EKS_CLUSTER_NAME`; assert non-zero exit, `EKS_CLUSTER_NAME` in `stderr`, and no `calls` file was created.
  - `test_cluster_autoscaler_script_applies_substituted_manifest_and_waits`: run with `{"EKS_CLUSTER_NAME": "test-cluster"}`; assert exit 0; assert call lines are `apply -f -` then `rollout status deployment/cluster-autoscaler -n kube-system --timeout=300s`; assert saved stdin contains `k8s.io/cluster-autoscaler/test-cluster` and no literal `${EKS_CLUSTER_NAME}`.
  - `test_cluster_autoscaler_script_fails_when_apply_fails`: run with `FAKE_FAIL_ON=apply`; assert non-zero exit.
  - `test_cluster_autoscaler_script_fails_when_rollout_fails`: run with `FAKE_FAIL_ON=rollout`; assert non-zero exit.
  - `test_cluster_autoscaler_script_passes_bash_syntax_check`: run `bash -n scripts/cluster-autoscaler-up.sh` from `REPO_ROOT`; assert exit 0.

**Definition of done:**
- [ ] `tests/test_cluster_autoscaler.py`, `test_cluster_autoscaler_manifest_upstream_objects_and_image`: proves spec behaviours 11–13; pure file read, no teardown.
- [ ] `tests/test_cluster_autoscaler.py`, `test_cluster_autoscaler_manifest_has_no_irsa_annotation`: proves spec behaviour 12; pure file read, no teardown.
- [ ] `tests/test_cluster_autoscaler.py`, `test_cluster_autoscaler_script_requires_cluster_name`: proves spec behaviour 14; uses `tmp_path` fake kubectl, cleaned automatically, no background processes.
- [ ] `tests/test_cluster_autoscaler.py`, `test_cluster_autoscaler_script_applies_substituted_manifest_and_waits`: proves spec behaviour 15 and script substitution/apply/rollout order; `subprocess.run` waits, `tmp_path` cleans up.
- [ ] `tests/test_cluster_autoscaler.py`, `test_cluster_autoscaler_script_fails_when_apply_fails` and `test_cluster_autoscaler_script_fails_when_rollout_fails`: prove the script’s non-zero failure contract; `tmp_path` fake kubectl, cleaned automatically.
- [ ] `tests/test_cluster_autoscaler.py`, `test_cluster_autoscaler_script_passes_bash_syntax_check`: proves spec behaviour 16; no teardown.

**Verify:**
```bash
python -m pytest tests/test_cluster_autoscaler.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Deploy step and autoscaler-friendly workload requests
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, kubernetes/deploy.yaml, kubernetes/gco-dev.yaml, tests/test_cluster_autoscaler.py -->
<!-- frozen: terraform/variables.tf, terraform/kubernetes-cluster.tf, terraform/iam.tf, kubernetes/cluster-autoscaler.yaml, scripts/cluster-autoscaler-up.sh, tests/test_gco_dev_platform.py, tests/test_deploy_workflow.py -->

**Goal:** Run the autoscaler script immediately after kubeconfig, add the specified resource requests and safe-to-evict annotation, and prove the workflow order and manifest shapes.

**Changes:**
- `.github/workflows/deploy.yaml`: in the deploy job, insert this step immediately after `Update kubeconfig for EKS` and before `Deploy to EKS`:
  ```yaml
        - name: Deploy cluster autoscaler
          env:
            EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}
          run: bash ./scripts/cluster-autoscaler-up.sh
  ```
- `kubernetes/deploy.yaml`: add resource requests only.
  - In the `db` container, after `ports`, add:
    ```yaml
            resources:
              requests:
                cpu: 100m
                memory: 256Mi
    ```
  - In the `s3-storage` container, after `ports`, add:
    ```yaml
            resources:
              requests:
                cpu: 50m
                memory: 128Mi
    ```
  - In the `video-streaming` container, after `ports`, add:
    ```yaml
            resources:
              requests:
                cpu: 50m
                memory: 128Mi
    ```
  Do not add limits or other `resources` fields.
- `kubernetes/gco-dev.yaml`: in the `gco` Deployment pod template metadata, add:
  ```yaml
        annotations:
          cluster-autoscaler.kubernetes.io/safe-to-evict: "true"
  ```
  Keep the existing `labels: app: gco`.
- `tests/test_cluster_autoscaler.py`: append helpers/tests:
  - `def _workflow_steps(text: str) -> dict[str, str]`: match `^      - name: (.+)$` with `re.M`, map each step name to its block up to the next step or EOF.
  - `def _container_block(manifest: str, name: str) -> str`: regex `(?ms)^        - name: <name>\s*$.*?(?=^        - name: |\Z)` and return the match, failing the test if absent.
  - `test_deploy_workflow_has_cluster_autoscaler_step_after_kubeconfig`: read `.github/workflows/deploy.yaml`; assert `list(steps).index("Deploy cluster autoscaler") == list(steps).index("Update kubeconfig for EKS") + 1`; assert the block contains `bash ./scripts/cluster-autoscaler-up.sh` and `EKS_CLUSTER_NAME: ${{ env.EKS_CLUSTER_NAME }}`.
  - `test_deploy_manifest_container_requests`: read `kubernetes/deploy.yaml`; assert the `db` block contains `resources:` → `requests:` → `cpu: 100m` → `memory: 256Mi`; assert `s3-storage` and `video-streaming` blocks each contain `cpu: 50m` and `memory: 128Mi`.
  - `test_gco_dev_pod_template_has_safe_to_evict_annotation`: read `kubernetes/gco-dev.yaml`; locate the `gco` Deployment and assert its pod-template metadata contains `cluster-autoscaler.kubernetes.io/safe-to-evict: "true"`.

**Definition of done:**
- [ ] `tests/test_cluster_autoscaler.py`, `test_deploy_workflow_has_cluster_autoscaler_step_after_kubeconfig`: proves spec behaviour 17; pure file read, no teardown.
- [ ] `tests/test_cluster_autoscaler.py`, `test_deploy_manifest_container_requests`: proves spec behaviours 18–19; pure file read, no teardown.
- [ ] `tests/test_cluster_autoscaler.py`, `test_gco_dev_pod_template_has_safe_to_evict_annotation`: proves spec behaviour 20; pure file read, no teardown.
- [ ] `tests/test_cluster_autoscaler.py` now contains the Terraform, manifest/script, workflow, request, and gco annotation tests required by spec behaviour 21.

**Verify:**
```bash
python -m pytest tests/test_cluster_autoscaler.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The Terraform tests read files as text, so a provider-schema or `terraform validate` problem with `aws_eks_addon.pod_identity` / `aws_eks_pod_identity_association` would not be caught by Phase 1’s Verify block. The resource shapes and provider `~> 5.70` are followed exactly; a real Terraform plan remains the final runtime check.
- The Cluster Autoscaler manifest test checks the required objects, image, flags and absence of IRSA, but not every RBAC verb. A missing upstream verb would only appear at runtime; Phase 2’s manifest test catches the major shape regressions.
- The workflow step assumes the deploy job exposes `EKS_CLUSTER_NAME`, as the spec states. Phase 3’s test asserts the step sets it, but a differently named job env would fail only in a real deploy.
- Existing `tests/test_deploy_workflow.py` remains frozen and is not run by the phase blocks, so it runs at final whole-suite verification; Phase 3’s new order test catches the immediate-after-kubeconfig requirement directly.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/014-litellm-gateway-piece-2-elastic-node/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/014-litellm-gateway-piece-2-elastic-node`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

