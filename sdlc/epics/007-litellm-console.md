# LiteLLM console: status

Design: [`docs/litellm-console.md`](../../docs/litellm-console.md) · Base branch: `epic/litellm-console` (one pull request into `main` at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco dev deploys the gateway | microservices-lab | 017-litellm-console-piece-1-gco-dev | #123 | #127 | merged |
| 2: EBS volumes and their clean-up | microservices-lab | 018-litellm-console-piece-2-ebs-volumes | #129 | #133 | merged |
| 3: LiteLLM keeps its data in Postgres | microservices-lab | 019-litellm-console-piece-3-postgres | #135 | #139 | merged |
| 4: The admin UI behind a restricted load balancer | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user chose: the UI on a CIDR-restricted load balancer (repo variable
  `LITELLM_UI_ALLOWED_CIDRS`, off when empty) with port-forward as the fallback; Postgres on an EBS
  volume set up in Terraform and removed by the destroy action; `gco dev` deploys the gateway.
- Made here: an NLB with `externalTrafficPolicy: Local` so the NetworkPolicy can admit the allowed
  CIDRs by client address; the database password is generated in the cluster once (no new repo
  secret); the Postgres pod is not evicted by the autoscaler (its volume is tied to one AZ); plain
  HTTP (no TLS or domain in scope).

## Next

Start piece 4.

## Deviations and follow-ups
- Piece 1: the reach check is a one-line `python -c` (the plan's multi-line Python broke the YAML block);
  the README says `litellm` is the default (the plan said `direct`; the workflow's default wins). Not
  testable here: a real `gco dev` run deploying the gateway and the reach check.
- Piece 2: the PV filter is `spec.claimRef.namespace` (the plan's `claimRef.namespace` never matches). Not
  testable here: the EBS CSI add-on with Pod Identity on EKS, a real volume released on destroy, the sweep.
- Piece 3: no pre-delete of the uniquely named health-check pod (an interrupted run can leave one
  `litellm-healthcheck-…` pod; harmless). Both fake `kubectl`s number calls under `flock`. Not testable here:
  Postgres on a real EBS volume, LiteLLM's migrations on EKS, the readiness body through `kubectl run -i`.
