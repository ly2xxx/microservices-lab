<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-2@7ac4dbb -->
## Summary
Adds the EBS CSI driver to the EKS Terraform, including its pod identity role and policy, and adds LiteLLM/EBS cleanup scripts to the destroy path. Operators can create EBS-backed gp3 volumes, and destroying the environment removes the `llm` namespace and orphaned available cluster-tagged volumes. Existing gateway behavior and tests are otherwise unchanged.

## Behaviour
1. Given `terraform/kubernetes-cluster.tf`, when read as text, then it declares `aws_eks_addon.ebs_csi` with `addon_name = "aws-ebs-csi-driver"`, both conflict-resolution fields set to `"OVERWRITE"`, `cluster_name = aws_eks_cluster.cluster.name`, and `depends_on = [aws_eks_pod_identity_association.ebs_csi]`.
2. Given `terraform/iam.tf`, when read as text, then it declares `aws_iam_role.ebs_csi` named `"${var.app_name}-ebs-csi"` whose assume-role policy trusts `pods.eks.amazonaws.com` for `sts:AssumeRole` and `sts:TagSession`.
3. Given `terraform/iam.tf`, when read as text, then it declares `aws_iam_role_policy_attachment.ebs_csi` with `role = aws_iam_role.ebs_csi.name` and `policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"`.
4. Given `terraform/iam.tf`, when read as text, then it declares `aws_eks_pod_identity_association.ebs_csi` with `cluster_name = aws_eks_cluster.cluster.name`, `namespace = "kube-system"`, `service_account = "ebs-csi-controller-sa"`, and `role_arn = aws_iam_role.ebs_csi.arn`.
5. Given namespace `llm` is absent and a fake `kubectl` records calls, when `scripts/litellm-down.sh` runs, then its namespace-delete call is exactly `delete namespace llm --ignore-not-found --wait=true --timeout=600s` and the script does not fail because the namespace is absent.
6. Given a fake `kubectl` reports a PersistentVolume with `claimRef.namespace` `llm` once and then reports none, when `scripts/litellm-down.sh` runs, then it checks again and exits 0 once no such PersistentVolume remains.
7. Given a fake `kubectl` always reports a PersistentVolume with `claimRef.namespace` `llm`, when `scripts/litellm-down.sh` reaches its 300 s wait deadline, then it exits 1 and prints a timeout message.
8. Given a fake `kubectl` reports only PersistentVolumes whose `claimRef.namespace` is not `llm`, when `scripts/litellm-down.sh` runs, then it exits 0 without waiting for those volumes.
9. Given `EKS_CLUSTER_NAME` is set and a fake `aws` records calls, when `scripts/sweep-ebs-volumes.sh` runs, then it requests volumes filtered by tag `microservices-lab/cluster=$EKS_CLUSTER_NAME` and status `available`.
10. Given a fake `aws` returns two available volumes matching that tag and status, when `scripts/sweep-ebs-volumes.sh` runs, then it deletes both volumes and prints exactly one line per volume.
11. Given a fake `aws` returns no volumes matching that tag and status, when `scripts/sweep-ebs-volumes.sh` runs, then it makes no delete calls and exits 0.
12. Given a fake `aws` returns available volumes without that tag or tagged volumes that are not available, when `scripts/sweep-ebs-volumes.sh` runs, then it does not delete or print those volumes.
13. Given `.github/workflows/deploy.yaml`, when the destroy job steps are read in order, then `Delete LiteLLM (releases its volume and load balancer)` is immediately after `Delete application resources (releases the LoadBalancer)` and its run text is exactly `bash ./scripts/litellm-down.sh || echo "No LiteLLM to delete."`.
14. Given `.github/workflows/deploy.yaml`, when the destroy job steps are read in order, then `Sweep orphaned EBS volumes` is immediately after `Terraform destroy`, has `if: always()`, appears before `Diagnostics`, and `Diagnostics` remains last.
15. Given `scripts/litellm-down.sh` and `scripts/sweep-ebs-volumes.sh`, when `bash -n` is run on each file, then each command exits 0.
16. Given `tests/test_litellm_storage.py`, when it runs with no network, no cluster, and no secrets, then it proves the EBS CSI Terraform declarations, both cleanup scripts, both `bash -n` checks, and the destroy-job step ordering.
17. Given the full pytest suite, when it runs with no network, no cluster, and no secrets, then all tests pass, including the existing tests.

## Interfaces
### `terraform/kubernetes-cluster.tf`
- Add `resource "aws_eks_addon" "ebs_csi"` with:
  - `cluster_name = aws_eks_cluster.cluster.name`
  - `addon_name = "aws-ebs-csi-driver"`
  - `resolve_conflicts_on_create = "OVERWRITE"`
  - `resolve_conflicts_on_update = "OVERWRITE"`
  - `depends_on = [aws_eks_pod_identity_association.ebs_csi]`

### `terraform/iam.tf`
- Add `resource "aws_iam_role" "ebs_csi"` with:
  - `name = "${var.app_name}-ebs-csi"`
  - `assume_role_policy` matching the Cluster Autoscaler trust: service `pods.eks.amazonaws.com`, actions `sts:AssumeRole` and `sts:TagSession`.
- Add `resource "aws_iam_role_policy_attachment" "ebs_csi"` with:
  - `role = aws_iam_role.ebs_csi.name`
  - `policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"`
- Add `resource "aws_eks_pod_identity_association" "ebs_csi"` with:
  - `cluster_name = aws_eks_cluster.cluster.name`
  - `namespace = "kube-system"`
  - `service_account = "ebs-csi-controller-sa"`
  - `role_arn = aws_iam_role.ebs_csi.arn`

### `scripts/litellm-down.sh`
- New executable Bash script.
- Required environment variables: none.
- Runs `kubectl delete namespace llm --ignore-not-found --wait=true --timeout=600s`.
- After the delete, polls at most once every 10 s for at most 300 s until no PersistentVolume has `claimRef.namespace` `llm`.
- Exits 0 on success; exits 1 with a timeout message when the PersistentVolume wait deadline passes.

### `scripts/sweep-ebs-volumes.sh`
- New executable Bash script.
- Reads `EKS_CLUSTER_NAME` from the environment.
- Calls `aws ec2 describe-volumes` filtered by tag `microservices-lab/cluster=$EKS_CLUSTER_NAME` and `status=available`.
- Deletes each matching volume and prints one line per deleted volume.
- Exits 0 when no matching volumes are found.

### `.github/workflows/deploy.yaml`
- In the `destroy` job, add step `Delete LiteLLM (releases its volume and load balancer)` immediately after `Delete application resources (releases the LoadBalancer)` with:
  - `run: bash ./scripts/litellm-down.sh || echo "No LiteLLM to delete."`
- In the `destroy` job, add step `Sweep orphaned EBS volumes` immediately after `Terraform destroy` and before `Diagnostics` with:
  - `if: always()`
  - invokes `scripts/sweep-ebs-volumes.sh`

### `tests/test_litellm_storage.py`
- New pytest module.
- Reads Terraform and workflow files as text.
- Runs both scripts with fake `kubectl` and `aws` on `PATH` under `tmp_path`.
- Runs `bash -n` on both new scripts.
- Uses no network, no cluster, and no secrets.

## Out of scope
- TLS or a domain name for the UI, SSO, LiteLLM virtual keys created by code, RDS, changes in `ly2xxx/gco`, Karpenter, or a second LiteLLM replica.
- Piece 3 work: the `litellm-db` StatefulSet/Service/Secret, the `gp3` StorageClass, the `litellm-ui` Service, and `LITELLM_UI_ALLOWED_CIDRS`.
- Changing `scripts/litellm-up.sh`, `kubernetes/litellm.yaml`, the gateway route in `gco-dev.yaml`, or existing application workloads.
- Creating PVCs or StorageClasses, or deleting EBS volumes that are not both tagged `microservices-lab/cluster=$EKS_CLUSTER_NAME` and `available`.

## Open questions
None.
