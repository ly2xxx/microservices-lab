<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tools-fix.md#fix,docs/aws-assist-tools-fix.md#facts-the-plan-must-not-guess@5930b37 -->
# Intent: AWS assist tools fix: Secret, internal-only access and UI wiring

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators running the AWS assist stack lack a clean, secure path to the tools server: it reuses another component's Secret, is exposed through a load balancer without a login of its own, and can deploy without becoming ready. The AWS assist UI is not wired to it, so admins cannot use the tools through the UI. These gaps make the server harder to trust, harder to operate, and less useful than intended.

## Outcome
The AWS assist tools server has its own deploy-managed Secret for inspector access, is reachable only from AWS assist UI pods or an admin port-forward, and its deploy fails when the pod cannot start. The AWS assist UI points at the tools MCP endpoint, and documentation/settings reflect the internal-only access and Secret sources. The affected tests describe and enforce this behavior without relying on a load balancer or old Secret wiring.

## Done when
- The tools server's `INSPECTOR_TOKEN` comes from Secret `aws-assist-tools` key `inspector_token`, filled by the deploy from `LITELLM_MASTER_KEY`; an empty token is allowed, and a token change restarts the pod.
- The tools Service is internal-only ClusterIP with port 80 to 8080 and the same selector, and a NetworkPolicy allows ingress only from AWS assist UI pods on TCP 8080; the README documents in-cluster or port-forward access rather than an NLB hostname.
- The tools deploy waits for the Deployment rollout to complete, fails if the pod cannot start, no longer prints a load balancer hostname, and ends with the in-cluster MCP URL.
- The AWS assist UI Deployment sets `ASSIST_TOOLS_URL` to the in-cluster tools MCP URL, and `docs/settings.md` records the `INSPECTOR_TOKEN` Secret source and that the manifest sets `ASSIST_TOOLS_URL`.
- The formerly pinned tests no longer assert the removed LoadBalancer/NLB or old `pod-inspector` Secret wiring, and new offline tests cover the Secret, internal-only access, rollout wait, and UI/docs wiring.
- The existing tests still pass.

## Not in scope
Adding a login to the tools server, changing its read-only tool behavior, adding new GitHub Actions secrets or variables, changing AWS assist UI behavior beyond the tools URL setting, and altering other components' networking or deployment behavior.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tools-fix.md#fix`
- `docs/aws-assist-tools-fix.md#facts-the-plan-must-not-guess`

