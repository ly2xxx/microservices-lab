# Build log: 008-gco-dev-instances-piece-2-platform

## Phase 1: Terraform platform settings and verify-cluster parameterization

- Files: `terraform/variables.tf`, `terraform/kubernetes-cluster.tf`, `terraform/container-registry.tf`, `scripts/verify-cluster.sh`, `tests/test_gco_dev_platform.py`. PR #48.
- Verify: `python -m pytest tests/test_gco_dev_platform.py -v` → 6 passed.
- Deviations: the verify-cluster tests compare the ordered list of `--repository-names` values (stricter than "contains"). Terraform was not run here (no `terraform` binary); the changes are the plan's text.

## Phase 2: Namespace helper and parameterized gco manifest

- Files: `scripts/gco-dev-namespace.sh`, `kubernetes/gco-dev.yaml`, `tests/test_gco_dev_platform.py`. PR #49.
- Verify: `python -m pytest tests/test_gco_dev_platform.py -v` → 18 passed (after installing `gettext-base` for `envsubst` locally; GitHub runners have it).
- Deviations: header comments added to the script and manifest; `manifest_documents` splits on `\n---` and keeps documents with a `kind:`; the length tests assert exact results (`== 63`, and `"gco-" + "a" * 58` after the trailing `-` is removed).

## Phase 3: Up/down scripts and fake-kubectl coverage

- Files: `scripts/gco-dev-up.sh`, `scripts/gco-dev-down.sh`, `tests/test_gco_dev_platform.py`. PR #51.
- Verify: `python -m pytest tests/test_gco_dev_platform.py -v` → 49 passed; the existing-tests command → passed.
- Deviations:
  - The fake `kubectl` reads its stdin first and takes its call index under a file lock: in `create ... | apply` both start together, and numbering at start made the order random.
  - Scripts run with `stdin=DEVNULL`; header comments added to both scripts.
  - The existing `tests/test_deploy_workflow.py::test_deploy_job_runs_playwright_e2e_checks_after_seed` already failed on the base (bc2eb8d on main moved `npx playwright test` into a `run: |` block). Fixed on `epic/gco-dev-instances` (PR #50) and merged into this feature branch, outside this plan's targets.

## After the pipeline's security scan

- The scan failed on KSV-0014 (HIGH): container `gco` didn't set `readOnlyRootFilesystem`. `kubernetes/gco-dev.yaml` now sets `readOnlyRootFilesystem: true` and `allowPrivilegeEscalation: false` on the container and on a new init container `seed-backup`, which copies the image's `/app/backup/` (the seed data) into an emptyDir mounted at `/app/backup`; `/tmp` is an emptyDir too. gco writes only to `data/`, `backup/` (backups and admin uploads) and temporary files.
- Checked by running Streamlit as `nobody` on the image's files with only `data/`, `backup/` and a temp folder writable: `/`, League, Cup, API Data and Scorecard Lab load with no exceptions and `data/` is seeded from `backup/`.
- Tests: `test_rendered_manifest_root_filesystem_is_read_only` and `test_rendered_manifest_seeds_backup_from_the_image` (51 passed).
