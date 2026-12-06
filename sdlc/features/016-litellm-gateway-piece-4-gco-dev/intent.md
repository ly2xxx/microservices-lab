<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-4@cb9f994 -->
# Intent: gco dev uses the LiteLLM gateway

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Developers' gco dev instances do not use the private LiteLLM gateway, so the gateway path is not exercised during development and a developer has no explicit, safe way to choose direct Ollama instead. This lets gateway problems surface later and makes dev instances differ from the intended default path.

## Outcome
The gco dev workflow (`.github/workflows/gco-dev.yaml`) offers an `llm` input with `litellm` or `direct`, defaulting to `litellm`. In `litellm` mode it refuses to start unless the LiteLLM deployment exists, supplies the gateway key and base URL to the instance, and omits the direct Ollama key; in `direct` mode it keeps today's environment. The start script (`scripts/gco-dev-up.sh`) can write optional `LITELLM_API_KEY` and `LITELLM_BASE_URL` settings into `secrets.toml`, and the run summary states which route was used.

## Done when
- The gco dev workflow exposes an `llm` choice of `litellm` or `direct`, defaulting to `litellm`.
- Choosing `litellm` fails preflight unless `kubectl get deployment litellm -n llm` succeeds, with a message to deploy the gateway or use `llm: direct`.
- Choosing `litellm` passes `LITELLM_API_KEY` from `secrets.LITELLM_MASTER_KEY` and `LITELLM_BASE_URL=http://litellm.llm.svc.cluster.local:4000`, and passes no `OLLAMA_API_KEY`; choosing `direct` keeps today's environment.
- The run summary says whether the instance uses LiteLLM or direct Ollama.
- `scripts/gco-dev-up.sh` writes optional `LITELLM_API_KEY` and `LITELLM_BASE_URL` to `secrets.toml` and validates them like the other settings, with `tests/test_gco_dev_llm.py` covering this.
- The existing tests still pass.

## Not in scope
- Changing the LiteLLM gateway deployment or its configuration.
- Changing gco's direct Ollama code path or default models.
- Changing production secrets.
- Adding a LiteLLM database, virtual keys, or a public LiteLLM endpoint.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-gateway.md#rules-for-every-piece`
- `docs/litellm-gateway.md#facts-the-plan-must-not-guess`
- `docs/litellm-gateway.md#done`
- `docs/litellm-gateway.md#piece-4`

