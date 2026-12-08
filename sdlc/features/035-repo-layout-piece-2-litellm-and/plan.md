<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-2@2a584db -->
## Approach
Use `git mv` for all 13 moved files, then in the same phase update every path reference (workflows, moved scripts, manifest headers, README, `docs/settings.md`, `.gitleaksignore` comment text, and affected tests) and add `tests/test_repo_layout_piece2.py` for new/old paths and script inputs. A small second phase extends that test to prove commit history, unchanged earlier layout tests, unchanged out-of-scope directories, unchanged workflow step names, and unchanged `.gitleaksignore` fingerprints against the approved tag.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The LiteLLM manifests `litellm.yaml`, `litellm-db.yaml`, and `litellm-ui.yaml`, plus `up.sh` and `down.sh`, are at `litellm/deploy/` with the same file names; the old `kubernetes/litellm*.yaml` and `scripts/litellm-*.sh` paths are gone. | 1, 4, 5, 6, 7, 8, 14, 23 | Phase 1; history check in Phase 2 |
| The gco dev manifest and `up.sh`, `down.sh`, `namespace.sh`, `db.sh`, `smoke.sh`, and `sweep.sh` are at `gco-dev/deploy/`; the old `kubernetes/gco-dev.yaml` and `scripts/gco-dev-*.sh` paths are gone. | 2, 4, 5, 6, 7, 9, 10, 14, 23 | Phase 1; history check in Phase 2 |
| `platform/storage-class.yaml` exists and the old `kubernetes/storage-class.yaml` path is gone. | 3, 4, 5, 14, 23 | Phase 1; history check in Phase 2 |
| References to the moved paths are updated in `deploy.yaml`, `gco-dev.yaml`, `gco-dev-sweep.yaml`, the moved scripts, manifest header comments, `README.md`, `docs/settings.md`, `.gitleaksignore` comment text, and the affected tests; `tests/test_repo_paths.py` passes. | 11, 12, 13, 14, 15, 16, 17, 18, 19, 20 | Phase 1 |
| A new `tests/test_repo_layout_piece2.py` pins the moves, earlier layout tests stay unchanged, each moved file's history follows it to the new path, and the moved scripts still run from the repository root with root-relative paths and no `cd` or `$(dirname "$0")`; affected tests change only for paths, no assertion is weakened, and old paths are built from fragments where a test names them. | 5, 6, 7, 8, 9, 10, 19, 21, 22, 24, 25 | Phase 1 for moves/scripts/fragments; Phase 2 for history/unchanged checks |
| The existing tests still pass. | 20, 22, 26 | Phase 1 and Phase 2; final full-suite verification |

## Phase 1: Move files and update every path reference
<!-- phase: 1 -->
<!-- targets: .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, .gitleaksignore, README.md, docs/settings.md, kubernetes/litellm.yaml, kubernetes/litellm-db.yaml, kubernetes/litellm-ui.yaml, kubernetes/storage-class.yaml, kubernetes/gco-dev.yaml, scripts/litellm-up.sh, scripts/litellm-down.sh, scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, scripts/gco-dev-namespace.sh, scripts/gco-dev-db.sh, scripts/gco-dev-smoke.sh, scripts/gco-dev-sweep.sh, litellm/deploy/litellm.yaml, litellm/deploy/litellm-db.yaml, litellm/deploy/litellm-ui.yaml, litellm/deploy/up.sh, litellm/deploy/down.sh, platform/storage-class.yaml, gco-dev/deploy/gco-dev.yaml, gco-dev/deploy/up.sh, gco-dev/deploy/down.sh, gco-dev/deploy/namespace.sh, gco-dev/deploy/db.sh, gco-dev/deploy/smoke.sh, gco-dev/deploy/sweep.sh, tests/test_litellm_db.py, tests/test_litellm_gateway.py, tests/test_litellm_ui.py, tests/test_litellm_storage.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_gco_dev_checkpoint_db.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_llm.py, tests/test_readme_personal_instances.py, tests/test_settings_doc.py, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py, tests/test_repo_layout_piece2.py -->
<!-- frozen: tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_moves.py, tests/test_aws_load_balancer_controller.py, terraform/**, video-streaming/**, s3-storage/**, db-fixture/**, e2e/** -->

**Goal:** All 13 moved files exist only at their new paths, every path reference points at the new paths, and the repo-path guard and affected tests pass.

**Changes:**
- Use `git mv` exactly for these pairs, preserving executable bits on scripts:
  - `kubernetes/litellm.yaml` → `litellm/deploy/litellm.yaml`
  - `kubernetes/litellm-db.yaml` → `litellm/deploy/litellm-db.yaml`
  - `kubernetes/litellm-ui.yaml` → `litellm/deploy/litellm-ui.yaml`
  - `scripts/litellm-up.sh` → `litellm/deploy/up.sh`
  - `scripts/litellm-down.sh` → `litellm/deploy/down.sh`
  - `kubernetes/storage-class.yaml` → `platform/storage-class.yaml`
  - `kubernetes/gco-dev.yaml` → `gco-dev/deploy/gco-dev.yaml`
  - `scripts/gco-dev-up.sh` → `gco-dev/deploy/up.sh`
  - `scripts/gco-dev-down.sh` → `gco-dev/deploy/down.sh`
  - `scripts/gco-dev-namespace.sh` → `gco-dev/deploy/namespace.sh`
  - `scripts/gco-dev-db.sh` → `gco-dev/deploy/db.sh`
  - `scripts/gco-dev-smoke.sh` → `gco-dev/deploy/smoke.sh`
  - `scripts/gco-dev-sweep.sh` → `gco-dev/deploy/sweep.sh`
- Everywhere in this phase that names a moved path, apply exactly these substitutions: `scripts/litellm-up.sh`→`litellm/deploy/up.sh`; `scripts/litellm-down.sh`→`litellm/deploy/down.sh`; `kubernetes/litellm.yaml`→`litellm/deploy/litellm.yaml`; `kubernetes/litellm-db.yaml`→`litellm/deploy/litellm-db.yaml`; `kubernetes/litellm-ui.yaml`→`litellm/deploy/litellm-ui.yaml`; `kubernetes/storage-class.yaml`→`platform/storage-class.yaml`; `kubernetes/gco-dev.yaml`→`gco-dev/deploy/gco-dev.yaml`; `scripts/gco-dev-up.sh`→`gco-dev/deploy/up.sh`; `scripts/gco-dev-down.sh`→`gco-dev/deploy/down.sh`; `scripts/gco-dev-namespace.sh`→`gco-dev/deploy/namespace.sh`; `scripts/gco-dev-db.sh`→`gco-dev/deploy/db.sh`; `scripts/gco-dev-smoke.sh`→`gco-dev/deploy/smoke.sh`; `scripts/gco-dev-sweep.sh`→`gco-dev/deploy/sweep.sh`. Keep any leading `./` and surrounding quotes.
- `litellm/deploy/up.sh`: its manifest inputs must be exactly `litellm/deploy/litellm-ui.yaml`, `platform/storage-class.yaml`, `litellm/deploy/litellm-db.yaml`, and `litellm/deploy/litellm.yaml`.
- `litellm/deploy/down.sh`: replace every moved manifest or script token with its new path from the substitution list.
- `gco-dev/deploy/up.sh`: its manifest input must be exactly `gco-dev/deploy/gco-dev.yaml`.
- `gco-dev/deploy/down.sh` and `gco-dev/deploy/sweep.sh`: every database-drop call must be exactly `bash gco-dev/deploy/db.sh drop ...`; replace other old gco script or manifest tokens with new paths.
- `gco-dev/deploy/namespace.sh`, `gco-dev/deploy/db.sh`, `gco-dev/deploy/smoke.sh`: update header comments and any sibling script or manifest paths using the substitution list; do not change CLI arguments or environment-variable contracts.
- Manifest header comments only:
  - `litellm/deploy/litellm.yaml` names `litellm/deploy/up.sh`.
  - `litellm/deploy/litellm-db.yaml` names `litellm/deploy/up.sh` and `gco-dev/deploy/db.sh`.
  - `litellm/deploy/litellm-ui.yaml` names `litellm/deploy/up.sh`.
  - `platform/storage-class.yaml` names `litellm/deploy/up.sh` and keeps `scripts/sweep-ebs-volumes.sh`.
  - `gco-dev/deploy/gco-dev.yaml` names `gco-dev/deploy/up.sh`.
  - Do not change `metadata.name`, `metadata.namespace`, or any Kubernetes object body.
- Workflows: edit only `run:` path tokens; do not edit step `name:` values.
  - `.github/workflows/deploy.yaml`: replace all moved tokens from the substitution list.
  - `.github/workflows/gco-dev.yaml`: replace all moved tokens from the substitution list.
  - `.github/workflows/gco-dev-sweep.yaml`: its run line must contain exactly `bash ./gco-dev/deploy/sweep.sh`.
- `README.md`, `docs/settings.md`, `.gitleaksignore`: replace every moved-path token from the substitution list. In `.gitleaksignore`, only comment text changes; non-comment fingerprint lines stay byte-for-byte unchanged.
- Existing test files `tests/test_litellm_db.py`, `tests/test_litellm_gateway.py`, `tests/test_litellm_ui.py`, `tests/test_litellm_storage.py`, `tests/test_gco_dev_platform.py`, `tests/test_gco_dev_workflow.py`, `tests/test_gco_dev_checkpoint_db.py`, `tests/test_gco_dev_sweep.py`, `tests/test_gco_dev_llm.py`, `tests/test_readme_personal_instances.py`, `tests/test_settings_doc.py`, `tests/test_cluster_autoscaler.py`, and `tests/test_deploy_workflow.py`: change only path string literals and `ROOT / "dir" / "file"` joins to the new paths. Do not remove, skip, or xfail a test, and do not change assertion conditions except for path strings or path joins. Specifically update `DEPLOY_YAML` and `GCO_UP` in `tests/test_settings_doc.py`; update `DEPLOYMENT_SCRIPTS` in `tests/test_deploy_workflow.py`; update `kubernetes/gco-dev.yaml` to `gco-dev/deploy/gco-dev.yaml` in `tests/test_cluster_autoscaler.py`; update `kubernetes/litellm-db.yaml` to `litellm/deploy/litellm-db.yaml` in `tests/test_gco_dev_checkpoint_db.py`.
- Create `tests/test_repo_layout_piece2.py` with:
  - `ROOT = Path(__file__).resolve().parents[1]`.
  - `MOVES: list[tuple[tuple[str, ...], tuple[str, ...]]]` containing all 13 old/new component tuples; never write an old moved path as one literal string.
  - `def _read(*parts: str) -> str: return ROOT.joinpath(*parts).read_text(encoding="utf-8")`.
  - `def _old_text(parts: tuple[str, ...]) -> str: return "/".join(parts)`.
  - `def test_new_paths_exist_and_old_paths_are_gone() -> None`: for each `MOVES` pair, assert `ROOT.joinpath(*new).is_file()` and `not ROOT.joinpath(*old).exists()`.
  - `def test_moved_scripts_are_root_relative() -> None`: read every moved script; assert `"cd " not in text` and `'$(dirname "$0")' not in text`.
  - `def test_litellm_up_uses_new_manifest_inputs() -> None`: assert the exact four new input paths are in `litellm/deploy/up.sh`, and old fragments from `_old_text` are absent.
  - `def test_gco_dev_up_uses_new_manifest_input() -> None`: assert `gco-dev/deploy/gco-dev.yaml` is in `gco-dev/deploy/up.sh`, and the old fragment is absent.
  - `def test_gco_dev_down_and_sweep_use_new_db_script() -> None`: assert `bash gco-dev/deploy/db.sh drop` is in both scripts, and `_old_text(("scripts", "gco-dev-db.sh"))` is absent.
  - `def test_workflows_use_new_paths() -> None`: assert new litellm/gco paths are in the three workflow files and old fragments are absent; `gco-dev-sweep.yaml` contains exactly `bash ./gco-dev/deploy/sweep.sh`.
  - `def test_manifest_headers_use_new_paths() -> None`: assert each manifest header names the new paths required above and no old fragment is present.
  - `def test_readme_settings_and_gitleaks_use_new_paths() -> None`: assert `README.md`, `docs/settings.md`, and `.gitleaksignore` contain the required new paths and no old moved-path fragment is present.

**Definition of done:**
- [ ] `tests/test_repo_layout_piece2.py`, `test_new_paths_exist_and_old_paths_are_gone`: proves spec behaviours 1–4 and 21; for every move assert new `is_file()` and old path does not exist; no fixtures or teardown.
- [ ] `tests/test_repo_layout_piece2.py`, `test_moved_scripts_are_root_relative`: proves spec behaviour 6; read each moved script and assert neither `cd ` nor `$(dirname "$0")` occurs; no fixtures.
- [ ] `tests/test_repo_layout_piece2.py`, `test_litellm_up_uses_new_manifest_inputs`: proves spec behaviour 8; assert the four exact new input strings and absence of old fragments.
- [ ] `tests/test_repo_layout_piece2.py`, `test_gco_dev_up_uses_new_manifest_input`: proves spec behaviour 9; assert `gco-dev/deploy/gco-dev.yaml` and absence of the old fragment.
- [ ] `tests/test_repo_layout_piece2.py`, `test_gco_dev_down_and_sweep_use_new_db_script`: proves spec behaviour 10; assert `bash gco-dev/deploy/db.sh drop` in both scripts and absence of the old fragment.
- [ ] `tests/test_repo_layout_piece2.py`, `test_workflows_use_new_paths`: proves spec behaviours 11–13 for `run:` tokens; existing `tests/test_aws_load_balancer_controller.py` and `tests/test_cluster_autoscaler.py` prove step names and order are unchanged.
- [ ] `tests/test_repo_layout_piece2.py`, `test_manifest_headers_use_new_paths`: proves spec behaviour 14.
- [ ] `tests/test_repo_layout_piece2.py`, `test_readme_settings_and_gitleaks_use_new_paths`: proves spec behaviours 15–17 for new paths and comment text; fingerprint-line equality is checked in Phase 2.
- [ ] `tests/test_litellm_db.py`, `tests/test_litellm_gateway.py`, `tests/test_litellm_ui.py`, `tests/test_litellm_storage.py`, `tests/test_gco_dev_platform.py`, `tests/test_gco_dev_workflow.py`, `tests/test_gco_dev_checkpoint_db.py`, `tests/test_gco_dev_sweep.py`, `tests/test_gco_dev_llm.py`: pass with updated paths; existing fake-kubectl and `tmp_path` fixtures exercise scripts from the repository root and assert Kubernetes object names/namespaces unchanged; proves spec behaviours 7, 18, and 23.
- [ ] `tests/test_readme_personal_instances.py`, `tests/test_settings_doc.py`, `tests/test_cluster_autoscaler.py`, `tests/test_deploy_workflow.py`, `tests/test_aws_load_balancer_controller.py`: pass with updated path references; proves spec behaviours 11–13, 15–16, and 18.
- [ ] `tests/test_repo_paths.py`, `test_repo_paths_exist`: passes offline and `find_missing_paths(ROOT)` reports no missing paths; proves spec behaviour 20.
- [ ] `tests/test_repo_layout_piece1.py` and `tests/test_repo_layout_moves.py`: pass unchanged; proves spec behaviour 22.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py tests/test_repo_layout_piece1.py tests/test_repo_layout_moves.py tests/test_repo_layout_piece2.py tests/test_litellm_db.py tests/test_litellm_gateway.py tests/test_litellm_ui.py tests/test_litellm_storage.py tests/test_gco_dev_platform.py tests/test_gco_dev_workflow.py tests/test_gco_dev_checkpoint_db.py tests/test_gco_dev_sweep.py tests/test_gco_dev_llm.py tests/test_readme_personal_instances.py tests/test_settings_doc.py tests/test_cluster_autoscaler.py tests/test_deploy_workflow.py tests/test_aws_load_balancer_controller.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Pin move history and unchanged invariants
<!-- phase: 2 -->
<!-- targets: tests/test_repo_layout_piece2.py -->
<!-- frozen: .github/workflows/**, .gitleaksignore, README.md, docs/settings.md, kubernetes/**, litellm/**, gco-dev/**, platform/**, scripts/**, tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_moves.py, tests/test_litellm_*.py, tests/test_gco_dev_*.py, tests/test_readme_personal_instances.py, tests/test_settings_doc.py, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py, tests/test_aws_load_balancer_controller.py, terraform/**, video-streaming/**, s3-storage/**, db-fixture/**, e2e/** -->

**Goal:** The new layout test proves each move’s history, unchanged earlier layout tests, unchanged out-of-scope directories, unchanged workflow step names, and unchanged `.gitleaksignore` fingerprints.

**Changes:**
- Extend `tests/test_repo_layout_piece2.py` only:
  - Add `APPROVED_TAG = "sdlc/035-repo-layout-piece-2-litellm-and/approved"`.
  - Add `def _git(*args: str) -> subprocess.CompletedProcess[str]: return subprocess.run(("git", *args), cwd=ROOT, text=True, capture_output=True, check=False)`.
  - Add `def _approved_text(path: str) -> str`: run `_git("show", f"{APPROVED_TAG}:{path}")`, assert return code `0`, return `stdout`.
  - Add `def _non_comment_lines(text: str) -> list[str]: return [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]`.
  - Add `def test_moved_files_history_follows() -> None`: for every `MOVES` pair, run `_git("log", "--follow", "--format=%H", "--", new_path)`, assert return code `0` and non-empty `stdout.strip()`; also assert `_git("ls-files", "--error-unmatch", new_path).returncode == 0`.
  - Add `def test_earlier_layout_tests_unchanged() -> None`: for `tests/test_repo_layout_piece1.py` and `tests/test_repo_layout_moves.py`, assert `_git("diff", "--quiet", APPROVED_TAG, "--", path).returncode == 0`.
  - Add `def test_out_of_scope_directories_unchanged() -> None`: assert `_git("diff", "--name-only", APPROVED_TAG, "--", "terraform", "video-streaming", "s3-storage", "db-fixture", "e2e").stdout.strip() == ""`.
  - Add `def test_gitleaks_fingerprint_lines_unchanged() -> None`: assert `_non_comment_lines(_read(".gitleaksignore")) == _non_comment_lines(_approved_text(".gitleaksignore"))`.
  - Add `def test_workflow_step_names_unchanged() -> None`: for `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, and `.github/workflows/gco-dev-sweep.yaml`, compare the list of stripped lines whose `lstrip()` starts with `"- name:"` between the current file and `_approved_text(path)`; assert the lists are equal.

**Definition of done:**
- [ ] `tests/test_repo_layout_piece2.py`, `test_moved_files_history_follows`: proves spec behaviour 5; every new path has a non-empty `git log --follow --format=%H` result and is tracked by `git ls-files --error-unmatch`; no fixtures.
- [ ] `tests/test_repo_layout_piece2.py`, `test_earlier_layout_tests_unchanged`: proves spec behaviour 22 against the approved tag; `git diff --quiet` returns `0` for both earlier layout test files.
- [ ] `tests/test_repo_layout_piece2.py`, `test_out_of_scope_directories_unchanged`: proves spec behaviours 24–25; `git diff --name-only` against the approved tag is empty for `terraform`, `video-streaming`, `s3-storage`, `db-fixture`, and `e2e`.
- [ ] `tests/test_repo_layout_piece2.py`, `test_gitleaks_fingerprint_lines_unchanged`: proves the fingerprint-line part of spec behaviour 17; non-comment lines equal the approved tag.
- [ ] `tests/test_repo_layout_piece2.py`, `test_workflow_step_names_unchanged`: proves spec behaviours 11–13 for step names; indented `- name:` lines equal the approved tag for all three workflows.
- [ ] `tests/test_repo_paths.py`, `tests/test_repo_layout_piece1.py`, and `tests/test_repo_layout_moves.py`: still pass unchanged; proves spec behaviours 20 and 22.

**Verify:**
```bash
python -m pytest tests/test_repo_layout_piece2.py tests/test_repo_paths.py tests/test_repo_layout_piece1.py tests/test_repo_layout_moves.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- A missed old moved-path literal in a workflow, script, manifest header, README, settings doc, gitleaks comment, or test makes `tests/test_repo_paths.py` or the Phase 1 layout test fail; Phase 1 checks catch it.
- A cross-component header such as `litellm/deploy/litellm-db.yaml` still naming `scripts/gco-dev-db.sh` is caught by Phase 1’s manifest-header test and `tests/test_litellm_db.py`.
- A file copied instead of moved, or `git mv` not used, makes Phase 2’s `test_moved_files_history_follows` fail.
- A workflow `name:` accidentally changed is caught by existing workflow tests in Phase 1 and by Phase 2’s `test_workflow_step_names_unchanged`.
- A moved script gaining `cd` or `$(dirname "$0")`, or resolving a wrong relative input, is caught by Phase 1’s script test and existing fake-kubectl tests.
- A `.gitleaksignore` fingerprint line changed is caught by Phase 2’s `test_gitleaks_fingerprint_lines_unchanged`.
- An accidental Terraform or app-directory edit is caught by Phase 2’s `test_out_of_scope_directories_unchanged`.
- An unrelated full-suite failure outside the affected tests would be caught by final whole-suite verification, not by the phase blocks.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/035-repo-layout-piece-2-litellm-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/035-repo-layout-piece-2-litellm-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

