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
