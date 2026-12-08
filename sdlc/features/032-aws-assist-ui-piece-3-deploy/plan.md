<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#done,docs/aws-assist-ui.md#piece-3@a72a684 -->
## Approach
Add the AWS assist UI to the cluster lifecycle by mirroring the pod inspector: Terraform IAM and Pod Identity, Kubernetes manifests, up/down scripts, workflow steps, and documentation, with a single offline deploy test file grown phase by phase. No application, graph, AWS-client, or existing behaviour code changes.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Terraform defines the `aws_assist_ui` IAM role, a policy with exactly the read-only actions `graph.py` calls, and the EKS Pod Identity association for namespace `aws-assist` and service account `aws-assist-ui`. | 1, 2, 3 | 1 |
| Kubernetes manifests deploy `aws-assist-ui` in namespace `aws-assist` with its token Secret, `REGIONS`, the pod inspector's security settings, a ClusterIP Service, and an optional `aws-assist-ui-public` internet-facing NLB Service. | 4, 5, 6, 7, 8, 9, 10 | 2 |
| `scripts/aws-assist-ui-up.sh` packages `aws-assist-ui/*.py`, `index.html` and `pod-inspector/aws.py` into the `aws-assist-ui-app` ConfigMap, checks `REGIONS`, never prints the token, and prints either `AWS assist UI: http://<host>/` or the port-forward command; `scripts/aws-assist-ui-down.sh` deletes the namespace. | 11–20 | 3 |
| `.github/workflows/deploy.yaml` deploys the AWS assist UI immediately after the pod inspector with `AWS_ASSIST_UI_TOKEN` from `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE`, and both deploy regions; destroy deletes it immediately after the pod inspector and sweeps its orphaned load balancer immediately after the pod inspector sweep with `if: always()` and `SERVICE_NAME: aws-assist/aws-assist-ui-public`. | 21–25 | 4 |
| `README.md` gains the AWS assist UI section, `docs/settings.md` lists `ASSIST_UI_TOKEN` and `REGIONS` and adds `aws-assist-ui` to the existing `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE` and `PORT` rows, and `ALLOWED_USERS` includes `aws-assist-ui`; `tests/test_aws_assist_ui_deploy.py` checks the Terraform blocks and exact actions, manifests, scripts, workflow positions and docs. | 26–29 | 4 |
| The existing tests still pass. | 30 | 1–4 |

## Phase 1: Terraform IAM and Pod Identity
<!-- phase: 1 -->
<!-- targets: terraform/iam.tf, tests/test_aws_assist_ui_deploy.py -->
<!-- frozen: tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_graph.py -->

**Goal:** Terraform defines the AWS assist UI role, its exact read-only policy, and its Pod Identity association.

**Changes:**
- `terraform/iam.tf`: add `resource "aws_iam_role" "aws_assist_ui"` with `name = "${var.app_name}-aws-assist-ui-role"`. Copy the exact `assume_role_policy` block from `aws_iam_role.pod_inspector` into this resource; do not reference the other role.
- `terraform/iam.tf`: add `resource "aws_iam_role_policy" "aws_assist_ui"` with `name = "${var.app_name}-aws-assist-ui-policy"`, `role = aws_iam_role.aws_assist_ui.id`, and a `jsonencode` policy whose `Action` list is exactly: `ec2:DescribeAddresses`, `ec2:DescribeInstances`, `ec2:DescribeNatGateways`, `ec2:DescribeNetworkInterfaces`, `ec2:DescribeVolumes`, `elasticloadbalancing:DescribeLoadBalancers`, `elasticloadbalancing:DescribeTags`, `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeTargetHealth`, `eks:ListClusters`. No other actions.
- `terraform/iam.tf`: add `resource "aws_eks_pod_identity_association" "aws_assist_ui"` with `namespace = "aws-assist"`, `service_account = "aws-assist-ui"`, `role_arn = aws_iam_role.aws_assist_ui.arn`, and the exact same `cluster_name` expression as `aws_eks_pod_identity_association.pod_inspector`.
- `tests/test_aws_assist_ui_deploy.py`: create the file with `REPO_ROOT = Path(__file__).resolve().parents[1]`, imports `re`, `pytest`, `from pathlib import Path`, and helpers:
  - `def _read(path: str) -> str`
  - `def _resource_block(text: str, resource_type: str, name: str) -> str`
  - `def _attr(block: str, name: str) -> str`
  - `def _actions(block: str) -> list[str]`
- Add tests:
  - `test_aws_assist_ui_terraform_role`: assert the role block exists, `name = "${var.app_name}-aws-assist-ui-role"`, and its `assume_role_policy` block equals the pod inspector role's `assume_role_policy` block after whitespace normalisation.
  - `test_aws_assist_ui_policy_actions_exact`: assert `role = aws_iam_role.aws_assist_ui.id` and the extracted action set equals exactly the ten actions above, with length `10`.
  - `test_aws_assist_ui_pod_identity`: assert namespace `aws-assist`, service account `aws-assist-ui`, `role_arn = aws_iam_role.aws_assist_ui.arn`, and the `cluster_name` line equals the pod inspector association's `cluster_name` line.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_deploy.py::test_aws_assist_ui_terraform_role` proves spec behaviour 1 by comparing the Terraform role name and trust-policy block with the existing pod inspector role.
- [ ] `tests/test_aws_assist_ui_deploy.py::test_aws_assist_ui_policy_actions_exact` proves spec behaviour 2 by extracting quoted IAM actions from the policy and asserting exact equality.
- [ ] `tests/test_aws_assist_ui_deploy.py::test_aws_assist_ui_pod_identity` proves spec behaviour 3 by asserting namespace, service account, role ARN, and copied cluster reference.
- [ ] `python -m pytest tests/test_aws_assist_ui_deploy.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Kubernetes manifests
<!-- phase: 2 -->
<!-- targets: kubernetes/aws-assist-ui.yaml, kubernetes/aws-assist-ui-public.yaml, tests/test_aws_assist_ui_deploy.py -->
<!-- frozen: terraform/iam.tf, tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_graph.py -->

**Goal:** Kubernetes manifests define the namespace, service account, deployment, ClusterIP service, and optional public NLB service with the pod inspector's security settings.

**Changes:**
- `kubernetes/aws-assist-ui.yaml`: create these documents in order:
  - `Namespace` named `aws-assist`.
  - `ServiceAccount` named `aws-assist-ui` in namespace `aws-assist`.
  - `Deployment` named `aws-assist-ui` in namespace `aws-assist`, labels `app: aws-assist-ui`, one replica, pod annotation `checksum/config: "__CHECKSUM__"`, `serviceAccountName: aws-assist-ui`. Pod `securityContext`: `runAsNonRoot: true`, `runAsUser: 65534`. Container `aws-assist-ui`: use the exact literal `image:` value from `kubernetes/pod-inspector.yaml`; `command: ["python", "-B", "/app/app.py"]`; `containerPort: 8080`; env `ASSIST_UI_TOKEN` from `secretKeyRef` name `aws-assist-ui` key `token`; env `REGIONS` value `"__REGIONS__"`; container `securityContext`: `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`; volume mount name `app` at `/app` with `readOnly: true`; volume `app` from `configMap` name `aws-assist-ui-app`.
  - `Service` named `aws-assist-ui` in namespace `aws-assist`, `type: ClusterIP`, selector `app: aws-assist-ui`, port `80` targeting `8080`.
  - No `Role`, `ClusterRole`, `RoleBinding`, or `ClusterRoleBinding`.
- `kubernetes/aws-assist-ui-public.yaml`: create `Service` named `aws-assist-ui-public` in namespace `aws-assist`, `type: LoadBalancer`, selector `app: aws-assist-ui`, port `80` targeting `8080`, and copy the exact `metadata.annotations` block from `kubernetes/pod-inspector-public.yaml`.
- `tests/test_aws_assist_ui_deploy.py`: add helpers `_docs(path: str) -> list[str]`, `_doc(text: str, kind: str, name: str) -> str`, and `_line(text: str, prefix: str) -> str`. Add tests:
  - `test_aws_assist_ui_namespace_and_service_account`: asserts spec behaviours 4.
  - `test_aws_assist_ui_deployment_env_and_command`: asserts spec behaviours 5 and 6, including ConfigMap mount read-only at `/app`, `python -B /app/app.py`, and port `8080`.
  - `test_aws_assist_ui_deployment_security_context`: asserts spec behaviour 7 for all five settings.
  - `test_aws_assist_ui_has_no_kubernetes_rbac`: asserts spec behaviour 8.
  - `test_aws_assist_ui_clusterip_service`: asserts spec behaviour 9.
  - `test_aws_assist_ui_public_service`: asserts spec behaviour 10 by comparing its annotations with `kubernetes/pod-inspector-public.yaml`, selector, type, and ports.
  - `test_aws_assist_ui_uses_pod_inspector_image`: asserts the `image:` line equals the `image:` line in `kubernetes/pod-inspector.yaml`.

**Definition of done:**
- [ ] All seven tests above exist and prove spec behaviours 4–10.
- [ ] `python -m pytest tests/test_aws_assist_ui_deploy.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Deploy and destroy scripts
<!-- phase: 3 -->
<!-- targets: scripts/aws-assist-ui-up.sh, scripts/aws-assist-ui-down.sh, tests/test_aws_assist_ui_deploy.py -->
<!-- frozen: terraform/iam.tf, kubernetes/aws-assist-ui.yaml, kubernetes/aws-assist-ui-public.yaml, tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_graph.py -->

**Goal:** The up script deploys the ConfigMap, Secret, manifests, public URL or port-forward command without leaking the token; the down script deletes the namespace.

**Changes:**
- `scripts/aws-assist-ui-up.sh`: create executable Bash script with `set -euo pipefail`. Defaults: `namespace="aws-assist"`, `app="aws-assist-ui"`, `token="${AWS_ASSIST_UI_TOKEN:-}"`, `profile="${DEPLOY_PROFILE:-}"`, `regions="${REGIONS:-eu-west-1}"`.
  - Exit `2` before any `kubectl` call if `profile` is not one of `""`, `dev`, `production`.
  - Exit `2` before any `kubectl` call if `regions` does not match `^[a-z]{2}-[a-z]+-[0-9]+(,[a-z]{2}-[a-z]+-[0-9]+)*$`.
  - Exit `2` if any required file is missing: `aws-assist-ui/app.py`, `aws-assist-ui/graph.py`, `aws-assist-ui/index.html`, `pod-inspector/aws.py`.
  - Ensure namespace exists: `kubectl get namespace aws-assist >/dev/null 2>&1 || kubectl create namespace aws-assist >/dev/null`.
  - Apply Secret `aws-assist-ui` in namespace `aws-assist` with key `token` whose value is `printf '%s' "$token" | base64 | tr -d '\n'`; use a here-document piped to `kubectl apply -f - >/dev/null`.
  - Apply ConfigMap `aws-assist-ui-app` in namespace `aws-assist` with keys `app.py`, `graph.py`, `index.html`, `aws.py` from the four required files; build YAML with `|-` block scalars and an `indent() { sed 's/^/    /' "$1"; }` helper, then pipe to `kubectl apply -f - >/dev/null`.
  - Compute `checksum` with `sha256sum` over the four files, hash that output again, and take field 1.
  - Apply `kubernetes/aws-assist-ui.yaml` through `sed -e "s|__REGIONS__|$regions|g" -e "s|__CHECKSUM__|$checksum|g" | kubectl apply -f - >/dev/null`.
  - Public branch: `if [[ "$profile" != "production" && -n "$token" ]]`; apply `kubernetes/aws-assist-ui-public.yaml`; poll 60 times with `sleep 5` using `kubectl get service aws-assist-ui-public -n aws-assist -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'`; on hostname print `AWS assist UI: http://$host/`; after 60 empty reads print `timed out waiting for AWS assist UI load balancer hostname` to stderr and exit `1`.
  - Non-public branch: `kubectl delete service aws-assist-ui-public -n aws-assist --ignore-not-found >/dev/null`; print exactly `AWS assist UI: kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`.
  - Never write `$token` to stdout or stderr.
- `scripts/aws-assist-ui-down.sh`: create executable Bash script with `set -euo pipefail` and one command: `kubectl delete namespace aws-assist --ignore-not-found`. Exit `0` when the namespace is absent.
- `tests/test_aws_assist_ui_deploy.py`: add helpers:
  - `def _fake_kubectl(tmp_path: Path, hostname: str = "") -> tuple[Path, Path, Path]`
  - `def _run_script(script: str, env: dict[str, str], bin_dir: Path) -> subprocess.CompletedProcess`
  - `def _stdin_docs(stdin_dir: Path) -> list[str]`
- Add tests:
  - `test_aws_assist_ui_up_configmap_contains_four_files`: with fake kubectl, run up script, find the applied ConfigMap, assert keys `app.py`, `graph.py`, `index.html`, `aws.py` and that `aws.py` content includes `class AwsClient`.
  - `test_aws_assist_ui_up_replaces_regions`: run with `REGIONS=eu-west-1,us-east-1`; find the applied Deployment and assert `value: "eu-west-1,us-east-1"` and no `__REGIONS__`.
  - `test_aws_assist_ui_up_secret_uses_base64_token`: run with token `s3cret`; find the applied Secret and assert `token:` equals `base64.b64encode(b"s3cret").decode()`.
  - `test_aws_assist_ui_up_never_prints_token`: run with a unique token; assert it is absent from `stdout` and `stderr`.
  - `test_aws_assist_ui_up_rejects_bad_regions`: run with `REGIONS=not-a-region`; assert exit `2` and fake-kubectl log is absent or empty.
  - `test_aws_assist_ui_up_rejects_bad_profile`: run with `DEPLOY_PROFILE=staging`; assert exit `2` and fake-kubectl log is absent or empty.
  - `test_aws_assist_ui_up_public_prints_url`: run with `DEPLOY_PROFILE=dev`, non-empty token, fake hostname `abc.elb.amazonaws.com`; assert exit `0`, public manifest applied, and stdout contains `AWS assist UI: http://abc.elb.amazonaws.com/`.
  - `test_aws_assist_ui_up_non_public_deletes_public_and_prints_port_forward`: parametrize over `("production", "token")` and `("dev", "")`; assert public manifest not applied, delete command logged, and stdout contains the exact port-forward line.
  - `test_aws_assist_ui_up_public_timeout`: run public mode with empty fake hostname and fake no-op `sleep`; assert exit `1`, stderr contains `timed out`, and stdout has no `AWS assist UI: http`.
  - `test_aws_assist_ui_down_deletes_namespace`: run down script with fake kubectl; assert exit `0` and log contains `delete namespace aws-assist --ignore-not-found`.

**Definition of done:**
- [ ] The scripts are executable and all ten tests above pass.
- [ ] The tests prove spec behaviours 11–20 with in-process fake `kubectl` and no network or real cluster.
- [ ] `python -m pytest tests/test_aws_assist_ui_deploy.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Workflow, documentation, and final test coverage
<!-- phase: 4 -->
<!-- targets: .github/workflows/deploy.yaml, README.md, docs/settings.md, tests/test_settings_doc.py, tests/test_pod_inspector_deploy.py, tests/test_deploy_workflow.py, tests/test_aws_assist_ui_deploy.py -->
<!-- frozen: terraform/iam.tf, kubernetes/aws-assist-ui.yaml, kubernetes/aws-assist-ui-public.yaml, scripts/aws-assist-ui-up.sh, scripts/aws-assist-ui-down.sh, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_graph.py -->

**Goal:** The workflow deploys, deletes, and sweeps the AWS assist UI in the required positions, documentation lists it, and all offline deploy assertions pass.

**Changes:**
- `.github/workflows/deploy.yaml`: in the deploy job, insert immediately after `Deploy pod inspector` and immediately before `Seed database fixture (idempotent)`:
  ```yaml
  - name: Deploy AWS assist UI
    env:
      AWS_ASSIST_UI_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}
      DEPLOY_PROFILE: <copy the exact DEPLOY_PROFILE line from Deploy pod inspector>
      REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}
    run: scripts/aws-assist-ui-up.sh
  ```
  Use the same indentation as the neighbouring steps.
- `.github/workflows/deploy.yaml`: in the destroy job, insert immediately after `Delete pod inspector (releases its load balancer)`:
  ```yaml
  - name: Delete AWS assist UI (releases its load balancer)
    run: scripts/aws-assist-ui-down.sh
  ```
  Copy the pod inspector delete step's `if:` or `working-directory:` keys if present; change only `name` and `run`.
- `.github/workflows/deploy.yaml`: in the destroy job, insert immediately after `Sweep orphaned pod inspector load balancer`:
  ```yaml
  - name: Sweep orphaned AWS assist UI load balancer
    if: always()
    env:
      SERVICE_NAME: aws-assist/aws-assist-ui-public
    run: <copy the exact run line from Sweep orphaned pod inspector load balancer>
  ```
- `README.md`: add a `## AWS assist UI` section documenting that the UI is read-only, runs in namespace `aws-assist`, uses the shared `LITELLM_MASTER_KEY` token, is deployed by `scripts/aws-assist-ui-up.sh`, prints a public URL in dev or a port-forward command otherwise, and is removed by `scripts/aws-assist-ui-down.sh`.
- `docs/settings.md`: add rows for `ASSIST_UI_TOKEN` and `REGIONS` using the existing table format. Add `aws-assist-ui` to the existing user/consumer column of the `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE`, and `PORT` rows.
- `tests/test_settings_doc.py`: add `"aws-assist-ui"` to `ALLOWED_USERS`.
- `tests/test_pod_inspector_deploy.py` and `tests/test_deploy_workflow.py`: update only any deploy/destroy step-order expectations that assert the old immediate neighbours of the pod inspector. Insert `Deploy AWS assist UI` after `Deploy pod inspector`, `Delete AWS assist UI (releases its load balancer)` after the pod inspector delete step, and `Sweep orphaned AWS assist UI load balancer` after the pod inspector sweep. Do not weaken or remove other assertions.
- `tests/test_aws_assist_ui_deploy.py`: add helpers `_job_block(text: str, job_id: str) -> str`, `_step_names(job_block: str) -> list[str]`, `_step_block(job_block: str, name: str) -> str`, and `_line_with(text: str, prefix: str) -> str`. Add tests:
  - `test_workflow_deploy_step_position`: asserts `Deploy AWS assist UI` is immediately after `Deploy pod inspector` and immediately before `Seed database fixture (idempotent)`.
  - `test_workflow_deploy_step_env`: asserts `AWS_ASSIST_UI_TOKEN: ${{ secrets.LITELLM_MASTER_KEY }}`, `REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`, `DEPLOY_PROFILE:` line identical to `Deploy pod inspector`, and `scripts/aws-assist-ui-up.sh`.
  - `test_workflow_destroy_delete_position`: asserts `Delete AWS assist UI (releases its load balancer)` is immediately after `Delete pod inspector (releases its load balancer)`.
  - `test_workflow_destroy_sweep_position_and_settings`: asserts `Sweep orphaned AWS assist UI load balancer` is immediately after `Sweep orphaned pod inspector load balancer`, has `if: always()`, `SERVICE_NAME: aws-assist/aws-assist-ui-public`, and the same `run:` line as the pod inspector sweep.
  - `test_readme_has_aws_assist_ui_heading`: asserts `## AWS assist UI` in `README.md`.
  - `test_settings_doc_rows_and_allowed_users`: asserts `docs/settings.md` contains `ASSIST_UI_TOKEN` and `REGIONS`; the lines for `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE`, and `PORT` each contain `aws-assist-ui`; and `tests/test_settings_doc.py` contains `aws-assist-ui` in the `ALLOWED_USERS` block.

**Definition of done:**
- [ ] The workflow steps are in the exact required positions with the required env, `if: always()`, and `SERVICE_NAME`.
- [ ] The docs tests above prove spec behaviours 21–29.
- [ ] Existing workflow-position tests that pinned the old pod inspector neighbours are updated only for the new intended order and still pass.
- [ ] `python -m pytest tests/test_aws_assist_ui_deploy.py tests/test_settings_doc.py tests/test_pod_inspector_deploy.py tests/test_deploy_workflow.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_deploy.py tests/test_settings_doc.py tests/test_pod_inspector_deploy.py tests/test_deploy_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Terraform block extraction can stop at nested braces in `jsonencode`; Phase 1 tests use line-based resource extraction and would catch a malformed block.
- The public NLB annotations and pinned image must be copied exactly from the pod inspector files; Phase 2 tests compare them directly.
- A fake `kubectl` that does not capture piped stdin would hide script errors; Phase 3 tests require the fake to store every `apply -f -` payload and assert the ConfigMap, Secret, and Deployment contents.
- Inserting workflow steps breaks any existing test that asserts the old pod inspector immediate neighbours; Phase 4 explicitly updates only those expected step lists and its Verify block runs both existing workflow test files.
- Documentation table formatting is not shown in full; Phase 4 tests assert setting names and `aws-assist-ui` appear on the same rows rather than guessing column widths.

## Open questions
- The exact `aws_iam_role_policy.aws_assist_ui` name is not given. Assumption: `${var.app_name}-aws-assist-ui-policy`, mirroring the pod inspector naming pattern.
- The exact cluster reference expression in the Pod Identity association is not given. Assumption: copy the `cluster_name` expression from `aws_eks_pod_identity_association.pod_inspector`.
- The checksum annotation key and public NLB annotations are not given. Assumption: use `checksum/config` and copy the exact annotation block from `kubernetes/pod-inspector-public.yaml`.
- The default `REGIONS` value is not given. Assumption: `eu-west-1`, matching `aws-assist-ui/app.py` and the pod inspector region default.
- The exact pinned image value is not given. Assumption: copy the literal `image:` value from `kubernetes/pod-inspector.yaml`.
- Existing workflow tests may assert the old pod inspector neighbours. Assumption: Phase 4 updates only those expected step lists to the new required order and leaves all other assertions unchanged.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/032-aws-assist-ui-piece-3-deploy/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/032-aws-assist-ui-piece-3-deploy`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

