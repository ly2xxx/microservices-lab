# Build log: 018-litellm-console-piece-2-ebs-volumes

## Phase 1: Terraform EBS CSI addon and identity

- Files: `terraform/kubernetes-cluster.tf`, `terraform/iam.tf`, `tests/test_litellm_storage.py` (PR #130).
- Verify: `python -m pytest tests/test_litellm_storage.py -v` — passed. Also `terraform fmt -check` and
  `terraform validate` (1.10.5, `init -backend=false`) pass.
- Deviations: none. The association test also checks its `depends_on` on the Pod Identity add-on.

## Phase 2: LiteLLM and EBS cleanup scripts

- Files: `scripts/litellm-down.sh`, `scripts/sweep-ebs-volumes.sh`, `tests/test_litellm_storage.py` (PR #131).
- Verify: `python -m pytest tests/test_litellm_storage.py -v` — passed (15).
- Deviations: the PersistentVolume filter is `@.spec.claimRef.namespace=="llm"`; the plan's
  `@.claimRef.namespace` is not where Kubernetes keeps a PV's claim, so it would never match and the
  wait would end at once. Extra test: the sweep requires `EKS_CLUSTER_NAME` before calling `aws`.

## Phase 3: Destroy workflow ordering

- Files: `.github/workflows/deploy.yaml`, `tests/test_litellm_storage.py` (PR #132; one assertion tidied on
  the feature branch afterwards).
- Verify: `python -m pytest tests/test_litellm_storage.py -v` — passed (18); `tests/test_eks_cleanup.py`,
  `tests/test_gco_dev_sweep.py`, `tests/test_deploy_workflow.py` still pass.
- Deviations: steps use the file's six-space step indentation. Extra test: LiteLLM is deleted before the
  node groups.
- Not testable here: the EBS CSI add-on on EKS (Pod Identity credentials), namespace deletion releasing a
  real volume, and the sweep against real volumes.
