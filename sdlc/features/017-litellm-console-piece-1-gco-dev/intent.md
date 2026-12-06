<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#piece-1@97ff5f1 -->
# Intent: gco dev deploys the LiteLLM gateway

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators using personal `gco dev` instances with `llm: litellm` need the LiteLLM gateway to exist and be current before their instance starts, but today they can start against a missing or stale gateway or discover missing secrets or unsupported source refs only after a slow run. The cost is failed or misleading instance runs, manual gateway upkeep, and instances that appear healthy while unable to reach LiteLLM.

## Outcome
Once done, a `gco dev` run with `llm: litellm` either starts only after the LiteLLM gateway has been deployed or updated and the instance has been shown to reach it, or stops early with an actionable error explaining why the instance could not use the gateway. The gateway rollout also reacts to changed keys or models, and the personal gco instance documentation reflects this route.

## Done when
- A gateway-route `gco dev` run blocks early with the specified missing-secret guidance when either repository secret is empty, and with the specified unsupported-source guidance when the selected `gco` source has no `llm_route.py`.
- A gateway-route run deploys or updates the gateway after checkout and, after the instance smoke test, verifies the instance can reach the gateway; failure exits 1 with the specified instance-cannot-reach error.
- The gateway apply path creates the `llm` namespace, applies the Secret before the manifest, uses a unique healthcheck pod per run, and waits for rollout; a changed key or model changes the config checksum and rolls the pods.
- The gateway Deployment has the required startup probe and checksum/config annotation, and the README’s personal gco instances section documents the `llm` input, gateway deployment, and two repository secrets.
- The gateway tests cover the new apply order, unique healthcheck pod, checksum behavior, startup probe, replacement workflow checks, and allowed `LITELLM_OLLAMA_API_KEY` secret.
- The existing tests still pass.

## Not in scope
- TLS or a domain name for the UI, SSO, LiteLLM virtual keys created by code, RDS, changes in `ly2xxx/gco`, Karpenter, or a second LiteLLM replica.
- The database, UI Service, and any LiteLLM console piece beyond this gateway-deployment piece.
- Changes to the `llm: direct` route.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-console.md#rules-for-every-piece`
- `docs/litellm-console.md#facts-the-plan-must-not-guess`
- `docs/litellm-console.md#piece-1`

