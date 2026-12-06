# Build log: 017-litellm-console-piece-1-gco-dev

## Phase 1: Gateway apply path and manifest

- Files: `scripts/litellm-up.sh`, `kubernetes/litellm.yaml`, `tests/test_litellm_gateway.py` (PR #124).
- Verify: `python -m pytest tests/test_litellm_gateway.py -v` — passed (27).
- Deviations: none in behaviour. The order test asserts all seven calls by position; the checksum test
  covers a model change and a key change (key built at runtime for gitleaks); the existing model-override
  test finds the manifest call by content instead of position 0, since the namespace now comes first.

## Phase 2: gco dev gateway route

- Files: `.github/workflows/gco-dev.yaml`, `tests/test_gco_dev_llm.py`, `tests/test_gco_dev_workflow.py` (PR #125).
- Verify: `python -m pytest tests/test_gco_dev_llm.py tests/test_gco_dev_workflow.py -v` — passed.
- Deviations:
  - `Check instance reaches LiteLLM` uses a one-line `python -c '…'`. The plan's multi-line Python had
    lines at column 0 inside the `run: |` block, which ends the YAML block scalar. A test compiles the
    one-liner.
  - The secret-guard test also covers a dispatch with no `llm` value (takes the gateway route).
- Extra: `test_reach_check_python_is_valid`.

## Phase 3: Personal instance documentation

- Files: `README.md`, `tests/test_readme_personal_instances.py` (PR #126).
- Verify: `python -m pytest tests/test_readme_personal_instances.py -v` — passed.
- Deviations: the plan's README bullet said the `llm` default is `direct`; the workflow's default is
  `litellm`, so the README says `litellm` (default) and a test pins it. Added a bullet that the
  `gco_ref` must include `llm_route.py`.
- Not testable here: a real `gco dev` run on EKS (gateway deployed by the run, the reach check).
