<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@3fa5721 -->
## Summary
This change adds `tests/test_repo_paths.py` as a guard that fails with one message listing every stale repository path reference and the file that names it. It also moves the pod inspector and AWS assist UI deploy manifests/scripts into their module `deploy/` directories and moves the AWS cost audit script under `tools/`, updating all current references without changing behaviour.

## Behaviour
1. Given all paths named in scanned files exist, when `tests/test_repo_paths.py` runs, then the path guard passes with no missing paths.
2. Given a scanned file names a path that does not exist, when the path guard runs, then it fails once and the failure names the missing path and the scanned file that names it.
3. Given multiple scanned files name missing paths, when the path guard runs, then its single failure reports every missing path with every file that names it.
4. Given the scanned inputs contain no matching path references or `"dir" / "file"` joins, when the path guard runs, then it passes.
5. Given a scanned component directory is absent or contains no matching files, when the path guard runs, then that directory contributes no missing path and the guard does not fail for it.
6. Given `find_missing_paths(repo_root)` is called on the repository, when it scans, then it reads `.github/workflows/*.y*ml`, `README.md`, `docs/settings.md`, every `README.md` one level down, `tests/*.py`, `terraform/*.tf`, and every `*.sh`, `*.yaml`, `*.py`, `*.ps1` under `kubernetes/`, `scripts/`, `pod-inspector/`, `aws-assist-ui/`, `litellm/`, `gco-dev/`, `flixtube/`, `platform/`, and `tools/`.
7. Given scanned text names a path under `kubernetes`, `scripts`, `pod-inspector`, `aws-assist-ui`, `litellm`, `gco-dev`, `flixtube`, `platform`, or `tools` ending in `.sh`, `.yaml`, `.yml`, `.ps1`, `.py`, or `.html`, when the path guard evaluates it, then it requires that path to exist.
8. Given a test contains a `"dir" / "file"` join that resolves to a path under one of those prefixes with one of those extensions, when the path guard evaluates it, then it requires that path to exist.
9. Given the move table is applied, when the old and new paths are checked, then every old path is absent and every new path exists.
10. Given the move table is applied with `git mv`, when the patch is inspected with rename detection, then each moved file appears as a rename from its old path to its new path.
11. Given `.github/workflows/deploy.yaml`, `gco-dev.yaml`, and `gco-dev-sweep.yaml` are read, when a `run:` line invokes a moved script, then it uses the new script path and no workflow step `name:` value changes.
12. Given the moved scripts are inspected and run from the repository root with fake `kubectl`, when their paths are checked, then their manifest paths are root-relative new paths and they contain no `cd` or `$(dirname "$0")`.
13. Given `pod-inspector/deploy/up.sh`, when its ConfigMap file list is inspected, then it ships `pod-inspector/*.py` and `pod-inspector/index.html` only and does not include files under `pod-inspector/deploy/`.
14. Given the workflows, scripts, manifest header comments, affected tests, `terraform/iam.tf` comments, `README.md`, `docs/settings.md`, both module READMEs, and `pod-inspector/audit.py`, when searched for old paths from the move table, then none of those files names an old moved path.
15. Given `pod-inspector/audit.py`, both module READMEs, and `tests/test_pod_inspector_aws.py`, when read for the cost-audit script path, then they name `tools/aws-cost-audit.ps1`.
16. Given the moved deploy tests, when `pytest tests/test_pod_inspector_deploy.py tests/test_aws_assist_ui_deploy.py tests/test_pod_inspector_aws.py` runs offline, then they pass after path-only updates.
17. Given files under `docs/` other than `docs/settings.md` and `docs/repo-layout.md`, or under `sdlc/`, when the change is applied, then those history files are not modified.
18. Given the full test suite, when `pytest` runs offline, then the path guard and the existing tests pass.

## Interfaces
No production runtime API, function signature, class, route, or response shape changes.

**File moves (old path → new path):**

| Old path | New path |
| :-- | :-- |
| `kubernetes/pod-inspector.yaml` | `pod-inspector/deploy/pod-inspector.yaml` |
| `kubernetes/pod-inspector-public.yaml` | `pod-inspector/deploy/public.yaml` |
| `scripts/pod-inspector-up.sh` | `pod-inspector/deploy/up.sh` |
| `scripts/pod-inspector-down.sh` | `pod-inspector/deploy/down.sh` |
| `kubernetes/aws-assist-ui.yaml` | `aws-assist-ui/deploy/aws-assist-ui.yaml` |
| `kubernetes/aws-assist-ui-public.yaml` | `aws-assist-ui/deploy/public.yaml` |
| `scripts/aws-assist-ui-up.sh` | `aws-assist-ui/deploy/up.sh` |
| `scripts/aws-assist-ui-down.sh` | `aws-assist-ui/deploy/down.sh` |
| `scripts/aws-cost-audit.ps1` | `tools/aws-cost-audit.ps1` |

**Test helper interface in `tests/test_repo_paths.py`:**
- `find_missing_paths(repo_root)`
- `missing_paths_message(missing)`

Facts from the code give those names and parameters but do not show their return types; no return types are invented here.

**Script entry points, invoked from the repository root:**
- `bash pod-inspector/deploy/up.sh`
- `bash pod-inspector/deploy/down.sh`
- `bash aws-assist-ui/deploy/up.sh`
- `bash aws-assist-ui/deploy/down.sh`
- PowerShell script at `tools/aws-cost-audit.ps1`

The scripts keep their existing arguments, environment variables, and behaviour; only their locations and path references change.

## Out of scope
- Behaviour changes, including app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, and `e2e/`.
- Renaming workflow step `name:` values, Kubernetes object names or namespaces, Terraform resources, or module/script behaviour.
- Repo-layout pieces after the path guard and the pod-inspector / AWS-assist moves in this piece.
- Rewriting history: epic design documents under `docs/` other than `docs/settings.md` and `docs/repo-layout.md`, everything under `sdlc/`, and the gco repository keep describing the code as it was.
- Moving or editing shared `kubernetes/` or `scripts/` files that are not in the move table, except where a path reference inside them changes because a moved file is named.

## Open questions
Facts from the code name `find_missing_paths(repo_root)` and `missing_paths_message(missing)` but do not show their return types. Assumption: the stopped feature 033 `tests/test_repo_paths.py` is added as is, so its existing return types are retained; this spec does not invent new return types.
