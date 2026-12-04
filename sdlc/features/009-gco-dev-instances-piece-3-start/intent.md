<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-3@d925f10 -->
# Intent: gco dev instances piece 3 — start and stop workflow

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Developers with write access to microservices-lab need a personal gco instance to try changes without touching production league data. Starting one currently requires knowing the namespace rules, image tag, expiry, required secrets and cluster workflow, and stopping one is a separate manual chore. That costs time and makes it easy to leave an instance running or expose secrets. A single per-developer start/stop workflow removes that friction while keeping dev data isolated.

## Outcome
Once this is done, a developer can dispatch one GitHub Actions workflow to start or update their own gco dev instance and receive a usable URL, or destroy it. Starting validates the requested lifetime and required admin secret, builds the desired gco image into ECR, creates only that developer's namespaced instance with the approved expiry and owner labels, waits for a LoadBalancer endpoint, smoke-tests it, and reports the URL, namespace, gco ref/commit, expiry, admin access hint and destroy instructions. Destroying removes that namespace and reports one line. Secrets are never printed in logs or job summaries.

## Done when
- A developer can dispatch `.github/workflows/gco-dev.yaml` with `action` (`up`/`down`, default `up`), `gco_ref` (default `main`) and `ttl_hours` (default `8`); it uses per-actor concurrency without cancellation, `contents: read`, and one `instance` job with a 30-minute timeout.
- An `up` run rejects an invalid TTL or missing `GCO_DEV_ADMIN_TOKEN` before building, preflights the cluster and `gco` ECR repository before building, tags the image with the namespace and 12-character gco commit, starts only that developer's instance with owner, expiry and optional Ollama settings, waits for the endpoint, and smoke-tests it.
- The `up` job summary gives the URL, namespace, gco ref and commit, UTC expiry, how to use admin pages with `GCO_DEV_ADMIN_TOKEN`, and how to destroy; secret values never appear in logs or the summary.
- A `down` run deletes the developer's namespace idempotently and writes a one-line summary.
- `scripts/gco-dev-smoke.sh <base url>` passes only when `/_stcore/health` is `ok` and `/` is HTTP 200 within 120 seconds and fails otherwise, and tests cover the workflow inputs/defaults/order/guards/secret handling/absence of `continue-on-error`, the smoke script with a fake `curl`, and `bash -n` for new scripts.
- The existing tests still pass.

## Not in scope
- Changing existing flixtube deploy/setup behaviour, Terraform, Kubernetes manifests, or the gco application itself.
- Reworking or replacing the piece 2 platform scripts beyond adding the smoke script and the workflow that calls them.
- Approval environments for dev instances, production data sync, GitHub-backed gco data, or secrets beyond `GCO_DEV_ADMIN_TOKEN`, `GCO_OLLAMA_API_KEY` and `GCO_OLLAMA_MODEL`.
- Cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names, preview instances per pull request, persistence beyond the pod.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/gco-dev-instances.md#rules-for-every-piece`
- `docs/gco-dev-instances.md#facts-the-plan-must-not-guess`
- `docs/gco-dev-instances.md#done`
- `docs/gco-dev-instances.md#piece-3`

