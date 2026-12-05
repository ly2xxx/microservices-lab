<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-3@5623867 -->
# Intent: Private LiteLLM gateway for gco dev instances

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
gco dev instances need a private in-cluster LiteLLM endpoint that they can call using the cluster’s standard model aliases and master key. Without it, the LiteLLM route added for gco has no gateway to target in this cluster, so dev instances cannot use the intended private path. This leaves the cluster without the controlled, network-restricted model endpoint described by the approved design.

## Outcome
Once this is done, the cluster runs a private LiteLLM gateway in the `llm` namespace, with `scorecard-vision` and `summary` aliases, a ClusterIP endpoint on port 4000, and ingress limited to `gco-dev` namespaces and `llm` itself. The gateway is defined in `kubernetes/litellm.yaml`, applied by `scripts/litellm-up.sh`, deployed from `.github/workflows/deploy.yaml` after `Deploy to EKS`, and covered by `tests/test_litellm_gateway.py`. The gateway is optional: when `LITELLM_MASTER_KEY` is empty, the deploy step prints a notice and skips.

## Done when
- `kubernetes/litellm.yaml` defines the `llm` Namespace; a ConfigMap with the `scorecard-vision` and `summary` aliases; a one-replica Deployment using the pinned LiteLLM image with args `--config /app/config.yaml --port 4000`; a ClusterIP Service on port 4000; and a NetworkPolicy allowing ingress on 4000 only from namespaces labelled `app.kubernetes.io/part-of: gco-dev` and from `llm` itself.
- The LiteLLM Deployment mounts `litellm-config` read-only at `/app/config.yaml`, uses an emptyDir at `/tmp`, runs the pod as non-root, sets the container to a read-only root filesystem without privilege escalation, requests 100m/1Gi, limits memory to 1536Mi, and defines readiness and liveness probes.
- `scripts/litellm-up.sh` requires `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`, applies the Secret and manifest with model aliases defaulting to `gemma4:31b-cloud`, waits for rollout, smoke-tests `/health/liveliness` from a short-lived pod in `llm`, and never prints the keys.
- `.github/workflows/deploy.yaml` has a `Deploy LiteLLM gateway` step after `Deploy to EKS`, passes the two repo secrets in `env:`, and when `LITELLM_MASTER_KEY` is empty prints a notice and skips.
- `tests/test_litellm_gateway.py` passes.
- The existing tests still pass.

## Not in scope
- A LiteLLM database or virtual keys.
- A public LiteLLM endpoint.
- Karpenter or EKS Auto Mode.
- Changing gco’s default models or production secrets.

## Open questions
- The manifest uses `${LITELLM_SCORECARD_MODEL}` and `${LITELLM_SUMMARY_MODEL}`, while the script says models default to `gemma4:31b-cloud`; assume `scripts/litellm-up.sh` reads those two environment variables and uses the defaults when they are unset.
- The deploy step is said to pass “the two repo secrets” in `env:`; assume their names are `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-gateway.md#rules-for-every-piece`
- `docs/litellm-gateway.md#facts-the-plan-must-not-guess`
- `docs/litellm-gateway.md#done`
- `docs/litellm-gateway.md#piece-3`

