<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-3@fd892bd -->
# Intent: Repo layout piece 3: flixtube, platform and old folders gone

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Contributors and CI still have to navigate the pre-reorg layout for the original FlixTube app and shared cluster tooling, where deployment manifests and scripts remain split across `kubernetes/` and `scripts/`. That inconsistency hides component ownership and makes path references easy to break after pieces 1 and 2. The cost is slower, riskier changes to deploy and platform tooling, plus stale folders that keep the repository from matching its documented structure.

## Outcome
Once done, the original application and its deploy scripts are grouped under `flixtube/`, shared cluster tooling is grouped under `platform/`, and the obsolete `kubernetes/` and `scripts/` folders are gone. Every in-repo reference to the moved paths resolves to the new locations, the path guard keeps future references honest, and README layout and manual-deploy guidance match the tree. Behaviour, Kubernetes object names, Terraform resources and app code are unchanged.

## Done when
- The original app deployment lives under `flixtube/deploy/`: the FlixTube manifest, its `up`/`down` scripts, and the build, push and seed scripts.
- Shared cluster tooling lives under `platform/`, including the autoscaler, load-balancer-controller, nodegroup, preflight, diagnostics, endpoint, volume-sweep and legacy-IAM scripts, and the service-NLB sweep under its new name.
- `kubernetes/` and `scripts/` no longer exist, and no workflow names `../scripts/`.
- All references to moved paths are updated across workflows, scripts, manifest header comments, tests, README including its layout and manual-deploy sections, `docs/settings.md`, and `terraform/iam.tf` comments; `tests/test_repo_paths.py` passes.
- `tests/test_repo_layout_piece3.py` checks that `kubernetes/` and `scripts/` are gone and that no workflow names `../scripts/`.
- The existing tests still pass.

## Not in scope
- Behaviour changes, renaming workflow steps, Kubernetes object names or namespaces, Terraform resources, or app code under `video-streaming/`, `s3-storage/`, `db-fixture/` or `e2e/`.
- Changing file contents beyond path references and header comments.
- Editing the historical design documents under `docs/`, anything under `sdlc/`, or the gco repository description.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/repo-layout.md#rules-for-every-piece`
- `docs/repo-layout.md#facts-the-plan-must-not-guess`
- `docs/repo-layout.md#done`
- `docs/repo-layout.md#piece-3`

