<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#piece-1@ed6cae8 -->
## Summary
This piece adds `tests/test_repo_paths.py` as an offline guard against references to missing repository paths, and moves the pod inspector and AWS assist UI deployment manifests and up/down scripts under their modules’ `deploy/` directories. It also moves the AWS cost audit PowerShell script to `tools/`, updates every required reference, and preserves existing behaviour, workflow step names, Kubernetes object names, Terraform resources, and history-as-written documents.

## Behaviour
1. Given the repository, when `pytest tests/test_repo_paths.py` runs, then it collects and runs the path guard with no network access, secrets, or manual steps.
2. Given `tests/test_repo_paths.py` runs, when it scans, then it reads `.github/workflows/*.y*ml`, `README.md`, `docs/settings.md`, every one-level-down `README.md`, `tests/*.py`, `terraform/*.tf`, and every `*.sh`, `*.yaml`, `*.py`, `*.ps1` under `kubernetes/`, `scripts/`, `pod-inspector/`, `aws-assist-ui/`, `litellm/`, `gco-dev/`, `flixtube/`, `platform/`, and `tools/`.
3. Given a scanned file, when it names a path under `kubernetes/`, `scripts/`, `pod-inspector/`, `aws-assist-ui/`, `litellm/`, `gco-dev/`, `flixtube/`, `platform/`, or `tools/` ending in `.sh`, `.yaml`, `.yml`, `.ps1`, `.py`, or `.html`, then the guard checks that path exists.
4. Given a scanned `tests/*.py` file, when it contains a literal `"dir" / "file"` join under those roots and extensions, then the guard checks the joined path exists.
5. Given every candidate path in every scanned file exists, when the guard runs, then it passes.
6. Given one candidate path is missing, when the guard runs, then it fails and reports that path together with the file that names it.
7. Given more than one candidate path is missing, when the guard runs, then a single failure reports every missing path with its naming file.
8. Given no candidate paths are present, when the guard runs, then it passes.
9. Given a listed scan root has no matching files, when the guard runs, then that root contributes no candidates and does not by itself fail.
10. Given the nine path moves in the Interfaces table, when the repository is inspected, then every new path exists and every old path does not.
11. Given the nine moved files, when Git history is followed at each new path, then it includes that file’s old history because the move used `git mv`.
12. Given the moved manifests, when parsed, then their Kubernetes object names, namespaces, labels, kinds, and resource bodies are unchanged except for header-comment path text.
13. Given `bash pod-inspector/deploy/up.sh`, `bash pod-inspector/deploy/down.sh`, `bash aws-assist-ui/deploy/up.sh`, and `bash aws-assist-ui/deploy/down.sh` are invoked from the repository root, when they run, then they use only root-relative paths and contain no added `cd` or `$(dirname "$0")`.
14. Given `pod-inspector/deploy/up.sh`, when it builds its ConfigMap, then it includes only `pod-inspector/*.py` and `pod-inspector/index.html` and does not include files under `pod-inspector/deploy/`.
15. Given `pod-inspector/deploy/up.sh`, when it applies manifests, then it reads `pod-inspector/deploy/pod-inspector.yaml` and `pod-inspector/deploy/public.yaml`.
16. Given `aws-assist-ui/deploy/up.sh`, when it builds its ConfigMap, then it includes `aws-assist-ui/app.py`, `aws-assist-ui/graph.py`, `aws-assist-ui/index.html`, and `pod-inspector/aws.py`.
17. Given `aws-assist-ui/deploy/up.sh`, when it applies manifests, then it reads `aws-assist-ui/deploy/aws-assist-ui.yaml` and `aws-assist-ui/deploy/public.yaml`.
18. Given the tests that exercise the moved scripts, when pytest runs, then they pass with only path strings or `Path` joins updated and no assertion weakened.
19. Given `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, and `.github/workflows/gco-dev-sweep.yaml`, when any references a moved script or manifest, then it uses the new path and no workflow step `name:` has changed.
20. Given any of the scripts, manifest headers, `README.md`, `docs/settings.md`, module READMEs, `pod-inspector/audit.py`, `terraform/iam.tf`, or tests, when it references a moved file, then it uses the new path and not the old path.
21. Given `scripts/aws-cost-audit.ps1` is referenced, when the reference is inspected, then it is `tools/aws-cost-audit.ps1` and `scripts/aws-cost-audit.ps1` does not exist.
22. Given the full pytest suite, when it runs, then all existing tests pass.
23. Given `docs/` except `docs/settings.md` and `docs/repo-layout.md`, everything under `sdlc/`, and the gco repository, when the diff is inspected, then those history-as-written files are unchanged.
24. Given `terraform/*.tf`, when parsed, then no Terraform resource name, type, or configuration has changed; only path/header comments in `terraform/iam.tf` may change.
25. Given `video-streaming/`, `s3-storage/`, `db-fixture/`, and `e2e/`, when the diff is inspected, then their app code is unchanged.

## Interfaces
- New file: `tests/test_repo_paths.py` — pytest path-guard module. The approved design names the file but not individual test functions, so no callable names, parameters, or return types are specified beyond pytest discovery.
- Move these files with `git mv`; these paths are the only path-interface changes:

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

- The moved Bash scripts keep their existing invocation contract from the repository root: `bash pod-inspector/deploy/up.sh`, `bash pod-inspector/deploy/down.sh`, `bash aws-assist-ui/deploy/up.sh`, and `bash aws-assist-ui/deploy/down.sh`. Their existing parameters, required environment variables, output behaviour, and exit codes do not change.
- `tools/aws-cost-audit.ps1` is the new PowerShell script path; no PowerShell command, parameter, or return interface changes are specified.
- No function, class, method, route, JSON response, Kubernetes object name, namespace, workflow step name, or Terraform resource name is added or changed by this piece. The `pod-inspector/audit.py` change is the file comment only.

## Out of scope
- Behaviour changes; renaming workflow steps, Kubernetes object names or namespaces, or Terraform resources.
- Changing app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, or `e2e/`.
- Other repo-layout pieces or moves beyond piece 1.
- Editing history-as-written documents under `docs/` except `docs/settings.md` and `docs/repo-layout.md`, anything under `sdlc/`, or the gco repository.
- Weakening existing test assertions; path updates only.
- Rewriting approved design text in `docs/repo-layout.md` beyond what is already present.

## Open questions
- Assumption: a listed scan root or glob with no matching files is empty input, not a guard failure.
- Assumption: only statically recognisable literal `"dir" / "file"` joins in `tests/*.py` are checked; paths assembled dynamically from variables are outside this piece.
- Assumption: individual pytest function names in `tests/test_repo_paths.py` are implementation details because the approved design names only the file.
- Assumption: `docs/repo-layout.md` remains the approved design document and may still contain old paths in its move table; it is not rewritten by this piece.
