<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@811e366 -->
## Approach

Add an offline pytest path guard first, then move the pod inspector deployment files and the AWS assist UI/cost-audit files with `git mv`, updating only the path references each move requires. Existing Kubernetes object bodies, workflow step names, Terraform resources, history documents, and app code stay untouched; the guard and the affected existing tests prove the layout and references.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| If any scanned file names a missing path under a component, `kubernetes/`, or `scripts/`, `tests/test_repo_paths.py` fails and reports every missing path with the file that names it in one failure. | 1-9 | Phase 1 |
| The pod inspector manifests and up/down scripts are in `pod-inspector/deploy/` as `pod-inspector.yaml`, `public.yaml`, `up.sh`, and `down.sh`. | 10 (pod-inspector), 12, 13-15, 18, 20 | Phase 2 |
| The AWS assist UI manifests and up/down scripts are in `aws-assist-ui/deploy/` as `aws-assist-ui.yaml`, `public.yaml`, `up.sh`, and `down.sh`, and the AWS cost audit script is `tools/aws-cost-audit.ps1`. | 10 (aws-assist-ui and cost audit), 12, 13, 16-17, 18, 20-21 | Phase 3 |
| Every reference to those moved files is updated in workflows, scripts, manifest headers, `README.md`, `docs/settings.md`, module READMEs, `pod-inspector/audit.py`, and tests; scripts still run from the repository root; workflow step names and history-as-written documents are unchanged. | 13, 19-21, 23-25 | Phase 2 (pod-inspector), Phase 3 (aws-assist-ui and cost audit) |
| The moved scripts' tests pass unchanged except for updated paths. | 18 | Phase 2 (pod-inspector), Phase 3 (aws-assist-ui) |
| The existing tests still pass. | 22 | Phase 3 (final verification) |

## Phase 1: Path guard

<!-- phase: 1 -->
<!-- targets: tests/test_repo_paths.py -->
<!-- frozen: tests/test_pod_inspector_deploy.py, tests/test_aws_assist_ui_deploy.py, tests/test_pod_inspector_aws.py, tests/test_deploy_workflow.py, tests/test_settings_doc.py, docs/repo-layout.md, sdlc/**, video-streaming/**, s3-storage/**, db-fixture/**, e2e/** -->

**Goal:** `tests/test_repo_paths.py` scans the repository offline and fails once with every missing component/`kubernetes/`/`scripts/` path and the file that names it.

**Changes:**
- `tests/test_repo_paths.py`: create the module with these exact public helpers and constants:
  ```python
  from __future__ import annotations

  import re
  from pathlib import Path

  REPO_ROOT = Path(__file__).resolve().parent.parent
  COMPONENT_ROOTS = (
      "kubernetes",
      "scripts",
      "pod-inspector",
      "aws-assist-ui",
      "litellm",
      "gco-dev",
      "flixtube",
      "platform",
      "tools",
  )
  PATH_SUFFIXES = (".sh", ".yaml", ".yml", ".ps1", ".py", ".html")
  SCANNED_SUFFIXES = {".sh", ".yaml", ".py", ".ps1"}
  _ROOT_GROUP = "|".join(re.escape(root) for root in COMPONENT_ROOTS)
  _DIRECT_PATH_RE = re.compile(
      rf"(?<![\w./-])(?:\./)?((?:{_ROOT_GROUP})/[A-Za-z0-9_./-]+\.(?:sh|yaml|yml|ps1|py|html))(?![A-Za-z0-9_-])"
  )
  _JOIN_RE = re.compile(rf'"({_ROOT_GROUP})"((?:\s*/\s*"[^"]+")+)')
  _QUOTED_RE = re.compile(r'"([^"]+)"')

  def _scanned_files(repo_root: Path) -> list[Path]:
      candidates: list[Path] = []
      candidates.extend(repo_root.glob(".github/workflows/*.y*ml"))
      candidates.extend([repo_root / "README.md", repo_root / "docs/settings.md"])
      candidates.extend(repo_root.glob("*/README.md"))
      candidates.extend(repo_root.glob("tests/*.py"))
      candidates.extend(repo_root.glob("terraform/*.tf"))
      for root in COMPONENT_ROOTS:
          root_path = repo_root / root
          if root_path.is_dir():
              candidates.extend(
                  path for path in root_path.rglob("*")
                  if path.is_file() and path.suffix in SCANNED_SUFFIXES
              )
      return sorted({path for path in candidates if path.is_file()})

  def _direct_paths(text: str) -> set[str]:
      return {match.group(1) for match in _DIRECT_PATH_RE.finditer(text)}

  def _join_paths(text: str) -> set[str]:
      paths: set[str] = set()
      for match in _JOIN_RE.finditer(text):
          root = match.group(1)
          parts = _QUOTED_RE.findall(match.group(2))
          candidate = "/".join([root, *parts])
          if candidate.endswith(PATH_SUFFIXES):
              paths.add(candidate)
      return paths

  def _candidate_paths(text: str, *, include_joins: bool) -> set[str]:
      paths = _direct_paths(text)
      if include_joins:
          paths |= _join_paths(text)
      return paths

  def find_missing_paths(repo_root: Path) -> list[tuple[str, str]]:
      missing: set[tuple[str, str]] = set()
      for file in _scanned_files(repo_root):
          rel = file.relative_to(repo_root).as_posix()
          text = file.read_text(encoding="utf-8", errors="replace")
          include_joins = rel.startswith("tests/") and rel.endswith(".py")
          for candidate in _candidate_paths(text, include_joins=include_joins):
              if not (repo_root / candidate).exists():
                  missing.add((candidate, rel))
      return sorted(missing)

  def missing_paths_message(missing: list[tuple[str, str]]) -> str:
      return "Missing repository paths:\n" + "\n".join(
          f"  {path} (named by {file})" for path, file in missing
      )
  ```
- Add helper:
  ```python
  def _write(path: Path, text: str) -> None:
      path.parent.mkdir(parents=True, exist_ok=True)
      path.write_text(text, encoding="utf-8")
  ```
- Do not put literal candidate paths that do not exist in the repository inside `tests/test_repo_paths.py`. Build expected missing paths with `"/".join((...))` so the guard does not flag its own fixtures.

**Definition of done:**
- [ ] `tests/test_repo_paths.py`, test `test_repository_has_no_missing_paths`: calls `find_missing_paths(REPO_ROOT)` and asserts it is `[]` with `missing_paths_message(missing)` as the assertion message. This proves the real repository passes behaviours 1-5 and 8.
- [ ] `tests/test_repo_paths.py`, test `test_guard_reports_every_missing_path_with_its_file`: uses `tmp_path`, writes `README.md` naming two constructed missing paths, calls `find_missing_paths(tmp_path)`, asserts the sorted list contains both `(path, "README.md")` pairs, and asserts `missing_paths_message` contains both constructed paths. This proves behaviours 6-7.
- [ ] `tests/test_repo_paths.py`, test `test_guard_passes_when_no_candidates`: writes a `README.md` with no candidate path and asserts `find_missing_paths(tmp_path) == []`. This proves behaviour 8.
- [ ] `tests/test_repo_paths.py`, test `test_guard_missing_scan_root_is_not_a_failure`: uses an empty `tmp_path` and asserts `find_missing_paths(tmp_path) == []`. This proves behaviour 9.
- [ ] `tests/test_repo_paths.py`, test `test_guard_reads_literal_joins_in_test_files`: writes `tests/test_sample.py` containing a generated literal join under `pod-inspector`, and asserts `find_missing_paths(tmp_path) == [(expected_constructed_path, "tests/test_sample.py")]` where `expected_constructed_path` is built with `"/".join((...))`. This proves behaviour 4.
- [ ] `tests/test_repo_paths.py`, test `test_guard_checks_existing_paths`: creates `kubernetes/present.yaml`, writes a `README.md` naming it, and asserts `find_missing_paths(tmp_path) == []`.
- [ ] `tests/test_repo_paths.py`, test `test_guard_ignores_paths_outside_the_roots`: writes `README.md` naming a path outside the scanned roots and asserts `find_missing_paths(tmp_path) == []`.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Pod inspector deployment move

<!-- phase: 2 -->
<!-- targets: kubernetes/pod-inspector.yaml, pod-inspector/deploy/pod-inspector.yaml, kubernetes/pod-inspector-public.yaml, pod-inspector/deploy/public.yaml, scripts/pod-inspector-up.sh, pod-inspector/deploy/up.sh, scripts/pod-inspector-down.sh, pod-inspector/deploy/down.sh, .github/workflows/deploy.yaml, README.md, docs/settings.md, pod-inspector/README.md, terraform/iam.tf, tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_deploy_workflow.py, tests/test_repo_paths.py -->
<!-- frozen: .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, tests/test_aws_assist_ui_deploy.py, tests/test_pod_inspector_aws.py, tests/test_readme_personal_instances.py, docs/repo-layout.md, sdlc/**, video-streaming/**, s3-storage/**, db-fixture/**, e2e/** -->

**Goal:** The pod inspector owns its four deployment files under `pod-inspector/deploy/`, all pod-inspector references use those paths, and its existing deploy tests pass with path updates only.

**Changes:**
- Run `mkdir -p pod-inspector/deploy`, then move with `git mv`:
  - `git mv kubernetes/pod-inspector.yaml pod-inspector/deploy/pod-inspector.yaml`
  - `git mv kubernetes/pod-inspector-public.yaml pod-inspector/deploy/public.yaml`
  - `git mv scripts/pod-inspector-up.sh pod-inspector/deploy/up.sh`
  - `git mv scripts/pod-inspector-down.sh pod-inspector/deploy/down.sh`
- `pod-inspector/deploy/up.sh`: replace every `kubernetes/pod-inspector.yaml` with `pod-inspector/deploy/pod-inspector.yaml` and every `kubernetes/pod-inspector-public.yaml` with `pod-inspector/deploy/public.yaml`. Keep the ConfigMap input exactly `files=(pod-inspector/*.py pod-inspector/index.html)`; do not add `deploy/` to that glob. Do not add `cd` or `$(dirname "$0")`. Update header-comment path text from the old script path to `pod-inspector/deploy/up.sh` if present.
- `pod-inspector/deploy/down.sh`: keep behaviour unchanged; update only header-comment path text from `scripts/pod-inspector-down.sh` to `pod-inspector/deploy/down.sh` if present.
- `pod-inspector/deploy/pod-inspector.yaml` and `pod-inspector/deploy/public.yaml`: change only header-comment path text that names the old script or old manifest path. Keep every Kubernetes object name, namespace, label, kind, and resource body unchanged.
- `.github/workflows/deploy.yaml`: in `run:` lines only, replace `bash ./scripts/pod-inspector-up.sh` or `bash scripts/pod-inspector-up.sh` with `bash pod-inspector/deploy/up.sh`; replace the down-script equivalents with `bash pod-inspector/deploy/down.sh`. Do not change any workflow step `name:`.
- `README.md`, `docs/settings.md`, `pod-inspector/README.md`: replace old pod-inspector path strings with the new paths. Do not edit history documents other than `docs/settings.md`.
- `terraform/iam.tf`: replace old pod-inspector path text in comments only; do not change resource names, types, or attributes.
- `tests/test_pod_inspector_deploy.py`: update path strings and `Path` joins only:
  - `scripts/pod-inspector-up.sh` → `pod-inspector/deploy/up.sh`
  - `scripts/pod-inspector-down.sh` → `pod-inspector/deploy/down.sh`
  - `kubernetes/pod-inspector.yaml` → `pod-inspector/deploy/pod-inspector.yaml`
  - `kubernetes/pod-inspector-public.yaml` → `pod-inspector/deploy/public.yaml`
  Update temp-repository copies and script parameter lists to the same relative paths. Do not weaken any assertion.
- `tests/test_settings_doc.py` and `tests/test_deploy_workflow.py`: if either contains an old pod-inspector path string or `Path` join, replace only that path with the new path; otherwise leave byte-identical. Do not change assertions.
- `tests/test_repo_paths.py`: add:
  ```python
  POD_INSPECTOR_NEW = (
      ("pod-inspector", "deploy", "pod-inspector.yaml"),
      ("pod-inspector", "deploy", "public.yaml"),
      ("pod-inspector", "deploy", "up.sh"),
      ("pod-inspector", "deploy", "down.sh"),
  )
  POD_INSPECTOR_OLD = (
      ("kubernetes", "pod-inspector.yaml"),
      ("kubernetes", "pod-inspector-public.yaml"),
      ("scripts", "pod-inspector-up.sh"),
      ("scripts", "pod-inspector-down.sh"),
  )

  def _repo_text(parts: tuple[str, ...]) -> str:
      return REPO_ROOT.joinpath(*parts).read_text(encoding="utf-8")

  def _inside(text: str, start: str, end: str) -> str:
      start_index = text.index(start) + len(start)
      end_index = text.index(end, start_index)
      return text[start_index:end_index]
  ```
  Add tests described below. Build old path strings with `"/".join((...))`, never as literals.

**Definition of done:**
- [ ] `tests/test_repo_paths.py`, test `test_pod_inspector_deploy_files_exist_and_old_paths_are_gone`: asserts every `POD_INSPECTOR_NEW` path `is_file()` and every `POD_INSPECTOR_OLD` path does not exist. This proves the pod-inspector part of behaviour 10.
- [ ] `tests/test_repo_paths.py`, test `test_pod_inspector_up_script_uses_new_manifests_and_configmap_inputs`: reads `pod-inspector/deploy/up.sh`, asserts it contains `pod-inspector/deploy/pod-inspector.yaml` and `pod-inspector/deploy/public.yaml`; extracts the text between `files=(` and the next `)` and asserts it contains `pod-inspector/*.py` and `pod-inspector/index.html`, does not contain `pod-inspector/deploy/`, and does not contain constructed old `scripts/pod-inspector-up.sh` or `kubernetes/pod-inspector` strings. This proves behaviours 13-15.
- [ ] `tests/test_repo_paths.py`, test `test_pod_inspector_scripts_do_not_use_cd_or_dirname`: reads both new scripts and asserts `$(dirname` is absent and `\ncd ` is absent. This proves behaviour 13.
- [ ] `tests/test_repo_paths.py`, test `test_deploy_workflow_uses_new_pod_inspector_paths`: reads `.github/workflows/deploy.yaml`, asserts `pod-inspector/deploy/up.sh` and `pod-inspector/deploy/down.sh` are present and constructed old `scripts/pod-inspector-up.sh` and `scripts/pod-inspector-down.sh` strings are absent. This proves behaviours 19-20.
- [ ] `tests/test_pod_inspector_deploy.py` existing tests after path updates: run the full file; the same Kubernetes object assertions and script behaviour assertions must remain, with no assertion weakened. This proves behaviours 12 and 18 for pod-inspector.
- [ ] Observable history check: `git log --follow --format=%H -- pod-inspector/deploy/up.sh` shows the pre-move history because the file was moved with `git mv`.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py tests/test_pod_inspector_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: AWS assist UI and cost audit move

<!-- phase: 3 -->
<!-- targets: kubernetes/aws-assist-ui.yaml, aws-assist-ui/deploy/aws-assist-ui.yaml, kubernetes/aws-assist-ui-public.yaml, aws-assist-ui/deploy/public.yaml, scripts/aws-assist-ui-up.sh, aws-assist-ui/deploy/up.sh, scripts/aws-assist-ui-down.sh, aws-assist-ui/deploy/down.sh, scripts/aws-cost-audit.ps1, tools/aws-cost-audit.ps1, .github/workflows/deploy.yaml, README.md, docs/settings.md, aws-assist-ui/README.md, pod-inspector/audit.py, terraform/iam.tf, tests/test_aws_assist_ui_deploy.py, tests/test_pod_inspector_aws.py, tests/test_settings_doc.py, tests/test_deploy_workflow.py, tests/test_repo_paths.py -->
<!-- frozen: .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, tests/test_pod_inspector_deploy.py, tests/test_readme_personal_instances.py, docs/repo-layout.md, sdlc/**, video-streaming/**, s3-storage/**, db-fixture/**, e2e/** -->

**Goal:** The AWS assist UI owns its four deployment files under `aws-assist-ui/deploy/`, the cost audit script lives at `tools/aws-cost-audit.ps1`, all references use the new paths, and all affected tests pass with path updates only.

**Changes:**
- Run `mkdir -p aws-assist-ui/deploy tools`, then move with `git mv`:
  - `git mv kubernetes/aws-assist-ui.yaml aws-assist-ui/deploy/aws-assist-ui.yaml`
  - `git mv kubernetes/aws-assist-ui-public.yaml aws-assist-ui/deploy/public.yaml`
  - `git mv scripts/aws-assist-ui-up.sh aws-assist-ui/deploy/up.sh`
  - `git mv scripts/aws-assist-ui-down.sh aws-assist-ui/deploy/down.sh`
  - `git mv scripts/aws-cost-audit.ps1 tools/aws-cost-audit.ps1`
- `aws-assist-ui/deploy/up.sh`: replace every `kubernetes/aws-assist-ui.yaml` with `aws-assist-ui/deploy/aws-assist-ui.yaml` and every `kubernetes/aws-assist-ui-public.yaml` with `aws-assist-ui/deploy/public.yaml`. Keep the ConfigMap input exactly `files=(aws-assist-ui/app.py aws-assist-ui/graph.py aws-assist-ui/index.html pod-inspector/aws.py)`. Do not add `cd` or `$(dirname "$0")`. Update header-comment path text from the old script path to `aws-assist-ui/deploy/up.sh` if present.
- `aws-assist-ui/deploy/down.sh`: keep behaviour unchanged; update only header-comment path text from `scripts/aws-assist-ui-down.sh` to `aws-assist-ui/deploy/down.sh` if present.
- `aws-assist-ui/deploy/aws-assist-ui.yaml` and `aws-assist-ui/deploy/public.yaml`: change only header-comment path text that names the old script or old manifest path. Keep every Kubernetes object name, namespace, label, kind, and resource body unchanged.
- `tools/aws-cost-audit.ps1`: content unchanged.
- `.github/workflows/deploy.yaml`: in `run:` lines only, replace old AWS assist script paths with `bash aws-assist-ui/deploy/up.sh` and `bash aws-assist-ui/deploy/down.sh`. If any of `.github/workflows/gco-dev.yaml` or `.github/workflows/gco-dev-sweep.yaml` contains a moved path, update only that `run:` path; do not change any workflow step `name:`. Expected result: only `deploy.yaml` changes.
- `README.md`, `docs/settings.md`, `aws-assist-ui/README.md`: replace old AWS assist and cost-audit path strings with the new paths.
- `pod-inspector/audit.py`: update the file comment only, replacing old `scripts/aws-cost-audit.ps1` text with `tools/aws-cost-audit.ps1`. Do not change any function, class, or code line.
- `terraform/iam.tf`: replace old AWS assist or cost-audit path text in comments only; do not change resource names, types, or attributes.
- `tests/test_aws_assist_ui_deploy.py`: update path strings and `Path` joins only:
  - `scripts/aws-assist-ui-up.sh` → `aws-assist-ui/deploy/up.sh`
  - `scripts/aws-assist-ui-down.sh` → `aws-assist-ui/deploy/down.sh`
  - `kubernetes/aws-assist-ui.yaml` → `aws-assist-ui/deploy/aws-assist-ui.yaml`
  - `kubernetes/aws-assist-ui-public.yaml` → `aws-assist-ui/deploy/public.yaml`
  Update temp-repository copies and script parameter lists to the same relative paths. Do not weaken any assertion.
- `tests/test_pod_inspector_aws.py`: update `scripts/aws-cost-audit.ps1` to `tools/aws-cost-audit.ps1` in strings and `Path` joins only.
- `tests/test_settings_doc.py` and `tests/test_deploy_workflow.py`: if either contains an old AWS assist or cost-audit path string or `Path` join, replace only that path; otherwise leave byte-identical. Do not change assertions.
- `tests/test_repo_paths.py`: add:
  ```python
  AWS_ASSIST_NEW = (
      ("aws-assist-ui", "deploy", "aws-assist-ui.yaml"),
      ("aws-assist-ui", "deploy", "public.yaml"),
      ("aws-assist-ui", "deploy", "up.sh"),
      ("aws-assist-ui", "deploy", "down.sh"),
  )
  AWS_ASSIST_OLD = (
      ("kubernetes", "aws-assist-ui.yaml"),
      ("kubernetes", "aws-assist-ui-public.yaml"),
      ("scripts", "aws-assist-ui-up.sh"),
      ("scripts", "aws-assist-ui-down.sh"),
  )
  COST_NEW = ("tools", "aws-cost-audit.ps1")
  COST_OLD = ("scripts", "aws-cost-audit.ps1")
  MOVES = (
      tuple(zip(POD_INSPECTOR_OLD, POD_INSPECTOR_NEW))
      + tuple(zip(AWS_ASSIST_OLD, AWS_ASSIST_NEW))
      + ((COST_OLD, COST_NEW),)
  )
  ```
  Add tests described below. Build old path strings with `"/".join((...))`, never as literals.

**Definition of done:**
- [ ] `tests/test_repo_paths.py`, test `test_aws_assist_ui_deploy_files_exist_and_old_paths_are_gone`: asserts every `AWS_ASSIST_NEW` path `is_file()` and every `AWS_ASSIST_OLD` path does not exist. This proves the AWS assist part of behaviour 10.
- [ ] `tests/test_repo_paths.py`, test `test_aws_cost_audit_script_moved`: asserts `REPO_ROOT.joinpath(*COST_NEW).is_file()` and `not REPO_ROOT.joinpath(*COST_OLD).exists()`. This proves behaviour 21.
- [ ] `tests/test_repo_paths.py`, test `test_aws_assist_ui_up_script_uses_new_manifests_and_configmap_inputs`: reads `aws-assist-ui/deploy/up.sh`, asserts it contains `aws-assist-ui/deploy/aws-assist-ui.yaml` and `aws-assist-ui/deploy/public.yaml`; extracts `files=(` through the next `)` and asserts it contains `aws-assist-ui/app.py`, `aws-assist-ui/graph.py`, `aws-assist-ui/index.html`, and `pod-inspector/aws.py`, does not contain `aws-assist-ui/deploy/`, and does not contain constructed old `scripts/aws-assist-ui-up.sh` or `kubernetes/aws-assist-ui` strings. This proves behaviours 13 and 16-17.
- [ ] `tests/test_repo_paths.py`, test `test_aws_assist_ui_scripts_do_not_use_cd_or_dirname`: reads both new scripts and asserts `$(dirname` is absent and `\ncd ` is absent. This proves behaviour 13.
- [ ] `tests/test_repo_paths.py`, test `test_deploy_workflow_uses_new_aws_assist_ui_paths`: reads `.github/workflows/deploy.yaml`, asserts `aws-assist-ui/deploy/up.sh` and `aws-assist-ui/deploy/down.sh` are present and constructed old `scripts/aws-assist-ui-up.sh` and `scripts/aws-assist-ui-down.sh` strings are absent. This proves behaviours 19-20.
- [ ] `tests/test_repo_paths.py`, test `test_readme_and_audit_comment_use_new_cost_audit_path`: reads `README.md` and `pod-inspector/audit.py`, asserts `tools/aws-cost-audit.ps1` is present and constructed old `scripts/aws-cost-audit.ps1` is absent. This proves behaviours 20-21.
- [ ] `tests/test_repo_paths.py`, test `test_all_nine_moves_are_at_new_paths_and_old_paths_are_gone`: asserts `len(MOVES) == 9`; for each pair asserts the new path `is_file()` and the old path does not exist. This proves behaviour 10.
- [ ] `tests/test_repo_paths.py`, test `test_no_scanned_file_names_an_old_moved_path`: builds `old_paths` from `MOVES` with `"/".join((...))`, scans `_scanned_files(REPO_ROOT)`, and asserts no scanned file text contains any old path. This proves behaviours 20-21 and keeps history documents outside the scan.
- [ ] `tests/test_aws_assist_ui_deploy.py` existing tests after path updates: run the full file; the same namespace, service, ConfigMap, secret, public-URL, and workflow-step assertions must remain, with no assertion weakened. This proves behaviours 12, 18, and 19 for AWS assist.
- [ ] `tests/test_pod_inspector_aws.py` existing tests after the cost-audit path update: run the full file; assertions unchanged except the path. This proves behaviour 18 for the cost audit script.
- [ ] Final feature verification runs `python -m pytest tests -v` and exits 0; this phase's block runs every pytest file touched by the layout change.

**Verify:**
```bash
python -m pytest tests/test_repo_paths.py tests/test_pod_inspector_deploy.py tests/test_aws_assist_ui_deploy.py tests/test_pod_inspector_aws.py tests/test_deploy_workflow.py tests/test_settings_doc.py tests/test_readme_personal_instances.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- The path guard can flag its own test fixtures if literal missing paths are written in `tests/test_repo_paths.py`. Phase 1 explicitly builds missing and old paths with `"/".join((...))`; Phase 2 and 3 repeat that rule for old paths.
- A missed reference in `README.md`, `docs/settings.md`, a module README, `pod-inspector/audit.py`, a workflow, a script, a manifest header, or a test will make `test_repository_has_no_missing_paths` fail. Phase 2 and 3 run the guard and the affected tests.
- `git mv` history is lost if files are copied and deleted instead of moved. Phase 2 and 3 require `git mv`, and the history check uses `git log --follow`.
- Workflow step `name:` lines or Kubernetes object bodies could be edited accidentally. Existing workflow tests and the pod-inspector/AWS deploy tests remain unweakened and are run in Phases 2 and 3.
- Moving into new directories can fail if the destination directory is absent. Phase 2 and 3 run `mkdir -p` before `git mv`.
- `terraform/iam.tf` could drift beyond comments. Phase 2 and 3 limit edits to comment path text; existing Terraform tests run in final verification.
- History-as-written documents under `docs/` except `docs/settings.md`, everything under `sdlc/`, and app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, and `e2e/` must stay unchanged. They are frozen in every phase and are not scanned by the guard.

## Open questions

None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/033-repo-layout-piece-1-path-guard/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/033-repo-layout-piece-1-path-guard`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

