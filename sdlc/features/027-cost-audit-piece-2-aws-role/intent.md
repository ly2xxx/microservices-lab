<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/pod-inspector-cost-audit.md#rules-for-every-piece,docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess,docs/pod-inspector-cost-audit.md#done,docs/pod-inspector-cost-audit.md#piece-2@94e97de -->
# Intent: Cost audit piece 2 — AWS role for the pod

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The deployed pod inspector has no AWS identity, so its cost audit cannot run from the cluster and operators must use local scripts and keys instead. That leaves the deployed page unable to show the cost picture, slows cost investigations, and encourages credential handling outside the cluster.

## Outcome
The deployed pod inspector can run its read-only AWS cost audit through an EKS Pod Identity role, with no AWS keys in the cluster and regions supplied by the existing deploy workflow. The change covers `terraform/iam.tf`, `kubernetes/pod-inspector.yaml`, `scripts/pod-inspector-up.sh`, `.github/workflows/deploy.yaml`, and the existing pod-inspector and settings docs.

## Done when
- `terraform/iam.tf` defines `aws_iam_role.pod_inspector` trusted by `pods.eks.amazonaws.com` with `sts:AssumeRole` and `sts:TagSession`, its policy allows exactly the read-only actions from the Rules with `Resource = "*"`, and `aws_eks_pod_identity_association.pod_inspector` binds namespace/service account `pod-inspector` and depends on `aws_eks_addon.pod_identity`.
- `scripts/pod-inspector-up.sh` puts every `pod-inspector/*.py` plus `index.html` into ConfigMap `pod-inspector-app`, checksums the same files, and the Deployment env in `kubernetes/pod-inspector.yaml` includes `AUDIT_REGIONS` with `"__AUDIT_REGIONS__"`.
- `scripts/pod-inspector-up.sh` reads `AUDIT_REGIONS` from env (default `eu-west-1`), rejects values not matching `^[a-z0-9-]+(,[a-z0-9-]+)*$` with exit 2 before any `kubectl` call, and renders the marker.
- The `Deploy pod inspector` step in `.github/workflows/deploy.yaml` sets `AUDIT_REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`.
- README `## Pod inspector`, `docs/settings.md` `Service environment`, and `pod-inspector/README.md` document the audit, routes, local run, IAM actions and the `AUDIT_REGIONS`/`AWS_ENDPOINT_URL` settings; `tests/test_pod_inspector_deploy.py` pins the Terraform blocks, ConfigMap files, region validation, Deployment env, workflow env and docs rows.
- The existing tests still pass.

## Not in scope
- Changing or deleting AWS resources; all AWS calls remain read-only.
- Cost Explorer forecasts, budgets, alerts, charts, other clouds, and `gco-dev.yaml`.
- New GitHub secrets or variables, and any AWS keys in the pod or cluster.
- Reworking the Piece 1 audit checks, AWS client or UI beyond making them deployable in the pod.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/pod-inspector-cost-audit.md#rules-for-every-piece`
- `docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess`
- `docs/pod-inspector-cost-audit.md#done`
- `docs/pod-inspector-cost-audit.md#piece-2`

