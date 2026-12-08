# Repository layout by component: status

Design: [`docs/repo-layout.md`](../../docs/repo-layout.md) · Base branch: `epic/repo-layout` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The path guard, and the two modules | microservices-lab | | | | planned |
| 2: LiteLLM and gco dev | microservices-lab | | | | planned |
| 3: The original app, the platform, and the old folders gone | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: grouping the Kubernetes manifests and scripts by component (the layout proposed in
  conversation: each component's deploy files next to it, a `platform/` folder for cluster-wide pieces, `tools/`
  for the cost-audit script), as an epic. As before, the user merges only the final epic pull request.
- Made here: a pure move with `git mv` (no behaviour change); scripts keep running from the repository root;
  inside a component folder the prefix goes (`pod-inspector/deploy/up.sh`, `public.yaml`); the original app is
  `flixtube/deploy/` with `kubernetes/deploy.yaml` → `flixtube.yaml` and `deploy.sh`/`delete.sh` → `up.sh`/`down.sh`;
  shared scripts (`verify-cluster.sh`, `wait-for-endpoint.sh`) and the cluster-wide `storage-class.yaml` go to
  `platform/`; `sweep-litellm-ui-lb.sh` becomes `platform/sweep-service-nlb.sh` (it sweeps any Service's NLB);
  workflow step names never change; historical design docs, `sdlc/` and the gco repo stay as written; a new test
  guards every path reference.

## Next

Piece 1: open its `sdlc` issue with the design lines.
