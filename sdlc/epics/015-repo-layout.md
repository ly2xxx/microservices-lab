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

## Deviations and follow-ups

- Piece 1, first run (feature 033, issue #252): stopped after its phase 1 (the path guard, PR #253 into the feature
  branch). Its plan moved the pod inspector in one phase while freezing `tests/test_aws_assist_ui_deploy.py`, which reads
  the pod inspector's manifests, so that phase could not pass its own guard. The design now says a move and every file
  naming it change in the same phase, and lists the cross-references; piece 1 runs again as a new feature.
- Piece 1, second run (feature 034, issue #255): built (PRs #256, #257); every test passes and the 9 renames check
  out, but the run's Verify failed: the plan's history check forbade any change under `sdlc/` except two docs, so the
  required `build-log.md` failed it. The design now says Verify blocks exclude the feature's own folder; the plan is
  rewritten (`start: plan`) on the same feature, keeping the built code.
