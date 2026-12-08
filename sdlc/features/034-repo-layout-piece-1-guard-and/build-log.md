# Build log: 034-repo-layout-piece-1-guard-and

## Phase 1: Add the repository path guard

- Files: `tests/test_repo_paths.py` (PR #256).
- Verify: `python -m pytest tests/test_repo_paths.py -v` — passed (69).
- Deviations: the guard is the one written in the stopped feature 033, as the plan says: `find_missing_paths` returns
  a sorted list of `(path, file that names it)` pairs (the plan's fallback type was a dict; the existing helper was
  kept, as the plan prefers), and `missing_paths_message` returns `""` when nothing is missing. The plan's tests were
  added beside 033's (constructed fixture paths throughout, so the guard never reads its own fixtures).

## Rebuilding to the re-planned plan (tag 1424d992a196)

The first build of phase 2, kept until phase 2 is logged again:

- Files: the nine `git mv` moves, `.github/workflows/deploy.yaml`, `README.md`, `docs/settings.md`,
  `pod-inspector/README.md`, `pod-inspector/audit.py`, the four moved manifests' and scripts' path references,
  `tests/test_pod_inspector_deploy.py`, `tests/test_aws_assist_ui_deploy.py`, `tests/test_pod_inspector_aws.py`,
  new `tests/test_repo_layout_moves.py` (PR #257).
- Verify: the plan's pytest command — passed; `git diff --find-renames --summary` — 9 renames; no history document
  under `docs/` or `sdlc/` changed; the whole suite passes (845).
- Deviations: `gco-dev.yaml`, `gco-dev-sweep.yaml`, `aws-assist-ui/README.md`, `terraform/iam.tf`, `test_deploy_workflow.py`
  and `test_settings_doc.py` named none of the moved paths, so they are unchanged. In
  `tests/test_pod_inspector_deploy.py`, three checks matched the public manifest's old file name inside `kubectl apply
  -f`'s argument; they now compare with `pod-inspector/deploy/public.yaml` exactly (the Service-name checks are
  unchanged), and its `_text(name)` helper reads from `pod-inspector/deploy/`. The ConfigMap check reads the pod
  inspector script's `APP_FILES=(...)` list (the plan said `files=(...)`, the AWS assist UI's name).
- Not testable here: a real Deploy and Destroy with the moved scripts (closing checklist).
