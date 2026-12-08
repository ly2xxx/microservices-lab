# Build log: 035-repo-layout-piece-2-litellm-and

Planned twice. The first plan's phase 2 compared files with this feature's `sdlc/.../approved` tag in tests, which a
later clone lacks and piece 3 would break (it edits `terraform/iam.tf` comments). The design now says tests read the
working tree only (#267), and the plan was re-written (issue #268) before anything was built.

## Phase 1: Move piece-2 files and update all references

- Files: the 13 `git mv` moves (`litellm/deploy/`, `gco-dev/deploy/`, `platform/storage-class.yaml`),
  `.github/workflows/deploy.yaml`, `gco-dev.yaml`, `gco-dev-sweep.yaml`, `README.md`, `docs/settings.md`,
  `.gitleaksignore` (comments only), the moved scripts' and manifests' path references, the affected tests
  (`test_litellm_db`, `_gateway`, `_ui`, `_storage`, `test_gco_dev_platform`, `_workflow`, `_checkpoint_db`, `_sweep`,
  `_llm`, `test_readme_personal_instances`, `test_settings_doc`, `test_cluster_autoscaler`), new
  `tests/test_repo_layout_piece2.py` (PR #269).
- Verify: the plan's block — passed (449 tests; 13 renames; frozen files, out-of-scope folders, step names and
  `.gitleaksignore` fingerprints unchanged). Whole suite: 863.
- Deviations: `tests/test_deploy_workflow.py` named none of the moved paths (unchanged); `tests/test_litellm_storage.py`
  is changed (it named `litellm/deploy/down.sh`'s old path). Beyond literal paths and joins: `tests/test_litellm_ui.py` found the LiteLLM steps by the substring
  `"litellm-up.sh"`, now `"litellm/deploy/up.sh"` (else the check would match nothing); `tests/test_gco_dev_llm.py`'s
  `run:` regex escapes the new path; `tests/test_litellm_gateway.py`'s temporary repository creates `litellm/deploy/`
  instead of `scripts/`; `gco-dev/deploy/smoke.sh`'s usage comment names its new path.

## Phase 2: Pin headers, workflows, docs, and old-path fragments

- Files: `tests/test_repo_layout_piece2.py` (PR #270).
- Verify: the plan's block — passed (96 tests; production files untouched). Whole suite: 868.
- Deviations: `test_piece2_manifest_headers_use_new_paths` pins the file name `sweep-ebs-volumes.sh` in
  `platform/storage-class.yaml`, not `scripts/sweep-ebs-volumes.sh` as the plan says: piece 3 moves that script, and
  earlier pieces' layout tests stay unchanged.
- Not testable here: a real Deploy, gco dev run and sweep with the moved scripts (closing checklist).
