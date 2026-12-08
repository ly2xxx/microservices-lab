# Build log: 030-aws-assist-ui-piece-1-infrastructure

## Phase 1: Core graph and EC2 resources

- Files: `aws-assist-ui/graph.py`, `tests/test_aws_assist_ui_graph.py` (PR #231).
- Verify: the four phase-1 tests — passed.
- Deviations: an EIP's label is its public IP and its `detail` is `{"allocation": <allocationId>}` (the plan had the
  allocation id as label and empty detail): the address is what a person recognises, and ids are unchanged. Each
  fetch is wrapped by one `_guarded(errors, step, fetch)` helper; `_text` also takes a path ("instanceState/name").
  `_add_edge` takes `nodes` too (it needs them to check both ends exist).

## Phase 2: Load balancers, tags and targets

- Files: `aws-assist-ui/graph.py`, `tests/test_aws_assist_ui_graph.py` (PR #232).
- Verify: the three phase-2 tests — passed.
- Deviations: the two tag fetchers share `_fetch_tags`; `DescribeTargetGroups` is skipped when there is no v2 load
  balancer; a Classic `DescribeLoadBalancers` failure is recorded as step `DescribeLoadBalancers (Classic)` so the two
  are told apart. The tag-batch test also checks the member numbering (1..N) and that nothing else is sent.

## Phase 3: Cross-resource links and EKS

- Files: `aws-assist-ui/graph.py`, `tests/test_aws_assist_ui_graph.py` (PR #233).
- Verify: the four phase-3 tests — passed.
- Deviations: ENI descriptions are matched with anchored regular expressions; extra parametrized test of
  `_lb_name_from_eni_description` with real-looking names (an NLB from the owner's account, an ALB, a Classic ELB).
  The unlinked-account test also checks no tag, target-group or network-interface call is made with nothing to ask.

## Phase 4: Collect and full-account proof

- Files: `aws-assist-ui/graph.py`, `tests/test_aws_assist_ui_graph.py` (PR #234).
- Verify: the four phase-4 tests and the pod inspector's AWS and app tests — passed; the whole suite passes (699).
- Deviations: the region-failure fake fails `DescribeAddresses` when the SigV4 credential scope names the region;
  the exact-account test also checks no edge repeats and that the graph is JSON.
- Not testable here: the owner's real account — whether its NLB public IPs appear in `DescribeAddresses` (if not,
  the NLBs link straight to `internet`, by the internet-facing rule) and the real ENI descriptions.
