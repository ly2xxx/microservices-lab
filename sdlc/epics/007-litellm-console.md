# LiteLLM console: status

Design: [`docs/litellm-console.md`](../../docs/litellm-console.md) · Base branch: `epic/litellm-console` (one pull request into `main` at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco dev deploys the gateway | microservices-lab | 017-litellm-console-piece-1-gco-dev | #123 | #127 | merged |
| 2: EBS volumes and their clean-up | microservices-lab | | | | planned |
| 3: LiteLLM keeps its data in Postgres | microservices-lab | | | | planned |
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

Start piece 2.

## Deviations and follow-ups
- Piece 1: the reach check is a one-line `python -c` (the plan's multi-line Python broke the YAML block);
  the README says `litellm` is the default (the plan said `direct`; the workflow's default wins). Not
  testable here: a real `gco dev` run deploying the gateway and the reach check.
