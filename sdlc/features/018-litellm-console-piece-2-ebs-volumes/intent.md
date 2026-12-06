<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-2@3c23295 -->
# Intent: LiteLLM Console Piece 2: EBS Volumes

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators running the LiteLLM console on EKS need encrypted gp3 volumes for its data, but the cluster does not yet install the EBS CSI driver or give it the IAM permissions to create those volumes. Destroying the environment also lacks a LiteLLM-specific cleanup step, so the `llm` namespace or available EBS volumes can be left behind and keep incurring storage cost until removed by hand.

## Outcome
The EKS cluster can create encrypted gp3 volumes for the LiteLLM console, and the destroy path reliably removes the `llm` namespace and any leftover available EBS volumes for the cluster. The Terraform, cleanup scripts, destroy workflow, and storage tests carry this behavior.

## Done when
- Terraform declares the `aws-ebs-csi-driver` addon in `OVERWRITE` mode with `depends_on` the EBS CSI pod identity association; it also declares the `${var.app_name}-ebs-csi` role using the autoscaler trust, attaches `AmazonEBSCSIDriverPolicy`, and associates it with `kube-system`/`ebs-csi-controller-sa`.
- `scripts/litellm-down.sh` runs `kubectl delete namespace llm --ignore-not-found --wait=true --timeout=600s`, then waits up to 300 s (every 10 s) until no PersistentVolume has `claimRef.namespace` `llm`, and exits 1 with a message on timeout.
- `scripts/sweep-ebs-volumes.sh` deletes each available volume tagged `microservices-lab/cluster=$EKS_CLUSTER_NAME`, prints one line per volume, and treats no matching volumes as success.
- The destroy job runs `Delete LiteLLM (releases its volume and load balancer)` immediately after `Delete application resources (releases the LoadBalancer)` using `bash ./scripts/litellm-down.sh || echo "No LiteLLM to delete."`, and runs `Sweep orphaned EBS volumes` with `if: always()` immediately after `Terraform destroy` and before `Diagnostics`.
- `tests/test_litellm_storage.py` covers the EBS CSI Terraform, both cleanup scripts, their `bash -n` syntax checks, and the destroy-job ordering, with no network, cluster, or secrets.
- The existing tests still pass.

## Not in scope
- TLS or a domain name for the UI, SSO, LiteLLM virtual keys created by code, RDS, changes in `ly2xxx/gco`, Karpenter, or a second LiteLLM replica.
- The Piece 3 database StatefulSet/Service/Secret, the `gp3` StorageClass, the `litellm-ui` Service, and `LITELLM_UI_ALLOWED_CIDRS`.

## Open questions
None

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-console.md#rules-for-every-piece`
- `docs/litellm-console.md#facts-the-plan-must-not-guess`
- `docs/litellm-console.md#done`
- `docs/litellm-console.md#piece-2`

