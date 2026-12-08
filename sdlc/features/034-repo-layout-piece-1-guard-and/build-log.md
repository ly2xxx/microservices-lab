# Build log: 034-repo-layout-piece-1-guard-and

Built twice. The first plan's history check failed on this folder's own `build-log.md`; the design was fixed (#258)
and the plan re-written (issue #259, tag `1424d992a196`). The code from the first build (#256, #257) stays; the
re-plan's named tests were added in #260 and #261.

## Phase 1: Add the repository path guard

- Files: `tests/test_repo_paths.py` (PR #256, then #260).
- Verify: `python -m pytest tests/test_repo_paths.py -v` — passed (76).
- Deviations: the guard is the one written in the stopped feature 033, as the plan says: `find_missing_paths` returns
  a sorted list of `(path, file that names it)` pairs, and `missing_paths_message` returns `""` when nothing is
  missing; both unchanged by the re-plan. #260 added the plan's helpers (`_write_guard_sample`, `_quoted_path`,
  `_source_join`) and its seven named tests beside the first build's.

## Phase 2: Move deploy assets and update every reference

- Files: the nine `git mv` moves, `.github/workflows/deploy.yaml`, `README.md`, `docs/settings.md`,
  `pod-inspector/README.md`, `pod-inspector/audit.py`, the four moved manifests' and scripts' path references,
  `tests/test_pod_inspector_deploy.py`, `tests/test_aws_assist_ui_deploy.py`, `tests/test_pod_inspector_aws.py`,
  `tests/test_repo_layout_moves.py` (PR #257); `tests/test_repo_layout_piece1.py` (PR #261).
- Verify: the plan's pytest command — passed (320); the history check passes; `git diff --find-renames --summary` —
  9 renames; the whole suite passes (857).
- Deviations: `gco-dev.yaml`, `gco-dev-sweep.yaml`, `aws-assist-ui/README.md`, `terraform/iam.tf`,
  `test_deploy_workflow.py` and `test_settings_doc.py` named none of the moved paths, so they are unchanged. In
  `tests/test_pod_inspector_deploy.py`, three checks matched the public manifest's old file name inside `kubectl apply
  -f`'s argument; they now compare with `pod-inspector/deploy/public.yaml` exactly, and `_text(name)` reads from
  `pod-inspector/deploy/`. The pod inspector's ConfigMap list is `APP_FILES=(...)`, so
  `test_pod_inspector_configmap_excludes_deploy_directory` matches the plan's `files=\(` case-insensitively.
  `test_cost_audit_paths_updated` checks only absence in `aws-assist-ui/README.md` (it never named the script) and
  the `"tools" / "aws-cost-audit.ps1"` join in `tests/test_pod_inspector_aws.py`. The down scripts name no manifest,
  so the new-manifest check applies to the up scripts.
- Not testable here: a real Deploy and Destroy with the moved scripts (closing checklist).
