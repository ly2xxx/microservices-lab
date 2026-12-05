<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-2@0ede203 -->
## Summary
This change makes the EKS cluster’s default managed node group elastic between configurable minimum and maximum bounds using Cluster Autoscaler in `kube-system`. It adds the Terraform variables and AWS plumbing, the Cluster Autoscaler manifest and deploy step, and the resource requests/safe-to-evict annotation needed for autoscaling, while leaving hosted-app behaviour unchanged.

## Behaviour
1. Given `terraform/variables.tf`, when the file is read, then it declares `node_min_count` as a `number` variable with default `1`.
2. Given `terraform/variables.tf`, when the file is read, then it declares `node_max_count` as a `number` variable with default `3` and a validation condition requiring `var.node_max_count >= 1`.
3. Given `node_max_count` is configured below `1`, when Terraform validates the configuration, then the validation rejects it.
4. Given `terraform/kubernetes-cluster.tf`, when `aws_eks_node_group.default`’s `scaling_config` is read, then `desired_size` is `var.node_count`, `min_size` is `var.node_min_count`, and `max_size` is `var.node_max_count`.
5. Given `aws_eks_node_group.default`, when its lifecycle block is read, then it ignores changes to `scaling_config[0].desired_size`.
6. Given `tests/test_gco_dev_platform.py::test_terraform_node_group_uses_node_variables`, when the test suite runs without AWS, then the updated test asserts `desired_size`, `min_size`, and `max_size` use `var.node_count`, `var.node_min_count`, and `var.node_max_count`.
7. Given `terraform/kubernetes-cluster.tf`, when it is read, then `aws_eks_addon.pod_identity` exists for addon `eks-pod-identity-agent` and follows the existing `aws_eks_addon.vpc_cni` pattern.
8. Given `terraform/iam.tf`, when the `aws_iam_role.cluster_autoscaler` trust policy is read, then it allows `pods.eks.amazonaws.com` to perform `sts:AssumeRole` and `sts:TagSession`.
9. Given the inline policy on `aws_iam_role.cluster_autoscaler`, when it is read, then it grants the autoscaler AWS actions for autoscaling `Describe*`, `SetDesiredCapacity`, `TerminateInstanceInAutoScalingGroup`; EC2 `DescribeLaunchTemplateVersions`, `DescribeInstanceTypes`, `DescribeImages`, `GetInstanceTypesFromInstanceRequirements`; and EKS `DescribeNodegroup`.
10. Given `terraform/iam.tf`, when `aws_eks_pod_identity_association.cluster_autoscaler` is read, then it associates namespace `kube-system` and service account `cluster-autoscaler` with `aws_iam_role.cluster_autoscaler`.
11. Given `kubernetes/cluster-autoscaler.yaml`, when it is read, then it contains the upstream Cluster Autoscaler ServiceAccount named `cluster-autoscaler` in namespace `kube-system`, its upstream RBAC objects, and a Deployment using image `registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0`.
12. Given `kubernetes/cluster-autoscaler.yaml`, when it is read, then it contains no IRSA annotation (`eks.amazonaws.com/role-arn`).
13. Given `kubernetes/cluster-autoscaler.yaml`, when the Deployment args are read, then they include `--skip-nodes-with-local-storage=false`, `--expander=least-waste`, and `--node-group-auto-discovery=asg:tag=k8s.io/cluster-autoscaler/enabled,k8s.io/cluster-autoscaler/${EKS_CLUSTER_NAME}`.
14. Given `scripts/cluster-autoscaler-up.sh` is run with `EKS_CLUSTER_NAME` unset or empty, when the script starts, then it exits non-zero and reports `EKS_CLUSTER_NAME` before invoking `kubectl`.
15. Given `scripts/cluster-autoscaler-up.sh` is run with `EKS_CLUSTER_NAME` set and a fake `kubectl` on `PATH`, when it succeeds, then it substitutes only `${EKS_CLUSTER_NAME}` in `kubernetes/cluster-autoscaler.yaml`, applies that manifest, and waits for the cluster-autoscaler Deployment rollout in `kube-system`.
16. Given `scripts/cluster-autoscaler-up.sh`, when `bash -n` is run, then it exits `0`.
17. Given `.github/workflows/deploy.yaml`, when the deploy job steps are read in order, then the step named `Deploy cluster autoscaler` appears immediately after `Update kubeconfig for EKS`.
18. Given `kubernetes/deploy.yaml`, when the `db` container is read, then its `resources.requests` are `cpu: 100m` and `memory: 256Mi`.
19. Given `kubernetes/deploy.yaml`, when the `s3-storage` and `video-streaming` containers are read, then each has `resources.requests` of `cpu: 50m` and `memory: 128Mi`.
20. Given `kubernetes/gco-dev.yaml`, when the pod template metadata for the `gco` Deployment is read, then it has annotation `cluster-autoscaler.kubernetes.io/safe-to-evict: "true"`.
21. Given `tests/test_cluster_autoscaler.py`, when the test suite runs without network access, secrets, or manual steps, then it covers the Terraform variables/resources, Cluster Autoscaler manifest, script requirement/apply/rollout, deploy step order, request values, and gco safe-to-evict annotation.
22. Given the existing test suite, when it is run after the change, then all existing tests still pass.

## Interfaces
**Terraform**
- `terraform/variables.tf`
  - Add `variable "node_min_count"`: `type = number`, `default = 1`.
  - Add `variable "node_max_count"`: `type = number`, `default = 3`, with validation condition `var.node_max_count >= 1`.
- `terraform/kubernetes-cluster.tf`
  - Change `aws_eks_node_group.default.scaling_config`: `desired_size = var.node_count`, `min_size = var.node_min_count`, `max_size = var.node_max_count`.
  - Add lifecycle ignore rule: `ignore_changes = [scaling_config[0].desired_size]`.
  - Add `aws_eks_addon.pod_identity` with `addon_name = "eks-pod-identity-agent"`, following the existing `aws_eks_addon.vpc_cni` pattern.
- `terraform/iam.tf`
  - Add `aws_iam_role.cluster_autoscaler` trusted by `pods.eks.amazonaws.com` with actions `sts:AssumeRole` and `sts:TagSession`.
  - Add an inline policy on `aws_iam_role.cluster_autoscaler` for autoscaling `Describe*`, `SetDesiredCapacity`, `TerminateInstanceInAutoScalingGroup`; EC2 `DescribeLaunchTemplateVersions`, `DescribeInstanceTypes`, `DescribeImages`, `GetInstanceTypesFromInstanceRequirements`; and EKS `DescribeNodegroup`.
  - Add `aws_eks_pod_identity_association.cluster_autoscaler`: `namespace = "kube-system"`, `service_account = "cluster-autoscaler"`, `role_arn = aws_iam_role.cluster_autoscaler.arn`.
- `tests/test_gco_dev_platform.py`
  - Update `test_terraform_node_group_uses_node_variables` to assert `desired_size = var.node_count`, `min_size = var.node_min_count`, and `max_size = var.node_max_count`.

**Kubernetes, scripts and workflow**
- `kubernetes/cluster-autoscaler.yaml`
  - Add the upstream `cluster-autoscaler-1.37.0` example objects: ServiceAccount `cluster-autoscaler` in `kube-system`, ClusterRole, Role, both bindings, and Deployment; copy the RBAC verbatim.
  - Use image `registry.k8s.io/autoscaling/cluster-autoscaler:v1.37.0`.
  - Include flags `--skip-nodes-with-local-storage=false`, `--expander=least-waste`, and `--node-group-auto-discovery=asg:tag=k8s.io/cluster-autoscaler/enabled,k8s.io/cluster-autoscaler/${EKS_CLUSTER_NAME}`.
  - Do not add an IRSA annotation.
- `scripts/cluster-autoscaler-up.sh`
  - Shell script, no positional arguments.
  - Required environment variable: `EKS_CLUSTER_NAME`.
  - Exit `0` on success; non-zero when `EKS_CLUSTER_NAME` is missing, manifest substitution/apply fails, or rollout fails.
  - Applies `kubernetes/cluster-autoscaler.yaml` after substituting only `${EKS_CLUSTER_NAME}`, then waits for the cluster-autoscaler Deployment rollout in `kube-system`.
- `.github/workflows/deploy.yaml`
  - Add a deploy-job step named `Deploy cluster autoscaler` immediately after `Update kubeconfig for EKS`.
  - The step invokes `scripts/cluster-autoscaler-up.sh` with `EKS_CLUSTER_NAME` available from the deploy job environment.
- `kubernetes/deploy.yaml`
  - Add `resources.requests` for container `db`: `cpu: 100m`, `memory: 256Mi`.
  - Add `resources.requests` for containers `s3-storage` and `video-streaming`: `cpu: 50m`, `memory: 128Mi`.
- `kubernetes/gco-dev.yaml`
  - Add pod template annotation `cluster-autoscaler.kubernetes.io/safe-to-evict: "true"` on the `gco` Deployment.
- `tests/test_cluster_autoscaler.py`
  - Add a pytest file that reads files as text and runs scripts with fake `kubectl`/`aws`, without network access, secrets, or manual steps.

## Out of scope
- A LiteLLM database, virtual keys, or a public LiteLLM endpoint.
- Karpenter or EKS Auto Mode.
- Changing gco’s default models, production secrets, or hosted-app behaviour.
- Rewriting gco’s direct Ollama path or routing behaviour.
- Adding resource limits or other `kubernetes/deploy.yaml` changes beyond the specified `resources.requests`.
- Changing node groups other than the EKS cluster’s default managed node group.

## Open questions
- The approved design names Terraform resources but not every `.tf` file placement. Assumption: variables go in `terraform/variables.tf`, node group and `aws_eks_addon.pod_identity` go in `terraform/kubernetes-cluster.tf`, and `aws_iam_role.cluster_autoscaler`/`aws_eks_pod_identity_association.cluster_autoscaler` go in `terraform/iam.tf`.
- The approved design does not give the validation `error_message` text. Assumption: use a clear message and have tests assert the `>= 1` condition, not the wording.
- The approved design does not name the Deployment resource for the rollout wait. Assumption: wait for `deployment/cluster-autoscaler` in `kube-system`, matching the upstream example.
- The approved design does not name individual test functions in `tests/test_cluster_autoscaler.py`. Assumption: use descriptive pytest functions covering the listed behaviours.
