<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@49ebc75 -->
# Intent: Repo layout piece 1: path guard and modules

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Maintainers and operators of the pod inspector, AWS assist UI and cost audit must find deployment files scattered between shared `kubernetes/`, `scripts/` and the modules themselves. That blurs module ownership and makes moves risky: a stale workflow, script, manifest header, README or test path can break a deploy or the test suite. There is no single offline guard that catches references to paths under components, `kubernetes/` or `scripts/` that no longer exist.

## Outcome
`tests/test_repo_paths.py` exists as an offline path guard, and the pod inspector and AWS assist UI own their deployment manifests and up/down scripts under their modules; the AWS cost audit PowerShell reference lives under `tools/`. All references to those files follow the new layout, scripts still run from the repository root, and history-as-written documents are left untouched. The layout change is behaviour-preserving and keeps existing tests, workflow step names, Kubernetes object names and Terraform resources unchanged.

## Done when
- If any scanned file names a missing path under a component, `kubernetes/`, or `scripts/`, `tests/test_repo_paths.py` fails and reports every missing path with the file that names it in one failure.
- The pod inspector manifests and up/down scripts are in `pod-inspector/deploy/` as `pod-inspector.yaml`, `public.yaml`, `up.sh`, and `down.sh`.
- The AWS assist UI manifests and up/down scripts are in `aws-assist-ui/deploy/` as `aws-assist-ui.yaml`, `public.yaml`, `up.sh`, and `down.sh`, and the AWS cost audit script is `tools/aws-cost-audit.ps1`.
- Every reference to those moved files is updated in workflows, scripts, manifest headers, `README.md`, `docs/settings.md`, module READMEs, `pod-inspector/audit.py`, and tests; scripts still run from the repository root; workflow step names and history-as-written documents are unchanged.
- The moved scripts' tests pass unchanged except for updated paths.
- The existing tests still pass.

## Not in scope
- Behaviour changes, renaming workflow steps, Kubernetes object names or namespaces, Terraform resources, or the app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, or `e2e/`.
- Other repo-layout pieces or moves beyond piece 1.
- Editing history-as-written documents under `docs/` except `docs/settings.md` and `docs/repo-layout.md`, anything under `sdlc/`, or the gco repository.
- Weakening existing test assertions; path updates only.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/repo-layout.md#rules-for-every-piece`
- `docs/repo-layout.md#facts-the-plan-must-not-guess`
- `docs/repo-layout.md#piece-1`

