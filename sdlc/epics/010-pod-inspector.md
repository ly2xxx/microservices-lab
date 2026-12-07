# Pod inspector: status

Design: [`docs/pod-inspector.md`](../../docs/pod-inspector.md) · Base branch: `epic/pod-inspector` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The pod log browser app | microservices-lab | | | | planned |
| 2: Deploy and destroy with the cluster | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: a new microservices-lab module to investigate EKS pod issues, starting with a simple GUI
  for browsing pod logs (a proof of concept), deployed and removed by the EKS deploy/destroy workflow, ideally
  with no new Actions secret or variable, self-contained, compact and well structured. The user merges only
  the final epic pull request.
- Made here: the module is `pod-inspector/`, Python standard library only (no image build, ECR repository or
  Terraform change): the code ships in a ConfigMap and runs on a pinned `python:3.13-alpine`; read-only RBAC
  (`get`/`list` namespaces and pods, `get` pods/log); login is HTTP Basic with the existing
  `LITELLM_MASTER_KEY` (no new secret); exposure follows the existing `DEPLOY_PROFILE`: dev and a key → an
  internet-facing NLB with a warning, production or no key → no load balancer (`kubectl port-forward`); no new
  CIDR variable; the destroy job deletes it and sweeps its NLB by reusing `scripts/sweep-litellm-ui-lb.sh` with
  `SERVICE_NAME`.

## Next

Piece 1: open its `sdlc` issue with the design lines.
