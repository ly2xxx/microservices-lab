# Build log: 032-aws-assist-ui-piece-3-deploy

## Phase 1: Terraform IAM and Pod Identity

- Files: `terraform/iam.tf`, `tests/test_aws_assist_ui_deploy.py` (PR #244).
- Verify: `python -m pytest tests/test_aws_assist_ui_deploy.py -v` — passed (4). `terraform fmt -check` and
  `terraform validate` (1.9.8, cached providers) — clean.
- Deviations: `depends_on = [aws_eks_addon.pod_identity]` on the association, as the pod inspector's; extra test
  `test_policy_actions_match_the_calls_graph_makes` (the role's actions equal the calls `graph.py` makes).

## Phase 2: Kubernetes manifests

- Files: `kubernetes/aws-assist-ui.yaml`, `kubernetes/aws-assist-ui-public.yaml`, `tests/test_aws_assist_ui_deploy.py` (PR #245).
- Verify: `python -m pytest tests/test_aws_assist_ui_deploy.py -v` — passed (11).
- Deviations: probes on `/healthz` and requests and limits, as the pod inspector's; the tests read the manifests as
  text (the pipeline's runner has no PyYAML).

## Phase 3: Deploy and destroy scripts

- Files: `scripts/aws-assist-ui-up.sh`, `scripts/aws-assist-ui-down.sh`, `tests/test_aws_assist_ui_deploy.py` (PR #246).
- Verify: `python -m pytest tests/test_aws_assist_ui_deploy.py -v` — passed (28).
- Deviations, following the pod inspector's script as the design says: the ConfigMap is built with `awk` and uses
  `|-` only for a file without a final newline (so every file arrives byte for byte; the plan's `sed` with `|-`
  for all would drop final newlines), the script waits for `kubectl rollout status`, the public branch also appends
  the URL to the job summary and prints a "public" warning, and the down script waits for the namespace
  (`--wait=true --timeout=300s`, so the NLB is gone before the nodes). The regions check uses the app's pattern.

## Phase 4: Workflow, documentation, and final test coverage

- Files: `.github/workflows/deploy.yaml`, `README.md`, `docs/settings.md`, `tests/test_settings_doc.py`,
  `tests/test_aws_assist_ui_deploy.py` (PR #247).
- Verify: the deploy, settings, pod inspector deploy and deploy-workflow tests — passed; the whole suite: 771 passed.
- Deviations: the steps run `bash ./scripts/...` with the pod inspector's `|| echo` fallback on delete; no existing
  workflow test needed a change (none pinned the pod inspector's following step); `AWS_ENDPOINT_URL`'s row also
  lists `aws-assist-ui`.
- Not testable here: a real cluster and account (Terraform apply, Pod Identity, the NLB, the diagram of the real
  resources).
