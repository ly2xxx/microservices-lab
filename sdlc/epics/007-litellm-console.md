# LiteLLM console: status

Design: [`docs/litellm-console.md`](../../docs/litellm-console.md) · Base branch: `epic/litellm-console` (one pull request into `main` at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: gco dev deploys the gateway | microservices-lab | 017-litellm-console-piece-1-gco-dev | #123 | #127 | merged |
| 2: EBS volumes and their clean-up | microservices-lab | 018-litellm-console-piece-2-ebs-volumes | #129 | #133 | merged |
| 3: LiteLLM keeps its data in Postgres | microservices-lab | 019-litellm-console-piece-3-postgres | #135 | #139 | merged |
| 4: The admin UI behind a restricted load balancer | microservices-lab | 020-litellm-console-piece-4-admin-ui | #141 | #145 (+ #146) | merged |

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

All four pieces are merged into `epic/litellm-console`, and the `base:` line is removed from
`.github/workflows/sdlc.yml`. One pull request takes the epic into `main`, for the owner to review and merge.

## Closing checklist

Things no check here could do:

1. Set the repository variable `LITELLM_UI_ALLOWED_CIDRS` to your address as a `/32` (comma-separate
   several). Empty means no UI load balancer; `/0` ranges are refused.
2. Merging into `main` runs the deploy's plan job; the Setup job (approval as before) adds the EBS CSI
   add-on, its IAM role and Pod Identity association.
3. After the first deploy, check: the `ebs-csi-controller` pods in `kube-system` are running; PVC
   `data-litellm-db-0` in `llm` is Bound to an encrypted gp3 volume tagged
   `microservices-lab/cluster=<cluster>`; `litellm-db-0` is Ready; the deploy log shows the readiness check
   passing (it requires `"db":"connected"`) and `LiteLLM console: http://<host>/ui`.
4. Open the console from an allowed address and log in as `admin` with `LITELLM_MASTER_KEY`; check the
   models and that a gco read shows up under usage. From an address outside the CIDRs, check the URL does
   not answer (the NLB source ranges and the NetworkPolicy are only proven on paper here; the VPC CNI's
   NetworkPolicy enforcement is on in Terraform, `enableNetworkPolicy = "true"`).
5. Run `gco dev` with `llm: litellm` and no prior deploy: the run deploys the gateway itself, and `Check
   instance reaches LiteLLM` passes. A `gco_ref` without `llm_route.py` fails early with a clear message.
6. On the next destroy, check the log: `Delete LiteLLM` waits for the volume, and the two sweeps find nothing
   left (no available volumes tagged for the cluster, no `llm/litellm-ui` NLB).

## Deviations and follow-ups
- Piece 1: the reach check is a one-line `python -c` (the plan's multi-line Python broke the YAML block);
  the README says `litellm` is the default (the plan said `direct`; the workflow's default wins). Not
  testable here: a real `gco dev` run deploying the gateway and the reach check.
- Piece 2: the PV filter is `spec.claimRef.namespace` (the plan's `claimRef.namespace` never matches). Not
  testable here: the EBS CSI add-on with Pod Identity on EKS, a real volume released on destroy, the sweep.
- Piece 3: no pre-delete of the uniquely named health-check pod (an interrupted run can leave one
  `litellm-healthcheck-…` pod; harmless). Both fake `kubectl`s number calls under `flock`. Not testable here:
  Postgres on a real EBS volume, LiteLLM's migrations on EKS, the readiness body through `kubectl run -i`.

- Piece 4: the CIDR variable is passed to gco dev's `Deploy LiteLLM gateway` (the plan named the start step,
  which would have made every gco dev run delete the UI); the UI sweep step has `if: always()`. Review
  follow-up #146: every `/0` and leading-zero octets are refused (only the literal `0.0.0.0/0` was). Not
  testable here: the in-tree NLB, `loadBalancerSourceRanges` and client addresses on EKS, the UI login.
