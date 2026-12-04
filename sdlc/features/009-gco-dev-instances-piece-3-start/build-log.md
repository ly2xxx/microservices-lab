# Build log: 009-gco-dev-instances-piece-3-start

## Phase 1: Smoke script

- Files: `scripts/gco-dev-smoke.sh`, `tests/test_gco_dev_workflow.py`. PR #56.
- Verify: `python -m pytest tests/test_gco_dev_workflow.py -v` → 5 passed.
- Deviations: header comment added to the script; the sleep is capped at the remaining time with one arithmetic expression.

## Phase 2: Dispatch workflow, common steps, and down

- Files: `.github/workflows/gco-dev.yaml`, `tests/test_gco_dev_workflow.py`. PR #57.
- Verify: `python -m pytest tests/test_gco_dev_workflow.py -v` → 15 passed.
- Deviations: input descriptions and a header comment added; `options: [up, down]` is written as a flow list (the test checks that form); a `job_env` helper reads the job-level `env:` block.

## Phase 3: Up build, start, wait, and smoke

- Files: `.github/workflows/gco-dev.yaml`, `tests/test_gco_dev_workflow.py`. PR #58.
- Verify: `python -m pytest tests/test_gco_dev_workflow.py -v` → 25 passed.
- Deviations: validation errors use `::error::` annotations; the TTL message says "from 1 to 72"; the three settings are written to `$GITHUB_ENV` in one `{ ... }` group.

## Phase 4: Up summary and secret audit

- Files: `.github/workflows/gco-dev.yaml`, `tests/test_gco_dev_workflow.py`. PR #59.
- Verify: `python -m pytest tests/test_gco_dev_workflow.py -v` → 31 passed; whole pytest suite 139 passed; full feature verification against `epic/gco-dev-instances` PASSED.
- Deviations:
  - The plan's one-line `run: echo "gco dev instance destroyed: ${NAMESPACE}" >> …` (phase 2) is not valid YAML (`: ` inside a plain scalar), so GitHub would have rejected the whole workflow. It is now a `run: |` block, and `test_workflow_is_valid_yaml` parses the file with PyYAML (skipped where PyYAML is missing).
  - `test_secrets_expressions_are_only_in_env_blocks` also pins the number of `secrets.` lines (7).
- Not testable here: a real dispatch (credentials through `env.`, ECR push, the LoadBalancer, GNU `date -d`).
