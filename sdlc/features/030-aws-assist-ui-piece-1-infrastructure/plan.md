<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#piece-1@4c2f462 -->
## Approach
Add a new read-only `aws-assist-ui/graph.py` that uses the existing `pod-inspector/aws.py` client without changing it, building nodes/edges from the approved EC2, ELB v2, Classic ELB and EKS describe/list calls. Build it in four reviewable phases: core EC2 graph and error isolation, load balancers/tags/targets, cross-resource links and EKS, then `collect` plus the full approved fake-account proof and existing-test regression check.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Building a region's graph produces `{"region", "nodes", "edges", "errors"}`, with node ids that do not repeat and node/edge shapes matching the approved rules. | 1, 6, 7, 8, 18 | Phase 1 (core/EC2), Phase 2 (LB/k8s), Phase 3 (EKS) |
| The graph contains the approved resource kinds and flags, and edges point only in the approved directions when an AWS field links the two resources. | 2, 3, 4, 5, 8–17, 19–26, 28 | Phase 1–3 |
| Resources that cannot be linked remain in the graph, unconnected and flagged. | 19, 20, 27 | Phase 3 |
| A failing AWS call adds `{"step", "error"}` to its region's `errors` and the rest of that region's graph is still produced; `collect` returns the generation timestamp, region list and one graph per region. | 29, 32, 33, 34 | Phase 1 (call isolation), Phase 4 (collect/multi-region) |
| `tests/test_aws_assist_ui_graph.py` covers the approved fake account, exact edges and flags, paging, 20-ARN tag batches, error isolation and unique node ids. | 30, 31 | Phase 1 (EC2 paging/error/ids), Phase 2 (tag batches/LB paging), Phase 4 (exact full account) |
| The existing tests still pass. | 35 | Phase 4 (and final whole-suite verification) |

## Phase 1: Core graph and EC2 resources
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py -->
<!-- frozen: pod-inspector/aws.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py -->

**Goal:** `build_graph` returns `region`, `nodes`, `edges`, `errors` with unique EC2-derived nodes, the approved flags for EIPs, volumes and instances, `internet → eip` edges, and local error isolation.

**Changes:**
- `aws-assist-ui/graph.py`: create the module with `from __future__ import annotations`; import `AwsError` from `aws`, falling back to `sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pod-inspector"))` then `from aws import AwsError`.
- Add constants `EC2_VERSION = "2016-11-15"`.
- Add namespace-tolerant helpers `_local(tag: str) -> str`, `_children(element, name: str) -> list`, `_child(element, name: str)`, `_text(element, name: str) -> str`, `_items(element, set_name: str) -> list`, `_node(node_id: str, kind: str, label: str, detail: dict | None = None, flags: list[str] | None = None) -> dict`, `_add_node(nodes: dict, node: dict) -> None`, and `_add_edge(edges: list, seen: set, from_id: str, to_id: str, label: str = "") -> None`. `_add_edge` adds only when both endpoint ids already exist in `nodes`.
- Add `def _query_ec2_pages(client, region: str, action: str, extra: dict | None = None) -> list`: sends `client.query("ec2", region, {"Action": action, "Version": EC2_VERSION, **extra})`; if the response has direct child `nextToken`, repeats with `NextToken=<token>`; returns every root.
- Add `def _fetch_addresses(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeAddresses`; returns dicts with keys `allocation_id`, `association_id`, `network_interface_id`, `instance_id`, read from `addressesSet/item`.
- Add `def _fetch_instances(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeInstances`; walks `reservationSet/item/instancesSet/item`; returns `instance_id`, `instance_type`, `state`, `private_ip`, `tags` dict from `tagSet/item` `key`/`value`; keeps only `state in {"running", "stopped"}`.
- Add `def _fetch_volumes(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeVolumes`; returns `volume_id`, `size`, `volume_type`, `status`, `attachments` list from `attachmentSet/item/instanceId`, `tags` from `tagSet/item`.
- Add `def _fetch_nat_gateways(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeNatGateways`; returns `nat_gateway_id`, `state`, `vpc_id`; keeps only `state in {"available", "pending"}`.
- Each fetch catches `AwsError` separately and appends `{"step": action, "error": str(exc)}` to `errors`; it returns `[]` and lets later fetches continue.
- Add `def build_graph(client, region: str) -> dict`: calls the four EC2 fetchers, creates `nodes` as an insertion-ordered dict keyed by node id, always adds `internet` node `{"id":"internet","kind":"internet","label":"internet","detail":{},"flags":[]}`, then:
  - EIP nodes: id `eip:<allocationId>`, kind `eip`, label `allocationId`, detail `{}`, flags `["idle"]` when `association_id == ""`, else `[]`.
  - Instance nodes: id `i:<instanceId>`, kind `instance`, label `Name` tag else instance id, detail `{"type": instance_type, "state": state, "private_ip": private_ip, "nodegroup": tags.get("eks:nodegroup-name", "")}`, flags `["stopped"]` when state != `"running"` else `[]`.
  - Volume nodes: id `vol:<volumeId>`, kind `volume`, label `<pvc namespace>/<pvc name>` only when both tags `kubernetes.io/created-for/pvc/namespace` and `kubernetes.io/created-for/pvc/name` exist, else volume id; detail `{"size_gib": size, "type": volume_type}`; flags `["unattached"]` when status == `"available"` else `[]`.
  - NAT nodes: id `nat:<natGatewayId>`, kind `nat_gateway`, label `natGatewayId`, detail `{}`, flags `[]`.
  - Add `internet → eip:<allocationId>` for every EIP.
  - Return `{"region": region, "nodes": list(nodes.values()), "edges": edges, "errors": errors}`.
- `tests/test_aws_assist_ui_graph.py`: create the test module. Load `graph` with `importlib.util.spec_from_file_location("aws_assist_ui_graph", ROOT / "aws-assist-ui" / "graph.py")` after inserting `ROOT / "pod-inspector"` into `sys.path`. Import `from test_pod_inspector_aws import _FakeAws, KEYS, _client`.
- Add a `fake` pytest fixture: `server = _FakeAws()`, `server.respond = _GraphAccount()`, `yield server`, `server.close()`.
- Define `_GraphAccount.__call__(request)` returning XML for EC2 actions and recording `(action, dict(request.form))` in `self.calls`; it returns `500` XML for `action in self.fail`. Use these EC2 resources:
  - Instances: `i-healthy` running `t3.micro` `10.0.1.11` tags `Name=web-1`, `eks:cluster-name=cluster-a`, `eks:nodegroup-name=ng-a`; `i-unhealthy` running `t3.small` `10.0.1.12` tags `Name=web-2`, same EKS tags; `i-stopped` stopped `t3.nano` `10.0.1.13` tag `Name=idle-box`; `i-classic` running `t3.micro` `10.0.1.14` tag `Name=classic-target`; `i-terminated` terminated. Pagination: first page healthy/unhealthy with `nextToken=page-2`, second page stopped/classic/terminated.
  - Volumes: `vol-pvc` size `10` type `gp3` status `in-use` attached to `i-healthy` with PVC tags `default`/`data`; `vol-free` size `20` type `gp2` status `available`.
  - EIPs: `eipalloc-1`/`-2`/`-3` with association ids and network interface ids `eni-nlb-1`/`-2`/`-3`; `eipalloc-4` with empty `associationId`; `eipalloc-nat` with `eni-nat`; `eipalloc-instance` with `eni-instance`.
  - NAT gateways: `nat-1` state `available`; `nat-pending` state `pending`; `nat-deleted` state `deleted`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_build_graph_shape_and_ec2_nodes`: proves spec behaviours 1, 6, 7, 8, 13, 14, 17, 18, 21, 28. Builds with `graph.build_graph(_client(fake), "eu-west-1")`; asserts exact top-level keys, `region == "eu-west-1"`, list types, every node has exactly `id`, `kind`, `label`, `detail`, `flags` with the required types, `len(ids) == len(set(ids))`, every edge has exactly `from`, `to`, `label` strings, node ids include `internet`, `eip:eipalloc-1`, `eip:eipalloc-4`, `nat:nat-1`, `nat:nat-pending`, `i:i-healthy`, `i:i-stopped`, `vol:vol-pvc`, `vol:vol-free`, no `i:i-terminated`, no `nat:nat-deleted`, every EIP has an `internet → eip` edge, and `errors == []`.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_instance_and_volume_labels_details_and_flags`: proves spec behaviours 9, 10, 12, 13, 14, 17. Asserts `i:i-healthy` label `web-1` and detail `{"type":"t3.micro","state":"running","private_ip":"10.0.1.11","nodegroup":"ng-a"}`; `i:i-stopped` has flag `stopped`; `vol:vol-pvc` label `default/data` and detail `{"size_gib":"10","type":"gp3"}`; `vol:vol-free` label `vol-free`, flag `unattached`; `eip:eipalloc-4` flag `idle`; a normal node has `flags == []`.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_describe_instances_pages_and_filters`: proves spec behaviours 3 and 30 for EC2. After build, asserts `fake.respond.calls` contains two `DescribeInstances` forms and the second has `NextToken == "page-2"`; asserts `i:i-stopped` and `i:i-classic` exist and `i:i-terminated` does not.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_error_isolation_keeps_other_ec2_nodes`: proves spec behaviour 29 for EC2. Sets `fake.respond.fail = {"DescribeInstances"}`, builds, asserts one error with `step == "DescribeInstances"` and string `error`, asserts EIP and volume nodes are still present, and asserts no instance nodes exist. Fixture closes the fake server in teardown.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_graph.py::test_build_graph_shape_and_ec2_nodes tests/test_aws_assist_ui_graph.py::test_instance_and_volume_labels_details_and_flags tests/test_aws_assist_ui_graph.py::test_describe_instances_pages_and_filters tests/test_aws_assist_ui_graph.py::test_error_isolation_keeps_other_ec2_nodes -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Load balancers, tags and targets
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py -->
<!-- frozen: pod-inspector/aws.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py -->

**Goal:** Every ELB v2 and Classic load balancer becomes a node with the approved detail keys, `k8s_service` nodes and `load_balancer → k8s_service` edges come from tags, target health creates `load_balancer → instance` edges and the `unhealthy`/`no targets` flags, and tag requests are batched at 20.

**Changes:**
- `aws-assist-ui/graph.py`: add `ELBV2_VERSION = "2015-12-01"`, `ELB_CLASSIC_VERSION = "2012-06-01"`, `TAG_BATCH = 20`.
- Add `def _query_elb_pages(client, region: str, action: str, version: str, extra: dict | None = None) -> list`: sends `client.query("elasticloadbalancing", region, {"Action": action, "Version": version, **extra})`; if response has `NextMarker`, repeats with `Marker=<token>`.
- Add `def _fetch_v2_load_balancers(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeLoadBalancers` version `ELBV2_VERSION`; returns `arn`, `name`, `type` lowercased from `Type`, `scheme`, `dns`, `state` from `State/Code`.
- Add `def _fetch_classic_load_balancers(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeLoadBalancers` version `ELB_CLASSIC_VERSION`; returns `name`, `scheme`, `dns`, `state == ""`, and `instances` from `Instances/member/InstanceId`.
- Add `def _fetch_target_groups(client, region: str, errors: list[dict]) -> list[dict]`: calls `DescribeTargetGroups` version `ELBV2_VERSION`; returns `arn`, `name`, `port`, `target_type`, `load_balancer_arns` from `LoadBalancerArns/member`; follows `NextMarker`.
- Add `def _fetch_target_health(client, region: str, target_groups: list[dict], errors: list[dict]) -> dict[str, list[dict]]`: for each target group calls `DescribeTargetHealth` with `TargetGroupArn`; catches each failure separately and appends `{"step": "DescribeTargetHealth", "error": str(exc)}`; returns target group ARN -> list of `{"target_id": Target/Id, "port": Target/Port, "health": TargetHealth/State}`.
- Add `def _batch(values: list[str], size: int = TAG_BATCH) -> list[list[str]]`.
- Add `def _fetch_v2_tags(client, region: str, lbs: list[dict], errors: list[dict]) -> dict[str, dict[str, str]]`: batches `LoadBalancerArn` values; each call uses params `ResourceArns.member.N` for N from 1 to batch length and `Version = ELBV2_VERSION`; returns ARN -> tag dict from `TagDescriptions/member` `ResourceArn` and `Tags/member` `Key`/`Value`.
- Add `def _fetch_classic_tags(client, region: str, lbs: list[dict], errors: list[dict]) -> dict[str, dict[str, str]]`: batches names; each call uses `LoadBalancerNames.member.N` and `Version = ELB_CLASSIC_VERSION`; returns name -> tag dict.
- In `build_graph`, after EC2 fetches, call the ELB fetchers and tag fetchers. Create `load_balancer` nodes keyed by `lb:<name>` with detail `{"type", "scheme", "dns", "state"}`; v2 uses lowercased `Type` and `State/Code`, Classic uses `type == "classic"` and `state == ""`. Create `k8s_service` nodes for any load balancer tag `kubernetes.io/service-name` containing `/`: id `svc:<ns>/<name>`, kind `k8s_service`, label `<ns>/<name>`, detail `{}`, flags `[]`; add `lb:<name> → svc:<ns>/<name>`.
- Add target flags: mark an instance node `unhealthy` when a linked v2 target has `health != "healthy"`; mark a load balancer `no targets` when it has no v2 target-health descriptions in any linked target group and no Classic `instances`.
- Add v2 edges for every target group linked to a load balancer: `lb:<name> → i:<target_id>` label `f"{port} {health}"`; add Classic edges `lb:<name> → i:<instanceId>` label `registered`. Do not add `internet → load_balancer` in this phase; Phase 3 adds it after EIP links are known.
- `tests/test_aws_assist_ui_graph.py`: extend `_GraphAccount` with:
  - v2 LBs `nlb-a` (`network`, `internet-facing`, `active`, tag `kubernetes.io/service-name=default/web`), `alb-internal` (`application`, `internal`, `active`), `nlb-no-targets` (`network`, `internet-facing`, `active`). Page `nlb-a` and `nlb-no-targets` first with `NextMarker=lb-page-2`, then `alb-internal`.
  - Target group `tg-healthy` linked to `nlb-a`, target health `i-healthy` port `8080` state `healthy`, `i-unhealthy` port `8081` state `unhealthy`.
  - Classic LBs `classic-a` (`internet-facing`, instance `i-classic`, tag `kubernetes.io/service-name=default/classic`) and `classic-empty` (`internal`, no instances).
  - Add `_TagBatchAccount` for the batch test: 25 v2 LBs and 25 Classic LBs, tags `kubernetes.io/service-name=default/v2-N` and `default/classic-N`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_load_balancer_nodes_details_and_targets`: proves spec behaviours 5, 11, 12, 15, 16, 22, 23, 24. Builds the graph and asserts `lb:nlb-a` detail `{"type":"network","scheme":"internet-facing","dns":"nlb-a.elb.local","state":"active"}`, `lb:classic-a` detail `{"type":"classic","scheme":"internet-facing","dns":"classic-a.elb.local","state":""}`, flags `no targets` on `lb:alb-internal`, `lb:nlb-no-targets` and `lb:classic-empty`, `unhealthy` on `i:i-unhealthy`, edges `lb:nlb-a → svc:default/web`, `lb:classic-a → svc:default/classic`, `lb:nlb-a → i:i-healthy` label `8080 healthy`, `lb:nlb-a → i:i-unhealthy` label `8081 unhealthy`, and `lb:classic-a → i:i-classic` label `registered`.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_load_balancer_paging`: proves spec behaviour 30 for ELB. Asserts `lb:alb-internal` from the second page exists and `fake.respond.calls` has two v2 `DescribeLoadBalancers` forms, the second with `Marker == "lb-page-2"`.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_tag_batches_do_not_exceed_twenty`: proves spec behaviour 31. Uses `_TagBatchAccount`; after build asserts every v2 `DescribeTags` form has only `ResourceArns.member.<1..20>` keys with at most 20 values, every Classic `DescribeTags` form has only `LoadBalancerNames.member.<1..20>` keys with at most 20 values, and all 25 v2 and 25 Classic service-name tags produced `svc:default/v2-N` and `svc:default/classic-N` nodes/edges.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_graph.py::test_load_balancer_nodes_details_and_targets tests/test_aws_assist_ui_graph.py::test_load_balancer_paging tests/test_aws_assist_ui_graph.py::test_tag_batches_do_not_exceed_twenty -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Cross-resource links and EKS
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py -->
<!-- frozen: pod-inspector/aws.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py -->

**Goal:** EIPs link through network-interface descriptions or attachments to load balancers, NAT gateways and instances; instances link to attached volumes and matching EKS clusters; internet-facing load balancers without an EIP link get `internet → load_balancer`.

**Changes:**
- `aws-assist-ui/graph.py`: add `from urllib.parse import urlencode`.
- Add `def _fetch_network_interfaces(client, region: str, addresses: list[dict], errors: list[dict]) -> dict[str, dict]`: collects non-empty `network_interface_id` values; if none, returns `{}` without calling AWS; otherwise calls `DescribeNetworkInterfaces` with `NetworkInterfaceId.N` for N from 1; returns network interface id -> `{"description": ..., "attachment_instance_id": ...}` from `networkInterfaceSet/item` `description` and `attachment/instanceId`; follows `nextToken`.
- Add `def _fetch_eks_clusters(client, region: str, errors: list[dict]) -> list[str]`: calls `client.rest("eks", region, "/clusters")`; appends `data.get("clusters", [])`; if `data.get("nextToken")`, repeats with `/clusters?` plus `urlencode({"nextToken": token})`; catches `AwsError` and appends `{"step": "ListClusters", "error": str(exc)}`.
- Add `def _lb_name_from_eni_description(description: str) -> str`: returns the name from `ELB net/<name>/<id>`, `ELB app/<name>/<id>`, or `ELB <name>`; otherwise `""`.
- Add `def _nat_id_from_eni_description(description: str) -> str`: returns the id from `Interface for NAT Gateway <nat-id>`; otherwise `""`.
- In `build_graph`, after EC2 and ELB fetches:
  - Call `_fetch_network_interfaces` using the EIP network-interface ids.
  - Call `_fetch_eks_clusters`; create `eks_cluster` nodes id `eks:<name>`, label `<name>`, detail `{}`, flags `[]`.
  - Track `eip_linked_lb_ids`.
  - For each EIP: if its network-interface description yields a load balancer name with an existing `lb:<name>` node, add `eip:<allocationId> → lb:<name>` and record that LB id as EIP-linked; if the description yields a NAT id with an existing `nat:<id>` node, add `eip:<allocationId> → nat:<id>`; if the address `instance_id` or the ENI `attachment_instance_id` matches an existing `i:<id>` node, add `eip:<allocationId> → i:<id>`.
  - For every load balancer with `scheme == "internet-facing"` and id not in `eip_linked_lb_ids`, add `internet → lb:<name>`.
  - For every volume attachment instance id with an existing `i:<id>` node, add `i:<id> → vol:<volumeId>`.
  - For every instance tag `eks:cluster-name` matching an existing `eks:<name>` node, add `i:<instanceId> → eks:<name>`.
- `tests/test_aws_assist_ui_graph.py`: extend `_GraphAccount` with network interfaces `eni-nlb-1`/`-2`/`-3` descriptions `ELB net/nlb-a/<id>`, `eni-nat` description `Interface for NAT Gateway nat-1`, `eni-instance` description `primary` and `attachment/instanceId=i-healthy`; add EKS cluster `cluster-a` from `GET /clusters`. Add `_UnlinkedAccount` with one idle EIP and no network interface, and `_EksPagingAccount` returning `{"clusters":["cluster-a"],"nextToken":"next"}` then `{"clusters":["cluster-b"]}`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_eip_links_to_load_balancer_nat_and_instance`: proves spec behaviours 19, 20, 21, 25, 26, 27. Asserts edges `eip:eipalloc-1 → lb:nlb-a`, `eip:eipalloc-2 → lb:nlb-a`, `eip:eipalloc-3 → lb:nlb-a`, `eip:eipalloc-nat → nat:nat-1`, `eip:eipalloc-instance → i:i-healthy`; asserts `internet → lb:nlb-no-targets` and `internet → lb:classic-a` exist; asserts no `internet → lb:nlb-a`, no `internet → lb:alb-internal`, no `internet → lb:classic-empty`; asserts `i:i-healthy → vol:vol-pvc` exists and no edge points to `vol:vol-free`; asserts `i:i-healthy → eks:cluster-a` and `i:i-unhealthy → eks:cluster-a` exist.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_eip_without_interface_remains_unconnected`: proves spec behaviour 27. Uses `_UnlinkedAccount`; asserts the idle EIP node exists with flag `idle`, the only edge from that EIP is none, and the only graph edge is `internet → eip:<id>`; `errors == []`.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_network_interface_calls_only_for_eip_network_interfaces`: proves the approved-call rule for `DescribeNetworkInterfaces`. Asserts the form contains exactly `NetworkInterfaceId.1`, `.2`, `.3`, `.4`, `.5` for the non-empty EIP network-interface ids and no `DescribeNetworkInterfaces` call when no EIP has a network-interface id.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_eks_list_clusters_pages`: proves EKS collection and paging. Uses `_EksPagingAccount`; asserts `eks:cluster-a` and `eks:cluster-b` nodes exist and the recorded EKS requests include `/clusters` and `/clusters?nextToken=next`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_graph.py::test_eip_links_to_load_balancer_nat_and_instance tests/test_aws_assist_ui_graph.py::test_eip_without_interface_remains_unconnected tests/test_aws_assist_ui_graph.py::test_network_interface_calls_only_for_eip_network_interfaces tests/test_aws_assist_ui_graph.py::test_eks_list_clusters_pages -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Collect and full-account proof
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py -->
<!-- frozen: pod-inspector/aws.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_deploy.py -->

**Goal:** `collect` returns a UTC ISO timestamp, the requested regions and one graph per region in order; empty regions make no AWS call; one failing region does not stop the other; the approved fake account has the exact expected nodes, edges, flags and unique ids.

**Changes:**
- `aws-assist-ui/graph.py`: add `from datetime import datetime, timezone`.
- Add `def collect(client, regions: list[str]) -> dict`: `generated = datetime.now(timezone.utc).isoformat()`; return `{"generated": generated, "regions": list(regions), "graphs": [build_graph(client, region) for region in regions]}`. For `regions == []`, no `build_graph` call and no AWS call.
- `tests/test_aws_assist_ui_graph.py`: add `_NoCallAccount` whose `__call__` fails the test if invoked; add `_GraphAccount.fail_region` support by returning a 500 XML error for `DescribeAddresses` when `fail_region` appears in `request.headers.get("Authorization", "")`.
- Add the full approved fake-account assertions. The exact node id set is: `internet`, `eip:eipalloc-1`, `eip:eipalloc-2`, `eip:eipalloc-3`, `eip:eipalloc-4`, `eip:eipalloc-nat`, `eip:eipalloc-instance`, `nat:nat-1`, `nat:nat-pending`, `i:i-healthy`, `i:i-unhealthy`, `i:i-stopped`, `i:i-classic`, `vol:vol-pvc`, `vol:vol-free`, `lb:nlb-a`, `lb:alb-internal`, `lb:nlb-no-targets`, `lb:classic-a`, `lb:classic-empty`, `svc:default/web`, `svc:default/classic`, `eks:cluster-a`.
- The exact edge set is: `internet → eip:eipalloc-1`, `internet → eip:eipalloc-2`, `internet → eip:eipalloc-3`, `internet → eip:eipalloc-4`, `internet → eip:eipalloc-nat`, `internet → eip:eipalloc-instance`, `eip:eipalloc-1 → lb:nlb-a`, `eip:eipalloc-2 → lb:nlb-a`, `eip:eipalloc-3 → lb:nlb-a`, `eip:eipalloc-nat → nat:nat-1`, `eip:eipalloc-instance → i:i-healthy`, `internet → lb:nlb-no-targets`, `internet → lb:classic-a`, `lb:nlb-a → svc:default/web`, `lb:classic-a → svc:default/classic`, `lb:nlb-a → i:i-healthy` label `8080 healthy`, `lb:nlb-a → i:i-unhealthy` label `8081 unhealthy`, `lb:classic-a → i:i-classic` label `registered`, `i:i-healthy → vol:vol-pvc`, `i:i-healthy → eks:cluster-a`, `i:i-unhealthy → eks:cluster-a`; all other labels are `""`.
- The exact non-empty flags map is: `eip:eipalloc-4: ["idle"]`, `vol:vol-free: ["unattached"]`, `lb:alb-internal: ["no targets"]`, `lb:nlb-no-targets: ["no targets"]`, `lb:classic-empty: ["no targets"]`, `i:i-unhealthy: ["unhealthy"]`, `i:i-stopped: ["stopped"]`; every other node has `flags == []`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_approved_fake_account_exact_edges_flags_and_unique_ids`: proves the full intent fake-account requirement and spec behaviours 1, 5–27, 28. Builds the graph, asserts `errors == []`, exact node id set, exact edge set as `(from, to, label)` tuples, exact flags map, and `len(nodes) == len({node["id"] for node in nodes})`.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_collect_empty_regions_makes_no_aws_calls`: proves spec behaviour 33. Calls `collect(_client(fake), [])` with `_NoCallAccount`; asserts `regions == []`, `graphs == []`, `datetime.fromisoformat(result["generated"]).tzinfo is not None`, and no calls were recorded.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_collect_returns_one_graph_per_region_in_order`: proves spec behaviour 32. Calls `collect(_client(fake), ["eu-west-1", "us-east-1"])`; asserts keys `generated`, `regions`, `graphs`; `regions` equals the input list; `len(graphs) == 2`; `[g["region"] for g in graphs] == regions`; generated parses as timezone-aware ISO 8601.
- [ ] `tests/test_aws_assist_ui_graph.py`, test `test_collect_isolates_region_errors`: proves spec behaviour 34. Sets `fake.respond.fail_region = "us-east-1"`, calls `collect(_client(fake), ["eu-west-1", "us-east-1"])`; asserts both graphs exist, the first has `errors == []`, the second has one `{"step": "DescribeAddresses", "error": str}` entry and still contains non-address nodes such as `i:i-healthy`.
- [ ] Existing-test check: `python -m pytest tests/test_pod_inspector_aws.py tests/test_pod_inspector_app.py -v` passes; final verification later runs the whole suite.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_graph.py::test_approved_fake_account_exact_edges_flags_and_unique_ids tests/test_aws_assist_ui_graph.py::test_collect_empty_regions_makes_no_aws_calls tests/test_aws_assist_ui_graph.py::test_collect_returns_one_graph_per_region_in_order tests/test_aws_assist_ui_graph.py::test_collect_isolates_region_errors -v
python -m pytest tests/test_pod_inspector_aws.py tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- XML namespace and ELB result-wrapper parsing can silently miss nodes. Phase 1 and Phase 2 tests assert exact ids and details from the fake account; Phase 4’s exact node set catches omissions or duplicates.
- ENI description parsing for `ELB net/...`, `ELB app/...`, `ELB ...` and NAT descriptions is brittle. Phase 3 tests assert exact EIP links and the absence of invented links.
- Tag batching may send more than 20 ARNs or names. Phase 2’s `_TagBatchAccount` test inspects every `DescribeTags` form and asserts all tags are applied.
- Error isolation may be defeated by one fetch helper raising outside the `try`. Phase 1 and Phase 4 tests force a failing action and assert the rest of the graph remains.
- Final verification re-runs every phase Verify block after later phases. Phase 1 and Phase 2 tests therefore assert required edges/nodes are present, not that later-phase edges are absent; only Phase 4 asserts the exact full edge set.
- Adding edges only when both endpoint nodes exist is an assumption; Phase 4’s exact edge test confirms the approved fake account still contains every required edge.

## Open questions
- The spec does not say whether an edge should exist when the linked resource was filtered out (for example a terminated instance target). Assumption: `_add_edge` emits an edge only when both endpoint ids already exist as nodes. This keeps the graph self-consistent and does not change the approved fake-account result.
- The spec shows EKS `GET /clusters` but not EKS paging. Assumption: if the response contains `nextToken`, `_fetch_eks_clusters` follows `/clusters?nextToken=...` and appends every page’s `clusters` list.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/030-aws-assist-ui-piece-1-infrastructure/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/030-aws-assist-ui-piece-1-infrastructure`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

