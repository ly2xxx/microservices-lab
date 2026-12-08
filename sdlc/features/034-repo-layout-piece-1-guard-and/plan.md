<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@a1c15fb -->
## Approach
Add the path guard first and prove its scanning and failure reporting against temporary repositories. Then make the nine moves atomically with `git mv`, update every current reference in the same phase, add move/path invariants, and keep the guard plus affected offline tests green.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `tests/test_repo_paths.py` scans the approved workflows, root and module READMEs, `docs/settings.md`, `tests/*.py`, `terraform/*.tf`, and the listed component directories; it finds component/`kubernetes`/`scripts` file paths and test `"dir" / "file"` joins, asserts each exists, and reports every missing path with the file that names it in one failure. | 1–8 | Phase 1 |
| The move table is fully applied with history preserved, and the plan records both old and new paths for each move. | 9, 10, 12, 13 | Phase 2 |
| Every current reference to a moved path is updated in the workflows, scripts, manifest header comments, affected tests, `terraform/iam.tf` comments, `README.md`, `docs/settings.md`, both module READMEs, and `pod-inspector/audit.py`; workflow step `name:` values are unchanged, scripts still run from the repository root with root-relative paths, and history documents under `docs/` and `sdlc/` are left as written. | 11, 14, 15, 17 | Phase 2 |
| The path guard passes; test changes are limited to path updates with no weakened assertions, and the moved scripts’ tests pass when run offline. | 16 | Phase 2 |
| The existing tests still pass. | 18 | Phase 2 (final full suite) |

## Phase 1: Add the repository path guard
<!-- phase: 1 -->
<!-- targets: tests/test_repo_paths.py -->
<!-- frozen: tests/test_pod_inspector_deploy.py, tests/test_aws_assist_ui_deploy.py, tests/test_pod_inspector_aws.py, tests/test_settings_doc.py, tests/test_repo_layout_moves.py, README.md, docs/settings.md -->

**Goal:** The path guard passes on the current repository and its added tests prove it reports every missing scanned path, with every naming file, in one message.

**Changes:**
- `tests/test_repo_paths.py`: keep the existing `find_missing_paths(repo_root)` and `missing_paths_message(missing)` implementations and signatures unchanged. Add these test helpers and tests to the same file:
  - `def _write_guard_sample(repo_root: Path, relative: str, text: str) -> None`: create parent directories and write UTF-8 text.
  - `def _quoted_path(*parts: str) -> str`: return `'"' + "/".join(parts) + '"'`.
  - `def _source_join(*parts: str) -> str`: return `" / ".join(f'"{part}"' for part in parts)`.
  - `def test_guard_passes_when_scanned_paths_exist(tmp_path: Path) -> None`: create `tmp_path.joinpath("pod-inspector", "deploy", "up.sh")` and a sample `tests/test_sample.py` naming it via `_quoted_path("pod-inspector", "deploy", "up.sh")`; assert `not find_missing_paths(tmp_path)`.
  - `def test_guard_reports_missing_path_and_naming_file(tmp_path: Path) -> None`: sample file names `_quoted_path("scripts", "missing.sh")`; assert `find_missing_paths(tmp_path)` is truthy, `missing_paths_message(missing)` contains `"/".join(("scripts", "missing.sh"))`, and contains `tests/test_sample.py`.
  - `def test_guard_reports_every_missing_path_and_file_in_one_message(tmp_path: Path) -> None`: two sample files name `scripts/missing.sh` and `tools/missing.ps1`; assert both missing paths and both sample file names appear in the one message.
  - `def test_guard_passes_with_no_matching_references(tmp_path: Path) -> None`: sample file contains only `X = "hello"`; assert `not find_missing_paths(tmp_path)`.
  - `def test_guard_passes_when_component_directories_are_absent(tmp_path: Path) -> None`: no component directories and no matching references; assert `not find_missing_paths(tmp_path)`.
  - `def test_guard_requires_paths_in_test_string_joins(tmp_path: Path) -> None`: write sample content `P = ROOT / ` plus `_source_join("pod-inspector", "deploy", "missing.py")`; assert the missing path and `tests/test_sample.py` appear in the failure message.
  - `def test_repo_paths_exist() -> None`: `missing = find_missing_paths(REPO_ROOT)`; assert `not missing`, using `missing_paths_message(missing)` as the assertion message.
- Build every temporary path and every sample `"dir" / "file"` source line with `tmp_path.joinpath(...)`, `_quoted_path(...)`, or `_source_join(...)`. Do not write a non-existent path as a literal in `tests/test_repo_paths.py`, because the real guard scans `tests/*.py` and would otherwise flag the guard itself.

**Definition of done:**
- [ ] `tests/test_repo_paths.py`, test `test_guard_passes_when_scanned_paths_exist`: proves spec behaviour 1 for an existing scanned path.
- [ ] `tests/test_repo_paths.py`, test `test_guard_reports_missing_path_and_naming_file`: proves spec behaviour 2, including the naming file.
- [ ] `tests/test_repo_paths.py`, test `test_guard_reports_every_missing_path_and_file_in_one_message`: proves spec behaviour 3.
- [ ] `tests/test_repo_paths.py`, test `test_guard_passes_with_no_matching_references`: proves spec behaviour 4.
- [ ] `tests/test_repo_paths.py`, test `test_guard_passes_when_component_directories_are_absent`: proves spec behaviour 5.
- [ ] `tests/test_repo_paths.py`, test `test_guard_requires_paths_in_test_string_joins`: proves the `"dir" / "file"` join part of spec behaviour 8.
- [ ] `tests/test_repo_paths.py`, test `test_repo_paths_exist`: proves the real repository satisfies the approved scan list in spec behaviour 6 and path rules in spec behaviour 7.
- [ ] `python -m pytest tests/test_repo_paths.py -v` exits 0, and no file outside `tests/test_repo_paths.py` is changed.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Move deploy assets and update every reference
<!-- phase: 2 -->
<!-- targets: kubernetes/pod-inspector.yaml, pod-inspector/deploy/pod-inspector.yaml, kubernetes/pod-inspector-public.yaml, pod-inspector/deploy/public.yaml, scripts/pod-inspector-up.sh, pod-inspector/deploy/up.sh, scripts/pod-inspector-down.sh, pod-inspector/deploy/down.sh, kubernetes/aws-assist-ui.yaml, aws-assist-ui/deploy/aws-assist-ui.yaml, kubernetes/aws-assist-ui-public.yaml, aws-assist-ui/deploy/public.yaml, scripts/aws-assist-ui-up.sh, aws-assist-ui/deploy/up.sh, scripts/aws-assist-ui-down.sh, aws-assist-ui/deploy/down.sh, scripts/aws-cost-audit.ps1, tools/aws-cost-audit.ps1, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, terraform/iam.tf, README.md, docs/settings.md, pod-inspector/README.md, aws-assist-ui/README.md, pod-inspector/audit.py, tests/test_pod_inspector_deploy.py, tests/test_aws_assist_ui_deploy.py, tests/test_pod_inspector_aws.py, tests/test_repo_layout_moves.py, tests/test_repo_layout_piece1.py -->
<!-- frozen: tests/test_repo_paths.py -->

**Goal:** Every moved file is a git rename, every old moved path is absent and every new path exists, and all current references name the new paths without changing workflow step names or script behaviour.

**Changes:**
- Create destination directories if absent, then move with `git mv` exactly:
  - `git mv kubernetes/pod-inspector.yaml pod-inspector/deploy/pod-inspector.yaml`
  - `git mv kubernetes/pod-inspector-public.yaml pod-inspector/deploy/public.yaml`
  - `git mv scripts/pod-inspector-up.sh pod-inspector/deploy/up.sh`
  - `git mv scripts/pod-inspector-down.sh pod-inspector/deploy/down.sh`
  - `git mv kubernetes/aws-assist-ui.yaml aws-assist-ui/deploy/aws-assist-ui.yaml`
  - `git mv kubernetes/aws-assist-ui-public.yaml aws-assist-ui/deploy/public.yaml`
  - `git mv scripts/aws-assist-ui-up.sh aws-assist-ui/deploy/up.sh`
  - `git mv scripts/aws-assist-ui-down.sh aws-assist-ui/deploy/down.sh`
  - `git mv scripts/aws-cost-audit.ps1 tools/aws-cost-audit.ps1`
- Apply these exact old-to-new replacements everywhere they name a moved path in the target files listed below:
  - `kubernetes/pod-inspector.yaml` → `pod-inspector/deploy/pod-inspector.yaml`
  - `kubernetes/pod-inspector-public.yaml` → `pod-inspector/deploy/public.yaml`
  - `scripts/pod-inspector-up.sh` → `pod-inspector/deploy/up.sh`
  - `scripts/pod-inspector-down.sh` → `pod-inspector/deploy/down.sh`
  - `kubernetes/aws-assist-ui.yaml` → `aws-assist-ui/deploy/aws-assist-ui.yaml`
  - `kubernetes/aws-assist-ui-public.yaml` → `aws-assist-ui/deploy/public.yaml`
  - `scripts/aws-assist-ui-up.sh` → `aws-assist-ui/deploy/up.sh`
  - `scripts/aws-assist-ui-down.sh` → `aws-assist-ui/deploy/down.sh`
  - `scripts/aws-cost-audit.ps1` → `tools/aws-cost-audit.ps1`
- In `.github/workflows/deploy.yaml`, also replace run-line forms exactly: `bash ./scripts/pod-inspector-up.sh` → `bash ./pod-inspector/deploy/up.sh`; `bash scripts/pod-inspector-up.sh` → `bash pod-inspector/deploy/up.sh`; and the same for `pod-inspector-down.sh`, `aws-assist-ui-up.sh`, and `aws-assist-ui-down.sh`. Do not change any workflow step `name:` value. Apply the same path-only replacement in `.github/workflows/gco-dev.yaml` and `.github/workflows/gco-dev-sweep.yaml` if any moved path appears.
- In `pod-inspector/deploy/up.sh`: keep the ConfigMap file list exactly as `pod-inspector/*.py` and `pod-inspector/index.html`; do not add `pod-inspector/deploy/*`. Change only manifest paths and header comments to the new paths. Keep the script runnable from the repository root; no `cd`, no `$(dirname "$0")`.
- In `pod-inspector/deploy/down.sh`, `aws-assist-ui/deploy/up.sh`, and `aws-assist-ui/deploy/down.sh`: change only old moved path strings in comments or manifest references. Keep `aws-assist-ui/deploy/up.sh` ConfigMap files as `aws-assist-ui/app.py`, `aws-assist-ui/index.html`, `aws-assist-ui/graph.py`, `pod-inspector/aws.py`. Keep all scripts root-relative; no `cd`, no `$(dirname "$0")`.
- In the moved manifests `pod-inspector/deploy/pod-inspector.yaml`, `pod-inspector/deploy/public.yaml`, `aws-assist-ui/deploy/aws-assist-ui.yaml`, and `aws-assist-ui/deploy/public.yaml`: update header comments and any old moved path strings only. Do not rename Kubernetes object names or namespaces.
- In `terraform/iam.tf`, `README.md`, `docs/settings.md`, `pod-inspector/README.md`, `aws-assist-ui/README.md`, and `pod-inspector/audit.py`: apply the old-to-new replacement table. Do not edit other `docs/` files or anything under `sdlc/` except the feature’s own folder.
- In `tests/test_pod_inspector_deploy.py`, `tests/test_aws_assist_ui_deploy.py`, and `tests/test_pod_inspector_aws.py`: update only paths and temporary-repository copy destinations. Use the exact replacements above, including `ROOT / "kubernetes" / "pod-inspector.yaml"` → `ROOT / "pod-inspector" / "deploy" / "pod-inspector.yaml"`, and the equivalent for every moved file. Where a test copies a moved script or manifest into a temporary repository, create the new parent directory with `mkdir(parents=True, exist_ok=True)` and use the new relative path. Do not weaken any assertion or change expected workflow step names.
- If `tests/test_repo_layout_moves.py` exists, replace only old moved path strings with new paths there; do not weaken or remove assertions and do not assert anything new from that file.
- Add `tests/test_repo_layout_piece1.py` with these tests. Build old paths dynamically, e.g. `def old_path(*parts: str) -> str: return "/".join(parts)`, so no non-existent old path appears as a literal in `tests/*.py` and trips the path guard.
  - `def test_move_table_is_applied() -> None`: for each old/new pair, assert `not (REPO_ROOT / old).exists()` and `(REPO_ROOT / new).exists()`.
  - `def test_scripts_use_new_root_relative_manifest_paths() -> None`: read the four moved shell scripts; assert they contain the new manifest paths, do not contain the old moved path strings, do not contain `cd `, and do not contain `$(dirname "$0")`.
  - `def test_pod_inspector_configmap_excludes_deploy_directory() -> None`: read `pod-inspector/deploy/up.sh`; match `re.search(r"files=\(([\s\S]*?)\)", text)`; assert the tokens include `pod-inspector/*.py` and `pod-inspector/index.html`, and no token starts with `pod-inspector/deploy/`.
  - `def test_no_old_moved_paths_in_current_references() -> None`: read `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, `.github/workflows/gco-dev-sweep.yaml`, the four moved shell scripts, the four moved manifests, `terraform/iam.tf`, `README.md`, `docs/settings.md`, `pod-inspector/README.md`, `aws-assist-ui/README.md`, `pod-inspector/audit.py`, `tests/test_pod_inspector_deploy.py`, `tests/test_aws_assist_ui_deploy.py`, and `tests/test_pod_inspector_aws.py`; assert no dynamically built old moved path appears.
  - `def test_cost_audit_paths_updated() -> None`: read `pod-inspector/audit.py`, `pod-inspector/README.md`, `aws-assist-ui/README.md`, and `tests/test_pod_inspector_aws.py`; assert `tools/aws-cost-audit.ps1` appears and the dynamically built `scripts/aws-cost-audit.ps1` does not.

**Definition of done:**
- [ ] `tests/test_repo_layout_piece1.py`, test `test_move_table_is_applied`: proves spec behaviours 9 and 10 with old paths absent and new paths present.
- [ ] `tests/test_repo_layout_piece1.py`, test `test_scripts_use_new_root_relative_manifest_paths`: proves spec behaviours 12 and the root-relative/script part of 3.
- [ ] `tests/test_repo_layout_piece1.py`, test `test_pod_inspector_configmap_excludes_deploy_directory`: proves spec behaviour 13.
- [ ] `tests/test_repo_layout_piece1.py`, test `test_no_old_moved_paths_in_current_references`: proves spec behaviours 11 and 14 in the named current-reference files.
- [ ] `tests/test_repo_layout_piece1.py`, test `test_cost_audit_paths_updated`: proves spec behaviour 15.
- [ ] `tests/test_repo_paths.py`, test `test_repo_paths_exist`: the guard passes against the real repository after the moves.
- [ ] `tests/test_pod_inspector_deploy.py`, `tests/test_aws_assist_ui_deploy.py`, and `tests/test_pod_inspector_aws.py`: path-only updates only; all assertions and workflow step names are unchanged, and all tests pass offline.
- [ ] History check: no changes under `docs/` except `docs/settings.md` and `docs/repo-layout.md`, and no changes under `sdlc/` except `sdlc/features/034-repo-layout-piece-1-guard-and/`.

**Verify:**
```bash
python -m pytest \
  tests/test_repo_paths.py \
  tests/test_repo_layout_piece1.py \
  tests/test_pod_inspector_deploy.py \
  tests/test_aws_assist_ui_deploy.py \
  tests/test_pod_inspector_aws.py \
  tests/test_settings_doc.py \
  tests/test_readme_personal_instances.py \
  tests/test_deploy_workflow.py \
  tests/test_aws_load_balancer_controller.py \
  tests/test_cluster_autoscaler.py \
  tests/test_eks_cleanup.py \
  tests/test_eks_plan_apply.py \
  -v
test -z "$(git diff --name-only sdlc/034-repo-layout-piece-1-guard-and/approved -- docs sdlc | grep -v -E '^(docs/settings\.md|docs/repo-layout\.md|sdlc/features/034-repo-layout-piece-1-guard-and/)' || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- A missed old reference survives Phase 2. The path guard fails for missing paths, and `test_no_old_moved_paths_in_current_references` fails for the named current-reference files.
- A test literal accidentally names an old moved path. Phase 2’s new test builds old paths dynamically; Phase 1’s guard tests build temporary paths with helpers, so the guard does not scan its own examples as real references.
- A workflow step `name:` is changed while editing `run:`. The workflow-parsing tests in Phase 2 Verify (`test_deploy_workflow.py`, `test_aws_load_balancer_controller.py`, `test_cluster_autoscaler.py`, `test_eks_cleanup.py`, `test_eks_plan_apply.py`) catch changes to step names and order.
- A moved script starts depending on its own directory or breaks root-relative paths. `test_scripts_use_new_root_relative_manifest_paths` fails on `cd` or `$(dirname "$0")` and on missing new manifest paths.
- `pod-inspector/deploy/up.sh` accidentally ships `deploy/` files in its ConfigMap. `test_pod_inspector_configmap_excludes_deploy_directory` fails.
- A history file under `docs/` or `sdlc/` is edited. The Phase 2 history check fails.
- The approved tag is unavailable in the verification checkout, so the history check cannot run. Open questions records the assumption that the tag exists.

## Open questions
- The return types of `find_missing_paths(repo_root)` and `missing_paths_message(missing)` are not shown in the approved documents. Assumption: the existing `tests/test_repo_paths.py` from the stopped feature 033 is retained as-is, and Phase 1 tests assert only truthiness and message substrings, never the helper return structure.
- `tests/test_repo_layout_moves.py` appears in the repository file list but is not described by the approved documents. Assumption: if present, it is a path-only move test from the stopped attempt and Phase 2 updates only its old moved path strings; if it asserts other behaviour, the Phase 2 Verify command and final full suite will surface it.
- The history check assumes the approved tag `sdlc/034-repo-layout-piece-1-guard-and/approved` exists in the verification checkout. If it does not, the check cannot distinguish pre-existing history files from edits.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/034-repo-layout-piece-1-guard-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/034-repo-layout-piece-1-guard-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

