# Build log: 020-litellm-console-piece-4-admin-ui

## Phase 1: Render and apply the restricted UI, or delete it

- Files: `kubernetes/litellm-ui.yaml`, `scripts/litellm-up.sh`, `tests/test_litellm_ui.py`,
  `tests/test_litellm_gateway.py`, `tests/test_litellm_db.py` (PR #142).
- Verify: `python -m pytest tests/test_litellm_ui.py tests/test_litellm_gateway.py tests/test_litellm_db.py -v`
  and `bash -n scripts/litellm-up.sh` — passed (56).
- Deviations: none in behaviour. Extra tests: the rendered UI manifest parses as YAML with the CIDRs in
  both lists, and `kubernetes/litellm.yaml` still has no LoadBalancer. Tests that took the last kubectl call
  as the health check now find it by name, since the UI apply/delete comes last.

## Phase 2: Wire CIDRs into workflows and sweep orphaned UI NLBs

- Files: `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, `scripts/sweep-litellm-ui-lb.sh`,
  `tests/test_litellm_ui.py` (PR #143).
- Verify: `python -m pytest tests/test_litellm_ui.py tests/test_eks_cleanup.py tests/test_deploy_workflow.py tests/test_gco_dev_workflow.py -v`
  and `bash -n scripts/sweep-litellm-ui-lb.sh` — passed.
- Deviations:
  - In `gco-dev.yaml` the variable goes on `Deploy LiteLLM gateway`, not on `Start or update gco dev
    instance with LiteLLM` as the plan said: the deploy step is the one that runs `litellm-up.sh`, and
    without the variable every `gco dev` run would delete the UI (design rule: both callers pass every
    setting the script reads). A test checks every step that runs `litellm-up.sh` passes it.
  - The destroy sweep step has `if: always()`, like the Classic ELB sweep before it.

## Phase 3: Document the LiteLLM console

- Files: `README.md`, `tests/test_litellm_ui.py` (PR #144).
- Verify: `python -m pytest tests/test_litellm_ui.py tests/test_readme_personal_instances.py -v` — passed.
- Deviations: none; the section also covers the empty-variable removal, the refused `0.0.0.0/0`, cost,
  and the `aws eks update-kubeconfig` step before the port-forward fallback.
- Not testable here: the in-tree NLB on EKS honouring `loadBalancerSourceRanges` and keeping client
  addresses with `externalTrafficPolicy: Local`, the VPC CNI NetworkPolicy admitting them, and the UI login.
