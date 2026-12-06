<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-4@0d3805a -->
# Intent: LiteLLM admin UI behind a restricted load balancer

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators of the LiteLLM gateway have an admin console for models, usage and keys, but the gateway is only a ClusterIP Service. Reaching `/ui` today means port-forwarding or otherwise working around the cluster boundary, which is slow and does not give a controlled way to allow only approved networks. The cost is that routine administration is awkward and operators cannot rely on a documented, restricted entry point.

## Outcome
People on allowed IPv4 networks can open `http://<host>/ui` and log in as `admin` with the master key. The console is exposed through a restricted NLB Service `litellm-ui` and matching NetworkPolicy, controlled by `LITELLM_UI_ALLOWED_CIDRS`; the same script still handles deploy and cleanup. The change most likely belongs in `kubernetes/litellm-ui.yaml`, `scripts/litellm-up.sh`, a new `scripts/sweep-litellm-ui-lb.sh`, both GitHub workflows, and the README.

## Done when
- With `LITELLM_UI_ALLOWED_CIDRS` set to comma-separated IPv4 CIDRs, `scripts/litellm-up.sh` applies Service `litellm-ui` as an NLB with `loadBalancerSourceRanges` equal to those CIDRs, applies NetworkPolicy `litellm-ui` allowing port 4000 from an `ipBlock` per CIDR, waits up to 300 s for the hostname, then prints `LiteLLM console: http://<host>/ui` and appends it to `$GITHUB_STEP_SUMMARY` when set.
- With an empty `LITELLM_UI_ALLOWED_CIDRS`, the script deletes Service and NetworkPolicy `litellm-ui`; with a malformed CIDR or `0.0.0.0/0`, it exits 2.
- Both `.github/workflows/deploy.yaml` and `.github/workflows/gco-dev.yaml` pass `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`.
- The destroy job runs `Sweep orphaned LiteLLM UI load balancer` immediately after `Sweep orphaned Kubernetes Classic ELBs`, and `scripts/sweep-litellm-ui-lb.sh` deletes NLBs tagged `kubernetes.io/service-name=llm/litellm-ui`.
- README has a `## LiteLLM console` section documenting the variable, the URL, admin login with the master key, what the UI shows (models, usage, keys), that it is plain HTTP so CIDRs must stay tight, and the `kubectl port-forward -n llm svc/litellm 4000:4000` fallback.
- `tests/test_litellm_ui.py` covers the UI manifest, script behavior, workflow wiring, sweep step and README; the existing tests still pass.

- The existing tests still pass.

## Not in scope
- TLS, a domain name, SSO, or any public/unrestricted exposure of the UI.
- Creating LiteLLM virtual keys by code.
- RDS, Karpenter, changes in `ly2xxx/gco`, or a second LiteLLM replica.
- Changes to the existing LiteLLM gateway Service or database beyond what the admin UI needs.

## Open questions
- The actual allowed CIDRs are not given; assumed they come from the repository variable `LITELLM_UI_ALLOWED_CIDRS`, with unset/empty meaning no UI load balancer and no default CIDR.
- No existing `intent.md` was supplied; assumed this is a new intent for piece 4, not a revision.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-console.md#rules-for-every-piece`
- `docs/litellm-console.md#facts-the-plan-must-not-guess`
- `docs/litellm-console.md#done`
- `docs/litellm-console.md#piece-4`

