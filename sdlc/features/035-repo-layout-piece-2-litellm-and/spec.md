<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-2@05b9c74 -->
## Summary

Piece 2 moves LiteLLM's manifests and scripts to `litellm/deploy/`, gco dev's manifest and scripts to `gco-dev/deploy/`, and the cluster-wide storage class to `platform/`. All workflows, scripts, manifest header comments, README, settings doc, `.gitleaksignore` comment text, and affected tests are updated to the new paths while scripts still run from the repository root. The repo-path guard and existing tests remain green, and no workflow step, Kubernetes object, namespace, Terraform resource, or app behaviour changes.

## Behaviour

1. Given the repository, when the new LiteLLM deploy files are checked, then `litellm/deploy/litellm.yaml`, `litellm/deploy/litellm-db.yaml`, `litellm/deploy/litellm-ui.yaml`, `litellm/deploy/up.sh`, and `litellm/deploy/down.sh` exist.
2. Given the repository, when the new gco dev deploy files are checked, then `gco-dev/deploy/gco-dev.yaml`, `gco-dev/deploy/up.sh`, `gco-dev/deploy/down.sh`, `gco-dev/deploy/namespace.sh`, `gco-dev/deploy/db.sh`, `gco-dev/deploy/smoke.sh`, and `gco-dev/deploy/sweep.sh` exist.
3. Given the repository, when `platform/storage-class.yaml` is checked, then it exists.
4. Given the repository, when the old moved paths are checked, then none exist: `kubernetes/litellm.yaml`, `kubernetes/litellm-db.yaml`, `kubernetes/litellm-ui.yaml`, `scripts/litellm-up.sh`, `scripts/litellm-down.sh`, `kubernetes/storage-class.yaml`, `kubernetes/gco-dev.yaml`, `scripts/gco-dev-up.sh`, `scripts/gco-dev-down.sh`, `scripts/gco-dev-namespace.sh`, `scripts/gco-dev-db.sh`, `scripts/gco-dev-smoke.sh`, and `scripts/gco-dev-sweep.sh`.
5. Given each moved file, when a local `git log --follow --format=%H -- <new-path>` check is run, then it returns at least one commit and the path is tracked at the new location.
6. Given each moved script, when its text is checked, then it contains neither `cd ` nor `$(dirname "$0")`.
7. Given each moved script, when it is run from the repository root in an offline test fixture, then it resolves every moved manifest or script input from a repository-root-relative new path.
8. Given `litellm/deploy/up.sh`, when its manifest input paths are checked, then they are `litellm/deploy/litellm-ui.yaml`, `platform/storage-class.yaml`, `litellm/deploy/litellm-db.yaml`, and `litellm/deploy/litellm.yaml`.
9. Given `gco-dev/deploy/up.sh`, when its manifest input path is checked, then it is `gco-dev/deploy/gco-dev.yaml`.
10. Given `gco-dev/deploy/down.sh` and `gco-dev/deploy/sweep.sh`, when their database-drop calls are checked, then they invoke `bash gco-dev/deploy/db.sh drop ...`.
11. Given `.github/workflows/deploy.yaml`, when its `run:` path tokens and step `name:` values are checked, then each moved-path token is the corresponding new path and no step name changed.
12. Given `.github/workflows/gco-dev.yaml`, when its `run:` path tokens and step `name:` values are checked, then each moved-path token is the corresponding new path and no step name changed.
13. Given `.github/workflows/gco-dev-sweep.yaml`, when its `run:` path and step `name:` values are checked, then it runs `bash ./gco-dev/deploy/sweep.sh` and the step name is unchanged.
14. Given the moved LiteLLM, gco dev, and storage manifest header comments, when scanned, then no old moved path literal remains and the paths named are new; specifically `litellm/deploy/litellm-ui.yaml` names `litellm/deploy/up.sh`, `litellm/deploy/litellm-db.yaml` names `gco-dev/deploy/db.sh`, and `platform/storage-class.yaml` names `litellm/deploy/up.sh` and keeps `scripts/sweep-ebs-volumes.sh`.
15. Given `README.md`, when scanned for old moved path tokens, then none remain and references that named `scripts/litellm-up.sh` use `litellm/deploy/up.sh`.
16. Given `docs/settings.md`, when scanned for old moved path tokens, then none remain and rows that named moved scripts use the new script paths.
17. Given `.gitleaksignore`, when checked, then its comment text uses `litellm/deploy/up.sh` and `gco-dev/deploy/db.sh` instead of the old script paths, and its fingerprint lines are unchanged.
18. Given `tests/test_litellm_db.py`, `tests/test_litellm_gateway.py`, `tests/test_litellm_ui.py`, `tests/test_litellm_storage.py`, `tests/test_gco_dev_platform.py`, `tests/test_gco_dev_workflow.py`, `tests/test_gco_dev_checkpoint_db.py`, `tests/test_gco_dev_sweep.py`, `tests/test_gco_dev_llm.py`, `tests/test_readme_personal_instances.py`, `tests/test_settings_doc.py`, `tests/test_cluster_autoscaler.py`, and `tests/test_deploy_workflow.py`, when scanned for old moved path literals, then none remain; they use new paths and no test function is removed, skipped, or xfailed, and no assertion condition is changed except for path strings or path joins.
19. Given any file under `tests/` that names a moved-away path, when scanned, then that old path is assembled from fragments, for example `"/".join(("scripts", "litellm-up.sh"))`, and is not a contiguous literal.
20. Given `tests/test_repo_paths.py`, when `pytest tests/test_repo_paths.py` runs offline, then it passes and reports no missing paths.
21. Given `tests/test_repo_layout_piece2.py`, when `pytest tests/test_repo_layout_piece2.py` runs offline, then it asserts the new and old path state for every file moved in this piece.
22. Given `tests/test_repo_layout_piece1.py` and `tests/test_repo_layout_moves.py`, when the change is diffed and the suite runs, then those files are unchanged and pass.
23. Given the moved Kubernetes manifests, when their `metadata.name` and `metadata.namespace` values are checked, then they are unchanged from the pre-move files.
24. Given `terraform/`, when the change is diffed, then no Terraform resource, variable, output, provider, or module file changes.
25. Given `video-streaming/`, `s3-storage/`, `db-fixture/`, and `e2e/`, when the change is diffed, then no file under those directories changes.
26. Given the whole repository, when the full pytest suite runs offline without network access, secrets, or manual steps, then all existing tests and the new layout test pass.

## Interfaces

**Moved files**

| Old path | New path |
|---|---|
| `kubernetes/litellm.yaml` | `litellm/deploy/litellm.yaml` |
| `kubernetes/litellm-db.yaml` | `litellm/deploy/litellm-db.yaml` |
| `kubernetes/litellm-ui.yaml` | `litellm/deploy/litellm-ui.yaml` |
| `scripts/litellm-up.sh` | `litellm/deploy/up.sh` |
| `scripts/litellm-down.sh` | `litellm/deploy/down.sh` |
| `kubernetes/storage-class.yaml` | `platform/storage-class.yaml` |
| `kubernetes/gco-dev.yaml` | `gco-dev/deploy/gco-dev.yaml` |
| `scripts/gco-dev-up.sh` | `gco-dev/deploy/up.sh` |
| `scripts/gco-dev-down.sh` | `gco-dev/deploy/down.sh` |
| `scripts/gco-dev-namespace.sh` | `gco-dev/deploy/namespace.sh` |
| `scripts/gco-dev-db.sh` | `gco-dev/deploy/db.sh` |
| `scripts/gco-dev-smoke.sh` | `gco-dev/deploy/smoke.sh` |
| `scripts/gco-dev-sweep.sh` | `gco-dev/deploy/sweep.sh` |

**Path substitutions used by references**

- `scripts/litellm-up.sh` becomes `litellm/deploy/up.sh`.
- `scripts/litellm-down.sh` becomes `litellm/deploy/down.sh`.
- `kubernetes/litellm.yaml` becomes `litellm/deploy/litellm.yaml`.
- `kubernetes/litellm-db.yaml` becomes `litellm/deploy/litellm-db.yaml`.
- `kubernetes/litellm-ui.yaml` becomes `litellm/deploy/litellm-ui.yaml`.
- `kubernetes/storage-class.yaml` becomes `platform/storage-class.yaml`.
- `kubernetes/gco-dev.yaml` becomes `gco-dev/deploy/gco-dev.yaml`.
- `scripts/gco-dev-up.sh` becomes `gco-dev/deploy/up.sh`.
- `scripts/gco-dev-down.sh` becomes `gco-dev/deploy/down.sh`.
- `scripts/gco-dev-namespace.sh` becomes `gco-dev/deploy/namespace.sh`.
- `scripts/gco-dev-db.sh` becomes `gco-dev/deploy/db.sh`.
- `scripts/gco-dev-smoke.sh` becomes `gco-dev/deploy/smoke.sh`.
- `scripts/gco-dev-sweep.sh` becomes `gco-dev/deploy/sweep.sh`.

**Files whose path references change**

- `.github/workflows/deploy.yaml`
- `.github/workflows/gco-dev.yaml`
- `.github/workflows/gco-dev-sweep.yaml`
- `litellm/deploy/up.sh`
- `litellm/deploy/down.sh`
- `litellm/deploy/litellm.yaml`
- `litellm/deploy/litellm-db.yaml`
- `litellm/deploy/litellm-ui.yaml`
- `platform/storage-class.yaml`
- `gco-dev/deploy/gco-dev.yaml`
- `gco-dev/deploy/up.sh`
- `gco-dev/deploy/down.sh`
- `gco-dev/deploy/namespace.sh`
- `gco-dev/deploy/db.sh`
- `gco-dev/deploy/smoke.sh`
- `gco-dev/deploy/sweep.sh`
- `README.md`
- `docs/settings.md`
- `.gitleaksignore` comment text only; fingerprint lines do not change
- `tests/test_litellm_db.py`
- `tests/test_litellm_gateway.py`
- `tests/test_litellm_ui.py`
- `tests/test_litellm_storage.py`
- `tests/test_gco_dev_platform.py`
- `tests/test_gco_dev_workflow.py`
- `tests/test_gco_dev_checkpoint_db.py`
- `tests/test_gco_dev_sweep.py`
- `tests/test_gco_dev_llm.py`
- `tests/test_readme_personal_instances.py`
- `tests/test_settings_doc.py` (`DEPLOY_YAML`, `GCO_UP`)
- `tests/test_cluster_autoscaler.py`
- `tests/test_deploy_workflow.py` (`DEPLOYMENT_SCRIPTS`)

**New test module**

- `tests/test_repo_layout_piece2.py` (new pytest module; no exported callable API is required by the approved design).

**Unchanged callable interfaces**

- `tests/test_repo_paths.py` keeps `find_missing_paths(repo_root) -> list[tuple[str, str]]`, `missing_paths_message(missing) -> str`, and `test_repo_paths_exist` unchanged.
- Moved shell scripts keep their existing CLI arguments and environment-variable contracts; their invocation interface is from the repository root as `bash <new-path>`.
- Workflow step `name:` values do not change; only `run:` path tokens change.

## Out of scope

- Behaviour changes, including shell script argument or environment-variable semantics.
- Renaming workflow steps, Kubernetes object names, Kubernetes namespaces, Terraform resources, or app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, or `e2e/`.
- Moving or editing files not listed in the move table; piece 1 files, piece 1 layout tests, and piece 1 guard behaviour remain unchanged.
- Editing history documents under `docs/` other than `docs/settings.md` and `docs/repo-layout.md`; editing anything under `sdlc/`; editing the gco repository.
- Changing `.gitleaksignore` fingerprint lines; only its comment text is updated.
- Weakening, deleting, skipping, or xfailing tests.
- Any network access, secrets, or manual steps in the tests.

## Open questions

None.
