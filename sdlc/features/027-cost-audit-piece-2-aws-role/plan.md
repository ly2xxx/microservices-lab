<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/pod-inspector-cost-audit.md#rules-for-every-piece,docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess,docs/pod-inspector-cost-audit.md#done,docs/pod-inspector-cost-audit.md#piece-2@83f606a -->
## Approach
Add the pod-inspector IAM role, policy and EKS Pod Identity association; extend the deploy script to include every audit module in the ConfigMap, checksum the same files, validate and render `AUDIT_REGIONS`; add the marker to the Deployment, pass the two workflow regions, update the docs, and pin every behaviour in `tests/test_pod_inspector_deploy.py`.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `terraform/iam.tf` defines `aws_iam_role.pod_inspector` trusted by `pods.eks.amazonaws.com` with `sts:AssumeRole` and `sts:TagSession`, its policy allows exactly the read-only actions from the Rules with `Resource = "*"`, and `aws_eks_pod_identity_association.pod_inspector` binds namespace/service account `pod-inspector` and depends on `aws_eks_addon.pod_identity`. | 1, 2, 3 | Phase 1 |
| `scripts/pod-inspector-up.sh` puts every `pod-inspector/*.py` plus `index.html` into ConfigMap `pod-inspector-app`, checksums the same files, and the Deployment env in `kubernetes/pod-inspector.yaml` includes `AUDIT_REGIONS` with `"__AUDIT_REGIONS__"`. | 4, 8, 9, 10 | Phase 2 |
| `scripts/pod-inspector-up.sh` reads `AUDIT_REGIONS` from env (default `eu-west-1`), rejects values not matching `^[a-z0-9-]+(,[a-z0-9-]+)*$` with exit 2 before any `kubectl` call, and renders the marker. | 5, 6, 7 | Phase 2 |
| The `Deploy pod inspector` step in `.github/workflows/deploy.yaml` sets `AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`. | 11 | Phase 2 |
| README `## Pod inspector`, `docs/settings.md` `Service environment`, and `pod-inspector/README.md` document the audit, routes, local run, IAM actions and the `AUDIT_REGIONS`/`AWS_ENDPOINT_URL` settings; `tests/test_pod_inspector_deploy.py` pins the Terraform blocks, ConfigMap files, region validation, Deployment env, workflow env and docs rows. | 12, 13, 14, 16 | Phases 1–3 |
| The existing tests still pass. | 17 | All phases; final whole-suite verification |

## Phase 1: Terraform pod-inspector IAM role
<!-- phase: 1 -->
<!-- targets: terraform/iam.tf, tests/test_pod_inspector_deploy.py -->
<!-- frozen: scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml, .github/workflows/deploy.yaml, README.md, docs/settings.md, pod-inspector/README.md, tests/test_cluster_autoscaler.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_aws.py -->

**Goal:** A reviewer can inspect `terraform/iam.tf` and see the exact pod-inspector role, read-only policy and Pod Identity association required by the spec.

**Changes:**
- `terraform/iam.tf`: append these three resources after the existing cluster-autoscaler Pod Identity resources, using the file’s existing two-space indentation and `jsonencode` style:
```hcl
resource "aws_iam_role" "pod_inspector" {
  name = "${var.app_name}-pod-inspector-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "pods.eks.amazonaws.com"
      }
      Action = [
        "sts:AssumeRole",
        "sts:TagSession"
      ]
    }]
  })
}

resource "aws_iam_role_policy" "pod_inspector" {
  name = "${var.app_name}-pod-inspector-policy"
  role = aws_iam_role.pod_inspector.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sts:GetCallerIdentity",
        "ce:GetCostAndUsage",
        "ec2:DescribeInstances",
        "ec2:DescribeVolumes",
        "ec2:DescribeAddresses",
        "ec2:DescribeNatGateways",
        "elasticloadbalancing:DescribeLoadBalancers",
        "eks:ListClusters"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_eks_pod_identity_association" "pod_inspector" {
  cluster_name    = aws_eks_cluster.cluster.name
  namespace       = "pod-inspector"
  service_account = "pod-inspector"
  role_arn        = aws_iam_role.pod_inspector.arn

  depends_on = [aws_eks_addon.pod_identity]
}
```
- `tests/test_pod_inspector_deploy.py`: add `import re` if it is not already imported; add this helper near the other helpers:
```python
def _block(text: str, header: str) -> str:
    start = text.index(header)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise AssertionError(f"unterminated block: {header}")
```
- `tests/test_pod_inspector_deploy.py`: add `test_terraform_pod_inspector_iam_role_and_policy()`:
  - Read `_text("terraform/iam.tf")`.
  - Extract `_block(terraform, 'resource "aws_iam_role" "pod_inspector"')`.
  - Assert it contains `name = "${var.app_name}-pod-inspector-role"`, `pods.eks.amazonaws.com`, `sts:AssumeRole`, `sts:TagSession`.
  - Extract `_block(terraform, 'resource "aws_iam_role_policy" "pod_inspector"')`.
  - Assert it contains `role = aws_iam_role.pod_inspector.id` and `Resource = "*"`.
  - Extract the `Action = [` list with `re.search(r"Action\s*=\s*\[(.*?)\]", policy, re.S)` and assert the quoted strings equal exactly:
```python
[
    "sts:GetCallerIdentity",
    "ce:GetCostAndUsage",
    "ec2:DescribeInstances",
    "ec2:DescribeVolumes",
    "ec2:DescribeAddresses",
    "ec2:DescribeNatGateways",
    "elasticloadbalancing:DescribeLoadBalancers",
    "eks:ListClusters",
]
```
- `tests/test_pod_inspector_deploy.py`: add `test_terraform_pod_inspector_pod_identity_association()`:
  - Extract `_block(terraform, 'resource "aws_eks_pod_identity_association" "pod_inspector"')`.
  - Assert it contains `cluster_name    = aws_eks_cluster.cluster.name`, `namespace       = "pod-inspector"`, `service_account = "pod-inspector"`, `role_arn        = aws_iam_role.pod_inspector.arn`, and `depends_on = [aws_eks_addon.pod_identity]`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_terraform_pod_inspector_iam_role_and_policy`: proves spec behaviours 1 and 2 with exact block extraction, exact action-list equality, trust principal/actions, and `Resource = "*"`. This is a text test with no teardown fixture.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_terraform_pod_inspector_pod_identity_association`: proves spec behaviour 3 with exact association fields and `depends_on`. This is a text test with no teardown fixture.
- [ ] `python -m pytest tests/test_pod_inspector_deploy.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Deploy the audit with Pod Identity regions
<!-- phase: 2 -->
<!-- targets: scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml, .github/workflows/deploy.yaml, tests/test_pod_inspector_deploy.py -->
<!-- frozen: terraform/iam.tf, README.md, docs/settings.md, pod-inspector/README.md, kubernetes/pod-inspector-public.yaml, tests/test_cluster_autoscaler.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_aws.py -->

**Goal:** The deploy script packages every audit module, validates and renders `AUDIT_REGIONS`, and the workflow supplies the two deployment regions without adding AWS keys.

**Changes:**
- `scripts/pod-inspector-up.sh`: add validation after `set -euo pipefail` and before the first `kubectl` invocation. Use `${AUDIT_REGIONS-eu-west-1}` exactly, so an unset value defaults while an explicitly empty value still fails:
```bash
AUDIT_REGIONS="${AUDIT_REGIONS-eu-west-1}"
if [[ ! "$AUDIT_REGIONS" =~ ^[a-z0-9-]+(,[a-z0-9-]+)*$ ]]; then
  echo "Invalid AUDIT_REGIONS: $AUDIT_REGIONS" >&2
  exit 2
fi
```
- `scripts/pod-inspector-up.sh`: replace the hard-coded ConfigMap entries for `app.py` and `index.html` with a loop over `pod-inspector/*.py pod-inspector/index.html`, preserving the existing `indent`/`awk` mechanism and its trailing-newline handling. Each data key is the file basename:
```bash
for file in pod-inspector/*.py pod-inspector/index.html; do
  printf '  %s: |\n' "$(basename "$file")"
  indent < "$file"
done
```
Keep the surrounding YAML `data:` indentation identical to the current script.
- `scripts/pod-inspector-up.sh`: change the app checksum to the sha256 of the files concatenated in shell glob order:
```bash
APP_CHECKSUM=$(cat pod-inspector/*.py pod-inspector/index.html | sha256sum | awk '{print $1}')
```
- `scripts/pod-inspector-up.sh`: wherever it renders `kubernetes/pod-inspector.yaml`, replace both markers in one `sed`:
```bash
sed -e "s/__APP_CHECKSUM__/$APP_CHECKSUM/g" \
    -e "s/__AUDIT_REGIONS__/$AUDIT_REGIONS/g" \
    "$MANIFEST" | kubectl apply -f -
```
- `kubernetes/pod-inspector.yaml`: add this env entry to the `pod-inspector` Deployment container immediately after the existing `INSPECTOR_TOKEN` entry, matching the file’s current indentation:
```yaml
            - name: AUDIT_REGIONS
              value: "__AUDIT_REGIONS__"
```
Do not add any `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, or `AWS_SESSION_TOKEN` env var.
- `.github/workflows/deploy.yaml`: in the `Deploy pod inspector` step’s `env:` mapping, keep `POD_INSPECTOR_TOKEN` and `DEPLOY_PROFILE` unchanged and add exactly:
```yaml
          AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}
```
- `tests/test_pod_inspector_deploy.py`: update `test_up_configmap_holds_the_code_exactly`:
  - Expected names are `{p.name for p in sorted((REPO / "pod-inspector").glob("*.py"))} | {"index.html"}`.
  - Assert the ConfigMap `data` keys equal that set.
  - For every name, assert `data[name] == (REPO / "pod-inspector" / name).read_text()` exactly.
  - Keep the existing fake-kubectl process cleanup and temp-repo fixtures unchanged.
- `tests/test_pod_inspector_deploy.py`: update `test_up_renders_app_checksum_into_manifest` to expect:
```python
paths = sorted((REPO / "pod-inspector").glob("*.py")) + [REPO / "pod-inspector" / "index.html"]
expected = hashlib.sha256(b"".join(path.read_bytes() for path in paths)).hexdigest()
```
Assert the applied manifest contains `expected` and no `__APP_CHECKSUM__`.
- `tests/test_pod_inspector_deploy.py`: update `test_pod_inspector_deployment_spec` so the exact Deployment env list contains the existing `INSPECTOR_TOKEN` entry and then:
```python
{"name": "AUDIT_REGIONS", "value": "__AUDIT_REGIONS__"}
```
- `tests/test_pod_inspector_deploy.py`: add `test_up_audit_regions_defaults_to_eu_west_1(tmp_path, monkeypatch)`:
  - `monkeypatch.delenv("AUDIT_REGIONS", raising=False)`.
  - Run `_run_up(tmp_path, {})`.
  - Read the applied manifest with the same capture used by `test_up_renders_app_checksum_into_manifest`.
  - Assert the manifest contains `value: eu-west-1`, does not contain `__AUDIT_REGIONS__`, and the run succeeds.
- `tests/test_pod_inspector_deploy.py`: add `test_up_audit_regions_custom_value_is_rendered(tmp_path)`:
  - Run `_run_up(tmp_path, {"AUDIT_REGIONS": "eu-west-1,ap-east-1"})`.
  - Assert the applied manifest contains `value: eu-west-1,ap-east-1` and no `__AUDIT_REGIONS__`.
- `tests/test_pod_inspector_deploy.py`: add parametrized `test_up_invalid_audit_regions_exits_2_without_kubectl(tmp_path, value)` with values `["", "EU-west-1", "eu_west_1", "eu-west-1 ", " eu-west-1", ",eu-west-1", "eu-west-1,", "eu-west-1,,ap-east-1"]`:
  - Run `_run_up(tmp_path, {"AUDIT_REGIONS": value})`.
  - Assert `result.returncode == 2`.
  - Assert `_calls(record) == []` using the same fake-kubectl record path as `test_up_invalid_profile_exits_2_without_kubectl`.
  - Assert `Invalid AUDIT_REGIONS` appears in stderr.
- `tests/test_pod_inspector_deploy.py`: add `test_deploy_pod_inspector_step_sets_audit_regions()`:
  - Read `_text(".github/workflows/deploy.yaml")`.
  - Use `_step_block(_job_block(text, "deploy"), "Deploy pod inspector")`.
  - Assert the block contains exactly `AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`.
  - Assert it still contains `POD_INSPECTOR_TOKEN` and `DEPLOY_PROFILE`.
- `tests/test_pod_inspector_deploy.py`: add `test_pod_inspector_manifest_has_no_aws_key_env()`:
  - Read the Deployment `env` list from `_deployment()`.
  - Assert the env names do not include `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, or `AWS_SESSION_TOKEN`.
  - Read the `Deploy pod inspector` step block and assert it does not contain those strings.
- Keep `test_up_configmap_survives_a_last_line_without_newline` passing unchanged; it proves the existing no-trailing-newline handling still works with the new glob loop.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_configmap_holds_the_code_exactly`: proves spec behaviours 8 and 9, including `aws.py` and `audit.py`, exact file contents, and the existing last-line-without-newline test remains green. No extra teardown beyond the existing fake-kubectl helper.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_renders_app_checksum_into_manifest`: proves spec behaviour 10 with the concatenated sha256 over `pod-inspector/*.py` then `index.html`; no teardown beyond the existing fake-kubectl helper.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_deployment_spec`: proves spec behaviour 4 by asserting the exact Deployment env entry `AUDIT_REGIONS` with `"__AUDIT_REGIONS__"`.
- [ ] `tests/test_pod_inspector_deploy.py`, tests `test_up_audit_regions_defaults_to_eu_west_1` and `test_up_audit_regions_custom_value_is_rendered`: prove spec behaviours 5 and 6 by reading the captured applied manifest and asserting the exact value and absence of `__AUDIT_REGIONS__`.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_up_invalid_audit_regions_exits_2_without_kubectl`: proves spec behaviour 7 for every invalid value listed in the spec, asserting exit 2 and no fake-kubectl calls.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_deploy_pod_inspector_step_sets_audit_regions`: proves spec behaviour 11 with the exact workflow expression and existing env entries.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_manifest_has_no_aws_key_env`: proves the no-AWS-keys part of spec behaviour 15.
- [ ] `bash -n scripts/pod-inspector-up.sh` exits 0.

**Verify:**
```bash
bash -n scripts/pod-inspector-up.sh
python -m pytest tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Document the deployed audit
<!-- phase: 3 -->
<!-- targets: README.md, docs/settings.md, pod-inspector/README.md, tests/test_pod_inspector_deploy.py -->
<!-- frozen: terraform/iam.tf, scripts/pod-inspector-up.sh, kubernetes/pod-inspector.yaml, .github/workflows/deploy.yaml, tests/test_cluster_autoscaler.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_aws.py -->

**Goal:** The three documentation locations name the audit, its routes, its local run command, its IAM actions, and the two service environment settings.

**Changes:**
- `README.md`: in `## Pod inspector`, after the existing description and before the deploy-profile paragraph, add:
```markdown
The pod inspector also runs a read-only AWS cost audit from the deployed page: open it and use the **Run audit** action to see EC2, EBS, Elastic IP, NAT gateway, load balancer, EKS and Cost Explorer data. Cost Explorer charges **$0.01 per request**, and a report is cached for 3600 seconds unless you refresh it. In the cluster the audit uses the read-only EKS Pod Identity role `aws_iam_role.pod_inspector`; there are no AWS keys in the pod. To run the same audit locally, copy `scripts/aws-cost-audit.ps1` and use your own read-only profile.
```
- `docs/settings.md`: in the `Service environment` table, add rows in the table’s existing column order. The row text must include the setting name and `pod-inspector`:
```markdown
| `AUDIT_REGIONS` | `eu-west-1` | `pod-inspector` | Comma-separated AWS regions for the read-only cost audit. |
| `AWS_ENDPOINT_URL` | empty | `pod-inspector` | Overrides AWS endpoints, used by tests with a fake AWS server. |
```
- `pod-inspector/README.md`: add an `## AWS cost audit` section before `## Code`:
```markdown
## AWS cost audit

The deployed inspector can run a read-only AWS cost audit. The page's **Run audit** button calls `GET /api/audit`; add `?refresh=1` to skip the 3600-second cache. Cost Explorer charges $0.01 per request. In the cluster, credentials come from the EKS Pod Identity association `pod-inspector`/`pod-inspector`; do not put AWS keys in the pod.

Run it locally with a read-only AWS profile:

```bash
AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 pod-inspector/app.py
```

The role's IAM policy allows exactly:
`sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`, `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`, `elasticloadbalancing:DescribeLoadBalancers`, `eks:ListClusters`.
```
- `tests/test_pod_inspector_deploy.py`: add `test_readme_pod_inspector_documents_the_audit()`:
  - Read `README.md`.
  - Assert the `## Pod inspector` section contains `Run audit`, `$0.01`, `EKS Pod Identity`, and `aws-cost-audit.ps1`.
- `tests/test_pod_inspector_deploy.py`: add `test_settings_doc_documents_audit_regions_and_endpoint()`:
  - Use `_row(_text("docs/settings.md"), "AUDIT_REGIONS")` and `_row(_text("docs/settings.md"), "AWS_ENDPOINT_URL")`.
  - Assert both rows contain `pod-inspector`.
- `tests/test_pod_inspector_deploy.py`: add `test_pod_inspector_readme_documents_audit_routes_and_iam_actions()`:
  - Read `pod-inspector/README.md`.
  - Assert it contains `/api/audit`, `?refresh=1`, and the exact local run command `AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 pod-inspector/app.py`.
  - Assert it contains every action from the role policy: `sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`, `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`, `elasticloadbalancing:DescribeLoadBalancers`, `eks:ListClusters`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_readme_pod_inspector_documents_the_audit`: proves spec behaviour 12. Text-only test, no teardown.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_settings_doc_documents_audit_regions_and_endpoint`: proves spec behaviour 13 by asserting both rows and `pod-inspector`. Text-only test, no teardown.
- [ ] `tests/test_pod_inspector_deploy.py`, test `test_pod_inspector_readme_documents_audit_routes_and_iam_actions`: proves spec behaviour 14 with the audit route, local run command, and all eight IAM actions. Text-only test, no teardown.
- [ ] `python -m pytest tests/test_pod_inspector_deploy.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Terraform block text or action list drifts from the spec; Phase 1’s exact block and action-list assertions catch it.
- The ConfigMap loop changes file ordering, key names, or trailing-newline behaviour; Phase 2’s exact-content and no-trailing-newline tests catch it.
- The checksum changes from file hashes to concatenated bytes incorrectly; Phase 2’s checksum test catches the mismatch.
- `AUDIT_REGIONS` validation uses `:-` and accepts an empty value, or runs after `kubectl`; Phase 2’s invalid-region test catches exit status and no-call assertions.
- The Deployment marker is left unrendered or the default/custom value is wrong; Phase 2’s applied-manifest tests catch it.
- The workflow expression or existing step env is altered; Phase 2’s step-block test catches it.
- Docs omit required phrases or the settings rows; Phase 3’s text tests catch it.
- Existing tests expect the old ConfigMap file list or old Deployment env list; Phase 2 updates those tests and the final whole-suite verification catches any remaining regression.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/027-cost-audit-piece-2-aws-role/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/027-cost-audit-piece-2-aws-role`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

