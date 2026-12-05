<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-2@648beb3 -->
# Intent: gco dev instances piece 2 — platform

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Developers and operators who want to run gco need disposable, isolated dev instances on the existing EKS cluster, but the cluster is provisioned only for the flixtube services and has no gco registry, right-sized node group, manifests, or up/down tooling. Without that platform, creating an instance is manual and inconsistent, and it is easy to mix dev secrets or data with production. This piece gives them a repeatable platform to host a gco dev instance without changing existing flixtube behaviour or allowing dev data into production.

## Outcome
An operator can create, update and remove a gco dev instance in the cluster using approved Terraform, a namespace helper, a parameterized manifest, and up/down scripts. The platform includes a `gco` ECR repository with lifecycle cleanup, configurable node size/count, namespace naming per the approved rule, safe secret handling, and a LoadBalancer endpoint on port 80. Dev data stays in the pod, secrets are never printed, and existing flixtube deploy/destroy behaviour remains unchanged. The work most likely belongs in `terraform/`, `scripts/`, `kubernetes/`, and `tests/`.

## Done when
- Terraform declares the `gco` ECR repository by default, expires `gco` images beyond the newest 30, and uses configurable node instance type/count with defaults `t3.medium` and `1`.
- `scripts/verify-cluster.sh` keeps existing callers working and verifies a configurable space-separated `ECR_REPOSITORIES` list; `scripts/gco-dev-namespace.sh` prints the lowercased/dash-normalized namespace capped at 63 characters with no trailing `-`, and exits 2 for an empty argument.
- Rendering `kubernetes/gco-dev.yaml` with `NAMESPACE`, `OWNER`, `EXPIRES_AT`, and `GCO_IMAGE` produces the required Namespace labels, the `gco` Deployment with the specified security context, image, port, resources, probes, Secret mount, and `emptyDir`, plus the `gco` LoadBalancer Service on port 80 → 8501.
- `scripts/gco-dev-up.sh` fails before any kubectl call when required env is missing or values contain `"` or `\`, applies/updates the manifest and `gco-secrets` with only `ADMIN_TOKEN` and the Ollama keys that are set, then waits for rollout; `scripts/gco-dev-down.sh` deletes the namespace idempotently with the required timeout.
- `tests/test_gco_dev_platform.py` covers the Terraform text, manifest labels/probes/mounts/resources and absence of `GITHUB_`, the namespace rule, and up/down with a fake `kubectl` recording arguments/stdin, including no `GITHUB_` in the secret, missing-env failure before kubectl, and `bash -n` for new scripts; the tests run without AWS, network, or docker.
- The existing tests still pass.

## Not in scope
- Cluster autoscaler, ALB/Ingress controllers, HTTPS or DNS names, per-PR preview instances, or persistence beyond the pod.
- Building or changing the gco image, or adding the GitHub Actions workflow/UI that requests dev instances; this piece is the underlying platform and scripts only.
- Any change to existing flixtube deployment behaviour beyond the explicitly named Terraform, node-size/count, `gco` ECR lifecycle, and `verify-cluster.sh` parameterization changes.
- Migration or syncing of production data; dev instances remain disposable and store their data in the pod.

## Open questions
- Piece 2 requires `EXPIRES_AT` but does not specify where the 8-hour default or the 1–72 hour range is calculated or enforced. Assumption: the caller supplies a valid expiry for this piece, and enforcement remains outside it.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/gco-dev-instances.md#rules-for-every-piece`
- `docs/gco-dev-instances.md#facts-the-plan-must-not-guess`
- `docs/gco-dev-instances.md#done`
- `docs/gco-dev-instances.md#piece-2`

