# Build log: 013-resilient-eks-piece-3-plan-before

## Phase 1: Pin Terraform and enable state locking

- Files: `.github/workflows/deploy.yaml`, `terraform/backend.hcl`, `tests/test_eks_plan_apply.py`. PR #89.
- Verify: the phase's two tests → passed.
- Checked with Terraform 1.10.5: `terraform init -backend-config=backend.hcl` accepts `use_lockfile` (it stops only at the credential check), and `terraform validate` passes.
- Deviations: `read()` reads from the repository root (the plan's `Path(path)` depended on the working directory); a comment above `use_lockfile`; the lockfile test anchors `use_lockfile = true` to a line.

## Phase 2: Add the plan job and publish the plan

- Files: `.github/workflows/deploy.yaml`, `tests/test_eks_plan_apply.py`. PR #90.
- Verify: `python -m pytest tests/test_eks_plan_apply.py tests/test_eks_preflight.py tests/test_eks_cleanup.py -v` → 71 passed.
- Deviations:
  - The plan's YAML had no `runs-on`; the job has `runs-on: ubuntu-latest` and `timeout-minutes: 30`.
  - Diagnostics keeps piece 2's form (`if: failure() || cancelled()`, output appended to `$GITHUB_STEP_SUMMARY`); the plan's version printed nothing to the summary and would also have broken piece 2's frozen test for setup in phase 3.
  - The artifact also carries `terraform/.terraform.lock.hcl` (`include-hidden-files: true`, `if-no-files-found: error`): the lock file isn't committed (`.gitignore`), and a saved plan only applies with the provider versions it was made with.
  - The summary tests run the step's real script with a fake `terraform` and real `jq`.

## Phase 3: Apply only the downloaded plan in setup

- Files: `.github/workflows/deploy.yaml`, `tests/test_eks_plan_apply.py`, `tests/test_eks_preflight.py`, `tests/test_eks_cleanup.py`. PR #91.
- Verify: the phase's command → passed; whole pytest suite 231 passed; full feature verification against `epic/resilient-eks` PASSED. The workflow parses as YAML (jobs `plan`, `setup`, `deploy`, `destroy`).
- Deviations: `Download plan artifact` runs before `Terraform init` (so init uses the plan's lock file), and the steps list and its test follow that order; setup keeps its Diagnostics step as piece 2 built it.
- Not done here: `actionlint` (downloading it was not permitted in this session), and a real run (plan → approval → apply of the saved plan, S3 lock object).
