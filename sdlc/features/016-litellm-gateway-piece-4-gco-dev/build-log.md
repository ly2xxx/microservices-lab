# Build log: 016-litellm-gateway-piece-4-gco-dev

## Before the phases

- The frozen `tests/test_gco_dev_workflow.py::test_secrets_expressions_are_only_in_env_blocks` asserted exactly 7
  lines mention `secrets.`, so any gateway route (which must read `secrets.LITELLM_MASTER_KEY`) would fail it.
  Fixed on the epic branch (#116, outside this plan's targets) and merged into this feature: the test still
  requires every secret expression to sit in an `env:` block, and now limits the secrets read to a named set
  (today's six plus `LITELLM_MASTER_KEY`) instead of counting lines.

## Phase 1: Add optional LiteLLM settings to gco-dev-up

- Files: `scripts/gco-dev-up.sh`, `tests/test_gco_dev_llm.py` (PR #117).
- Verify: `python -m pytest tests/test_gco_dev_llm.py tests/test_gco_dev_platform.py -v` — passed (77).
- Deviations:
  - The test's made-up key values are built at runtime (`"-".join(...)`) so gitleaks does not read them as
    keys (piece 3's scan flagged literal ones). The plan named `master-key` / `super-secret-value`.
  - `EXPIRES_AT` in the helper is Unix seconds (`1893456000`), as the workflow writes it, not the plan's ISO date.
  - The fake `kubectl` records `<n>.args` and `<n>.stdin` as planned; the secrets test also checks the key is
    written while not printed.

## Phase 2: Route the gco dev workflow through LiteLLM or direct Ollama

- Files: `.github/workflows/gco-dev.yaml`, `tests/test_gco_dev_llm.py` (PR #118).
- Verify: `python -m pytest tests/test_gco_dev_llm.py tests/test_gco_dev_platform.py tests/test_gco_dev_workflow.py -v` — passed (120).
- Deviations (the code wins):
  - Conditions use `inputs.llm` like every other step here (`inputs.action`), not `github.event.inputs.llm`.
    The gateway steps run on `inputs.llm != 'direct'`, so a dispatch without the input takes the default
    route (behaviour 2) instead of starting no instance.
  - The kubeconfig step is `Update kubeconfig` (the plan said `Update kubeconfig for EKS`). The preflight sits
    right after `Validate up inputs`, so a missing gateway fails before the gco image is built; it prints
    `::error::…deploy the gateway or use llm: direct`.
  - The input is written `options: [litellm, direct]`, matching the existing `action` input's style.
  - The route lines are inside the existing summary's `{ … } >> "$GITHUB_STEP_SUMMARY"` group, not a separate append.
  - Extra tests: the preflight and summary run blocks are executed (fake `kubectl`, temp summary file), and
    exactly one start step runs per route.
- Not testable here: a real dispatch on EKS (gateway present or absent, and gco reading through it).
