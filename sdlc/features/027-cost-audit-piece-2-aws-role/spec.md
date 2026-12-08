<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/pod-inspector-cost-audit.md#rules-for-every-piece,docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess,docs/pod-inspector-cost-audit.md#done,docs/pod-inspector-cost-audit.md#piece-2@2761e44 -->
## Summary
This change gives the deployed pod inspector a read-only AWS identity through EKS Pod Identity and passes the audit regions from the existing deploy workflow into the pod. Operators can run the existing `/api/audit` from the cluster without AWS keys, and the deploy docs and deployment tests are updated to pin the new role, manifest, script, workflow and settings behaviour.

## Behaviour
1. Given `terraform/iam.tf`, when the `aws_iam_role.pod_inspector` block is inspected, then its name is `${var.app_name}-pod-inspector-role`, its trust policy allows `sts:AssumeRole` and `sts:TagSession`, and its principal service is `pods.eks.amazonaws.com`.
2. Given `terraform/iam.tf`, when the `aws_iam_role_policy.pod_inspector` policy is inspected, then its `Action` list is exactly `sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`, `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`, `elasticloadbalancing:DescribeLoadBalancers`, `eks:ListClusters`, and its `Resource` is `"*"`.
3. Given `terraform/iam.tf`, when `aws_eks_pod_identity_association.pod_inspector` is inspected, then `cluster_name` is `aws_eks_cluster.cluster.name`, `namespace` is `"pod-inspector"`, `service_account` is `"pod-inspector"`, `role_arn` is `aws_iam_role.pod_inspector.arn`, and `depends_on` contains `aws_eks_addon.pod_identity`.
4. Given `kubernetes/pod-inspector.yaml`, when the `pod-inspector` Deployment env is inspected, then it contains `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token` and an `AUDIT_REGIONS` entry whose value is exactly `"__AUDIT_REGIONS__"`.
5. Given `scripts/pod-inspector-up.sh` is run with `AUDIT_REGIONS` unset and a fake `kubectl`, when it renders `kubernetes/pod-inspector.yaml`, then the applied manifest has `AUDIT_REGIONS` value `eu-west-1` and no `__AUDIT_REGIONS__` marker remains.
6. Given `scripts/pod-inspector-up.sh` is run with `AUDIT_REGIONS` set to a value matching `^[a-z0-9-]+(,[a-z0-9-]+)*$`, when it renders `kubernetes/pod-inspector.yaml`, then the applied manifest has `AUDIT_REGIONS` value exactly that value and no `__AUDIT_REGIONS__` marker remains.
7. Given `scripts/pod-inspector-up.sh` is run with `AUDIT_REGIONS` set to an empty string, an uppercase letter, an underscore, a space, a leading comma, a trailing comma, or any other value not matching `^[a-z0-9-]+(,[a-z0-9-]+)*$`, when it starts, then it exits with status 2 before invoking `kubectl`.
8. Given `pod-inspector/` contains one or more `.py` files and `index.html`, when `scripts/pod-inspector-up.sh` builds ConfigMap `pod-inspector-app`, then its data contains one entry per `pod-inspector/*.py` file plus `index.html`, keyed by file name, with each value equal to the file's exact contents.
9. Given any file included in ConfigMap `pod-inspector-app` ends without a trailing newline, when `scripts/pod-inspector-up.sh` builds the ConfigMap, then the ConfigMap value preserves that last line and does not add or drop characters.
10. Given the same `pod-inspector/*.py` files and `index.html`, when `scripts/pod-inspector-up.sh` computes the app checksum, then it replaces `__APP_CHECKSUM__` in `kubernetes/pod-inspector.yaml` with the sha256 of those files concatenated in shell glob order (`pod-inspector/*.py` then `pod-inspector/index.html`).
11. Given `.github/workflows/deploy.yaml`, when the `Deploy pod inspector` step env is inspected, then it contains `AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}` and still contains the existing `POD_INSPECTOR_TOKEN` and `DEPLOY_PROFILE` entries.
12. Given `README.md` section `## Pod inspector`, when it is read, then it contains a paragraph documenting the audit, the `Run audit` action, the `$0.01` Cost Explorer request cost, the EKS Pod Identity role, and copying the local audit script.
13. Given `docs/settings.md` section `Service environment`, when its rows are read, then it has rows for `AUDIT_REGIONS` and `AWS_ENDPOINT_URL` that name `pod-inspector`.
14. Given `pod-inspector/README.md`, when it is read, then it documents the audit and its routes, includes the local run command `AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 pod-inspector/app.py`, and lists every IAM action from the role policy.
15. Given the repository, when the deployment manifests and workflow are inspected, then no new Kubernetes Secret or environment variable contains an AWS access key or secret key for the pod, and no new GitHub secret or variable is referenced.
16. Given `tests/test_pod_inspector_deploy.py`, when it is read, then it contains text assertions for the three Terraform blocks, ConfigMap entries for `aws.py` and `audit.py`, invalid `AUDIT_REGIONS` exiting 2 with no `kubectl` call, the Deployment `AUDIT_REGIONS` entry, the workflow step `AUDIT_REGIONS` entry, and the docs rows.
17. Given the repository, when `pytest` runs without network access, secrets, or manual steps, then all existing tests and the updated `tests/test_pod_inspector_deploy.py` tests pass.

## Interfaces
**`pod-inspector/app.py`**
- No new or changed public signatures. The existing `Settings.audit_regions: list`, `_audit_regions(value) -> list`, `load_settings(env) -> Settings`, `make_handler(client, settings, page, audit=None)`, and route `/api/audit` are reused unchanged.

**`terraform/iam.tf`**
- `resource "aws_iam_role" "pod_inspector"`:
  - `name = "${var.app_name}-pod-inspector-role"`
  - `assume_role_policy` allows `sts:AssumeRole` and `sts:TagSession` for `Principal.Service = "pods.eks.amazonaws.com"`.
  - Exposes `aws_iam_role.pod_inspector.arn`.
- `resource "aws_iam_role_policy" "pod_inspector"`:
  - `role = aws_iam_role.pod_inspector.id`
  - `policy` contains exactly the actions `sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`, `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`, `elasticloadbalancing:DescribeLoadBalancers`, `eks:ListClusters` with `Resource = "*"`.
- `resource "aws_eks_pod_identity_association" "pod_inspector"`:
  - `cluster_name = aws_eks_cluster.cluster.name`
  - `namespace = "pod-inspector"`
  - `service_account = "pod-inspector"`
  - `role_arn = aws_iam_role.pod_inspector.arn`
  - `depends_on = [aws_eks_addon.pod_identity]`

**`kubernetes/pod-inspector.yaml`**
- Deployment `spec.template.spec.containers[name="pod-inspector"].env` adds:
  - `name: "AUDIT_REGIONS"`
  - `value: "__AUDIT_REGIONS__"`
- Existing `INSPECTOR_TOKEN` entry is unchanged.

**`scripts/pod-inspector-up.sh`**
- Environment input `AUDIT_REGIONS` is a string; when unset it defaults to `eu-west-1`.
- `AUDIT_REGIONS` must match `^[a-z0-9-]+(,[a-z0-9-]+)*$`; otherwise the script exits with status 2 before any `kubectl` call.
- ConfigMap `pod-inspector-app` data keys are the basenames of every `pod-inspector/*.py` file plus `index.html`; values are the exact file contents.
- The app checksum is sha256 over `pod-inspector/*.py` in shell glob order followed by `pod-inspector/index.html`, and replaces `__APP_CHECKSUM__` in `kubernetes/pod-inspector.yaml`.
- The validated `AUDIT_REGIONS` value replaces `__AUDIT_REGIONS__` in `kubernetes/pod-inspector.yaml`.

**`.github/workflows/deploy.yaml`**
- Step `Deploy pod inspector` env adds `AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`.
- Existing `POD_INSPECTOR_TOKEN` and `DEPLOY_PROFILE` entries remain unchanged.
- No new GitHub secret or variable is added.

**Documentation**
- `README.md` section `## Pod inspector`: add the audit paragraph.
- `docs/settings.md` section `Service environment`: add `AUDIT_REGIONS` and `AWS_ENDPOINT_URL` rows for `pod-inspector`.
- `pod-inspector/README.md`: add audit, routes, local run and IAM action documentation.

**`tests/test_pod_inspector_deploy.py`**
- Update `test_up_configmap_holds_the_code_exactly` to cover the ConfigMap entries for `app.py`, `aws.py`, `audit.py` and `index.html`.
- Update `test_pod_inspector_deployment_spec` to cover the Deployment `AUDIT_REGIONS` env entry.
- Add text assertions in this file for the Terraform blocks, invalid `AUDIT_REGIONS` behaviour, workflow step env and docs rows.

## Out of scope
- Changing or deleting AWS resources; all AWS calls remain read-only.
- Cost Explorer forecasts, budgets, alerts, charts, other clouds, and `gco-dev.yaml`.
- New GitHub secrets or variables, and any AWS keys in the pod or cluster.
- Reworking the Piece 1 audit checks, AWS client or UI beyond making them deployable in the pod.
- Adding boto3, a requirements file, or an image build.
- Changing the public inspector Service, NLB behaviour, read-only Kubernetes RBAC, or the inspector page.

## Open questions
None.
