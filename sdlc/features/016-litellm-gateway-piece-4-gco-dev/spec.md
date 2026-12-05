<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-4@494c7b8 -->
## Summary
The gco dev workflow gains an `llm` route input defaulting to `litellm`, with a deployment preflight and gateway environment injection for that route. `scripts/gco-dev-up.sh` accepts optional `LITELLM_API_KEY` and `LITELLM_BASE_URL` and writes them to `secrets.toml`, and the run summary reports whether the instance uses LiteLLM or direct Ollama.

## Behaviour
1. Given the gco dev workflow, when its inputs are inspected, then it exposes a choice input named `llm` with allowed values `litellm` and `direct` and default `litellm`.
2. Given a gco dev run where the `llm` input is omitted, when the workflow selects the route, then the selected route is `litellm`.
3. Given a gco dev run with `llm: litellm`, when preflight runs, then it executes `kubectl get deployment litellm -n llm`.
4. Given a gco dev run with `llm: litellm` and `kubectl get deployment litellm -n llm` fails, when preflight runs, then the workflow fails before starting the instance and the failure output contains `deploy the gateway or use` and `llm: direct`.
5. Given a gco dev run with `llm: direct`, when the workflow runs, then the preflight is skipped and a missing `litellm` deployment does not fail the run.
6. Given a gco dev run with `llm: litellm`, when the start step environment is rendered, then `LITELLM_API_KEY` is sourced from `secrets.LITELLM_MASTER_KEY`.
7. Given a gco dev run with `llm: litellm`, when the start step environment is rendered, then `LITELLM_BASE_URL` is exactly `http://litellm.llm.svc.cluster.local:4000`.
8. Given a gco dev run with `llm: litellm`, when the start step environment is rendered, then it does not contain `OLLAMA_API_KEY`.
9. Given a gco dev run with `llm: direct`, when the start step environment is rendered, then it keeps the existing direct environment and does not add `LITELLM_API_KEY` or `LITELLM_BASE_URL`.
10. Given a gco dev run with `llm: litellm`, when the run completes, then the run summary states that the instance uses LiteLLM and not direct Ollama.
11. Given a gco dev run with `llm: direct`, when the run completes, then the run summary states that the instance uses direct Ollama and not LiteLLM.
12. Given `scripts/gco-dev-up.sh` runs with `LITELLM_API_KEY` and `LITELLM_BASE_URL` unset or empty, when it writes `secrets.toml`, then it does not fail for them and includes neither setting.
13. Given `scripts/gco-dev-up.sh` runs with non-empty `LITELLM_API_KEY`, when it writes `secrets.toml`, then the content contains `LITELLM_API_KEY = "<value>"`.
14. Given `scripts/gco-dev-up.sh` runs with non-empty `LITELLM_BASE_URL`, when it writes `secrets.toml`, then the content contains `LITELLM_BASE_URL = "<value>"`.
15. Given `LITELLM_API_KEY` contains a double quote, backslash, line feed, or carriage return, when `scripts/gco-dev-up.sh` runs, then it exits `2` before invoking `kubectl` and prints `LITELLM_API_KEY must not contain a double quote, backslash or line break`.
16. Given `LITELLM_BASE_URL` contains a double quote, backslash, line feed, or carriage return, when `scripts/gco-dev-up.sh` runs, then it exits `2` before invoking `kubectl` and prints `LITELLM_BASE_URL must not contain a double quote, backslash or line break`.
17. Given `scripts/gco-dev-up.sh` runs with `LITELLM_API_KEY` set, when it produces output, then the secret value is not printed to stdout or stderr.
18. Given the existing gco dev tests in `tests/test_gco_dev_platform.py` and `tests/test_gco_dev_workflow.py`, when they are run unchanged, then they pass.

## Interfaces
No production function signatures or return types change. The new interface surface is:

**`.github/workflows/gco-dev.yaml`**
- Input `llm`: `type: choice`; options `litellm`, `direct`; default `litellm`.
- Preflight step: run only for `llm == 'litellm'`; command `kubectl get deployment litellm -n llm`; non-zero exit fails the job with text containing `deploy the gateway or use` and `llm: direct`.
- Start step environment:
  - `llm == 'litellm'`: `LITELLM_API_KEY: ${{ secrets.LITELLM_MASTER_KEY }}`; `LITELLM_BASE_URL: http://litellm.llm.svc.cluster.local:4000`; no `OLLAMA_API_KEY`.
  - `llm == 'direct'`: existing direct environment; no `LITELLM_API_KEY` or `LITELLM_BASE_URL`.
- Run summary: write to `$GITHUB_STEP_SUMMARY`; text contains `LiteLLM` for `litellm` and `direct Ollama` for `direct`.

**`scripts/gco-dev-up.sh`**
- Required env unchanged: `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN`.
- Optional env added: `LITELLM_API_KEY`, `LITELLM_BASE_URL`.
- Validation: add both names to the existing quote/backslash/line-break check; an invalid value exits `2` before any `kubectl` call with `<name> must not contain a double quote, backslash or line break` on stderr.
- `secrets.toml`: when non-empty, include `LITELLM_API_KEY = "${LITELLM_API_KEY}"` and/or `LITELLM_BASE_URL = "${LITELLM_BASE_URL}"`; when unset or empty, include neither.

**`tests/test_gco_dev_llm.py`**
- New pytest module covering the workflow input, preflight, start-step environment, summary, `secrets.toml` content, and validation behaviour above, without network access, secrets, or manual steps.

## Out of scope
- Changing `kubernetes/litellm.yaml`, `scripts/litellm-up.sh`, or the LiteLLM gateway deployment/configuration.
- Changing gco application code (`llm_route.py`, `league_scorecard.py`, `ai_summary.py`) or default models.
- Changing the direct Ollama code path or its models.
- Changing production secrets or adding any new secret beyond reading `secrets.LITELLM_MASTER_KEY`.
- Adding a LiteLLM database, virtual keys, or a public LiteLLM endpoint.
- Changing `kubernetes/gco-dev.yaml` or the down/sweep/namespace/smoke scripts.
- Changing Terraform, Cluster Autoscaler, `.github/workflows/deploy.yaml`, or other workflows.
- Making `LITELLM_API_KEY` or `LITELLM_BASE_URL` required in `scripts/gco-dev-up.sh`.
- Editing existing test assertions; only adding `tests/test_gco_dev_llm.py` while keeping existing tests passing.

## Open questions
None
