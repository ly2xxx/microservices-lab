<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@3220e25 -->
## Approach
Add the path guard first, then in one move phase apply all nine `git mv` moves and every path-only reference update in workflows, scripts, manifests, tests, Terraform comments, READMEs, `docs/settings.md`, module READMEs, and `pod-inspector/audit.py`, with a new invariant test for old paths absent/new paths present and scripts still root-relative.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `tests/test_repo_paths.py` scans the approved workflows, root and module READMEs, `docs/settings.md`, `tests/*.py`, `terraform/*.tf`, and the listed component directories; it finds component/`kubernetes`/`scripts` file paths and test `"dir" / "file"` joins, asserts each exists, and reports every missing path with the file that names it in one failure. | 1–8 | Phase 1 |
| The move table is fully applied with history preserved, and the plan records both old and new paths for each move. | 9–10 | Phase 2 |
| Every current reference to a moved path is updated in the workflows, scripts, manifest header comments, affected tests, `terraform/iam.tf` comments, `README.md`, `docs/settings.md`, both module READMEs, and `pod-inspector/audit.py`; workflow step `name:` values are unchanged, scripts still run from the repository root with root-relative paths, and history documents under `docs/` and `sdlc/` are left as written. | 11–15, 17 | Phase 2 |
| The path guard passes; test changes are limited to path updates with no weakened assertions, and the moved scripts’ tests pass when run offline. | 1, 16 | Phase 1, Phase 2 |
| The existing tests still pass. | 18 | Phase 2 (final verification) |

## Phase 1: Add the repository path guard
<!-- phase: 1 -->
<!-- targets: tests/test_repo_paths.py -->
<!-- frozen: docs/repo-layout.md, sdlc/** -->

**Goal:** `python -m pytest tests/test_repo_paths.py -v` passes on the pre-move repository and fails with one message listing every missing scanned path and the scanned file that names it.

**Changes:**
- `tests/test_repo_paths.py`: add the guard from the stopped feature 033. Use the existing helper names and parameters; if the stopped file must be recreated, use these public signatures:
  - `def find_missing_paths(repo_root: Path) -> dict[str, list[str]]`
  - `def missing_paths_message(missing: dict[str, list[str]]) -> str`
- `find_missing_paths` scans exactly:
  - `.github/workflows/*.y*ml`
  - `README.md`
  - `docs/settings.md`
  - every `*/README.md` one level down
  - `tests/*.py`
  - `terraform/*.tf`
  - every `*.sh`, `*.yaml`, `*.py`, `*.ps1` under `kubernetes/`, `scripts/`, `pod-inspector/`, `aws-assist-ui/`, `litellm/`, `gco-dev/`, `flixtube/`, `platform/`, and `tools/`
- Skip absent or empty directories. De-duplicate scanned files by resolved path and preserve deterministic sorted order.
- Add `PREFIXES = ("kubernetes", "scripts", "pod-inspector", "aws-assist-ui", "litellm", "gco-dev", "flixtube", "platform", "tools")` and `SUFFIXES = (".sh", ".yaml", ".yml", ".ps1", ".py", ".html")`.
- Detect ordinary path references with a regex equivalent to:
  ```python
  PATH_RE = re.compile(
      r'(?<![\w.-])(?:\./)?((?:'
      + "|".join(map(re.escape, PREFIXES))
      + r')/[A-Za-z0-9_.\-/]+\.(?:sh|yaml|yml|ps1|py|html))'
  )
  ```
  The optional `./` lets workflow lines such as `bash ./scripts/foo.sh` be checked as `scripts/foo.sh`.
- Detect test `"dir" / "file"` joins with a regex equivalent to `"<prefix>"` followed by one or more `/\s*"<segment>"` pieces, then join `prefix` and all quoted segments with `/`. Check the resulting path when it ends in one of `SUFFIXES`.
- Record `missing[path].add(source_relative_path)` for each missing path and scanned source file. Return `{path: sorted(sources) for path, sources in sorted(missing.items())}`.
- `missing_paths_message(missing)` returns `""` when `missing` is empty, otherwise one string with a heading and one line per missing path naming every source file that names it.
- Add tests:
  - `test_current_repository_has_no_missing_paths`: `assert missing_paths_message(find_missing_paths(REPO_ROOT)) == ""`.
  - `test_missing_path_is_reported_with_the_file_that_names_it`: write a `tmp_path/README.md` containing a constructed missing path under `kubernetes/`; assert the message contains that path and `README.md`.
  - `test_single_failure_lists_every_missing_path_and_file`: write two `tmp_path` files that name three missing paths; assert one message contains all missing paths and both source files.
  - `test_no_matching_references_passes`: write a `tmp_path/README.md` with no matching path; assert the message is `""`.
  - `test_absent_component_directories_are_ignored`: use a `tmp_path` with no component directories; assert the message is `""`.
  - `test_scans_all_approved_locations`: create representative missing-path references in `.github/workflows/deploy.yaml`, `README.md`, `docs/settings.md`, `pod-inspector/README.md`, `tests/test_sample.py`, `terraform/iam.tf`, and `litellm/script.sh`; assert every missing path and source file appears in the message.
  - `test_quoted_dir_file_join_is_checked`: write a `tmp_path/tests/test_sample.py` whose text is built from fragments like `ROOT / "<prefix>" / "<file>"`; assert the joined missing path is reported.
  - `test_every_prefix_and_suffix_is_checked`: parameterize over `PREFIXES` and `SUFFIXES`; for each pair write a constructed `tmp_path/README.md` reference and assert it is reported.
- Every test that creates fixture text containing a would-be missing path must construct that path from fragments, so `tests/test_repo_paths.py` does not scan its own literal fixture paths and require them in the real repository.

**Definition of done:**
- [ ] `tests/test_repo_paths.py`, test `test_current_repository_has_no_missing_paths`: proves spec behaviours 1, 6, 7, and 8 on the current repository; no teardown.
- [ ] `tests/test_repo_paths.py`, test `test_missing_path_is_reported_with_the_file_that_names_it`: proves spec behaviour 2; `tmp_path` fixture only.
- [ ] `tests/test_repo_paths.py`, test `test_single_failure_lists_every_missing_path_and_file`: proves spec behaviour 3; `tmp_path` fixture only.
- [ ] `tests/test_repo_paths.py`, tests `test_no_matching_references_passes` and `test_absent_component_directories_are_ignored`: prove spec behaviours 4 and 5; `tmp_path` fixtures only.
- [ ] `tests/test_repo_paths.py`, test `test_scans_all_approved_locations`: proves spec behaviour 6; `tmp_path` fixture only.
- [ ] `tests/test_repo_paths.py`, tests `test_quoted_dir_file_join_is_checked` and `test_every_prefix_and_suffix_is_checked`: prove spec behaviours 7 and 8; `tmp_path` fixtures only.
- [ ] `python -m pytest tests/test_repo_paths.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Move deploy assets, update references, and lock the layout
<!-- phase: 2 -->
<!-- targets: kubernetes/pod-inspector.yaml, pod-inspector/deploy/pod-inspector.yaml, kubernetes/pod-inspector-public.yaml, pod-inspector/deploy/public.yaml, scripts/pod-inspector-up.sh, pod-inspector/deploy/up.sh, scripts/pod-inspector-down.sh, pod-inspector/deploy/down.sh, kubernetes/aws-assist-ui.yaml, aws-assist-ui/deploy/aws-assist-ui.yaml, kubernetes/aws-assist-ui-public.yaml, aws-assist-ui/deploy/public.yaml, scripts/aws-assist-ui-up.sh, aws-assist-ui/deploy/up.sh, scripts/aws-assist-ui-down.sh, aws-assist-ui/deploy/down.sh, scripts/aws-cost-audit.ps1, tools/aws-cost-audit.ps1, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, README.md, docs/settings.md, pod-inspector/README.md, aws-assist-ui/README.md, terraform/iam.tf, pod-inspector/audit.py, tests/test_pod_inspector_deploy.py, tests/test_aws_assist_ui_deploy.py, tests/test_pod_inspector_aws.py, tests/test_deploy_workflow.py, tests/test_settings_doc.py, tests/test_repo_layout_moves.py -->
<!-- frozen: tests/test_repo_paths.py, docs/repo-layout.md, sdlc/** -->

**Goal:** After this phase the nine moved files exist only at their new paths, all listed references name the new paths, the moved scripts still run from the repository root, and the guard plus moved-deploy tests pass.

**Changes:**
- Create the destination directories and move each file with `git mv`:
  ```bash
  mkdir -p pod-inspector/deploy aws-assist-ui/deploy tools
  git mv kubernetes/pod-inspector.yaml pod-inspector/deploy/pod-inspector.yaml
  git mv kubernetes/pod-inspector-public.yaml pod-inspector/deploy/public.yaml
  git mv scripts/pod-inspector-up.sh pod-inspector/deploy/up.sh
  git mv scripts/pod-inspector-down.sh pod-inspector/deploy/down.sh
  git mv kubernetes/aws-assist-ui.yaml aws-assist-ui/deploy/aws-assist-ui.yaml
  git mv kubernetes/aws-assist-ui-public.yaml aws-assist-ui/deploy/public.yaml
  git mv scripts/aws-assist-ui-up.sh aws-assist-ui/deploy/up.sh
  git mv scripts/aws-assist-ui-down.sh aws-assist-ui/deploy/down.sh
  git mv scripts/aws-cost-audit.ps1 tools/aws-cost-audit.ps1
  ```
- `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, `.github/workflows/gco-dev-sweep.yaml`: replace only run-line path tokens for moved scripts. Use `bash pod-inspector/deploy/up.sh`, `bash pod-inspector/deploy/down.sh`, `bash aws-assist-ui/deploy/up.sh`, and `bash aws-assist-ui/deploy/down.sh` where the old `scripts/pod-inspector-up.sh`, `scripts/pod-inspector-down.sh`, `scripts/aws-assist-ui-up.sh`, and `scripts/aws-assist-ui-down.sh` paths appeared. Do not change any step `name:` value or surrounding environment.
- `pod-inspector/deploy/up.sh`: replace `kubernetes/pod-inspector-public.yaml` with `pod-inspector/deploy/public.yaml` and `kubernetes/pod-inspector.yaml` with `pod-inspector/deploy/pod-inspector.yaml`. Leave the ConfigMap file list exactly as `pod-inspector/*.py` plus `pod-inspector/index.html`; do not add any `pod-inspector/deploy/` entry.
- `pod-inspector/deploy/down.sh`: no manifest path change; update only a header comment if it names an old moved script path.
- `aws-assist-ui/deploy/up.sh`: replace `kubernetes/aws-assist-ui-public.yaml` with `aws-assist-ui/deploy/public.yaml` and `kubernetes/aws-assist-ui.yaml` with `aws-assist-ui/deploy/aws-assist-ui.yaml`. Leave its ConfigMap file list entries unchanged.
- `aws-assist-ui/deploy/down.sh`: no path change; update only a header comment if it names an old moved script path.
- `tools/aws-cost-audit.ps1`: move only; do not change behaviour or arguments.
- Moved manifests `pod-inspector/deploy/pod-inspector.yaml`, `pod-inspector/deploy/public.yaml`, `aws-assist-ui/deploy/aws-assist-ui.yaml`, `aws-assist-ui/deploy/public.yaml`: update header comments that name old script paths:
  - `scripts/pod-inspector-up.sh` → `pod-inspector/deploy/up.sh`
  - `scripts/pod-inspector-down.sh` → `pod-inspector/deploy/down.sh`
  - `scripts/aws-assist-ui-up.sh` → `aws-assist-ui/deploy/up.sh`
  - `scripts/aws-assist-ui-down.sh` → `aws-assist-ui/deploy/down.sh`
- `README.md`: replace every moved old path with its new path, including `scripts/aws-cost-audit.ps1` → `tools/aws-cost-audit.ps1`, `scripts/pod-inspector-*.sh` → `pod-inspector/deploy/*`, `kubernetes/pod-inspector*.yaml` → `pod-inspector/deploy/*`, `scripts/aws-assist-ui-*.sh` → `aws-assist-ui/deploy/*`, and `kubernetes/aws-assist-ui*.yaml` → `aws-assist-ui/deploy/*`.
- `docs/settings.md`: replace moved path references with the new paths, preserving table rows, columns, and surrounding prose.
- `pod-inspector/README.md`: replace `scripts/pod-inspector-up.sh`/`down.sh`, `kubernetes/pod-inspector*.yaml`, and `scripts/aws-cost-audit.ps1` with the new paths.
- `aws-assist-ui/README.md`: replace `scripts/aws-assist-ui-up.sh`/`down.sh` and `kubernetes/aws-assist-ui*.yaml` with the new paths.
- `terraform/iam.tf`: update comments that name `scripts/aws-cost-audit.ps1` to `tools/aws-cost-audit.ps1`; update any comment that names another moved path.
- `pod-inspector/audit.py`: update the comment that names `scripts/aws-cost-audit.ps1` to `tools/aws-cost-audit.ps1`.
- `tests/test_pod_inspector_deploy.py`: update only path literals and temp-repository copy destinations. Replace `scripts/pod-inspector-up.sh` with `pod-inspector/deploy/up.sh`, `scripts/pod-inspector-down.sh` with `pod-inspector/deploy/down.sh`, `kubernetes/pod-inspector.yaml` with `pod-inspector/deploy/pod-inspector.yaml`, and `kubernetes/pod-inspector-public.yaml` with `pod-inspector/deploy/public.yaml`. Copy scripts/manifests into `tmp_path / "pod-inspector" / "deploy" / ...` so root-relative paths resolve. Do not weaken assertions.
- `tests/test_aws_assist_ui_deploy.py`: update only path literals and temp-repository copy destinations. Replace `scripts/aws-assist-ui-up.sh` with `aws-assist-ui/deploy/up.sh`, `scripts/aws-assist-ui-down.sh` with `aws-assist-ui/deploy/down.sh`, `kubernetes/aws-assist-ui.yaml` with `aws-assist-ui/deploy/aws-assist-ui.yaml`, and `kubernetes/aws-assist-ui-public.yaml` with `aws-assist-ui/deploy/public.yaml`. Also replace reads of `kubernetes/pod-inspector.yaml` and `kubernetes/pod-inspector-public.yaml` with `pod-inspector/deploy/pod-inspector.yaml` and `pod-inspector/deploy/public.yaml`. Keep workflow step-name assertions unchanged.
- `tests/test_pod_inspector_aws.py`: replace `scripts/aws-cost-audit.ps1` with `tools/aws-cost-audit.ps1`.
- `tests/test_deploy_workflow.py`: replace moved script path entries in `DEPLOYMENT_SCRIPTS` with the new paths; keep tuple order and every assertion unchanged.
- `tests/test_settings_doc.py`: if it asserts a moved path string from `docs/settings.md`, replace only that expected string; otherwise leave unchanged.
- `tests/test_repo_layout_moves.py`: add a new offline test file with:
  - `test_move_table_applied`: iterate all nine old/new pairs; build each old path from concatenated fragments to avoid the guard scanning its own fixture; assert `not (ROOT / old).exists()` and `(ROOT / new).is_file()`.
  - `test_moved_scripts_use_new_root_relative_paths`: read `pod-inspector/deploy/up.sh`, `pod-inspector/deploy/down.sh`, `aws-assist-ui/deploy/up.sh`, and `aws-assist-ui/deploy/down.sh`; assert the new manifest paths are present where applicable, old manifest fragments are absent, `"cd "` is absent, and `'$(dirname "$0")'` is absent; run `bash -n <path>` with `subprocess.run(..., capture_output=True, text=True)` and assert `returncode == 0`.
  - `test_pod_inspector_configmap_ships_only_app_files`: extract the `files=(...)` block from `pod-inspector/deploy/up.sh`; assert its entries are exactly `pod-inspector/*.py` and `pod-inspector/index.html`, and `"pod-inspector/deploy/"` is not in the block.
  - `test_workflows_invoke_moved_scripts_at_new_paths`: read `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, and `.github/workflows/gco-dev-sweep.yaml`; construct old script paths from fragments and assert none are present; assert `deploy.yaml` contains `pod-inspector/deploy/up.sh` and `aws-assist-ui/deploy/up.sh`. Existing workflow tests remain responsible for step names and ordering.
- Do not edit any file under `docs/` other than `docs/settings.md` (and `docs/repo-layout.md` only if the approved design itself needs a correction; it does not here) and do not edit anything under `sdlc/`.

**Definition of done:**
- [ ] `tests/test_repo_layout_moves.py`, test `test_move_table_applied`: proves spec behaviour 9; no fixtures beyond the repository root.
- [ ] `tests/test_repo_layout_moves.py`, test `test_moved_scripts_use_new_root_relative_paths`: proves spec behaviour 12; subprocesses are `bash -n` only and terminate in the test, no cleanup needed.
- [ ] `tests/test_repo_layout_moves.py`, test `test_pod_inspector_configmap_ships_only_app_files`: proves spec behaviour 13; no fixtures.
- [ ] `tests/test_repo_layout_moves.py`, test `test_workflows_invoke_moved_scripts_at_new_paths`: proves spec behaviour 11 for run-line paths; existing `tests/test_aws_assist_ui_deploy.py` and `tests/test_deploy_workflow.py` workflow assertions prove step names and ordering are unchanged.
- [ ] `tests/test_pod_inspector_deploy.py`, `tests/test_aws_assist_ui_deploy.py`, `tests/test_pod_inspector_aws.py`, and `tests/test_deploy_workflow.py` pass offline with only path updates; proves spec behaviour 16 and no weakened assertions.
- [ ] `tests/test_repo_paths.py` passes on the moved repository; proves spec behaviours 1, 14, and 15 because any remaining old moved path in a scanned file is reported as missing.
- [ ] The Verify block’s rename-count command reports exactly 9 renames; proves spec behaviour 10.
- [ ] The Verify block’s `docs`/`sdlc` diff check reports no changed history file other than allowed `docs/settings.md` and `docs/repo-layout.md`; proves spec behaviour 17.
- [ ] Final verification after this phase runs `python -m pytest -v` and `npm --prefix video-streaming ci && npm --prefix video-streaming test`; both pass, proving spec behaviour 18 and the existing tests still pass.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py tests/test_repo_layout_moves.py tests/test_pod_inspector_deploy.py tests/test_aws_assist_ui_deploy.py tests/test_pod_inspector_aws.py tests/test_deploy_workflow.py tests/test_settings_doc.py -v
test "$(git diff --find-renames --summary sdlc/034-repo-layout-piece-1-guard-and/approved -- kubernetes/pod-inspector.yaml kubernetes/pod-inspector-public.yaml scripts/pod-inspector-up.sh scripts/pod-inspector-down.sh kubernetes/aws-assist-ui.yaml kubernetes/aws-assist-ui-public.yaml scripts/aws-assist-ui-up.sh scripts/aws-assist-ui-down.sh scripts/aws-cost-audit.ps1 pod-inspector/deploy aws-assist-ui/deploy tools/aws-cost-audit.ps1 | grep -c '^ rename' || true)" -eq 9
test -z "$(git diff --name-only sdlc/034-repo-layout-piece-1-guard-and/approved -- docs sdlc | grep -v -E '^(docs/settings.md|docs/repo-layout.md)$' || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The guard may scan literal fixture paths in its own tests and fail the real repository. Phase 1’s constructed-fixture rule and `python -m pytest tests/test_repo_paths.py -v` catch this immediately.
- A missed moved path in a workflow, moved script, manifest comment, test, Terraform comment, README, `docs/settings.md`, module README, or `pod-inspector/audit.py` will be reported by `tests/test_repo_paths.py`; Phase 2’s guard run catches it.
- Using copy/delete instead of `git mv` loses rename detection. Phase 2’s rename-count command catches it.
- Renaming a workflow step by accident is caught by existing `tests/test_aws_assist_ui_deploy.py` and `tests/test_deploy_workflow.py` workflow assertions.
- A moved script that starts with `cd` or `$(dirname "$0")`, or keeps an old manifest path, is caught by `tests/test_repo_layout_moves.py`.
- `pod-inspector/deploy/up.sh` accidentally shipping `pod-inspector/deploy/` files in its ConfigMap is caught by `tests/test_repo_layout_moves.py`.
- Updating a deploy test’s real path but not its temp-repository copy destination leaves a failing moved-deploy test; Phase 2’s selected pytest run catches it.
- Editing an epic history document under `docs/` or `sdlc/` is caught by the Phase 2 `docs`/`sdlc` diff check.

## Open questions
None in scope. The only code fact not shown is the stopped feature 033 helper return type; the plan restores that file as approved and tests it through `missing_paths_message`. If the file must be recreated, the fallback is `find_missing_paths(repo_root: Path) -> dict[str, list[str]]` and `missing_paths_message(missing: dict[str, list[str]]) -> str`; this is a test-helper fallback, not a new production API.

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

