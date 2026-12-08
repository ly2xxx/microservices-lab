<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#done,docs/aws-assist-ui.md#piece-3@009defd -->
## Summary

Add the AWS assist UI to the cluster lifecycle: Terraform IAM/Pod Identity, Kubernetes manifests, up/down scripts, deploy/destroy workflow steps, and documentation, mirroring the pod inspector. The UI runs read-only with the shared token, is publicly reachable only in dev with a token, and its namespace and orphaned NLB are removed on destroy. Offline deploy tests cover the new wiring; graph collection, diagram behaviour and existing AWS calls do not change.

## Behaviour

1. Given `terraform/iam.tf`, when inspected, then `aws_iam_role.aws_assist_ui` exists with name `${var.app_name}-aws-assist-ui-role` and the same trust policy as `aws_iam_role.pod_inspector`.
2. Given `aws_iam_role_policy.aws_assist_ui`, when its actions are extracted, then they equal exactly `ec2:DescribeAddresses`, `ec2:DescribeInstances`, `ec2:DescribeNatGateways`, `ec2:DescribeNetworkInterfaces`, `ec2:DescribeVolumes`, `elasticloadbalancing:DescribeLoadBalancers`, `elasticloadbalancing:DescribeTags`, `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeTargetHealth`, and `eks:ListClusters`, with no other actions.
3. Given `aws_eks_pod_identity_association.aws_assist_ui`, when inspected, then its namespace is `aws-assist` and its service account is `aws-assist-ui`.
4. Given `kubernetes/aws-assist-ui.yaml`, when parsed, then it defines Namespace `aws-assist` and ServiceAccount `aws-assist-ui` in namespace `aws-assist`.
5. Given the Deployment `aws-assist-ui` in `kubernetes/aws-assist-ui.yaml`, when parsed, then env `ASSIST_UI_TOKEN` comes from Secret `aws-assist-ui` key `token` and env `REGIONS` has value `__REGIONS__`.
6. Given the Deployment `aws-assist-ui`, when its pod spec is parsed, then ConfigMap `aws-assist-ui-app` is mounted read-only at `/app`, the container runs `python -B /app/app.py`, and it exposes container port `8080`.
7. Given the Deployment `aws-assist-ui`, when its security contexts are parsed, then it sets `runAsNonRoot: true`, `runAsUser: 65534`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, and drops all capabilities.
8. Given `kubernetes/aws-assist-ui.yaml`, when Kubernetes RBAC resources are searched, then no Role, ClusterRole, RoleBinding or ClusterRoleBinding is present.
9. Given Service `aws-assist-ui` in `kubernetes/aws-assist-ui.yaml`, when parsed, then it is type `ClusterIP` and maps Service port `80` to target port `8080`.
10. Given `kubernetes/aws-assist-ui-public.yaml`, when parsed, then Service `aws-assist-ui-public` in namespace `aws-assist` is type `LoadBalancer`, uses the same internet-facing NLB annotations as `kubernetes/pod-inspector-public.yaml`, and selects the `aws-assist-ui` Deployment.
11. Given required source files exist, when `scripts/aws-assist-ui-up.sh` runs with a fake `kubectl`, then it applies ConfigMap `aws-assist-ui-app` in namespace `aws-assist` containing `app.py`, `graph.py`, `index.html` and `aws.py` sourced from `aws-assist-ui/*.py`, `aws-assist-ui/index.html` and `pod-inspector/aws.py`.
12. Given valid `REGIONS`, when `scripts/aws-assist-ui-up.sh` runs, then it applies `kubernetes/aws-assist-ui.yaml` with `__REGIONS__` replaced by `REGIONS`.
13. Given `AWS_ASSIST_UI_TOKEN` is set, when `scripts/aws-assist-ui-up.sh` runs, then Secret `aws-assist-ui` in namespace `aws-assist` contains key `token` whose value is the base64 encoding of the token.
14. Given `AWS_ASSIST_UI_TOKEN` is set, when `scripts/aws-assist-ui-up.sh` runs, then neither stdout nor stderr contains the token.
15. Given `REGIONS` is invalid, when `scripts/aws-assist-ui-up.sh` runs, then it exits `2` and does not invoke `kubectl`.
16. Given `DEPLOY_PROFILE` is neither empty nor `dev` nor `production`, when `scripts/aws-assist-ui-up.sh` runs, then it exits `2` and does not invoke `kubectl`.
17. Given `DEPLOY_PROFILE` is empty or `dev`, `AWS_ASSIST_UI_TOKEN` is non-empty, and the public Service gets a hostname, when `scripts/aws-assist-ui-up.sh` runs, then it applies `kubernetes/aws-assist-ui-public.yaml` and stdout contains `AWS assist UI: http://<host>/`.
18. Given `DEPLOY_PROFILE` is `production` or `AWS_ASSIST_UI_TOKEN` is empty, when `scripts/aws-assist-ui-up.sh` runs, then it ensures `aws-assist-ui-public` is absent and stdout contains `AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`.
19. Given public mode is selected and no hostname appears within 300 seconds, when `scripts/aws-assist-ui-up.sh` runs, then it exits `1` with a timeout error.
20. Given namespace `aws-assist` exists or does not exist, when `scripts/aws-assist-ui-down.sh` runs, then it deletes namespace `aws-assist` with `--ignore-not-found` and exits `0`.
21. Given `.github/workflows/deploy.yaml`, when deploy-job step names are listed, then `Deploy AWS assist UI` is immediately after `Deploy pod inspector` and immediately before `Seed database fixture (idempotent)`.
22. Given the `Deploy AWS assist UI` step, when its env is read, then `AWS_ASSIST_UI_TOKEN` is `${{ secrets.LITELLM_MASTER_KEY }}`, `DEPLOY_PROFILE` is the same expression used by `Deploy pod inspector`, and `REGIONS` is `${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`.
23. Given `.github/workflows/deploy.yaml`, when destroy-job step names are listed, then `Delete AWS assist UI (releases its load balancer)` is immediately after `Delete pod inspector (releases its load balancer)`.
24. Given the destroy job, when step names are listed, then `Sweep orphaned AWS assist UI load balancer` is immediately after `Sweep orphaned pod inspector load balancer`.
25. Given `Sweep orphaned AWS assist UI load balancer`, when inspected, then it has `if: always()` and `SERVICE_NAME: aws-assist/aws-assist-ui-public`.
26. Given `README.md`, when read, then it contains the heading `## AWS assist UI`.
27. Given `docs/settings.md`, when read, then it documents `ASSIST_UI_TOKEN` and `REGIONS`, and lists `aws-assist-ui` in the existing `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE` and `PORT` rows.
28. Given `tests/test_settings_doc.py`, when `ALLOWED_USERS` is inspected, then it contains `aws-assist-ui`.
29. Given `tests/test_aws_assist_ui_deploy.py`, when read, then it contains offline assertions for the Terraform blocks and exact IAM actions, the Kubernetes manifests, both scripts, the workflow positions, and the documentation changes.
30. Given no network access, no AWS credentials or GitHub secrets, and no manual steps, when the full test suite runs, then all tests, including `tests/test_aws_assist_ui_deploy.py`, pass.

## Interfaces

**No Python signature changes.** `aws-assist-ui/app.py`, `aws-assist-ui/graph.py` and `pod-inspector/aws.py` keep their existing exported names, parameters and return types.

**`terraform/iam.tf`**

- Add `aws_iam_role.aws_assist_ui`.
  - `name = "${var.app_name}-aws-assist-ui-role"`.
  - Assume-role policy mirrors `aws_iam_role.pod_inspector`.
- Add `aws_iam_role_policy.aws_assist_ui`.
  - Attached to `aws_iam_role.aws_assist_ui`.
  - Policy actions are exactly:
    `ec2:DescribeAddresses`, `ec2:DescribeInstances`, `ec2:DescribeNatGateways`, `ec2:DescribeNetworkInterfaces`, `ec2:DescribeVolumes`, `elasticloadbalancing:DescribeLoadBalancers`, `elasticloadbalancing:DescribeTags`, `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeTargetHealth`, `eks:ListClusters`.
  - No other actions.
- Add `aws_eks_pod_identity_association.aws_assist_ui`.
  - `namespace = "aws-assist"`.
  - `service_account = "aws-assist-ui"`.
  - Cluster reference mirrors the existing pod inspector Pod Identity association.

**`kubernetes/aws-assist-ui.yaml`**

- Namespace: `aws-assist`.
- ServiceAccount: `aws-assist-ui` in namespace `aws-assist`.
- Deployment: `aws-assist-ui` in namespace `aws-assist`.
  - ConfigMap `aws-assist-ui-app` mounted read-only at `/app`.
  - Command: `["python", "-B", "/app/app.py"]`.
  - Container port: `8080`.
  - Image: same pinned Python image as `kubernetes/pod-inspector.yaml`.
  - Env `ASSIST_UI_TOKEN` from Secret `aws-assist-ui`, key `token`.
  - Env `REGIONS` value `__REGIONS__`.
  - Security settings mirror `kubernetes/pod-inspector.yaml`: `runAsNonRoot: true`, `runAsUser: 65534`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`.
  - No Kubernetes RBAC resources.
- Service: `aws-assist-ui` in namespace `aws-assist`.
  - Type: `ClusterIP`.
  - Port `80`, targetPort `8080`.

**`kubernetes/aws-assist-ui-public.yaml`**

- Service: `aws-assist-ui-public` in namespace `aws-assist`.
- Type: `LoadBalancer`.
- Internet-facing NLB, using the same Service annotations and shape as `kubernetes/pod-inspector-public.yaml`, with selector matching the `aws-assist-ui` Deployment and port `80` targeting `8080`.

**`scripts/aws-assist-ui-up.sh`**

- Argument vector: none.
- Environment:
  - `AWS_ASSIST_UI_TOKEN`: string, default empty.
  - `DEPLOY_PROFILE`: string, default empty; accepted values `""`, `dev`, `production`; invalid value exits `2`.
  - `REGIONS`: comma-separated string; invalid value exits `2`; default assumption recorded under Open questions.
- ConfigMap applied: `aws-assist-ui-app` in namespace `aws-assist`.
  - Keys from `aws-assist-ui/*.py`, `aws-assist-ui/index.html`, and `pod-inspector/aws.py`.
- Secret applied: `aws-assist-ui` in namespace `aws-assist`, key `token`.
- Manifest applied: `kubernetes/aws-assist-ui.yaml`, with `__REGIONS__` replaced by `REGIONS` and checksum handling mirroring `scripts/pod-inspector-up.sh`.
- Public branch: dev/unset profile plus non-empty token applies `kubernetes/aws-assist-ui-public.yaml`; stdout contains `AWS assist UI: http://<host>/`.
- Non-public branch: production or empty token removes `aws-assist-ui-public`; stdout contains `AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`.
- Exit status: `0` success, `2` invalid environment, `1` public hostname timeout.
- Must never print the token.

**`scripts/aws-assist-ui-down.sh`**

- Argument vector: none.
- Deletes namespace `aws-assist` with `--ignore-not-found`.
- Exits `0` when the namespace is missing.

**`.github/workflows/deploy.yaml`**

- Add step `Deploy AWS assist UI` immediately after `Deploy pod inspector` and before `Seed database fixture (idempotent)`.
  - `AWS_ASSIST_UI_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`.
  - `DEPLOY_PROFILE`: same expression as the pod inspector deploy step.
  - `REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`.
- Add step `Delete AWS assist UI (releases its load balancer)` immediately after `Delete pod inspector (releases its load balancer)`.
  - Runs `scripts/aws-assist-ui-down.sh`.
- Add step `Sweep orphaned AWS assist UI load balancer` immediately after `Sweep orphaned pod inspector load balancer`.
  - `if: always()`.
  - `SERVICE_NAME: aws-assist/aws-assist-ui-public`.
  - Uses the existing load balancer sweep script.

**Documentation and tests**

- `README.md`: add heading `## AWS assist UI`.
- `docs/settings.md`: add `ASSIST_UI_TOKEN` and `REGIONS` rows; add `aws-assist-ui` to existing `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE` and `PORT` rows.
- `tests/test_settings_doc.py`: add `aws-assist-ui` to `ALLOWED_USERS`.
- Add `tests/test_aws_assist_ui_deploy.py` with offline checks for Terraform blocks and exact IAM actions, manifests, both scripts, workflow positions, and documentation.

## Out of scope

- Changing `aws-assist-ui/graph.py` collection logic, diagram behaviour, or the AWS calls it already makes.
- Kubernetes API access, Kubernetes RBAC, Cost Explorer, an LLM, AWS writes, or any AWS permission beyond the exact read-only action list above.
- A new GitHub secret or variable.
- Moving the shared AWS client out of `pod-inspector/` before `aws-assist-mcp`.
- Live AWS or end-to-end verification beyond the offline deploy tests.

## Open questions

- The exact `name` for `aws_iam_role_policy.aws_assist_ui` is not given. Assumption: mirror the existing `aws_iam_role_policy.pod_inspector` naming pattern.
- The exact cluster reference in `aws_eks_pod_identity_association.aws_assist_ui` is not named. Assumption: use the same reference as the existing pod inspector Pod Identity association.
- The exact checksum annotation key and public NLB Service annotations are not named. Assumption: reuse the pod inspector constructs from `kubernetes/pod-inspector.yaml` and `kubernetes/pod-inspector-public.yaml`, substituting the AWS assist UI names.
- The default `REGIONS` value in `scripts/aws-assist-ui-up.sh` is not stated. Assumption: `eu-west-1`, matching `aws-assist-ui/app.py` and the pod inspector region default.
