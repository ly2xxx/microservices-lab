<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-2@7a74a40 -->
# Intent: Elastic node group for LiteLLM gateway

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators of the microservices-lab EKS cluster run a fixed-size managed node group. When workloads grow, pods that do not fit stay Pending until someone intervenes; when workloads shrink, idle nodes keep costing money. This makes capacity for the LiteLLM gateway and the rest of the lab manual and unpredictable.

## Outcome
The EKS cluster’s default node group can grow when pods do not fit and shrink when nodes are idle, within configured minimum and maximum bounds, using Cluster Autoscaler running in `kube-system`. The hosted app keeps today’s behavior, and the change belongs in the microservices-lab Terraform, Kubernetes manifests, deploy workflow and tests.

## Done when
- Terraform exposes `node_min_count` (default 1) and `node_max_count` (default 3, validation `>= 1`), uses `var.node_count` for desired size, the new variables for min/max, ignores desired-size drift, and updates the node-group test.
- The `eks-pod-identity-agent` addon and the Cluster Autoscaler IAM role/pod identity association exist with the autoscaler permissions named in the approved design.
- `kubernetes/cluster-autoscaler.yaml` follows the upstream example with image `v1.37.0`, `${EKS_CLUSTER_NAME}` substitution, and no IRSA annotation; `scripts/cluster-autoscaler-up.sh` requires `EKS_CLUSTER_NAME`, applies it, and waits for rollout.
- The deploy job has a `Deploy cluster autoscaler` step immediately after `Update kubeconfig for EKS`.
- `kubernetes/deploy.yaml` requests are `db` 100m/256Mi and `s3-storage`/`video-streaming` 50m/128Mi; the `gco-dev` pod template carries `cluster-autoscaler.kubernetes.io/safe-to-evict: "true"`; `tests/test_cluster_autoscaler.py` covers the change.
- The existing tests still pass.

## Not in scope
- A LiteLLM database, virtual keys, or a public LiteLLM endpoint.
- Karpenter or EKS Auto Mode.
- Changing gco’s default models, production secrets, or hosted-app behavior.
- Rewriting gco’s direct Ollama path or routing behavior.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-gateway.md#rules-for-every-piece`
- `docs/litellm-gateway.md#facts-the-plan-must-not-guess`
- `docs/litellm-gateway.md#done`
- `docs/litellm-gateway.md#piece-2`

