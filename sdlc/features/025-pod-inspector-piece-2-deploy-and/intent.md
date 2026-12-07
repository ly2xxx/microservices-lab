<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/pod-inspector.md#rules-for-every-piece,docs/pod-inspector.md#facts-the-plan-must-not-guess,docs/pod-inspector.md#done,docs/pod-inspector.md#piece-2@845d760 -->
# Intent: Pod inspector deploy and destroy

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Engineers deploying or tearing down the lab cluster currently get the pod inspector only as source files, so they must remember to install it after deployment and remove it during cleanup. A forgotten public load balancer keeps billing, and a missing inspector makes a fresh deployment harder to debug. The deploy and destroy workflows should manage the inspector as part of the cluster lifecycle.

## Outcome
The deploy workflow installs the pod inspector after the AWS Load Balancer Controller and prints where to reach it. In the `dev` profile with a token, it is exposed through an internet-facing load balancer with login behind the existing LiteLLM master key; in `production`, or without a token, it is reachable only through a printed port-forward command. The destroy workflow removes the inspector and its load balancer, and the inspector remains read-only with only `get`/`list` access.

## Done when
- The deploy workflow installs the pod inspector directly after `Install AWS Load Balancer Controller`, using the existing `LITELLM_MASTER_KEY` as the inspector token and the existing `DEPLOY_PROFILE`, with no new GitHub secret or variable.
- With `dev` and a token, the install applies the inspector resources, waits for rollout and the public hostname, prints the inspector URL and the public-exposure warning; with `production` or no token, it deletes the public service and prints the port-forward command with the reason.
- The inspector's RBAC grants only `get`/`list` on namespaces and pods and `get` on pod logs; its deployment runs non-root with a read-only root filesystem, health probes, a rendered app checksum, and no call or output contains the token.
- The destroy workflow deletes the inspector namespace and cluster-scoped RBAC after the LiteLLM delete, and sweeps its load balancer after the LiteLLM UI sweep, with the sweep honoring `SERVICE_NAME` while still defaulting to `llm/litellm-ui`.
- The piece's tests pass for the profile check, apply order and output, production/no-token behavior, checksum rendering, secret non-disclosure, destroy calls, workflow positions/env/`if:`, sweep selection, RBAC verbs and `bash -n`; the README and settings reference document the inspector and its environment.
- The existing tests still pass.

## Not in scope
Exec, shell, port-forward, deleting or restarting pods, editing anything, events, metrics, log streaming over websockets, TLS or a domain name, an image build or ECR repository, Terraform changes, `gco-dev.yaml`, and gco code. No new inspector read views or changes to the piece 1 app behavior beyond what deployment and removal require.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/pod-inspector.md#rules-for-every-piece`
- `docs/pod-inspector.md#facts-the-plan-must-not-guess`
- `docs/pod-inspector.md#done`
- `docs/pod-inspector.md#piece-2`

