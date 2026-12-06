# Build log: 021-scorecard-approval-piece-4-checkpoint-da

## Before the phases' hand-back

- `tests/test_gco_dev_platform.py::test_down_deletes_namespace_idempotently` pinned `gco-dev-down.sh`'s exact
  kubectl calls, and the file is frozen in every phase. Fixed on the epic branch (#157, outside this plan's
  targets) and merged into this feature: it ignores read-only `get` probes and still requires exactly one
  `delete`, of the namespace, last.

## Phase 1: Checkpoint database helper and network policy

- Files: `scripts/gco-dev-db.sh`, `kubernetes/litellm-db.yaml`, `tests/test_gco_dev_checkpoint_db.py`,
  `tests/test_litellm_db.py` (PR #154).
- Verify: `python -m pytest tests/test_gco_dev_checkpoint_db.py tests/test_litellm_db.py -v` — passed.
- Deviations:
  - The guarded statements use `format('CREATE ROLE %I', …)` / `format('CREATE DATABASE %I OWNER %I', …)` with
    `\gexec`. The SQL was run against a local Postgres 16: create twice (idempotent, password reset), the role logs
    in to its own database, drop removes both.
  - PyYAML isn't installed in the pipeline's environment: the YAML-parsing policy test uses
    `pytest.importorskip("yaml")`, and a text test always runs (the first Phase check failed on the import).
  - Extra tests: create fails (no URL) when psql fails; more invalid arguments rejected.

## Phase 2: Provision checkpoint database in the up path

- Files: `.github/workflows/gco-dev.yaml`, `scripts/gco-dev-up.sh`, `tests/test_gco_dev_checkpoint_db.py`,
  `tests/test_gco_dev_workflow.py` (PR #155).
- Verify: `python -m pytest tests/test_gco_dev_checkpoint_db.py tests/test_gco_dev_workflow.py tests/test_gco_dev_llm.py -v` — passed.
- Deviations (design wins): `Create gco checkpoint database` runs on the gateway route only
  (`inputs.action == 'up' && inputs.llm != 'direct'`), and the two settings go to `Start or update gco dev instance
  with LiteLLM` only. The plan's `inputs.action == 'up'` alone would run the step on `llm: direct`, where there may
  be no Postgres, and fail every direct run. A test checks the direct start step gets neither setting.

## Phase 3: Drop checkpoint database on teardown and document the secret

- Files: `scripts/gco-dev-down.sh`, `scripts/gco-dev-sweep.sh`, `README.md`, `tests/test_gco_dev_checkpoint_db.py`,
  `tests/test_gco_dev_sweep.py` (PR #156).
- Verify: `python -m pytest tests/test_gco_dev_checkpoint_db.py tests/test_gco_dev_sweep.py -v` — passed.
- Deviations:
  - The drop only warns on failure (`|| echo "warning: …" >&2`): both scripts run with `set -e`, so a failed drop
    would have stopped `down` before deleting the namespace and aborted the hourly sweep. Tests cover both.
  - In the sweep the drop runs with `</dev/null`, so nothing it runs can consume the loop's namespace list (a test
    with two namespaces caught a fake doing exactly that).
  - README: one more bullet saying a `litellm` run creates the database and `down`/the sweep drop it.
- Not testable here: `kubectl exec` into the real `litellm-db` pod, the VPC CNI admitting gco dev namespaces on
  5432, and a gco dev instance submitting and approving a scorecard.

## After the pipeline's security scan

- gitleaks flagged the made-up test password `"0123456789abcdef" * 3` (`tests/test_gco_dev_checkpoint_db.py:14`,
  commit `c8251b5`) as a generic API key. False positive: its fingerprint is in `.gitleaksignore`, added on the epic
  branch (outside this plan's targets) and merged into this feature.
