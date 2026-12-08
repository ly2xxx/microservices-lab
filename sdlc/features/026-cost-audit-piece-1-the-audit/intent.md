<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/pod-inspector-cost-audit.md#rules-for-every-piece,docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess,docs/pod-inspector-cost-audit.md#piece-1@f3f6032 -->
# Intent: Pod inspector AWS cost audit

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The maintainer of this lab needs to audit AWS spend and idle resources, but today that means cross-checking Cost Explorer, the AWS console, and separate scripts. That costs time and lets forgotten instances, load balancers, volumes, elastic IPs, NAT gateways, and EKS clusters quietly add to the bill.

## Outcome
The existing `pod-inspector` module gains an on-demand, read-only AWS cost audit. A person can run it with available AWS credentials and see caller identity, Cost Explorer spend grouped by service and usage type, and per-region inventory checks, with a one-hour cache and errors kept local to each section. The audit is standard-library-only and stays expandable.

## Done when
- The pod-inspector page offers an AWS cost audit view with **Run audit** and **Refresh audit**, the Cost Explorer charge and one-hour cache note, the identity, a cost-by-service table (date columns plus total, sorted by total), yesterday by usage type (sorted by amount), and per-region check details; section errors show in place and values are written with `textContent`.
- Running the audit with available AWS credentials returns the approved report shape: identity, cost rows for the specified date windows, and per-region inventory for running EC2 instances, load balancers, Classic ELBs, available EBS volumes, elastic IPs, NAT gateways, and EKS clusters, with paging followed; a failing call fills that section's error and the rest of the report still renders, and no credential is logged or returned.
- `/api/audit` and region settings behave as specified: the response includes `cached` and `age_seconds`, results cache for 3600 s, one run happens at a time, `refresh=1` forces a run and other refresh values return 400, no configured audit returns 503, login is required when a token is set, and `AUDIT_REGIONS` defaults to `eu-west-1` with the stated validation.
- The implementation stays read-only and standard-library-only on Python 3.9 or later, uses only the approved AWS calls, adds no dependency, image build, GitHub secret or variable, or deploy AWS keys in the pod.
- The owner's `scripts/aws-cost-audit.ps1` is copied byte-for-byte after two comment lines naming `pod-inspector/audit.py`, and pytest covers SigV4 `get-vanilla`, credentials, checks, paging, cost rows, error isolation, caching, refresh, 503, login, region parsing, page text, and the script copy.
- The existing tests still pass.

## Not in scope
- Changing or deleting AWS resources.
- Cost Explorer forecasts, budgets, alerts, or charts.
- Other clouds.
- `gco-dev.yaml`.
- Provisioning or changing the EKS Pod Identity association, IAM, Terraform, workflow, or deployment manifests for the audit.
- Any new GitHub secret or variable, or using the deploy's AWS keys in the pod.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/pod-inspector-cost-audit.md#rules-for-every-piece`
- `docs/pod-inspector-cost-audit.md#facts-the-plan-must-not-guess`
- `docs/pod-inspector-cost-audit.md#piece-1`

