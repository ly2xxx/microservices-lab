<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@1ff71ae -->
# Intent: Repo layout piece 1: path guard and module moves

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The pod inspector and AWS assist UI keep their deploy manifests and scripts in shared top-level `kubernetes/` and `scripts/` directories, mixed with every other component. Moves and path edits are risky because a stale reference in a workflow, script, manifest, test, or doc is found only when a test or deployment runs. That makes the layout harder to maintain and every future module move slower and more error-prone.

## Outcome
Repo layout piece 1 is implemented: `tests/test_repo_paths.py` guards every scanned path reference, and the pod inspector and AWS assist UI deploy assets live under their module `deploy/` directories, with the AWS cost audit script under `tools/`. All current references point at the new locations, moved scripts still run from the repository root with root-relative paths, workflow step names are unchanged, and file history follows each move. The result is a safer repository layout with no behaviour change.

## Done when
- `tests/test_repo_paths.py` scans the approved workflows, root and module READMEs, `docs/settings.md`, `tests/*.py`, `terraform/*.tf`, and the listed component directories; it finds component/`kubernetes`/`scripts` file paths and test `"dir" / "file"` joins, asserts each exists, and reports every missing path with the file that names it in one failure.
- The move table is fully applied with history preserved, and the plan records both old and new paths for each move: `kubernetes/pod-inspector.yaml` → `pod-inspector/deploy/pod-inspector.yaml`, `kubernetes/pod-inspector-public.yaml` → `pod-inspector/deploy/public.yaml`, `scripts/pod-inspector-up.sh`/`-down.sh` → `pod-inspector/deploy/up.sh`/`down.sh`, `kubernetes/aws-assist-ui.yaml` → `aws-assist-ui/deploy/aws-assist-ui.yaml`, `kubernetes/aws-assist-ui-public.yaml` → `aws-assist-ui/deploy/public.yaml`, `scripts/aws-assist-ui-up.sh`/`-down.sh` → `aws-assist-ui/deploy/up.sh`/`down.sh`, and `scripts/aws-cost-audit.ps1` → `tools/aws-cost-audit.ps1`.
- Every current reference to a moved path is updated in the workflows, scripts, manifest header comments, affected tests, `terraform/iam.tf` comments, `README.md`, `docs/settings.md`, both module READMEs, and `pod-inspector/audit.py`; workflow step `name:` values are unchanged, scripts still run from the repository root with root-relative paths, and history documents under `docs/` and `sdlc/` are left as written.
- The path guard passes; test changes are limited to path updates with no weakened assertions, and the moved scripts’ tests pass when run offline.
- The existing tests still pass.

## Not in scope
- Behaviour changes, including app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, and `e2e/`.
- Renaming workflow step `name:` values, Kubernetes object names or namespaces, Terraform resources, or module/script behaviour.
- Later repo-layout pieces beyond the path guard and the pod-inspector / AWS-assist moves in this piece.
- Rewriting history: the epic design documents under `docs/` (other than `docs/settings.md` and the layout document), `sdlc/`, and the gco repository keep describing the code as it was.

## Open questions
None

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/repo-layout.md#rules-for-every-piece`
- `docs/repo-layout.md#facts-the-plan-must-not-guess`
- `docs/repo-layout.md#piece-1`

