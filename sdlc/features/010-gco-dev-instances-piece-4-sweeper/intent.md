<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-4@3fd67dd -->
# Intent: Expire and destroy gco dev instances

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People with write access to microservices-lab can start personal gco dev instances, but an instance left running keeps its own load balancer and costs money. A cluster destroy also needs to remove those instances first so their load balancers do not survive the teardown. Without automatic expiry and an explicit destroy path, forgotten instances accumulate and become both a cost and a cleanup problem.

## Outcome
Forgotten gco dev instances expire and are deleted on a schedule, and someone can delete all of them manually. Destroying the cluster removes gco dev instances before the existing application resources, and the README explains how to use, secure, expire, and estimate the cost of personal instances. The work most likely belongs in the microservices-lab repository’s dev-instance scripts, GitHub workflows, README, and pytest suite.

## Done when
- `bash scripts/gco-dev-sweep.sh` lists namespaces labeled `app.kubernetes.io/part-of=gco-dev` and deletes those whose `gco-dev/expires-at` is missing, non-numeric, or at or before `NOW` (default `date +%s`), deletes every such namespace when `ALL=1`, prints one `deleted`/`kept` line per namespace with the reason, and exits 0 when there are none.
- `.github/workflows/gco-dev-sweep.yaml` runs hourly on cron `17 * * * *` and by `workflow_dispatch`, uses `concurrency: gco-dev-sweep`, checks out and configures AWS credentials, treats a missing EKS cluster as a notice and success, and otherwise updates kubeconfig and runs the sweep.
- In `deploy.yaml`’s destroy job, a step named `Delete gco dev instances (releases their load balancers)` sits between `Update kubeconfig for EKS (tolerate a missing cluster)` and `Delete application resources (releases the LoadBalancer)` and runs `ALL=1 bash ./scripts/gco-dev-sweep.sh || echo "No gco dev instances to delete."`.
- README has a `Personal gco instances` section covering up/down, `gco_ref`, `ttl_hours`, required `GCO_DEV_ADMIN_TOKEN`, optional `GCO_OLLAMA_API_KEY` and `GCO_OLLAMA_MODEL`, the need for the cluster to be up, the hourly sweep, and rough cost (each instance has its own load balancer, about $0.03/hour).
- `tests/test_gco_dev_sweep.py` covers the sweep with a fake `kubectl` for expired, future, missing and non-numeric expiry, `ALL=1`, and no namespaces; covers the sweep workflow text; covers the destroy step’s position; and `tests/test_deploy_workflow.py` is unchanged.
- The existing tests still pass.

## Not in scope
- Changing how gco dev instances are created, updated, configured, or exposed.
- Terraform, ECR, namespace, manifest, platform, or other cluster infrastructure changes.
- Cluster autoscaler, ALB/ingress controllers, HTTPS or DNS names, preview instances per pull request, or persistence beyond the pod.
- Any change to existing flixtube deploy behavior beyond the named destroy-job step.
- Printing secrets in logs or job summaries.

## Open questions
- The exact line format printed by the sweep is not specified. Assumption: one human-readable line per namespace that includes the namespace, `deleted` or `kept`, and the reason.
- The exact wording of the notice when the EKS cluster is missing is not specified. Assumption: emit a GitHub notice and let the workflow succeed.
- The README’s rough-cost wording is not exact. Assumption: state about $0.03/hour per instance because each instance has its own load balancer.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/gco-dev-instances.md#rules-for-every-piece`
- `docs/gco-dev-instances.md#facts-the-plan-must-not-guess`
- `docs/gco-dev-instances.md#done`
- `docs/gco-dev-instances.md#piece-4`

