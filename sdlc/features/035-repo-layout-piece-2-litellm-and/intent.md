<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-2@5122ea0 -->
# Intent: Repo layout piece 2 — LiteLLM and gco dev

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Maintainers and operators have to search the shared `kubernetes/` and `scripts/` directories to find LiteLLM's and gco dev's deploy files, and the cluster-wide storage class is buried among LiteLLM manifests. This slows changes and makes path updates across workflows, tests, README, and docs fragile, risking broken deploys, sweeps, and guard failures.

## Outcome
LiteLLM's manifests and scripts live under `litellm/deploy/`, gco dev's manifest and scripts under `gco-dev/deploy/`, and the cluster-wide storage class under `platform/`. Every workflow, script, manifest header, README, settings doc, `.gitleaksignore` comment, and affected test that names those paths uses the new locations, while the moved scripts still run from the repository root. The repo-path guard passes, and workflow step names, Kubernetes object names and namespaces, Terraform resources, and app code remain unchanged.

## Done when
- The LiteLLM manifests `litellm.yaml`, `litellm-db.yaml`, and `litellm-ui.yaml`, plus `up.sh` and `down.sh`, are at `litellm/deploy/` with the same file names; the old `kubernetes/litellm*.yaml` and `scripts/litellm-*.sh` paths are gone.
- The gco dev manifest and `up.sh`, `down.sh`, `namespace.sh`, `db.sh`, `smoke.sh`, and `sweep.sh` are at `gco-dev/deploy/`; the old `kubernetes/gco-dev.yaml` and `scripts/gco-dev-*.sh` paths are gone.
- `platform/storage-class.yaml` exists and the old `kubernetes/storage-class.yaml` path is gone.
- References to the moved paths are updated in `deploy.yaml`, `gco-dev.yaml`, `gco-dev-sweep.yaml`, the moved scripts, manifest header comments, `README.md`, `docs/settings.md`, `.gitleaksignore` comment text, and the affected tests; `tests/test_repo_paths.py` passes.
- A new `tests/test_repo_layout_piece2.py` pins the moves, earlier layout tests stay unchanged, each moved file's history follows it to the new path, and the moved scripts still run from the repository root with root-relative paths and no `cd` or `$(dirname "$0")`; affected tests change only for paths, no assertion is weakened, and old paths are built from fragments where a test names them.
- The existing tests still pass.

## Not in scope
- Behaviour changes, renaming workflow steps, Kubernetes object names or namespaces, Terraform resources, or app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, or `e2e/`.
- Editing history documents under `docs/` other than `docs/settings.md` and `docs/repo-layout.md`, anything under `sdlc/`, or the gco repository.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/repo-layout.md#rules-for-every-piece`
- `docs/repo-layout.md#facts-the-plan-must-not-guess`
- `docs/repo-layout.md#done`
- `docs/repo-layout.md#piece-2`

