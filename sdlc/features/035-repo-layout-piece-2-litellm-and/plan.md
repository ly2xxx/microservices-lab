<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-2@8d3be9c -->
## Approach
Move all 13 piece-2 files with `git mv` and update every path literal that names them in the same phase, so the repo-path guard, workflows, scripts, manifests, README, settings doc, `.gitleaksignore` comment, and affected tests stay green; then extend a new `tests/test_repo_layout_piece2.py` to pin the moves, script paths, headers, workflow tokens, docs, and test-path fragment rule, with no behaviour or name changes.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The LiteLLM manifests `litellm.yaml`, `litellm-db.yaml`, and `litellm-ui.yaml`, plus `up.sh` and `down.sh`, are at `litellm/deploy/` with the same file names; the old `kubernetes/litellm*.yaml` and `scripts/litellm-*.sh` paths are gone. | 1, 4, 8, 14, 18, 23 | 1 |
| The gco dev manifest and `up.sh`, `down.sh`, `namespace.sh`, `db.sh`, `smoke.sh`, and `sweep.sh` are at `gco-dev/deploy/`; the old `kubernetes/gco-dev.yaml` and `scripts/gco-dev-*.sh` paths are gone. | 2, 4, 9, 10, 14, 18, 23 | 1 |
| `platform/storage-class.yaml` exists and the old `kubernetes/storage-class.yaml` path is gone. | 3, 4, 14 | 1 |
| References to the moved paths are updated in `deploy.yaml`, `gco-dev.yaml`, `gco-dev-sweep.yaml`, the moved scripts, manifest header comments, `README.md`, `docs/settings.md`, `.gitleaksignore` comment text, and the affected tests; `tests/test_repo_paths.py` passes. | 11, 12, 13, 14, 15, 16, 17, 18, 20 | 1 |
| A new `tests/test_repo_layout_piece2.py` pins the moves, earlier layout tests stay unchanged, each moved file's history follows it to the new path, and the moved scripts still run from the repository root with root-relative paths and no `cd` or `$(dirname "$0")`; affected tests change only for paths, no assertion is weakened, and old paths are built from fragments where a test names them. | 5, 6, 7, 8, 9, 10, 14, 19, 21, 22 | 1, 2 |
| The existing tests still pass. | 20, 21, 22, 23, 24, 25, 26 | 1, 2 |

## Phase 1: Move piece-2 files and update all references
<!-- phase: 1 -->
<!-- targets: kubernetes/litellm.yaml, kubernetes/litellm-db.yaml, kubernetes/litellm-ui.yaml, scripts/litellm-up.sh, scripts/litellm-down.sh, kubernetes/storage-class.yaml, kubernetes/gco-dev.yaml, scripts/gco-dev-up.sh, scripts/gco-dev-down.sh, scripts/gco-dev-namespace.sh, scripts/gco-dev-db.sh, scripts/gco-dev-smoke.sh, scripts/gco-dev-sweep.sh, litellm/deploy/litellm.yaml, litellm/deploy/litellm-db.yaml, litellm/deploy/litellm-ui.yaml, litellm/deploy/up.sh, litellm/deploy/down.sh, platform/storage-class.yaml, gco-dev/deploy/gco-dev.yaml, gco-dev/deploy/up.sh, gco-dev/deploy/down.sh, gco-dev/deploy/namespace.sh, gco-dev/deploy/db.sh, gco-dev/deploy/smoke.sh, gco-dev/deploy/sweep.sh, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, README.md, docs/settings.md, .gitleaksignore, tests/test_litellm_db.py, tests/test_litellm_gateway.py, tests/test_litellm_ui.py, tests/test_litellm_storage.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_gco_dev_checkpoint_db.py, tests/test_gco_dev_sweep.py, tests/test_gco_dev_llm.py, tests/test_readme_personal_instances.py, tests/test_settings_doc.py, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py, tests/test_repo_layout_piece2.py -->
<!-- frozen: tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_moves.py, docs/repo-layout.md, terraform/**, video-streaming/**, s3-storage/**, db-fixture/**, e2e/**, sdlc/** -->

**Goal:** Every piece-2 file lives at its new path, every scanned old-path literal is updated, and the guard plus affected tests pass.

**Changes:**
- Move with `git mv` so history follows: `kubernetes/litellm.yaml` -> `litellm/deploy/litellm.yaml`; `kubernetes/litellm-db.yaml` -> `litellm/deploy/litellm-db.yaml`; `kubernetes/litellm-ui.yaml` -> `litellm/deploy/litellm-ui.yaml`; `scripts/litellm-up.sh` -> `litellm/deploy/up.sh`; `scripts/litellm-down.sh` -> `litellm/deploy/down.sh`; `kubernetes/storage-class.yaml` -> `platform/storage-class.yaml`; `kubernetes/gco-dev.yaml` -> `gco-dev/deploy/gco-dev.yaml`; `scripts/gco-dev-up.sh` -> `gco-dev/deploy/up.sh`; `scripts/gco-dev-down.sh` -> `gco-dev/deploy/down.sh`; `scripts/gco-dev-namespace.sh` -> `gco-dev/deploy/namespace.sh`; `scripts/gco-dev-db.sh` -> `gco-dev/deploy/db.sh`; `scripts/gco-dev-smoke.sh` -> `gco-dev/deploy/smoke.sh`; `scripts/gco-dev-sweep.sh` -> `gco-dev/deploy/sweep.sh`.
- In every moved script and moved manifest, replace each old moved-path literal with the corresponding new path: `scripts/litellm-up.sh` -> `litellm/deploy/up.sh`; `scripts/litellm-down.sh` -> `litellm/deploy/down.sh`; `kubernetes/litellm.yaml` -> `litellm/deploy/litellm.yaml`; `kubernetes/litellm-db.yaml` -> `litellm/deploy/litellm-db.yaml`; `kubernetes/litellm-ui.yaml` -> `litellm/deploy/litellm-ui.yaml`; `kubernetes/storage-class.yaml` -> `platform/storage-class.yaml`; `kubernetes/gco-dev.yaml` -> `gco-dev/deploy/gco-dev.yaml`; `scripts/gco-dev-up.sh` -> `gco-dev/deploy/up.sh`; `scripts/gco-dev-down.sh` -> `gco-dev/deploy/down.sh`; `scripts/gco-dev-namespace.sh` -> `gco-dev/deploy/namespace.sh`; `scripts/gco-dev-db.sh` -> `gco-dev/deploy/db.sh`; `scripts/gco-dev-smoke.sh` -> `gco-dev/deploy/smoke.sh`; `scripts/gco-dev-sweep.sh` -> `gco-dev/deploy/sweep.sh`. Leave CLI arguments, environment-variable contracts, and all non-path text unchanged. Do not add `cd ` or `$(dirname "$0")`.
- `litellm/deploy/up.sh` must read exactly `litellm/deploy/litellm-ui.yaml`, `platform/storage-class.yaml`, `litellm/deploy/litellm-db.yaml`, and `litellm/deploy/litellm.yaml` from the repository root. `gco-dev/deploy/up.sh` must read `gco-dev/deploy/gco-dev.yaml`. `gco-dev/deploy/down.sh` and `gco-dev/deploy/sweep.sh` must invoke `bash gco-dev/deploy/db.sh drop ...` with their existing arguments.
- In `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, and `.github/workflows/gco-dev-sweep.yaml`, replace old moved-path tokens in `run:` lines with the new paths, preserving the existing `bash ` or `bash ./` style. `.github/workflows/gco-dev-sweep.yaml` must contain `bash ./gco-dev/deploy/sweep.sh`. Do not change any workflow step `name:` value.
- In `README.md` and `docs/settings.md`, replace old moved-path tokens with the new paths; no old moved-path token remains. `README.md` references that named `scripts/litellm-up.sh` must use `litellm/deploy/up.sh`.
- In `.gitleaksignore`, change only comment text to name `litellm/deploy/up.sh` and `gco-dev/deploy/db.sh`; leave every fingerprint line unchanged.
- In the existing affected tests (`tests/test_litellm_db.py`, `tests/test_litellm_gateway.py`, `tests/test_litellm_ui.py`, `tests/test_litellm_storage.py`, `tests/test_gco_dev_platform.py`, `tests/test_gco_dev_workflow.py`, `tests/test_gco_dev_checkpoint_db.py`, `tests/test_gco_dev_sweep.py`, `tests/test_gco_dev_llm.py`, `tests/test_readme_personal_instances.py`, `tests/test_settings_doc.py`, `tests/test_cluster_autoscaler.py`, `tests/test_deploy_workflow.py`), update only string paths and `ROOT / "dir" / "file"` joins to the new paths. Do not remove, skip, or xfail any test function; do not change assertion conditions except path strings or path joins. If a test must name an old moved-away path, build it from fragments such as `"/".join(("scripts", "litellm-up.sh"))`. Leave `tests/test_repo_paths.py`, `tests/test_repo_layout_piece1.py`, and `tests/test_repo_layout_moves.py` unchanged.
- Create `tests/test_repo_layout_piece2.py` with `from pathlib import Path`, `REPO_ROOT = Path(__file__).resolve().parents[1]`, `NEW_PATHS` as the 13 new paths above, and `OLD_PATHS` built only from fragments, e.g. `"/".join(("kubernetes", "litellm.yaml"))`, `"/".join(("scripts", "litellm-up.sh"))`, through all 13 old paths. Add `def test_piece2_new_paths_exist() -> None`, `def test_piece2_old_paths_are_gone() -> None`, `def test_piece2_scripts_avoid_cd_and_dirname() -> None`, `def test_piece2_litellm_up_inputs() -> None`, `def test_piece2_gco_up_input() -> None`, and `def test_piece2_gco_db_drop_calls() -> None`.
- `test_piece2_new_paths_exist` asserts `(REPO_ROOT / path).is_file()` for every `NEW_PATHS` entry. `test_piece2_old_paths_are_gone` asserts `not (REPO_ROOT / path).exists()` for every fragment-built `OLD_PATHS` entry. `test_piece2_scripts_avoid_cd_and_dirname` reads each moved script and asserts `"cd " not in text` and `'$(dirname "$0")' not in text`. `test_piece2_litellm_up_inputs` asserts the four exact LiteLLM input paths are in `litellm/deploy/up.sh`. `test_piece2_gco_up_input` asserts `gco-dev/deploy/gco-dev.yaml` is in `gco-dev/deploy/up.sh`. `test_piece2_gco_db_drop_calls` asserts `bash gco-dev/deploy/db.sh drop` is in `gco-dev/deploy/down.sh` and `gco-dev/deploy/sweep.sh`.

**Definition of done:**
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_new_paths_exist`: proves spec behaviours 1-3 with `Path.is_file()` assertions over all 13 new paths.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_old_paths_are_gone`: proves spec behaviour 4 by asserting every old path, assembled from `"/".join(...)` fragments, does not exist.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_scripts_avoid_cd_and_dirname`: proves spec behaviour 6 by reading each moved script with `Path.read_text()` and asserting no `cd ` and no `$(dirname "$0")`.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_litellm_up_inputs`: proves spec behaviours 7 and 8 by asserting `litellm/deploy/litellm-ui.yaml`, `platform/storage-class.yaml`, `litellm/deploy/litellm-db.yaml`, and `litellm/deploy/litellm.yaml` are in `litellm/deploy/up.sh`.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_gco_up_input`: proves spec behaviours 7 and 9 by asserting `gco-dev/deploy/gco-dev.yaml` is in `gco-dev/deploy/up.sh`.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_gco_db_drop_calls`: proves spec behaviour 10 by asserting `bash gco-dev/deploy/db.sh drop` is in `gco-dev/deploy/down.sh` and `gco-dev/deploy/sweep.sh`.
- [ ] The affected existing tests listed above pass, and a diff of those tests against the approved tag shows only path strings or path joins changed, with no removed, skipped, or xfailed test function and no weakened assertion.
- [ ] `git diff --name-status -M <approved-tag> -- <old> <new>` reports a rename for every pair in the move table, proving history follows.
- [ ] `git diff --quiet <approved-tag> -- terraform video-streaming s3-storage db-fixture e2e` passes, proving spec behaviours 24 and 25.
- [ ] Workflow step `name:` lines are unchanged, and `.gitleaksignore` fingerprint lines are unchanged; the Verify block checks both diffs.

**Verify:**
```bash
approved=sdlc/035-repo-layout-piece-2-litellm-and/approved
python -m pytest \
  tests/test_litellm_db.py \
  tests/test_litellm_gateway.py \
  tests/test_litellm_ui.py \
  tests/test_litellm_storage.py \
  tests/test_gco_dev_platform.py \
  tests/test_gco_dev_workflow.py \
  tests/test_gco_dev_checkpoint_db.py \
  tests/test_gco_dev_sweep.py \
  tests/test_gco_dev_llm.py \
  tests/test_readme_personal_instances.py \
  tests/test_settings_doc.py \
  tests/test_cluster_autoscaler.py \
  tests/test_deploy_workflow.py \
  tests/test_repo_paths.py \
  tests/test_repo_layout_piece1.py \
  tests/test_repo_layout_moves.py \
  tests/test_repo_layout_piece2.py \
  -v
git diff --quiet "$approved" -- terraform video-streaming s3-storage db-fixture e2e
git diff --quiet "$approved" -- tests/test_repo_paths.py tests/test_repo_layout_piece1.py tests/test_repo_layout_moves.py docs/repo-layout.md
for pair in \
  "kubernetes/litellm.yaml:litellm/deploy/litellm.yaml" \
  "kubernetes/litellm-db.yaml:litellm/deploy/litellm-db.yaml" \
  "kubernetes/litellm-ui.yaml:litellm/deploy/litellm-ui.yaml" \
  "scripts/litellm-up.sh:litellm/deploy/up.sh" \
  "scripts/litellm-down.sh:litellm/deploy/down.sh" \
  "kubernetes/storage-class.yaml:platform/storage-class.yaml" \
  "kubernetes/gco-dev.yaml:gco-dev/deploy/gco-dev.yaml" \
  "scripts/gco-dev-up.sh:gco-dev/deploy/up.sh" \
  "scripts/gco-dev-down.sh:gco-dev/deploy/down.sh" \
  "scripts/gco-dev-namespace.sh:gco-dev/deploy/namespace.sh" \
  "scripts/gco-dev-db.sh:gco-dev/deploy/db.sh" \
  "scripts/gco-dev-smoke.sh:gco-dev/deploy/smoke.sh" \
  "scripts/gco-dev-sweep.sh:gco-dev/deploy/sweep.sh" \
; do
  old=${pair%%:*}
  new=${pair#*:}
  git diff --name-status -M "$approved" -- "$old" "$new" | grep -q '^R'
done
test -z "$(git diff -U0 "$approved" -- .github/workflows/deploy.yaml .github/workflows/gco-dev.yaml .github/workflows/gco-dev-sweep.yaml | grep -E '^[+-][[:space:]]*name:' || true)"
test -z "$(git diff -U0 "$approved" -- .gitleaksignore | grep -E '^[+-][^+-]' | grep -v '^[+-][[:space:]]*#' || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Pin headers, workflows, docs, and old-path fragments
<!-- phase: 2 -->
<!-- targets: tests/test_repo_layout_piece2.py -->
<!-- frozen: litellm/deploy/**, gco-dev/deploy/**, platform/storage-class.yaml, .github/workflows/**, README.md, docs/settings.md, .gitleaksignore, tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_moves.py, tests/test_litellm_*.py, tests/test_gco_dev_*.py, tests/test_readme_personal_instances.py, tests/test_settings_doc.py, tests/test_cluster_autoscaler.py, tests/test_deploy_workflow.py -->

**Goal:** The new layout test now also pins manifest headers, workflow path tokens, README/settings docs, the `.gitleaksignore` comment, and the no-old-path-literal rule for tests.

**Changes:**
- Extend `tests/test_repo_layout_piece2.py` without changing any production file. Keep the Phase 1 constants `REPO_ROOT`, `NEW_PATHS`, and fragment-built `OLD_PATHS`.
- Add `def test_piece2_manifest_headers_use_new_paths() -> None`: read `litellm/deploy/litellm-ui.yaml`, assert `litellm/deploy/up.sh` is in it; read `litellm/deploy/litellm-db.yaml`, assert `gco-dev/deploy/db.sh` is in it; read `platform/storage-class.yaml`, assert `litellm/deploy/up.sh` and `scripts/sweep-ebs-volumes.sh` are in it; read every moved manifest and assert no `OLD_PATHS` entry appears.
- Add `def test_piece2_workflows_use_new_paths() -> None`: read `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, and `.github/workflows/gco-dev-sweep.yaml`; assert no `OLD_PATHS` entry appears in any; assert `litellm/deploy/up.sh` and `litellm/deploy/down.sh` appear in `deploy.yaml`; assert `gco-dev/deploy/up.sh` and `gco-dev/deploy/down.sh` appear in `gco-dev.yaml`; assert `bash ./gco-dev/deploy/sweep.sh` appears in `gco-dev-sweep.yaml`.
- Add `def test_piece2_readme_and_settings_doc_have_no_old_paths() -> None`: read `README.md` and `docs/settings.md`; assert no `OLD_PATHS` entry appears in either; assert `litellm/deploy/up.sh` appears in `README.md`.
- Add `def test_piece2_gitleaks_comment_uses_new_paths() -> None`: read `.gitleaksignore`; assert `litellm/deploy/up.sh` and `gco-dev/deploy/db.sh` appear in the text; assert no `OLD_PATHS` entry appears.
- Add `def test_piece2_no_old_path_literals_in_tests() -> None`: for every `*.py` file returned by `(REPO_ROOT / "tests").glob("*.py")`, read the text and assert no `OLD_PATHS` entry appears. This proves old paths are assembled from fragments rather than written as contiguous literals.

**Definition of done:**
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_manifest_headers_use_new_paths`: proves spec behaviour 14 with the exact header-path assertions and no old `OLD_PATHS` entries in moved manifests.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_workflows_use_new_paths`: proves spec behaviours 11-13 with no old `OLD_PATHS` entries in the three workflows, the LiteLLM and gco dev new script tokens, and `bash ./gco-dev/deploy/sweep.sh`.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_readme_and_settings_doc_have_no_old_paths`: proves spec behaviours 15-16 with no old `OLD_PATHS` entries in `README.md` and `docs/settings.md`.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_gitleaks_comment_uses_new_paths`: proves spec behaviour 17 comment-text usage; fingerprint-line preservation is proven by the Phase 1 `.gitleaksignore` diff check.
- [ ] `tests/test_repo_layout_piece2.py`, test `test_piece2_no_old_path_literals_in_tests`: proves spec behaviour 19 by scanning every `tests/*.py` file for contiguous old path literals built from `OLD_PATHS` fragments.
- [ ] The Phase 2 Verify block leaves `litellm/deploy/**`, `gco-dev/deploy/**`, `platform/storage-class.yaml`, `.github/workflows/**`, `README.md`, `docs/settings.md`, and `.gitleaksignore` untouched.

**Verify:**
```bash
python -m pytest \
  tests/test_repo_layout_piece2.py \
  tests/test_repo_paths.py \
  tests/test_repo_layout_piece1.py \
  tests/test_repo_layout_moves.py \
  -v
git diff --quiet -- litellm/deploy gco-dev/deploy platform/storage-class.yaml .github/workflows README.md docs/settings.md .gitleaksignore
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- A move is copied instead of renamed, so history does not follow: Phase 1’s `git diff --name-status -M` loop fails.
- An old path literal remains in a scanned file, so the guard fails: Phase 1’s `tests/test_repo_paths.py` run and Phase 2’s `test_piece2_no_old_path_literals_in_tests` catch it.
- A workflow step `name:` line is accidentally changed: Phase 1’s workflow `name:` diff check fails, and existing workflow tests catch order/name regressions.
- A moved script adds `cd` or `$(dirname "$0")`, or still uses root-relative old paths: Phase 1’s script tests and Phase 2’s path tests fail.
- `.gitleaksignore` fingerprint lines change: Phase 1’s comment-only diff check fails.
- Kubernetes metadata names/namespaces or Terraform/app files change: the existing manifest/workflow tests plus Phase 1’s `git diff --quiet` checks fail.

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

