<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#piece-1@7bbf581 -->
## Summary
Adds `aws-assist-ui/graph.py`, a read-only module that collects one region's approved EC2, ELB, Classic ELB and EKS resources and builds the infrastructure graph data. It adds `build_graph(client, region)` and `collect(client, regions)` plus offline pytest coverage in `tests/test_aws_assist_ui_graph.py`; no page, server or deployment changes.

## Behaviour
1. Given a region and an AWS client, when `build_graph(client, region)` returns, then the result has keys `region`, `nodes`, `edges`, `errors`, where `region` equals the input, `nodes` and `edges` are lists, and `errors` is a list.
2. Given the client records requests, when `build_graph` runs, then it makes only the approved EC2, ELB v2, Classic ELB and EKS describe/list calls listed in Interfaces, and no other AWS operation.
3. Given EC2 instances in states other than `running` or `stopped`, when `build_graph` runs, then no instance node is created for them; every `running` or `stopped` instance is a node.
4. Given NAT gateways whose state is not `available` or `pending`, when `build_graph` runs, then no NAT gateway node is created for them; every `available` or `pending` NAT gateway is a node.
5. Given volumes, addresses, load balancers from both ELB APIs, and EKS cluster names returned by the approved calls, when `build_graph` runs, then every one is a node, without filtering by tag or attachment status.
6. Given any node in `nodes`, when inspected, then it has keys `id`, `kind`, `label`, `detail`, `flags`; `id`, `kind` and `label` are strings, `detail` is a dict with string values, and `flags` is a list of strings.
7. Given any graph with multiple resources, when `build_graph` returns, then no two nodes have the same `id`.
8. Given each supported node kind, when built, then `id` is exactly `internet`, `eip:<allocationId>`, `lb:<name>`, `nat:<id>`, `svc:<ns>/<name>`, `i:<id>`, `vol:<id>`, or `eks:<name>`.
9. Given an instance node, when built, then its label is the `Name` tag value when present, else the instance id; its `detail` has keys `type`, `state`, `private_ip`, `nodegroup`, with `nodegroup` read from the `eks:nodegroup-name` tag when present.
10. Given a volume node, when built, then its label is `<pvc namespace>/<pvc name>` when both PVC tags are present, else the volume id; its `detail` has keys `size_gib`, `type`.
11. Given a load balancer node, when built, then its `detail` has keys `type`, `scheme`, `dns`, `state`; for ELB v2 `type` is lowercased `Type`, `state` is `State/Code`, and Classic uses the Open Questions value for `state`.
12. Given any node that does not match an approved flag, when built, then its `flags` is `[]`.
13. Given an EIP without `associationId`, when built, then its EIP node has flag `idle`.
14. Given a volume whose status is `available`, when built, then its volume node has flag `unattached`.
15. Given a load balancer with no v2 target health descriptions in any linked target group and no Classic `Instances/member`, when built, then its load balancer node has flag `no targets`.
16. Given a v2 instance target whose `TargetHealth/State` is not `healthy`, when built, then the target instance node has flag `unhealthy`.
17. Given an instance whose state is not `running`, when built, then its instance node has flag `stopped`.
18. Given any edge in `edges`, when inspected, then it has keys `from`, `to`, `label` with string values.
19. Given an EIP node and a load balancer node, when the address's network-interface description or attachment links the EIP to that load balancer, then an edge `eip → load_balancer` exists; when they are not linked, no such edge is invented.
20. Given an EIP node and a NAT gateway or instance, when the address's network-interface description or attachment links the EIP to that NAT gateway or instance, then an edge `eip → nat_gateway` or `eip → instance` exists; when they are not linked, no such edge is invented.
21. Given an EIP node, when built, then an edge `internet → eip` exists; given an internet-facing load balancer with no EIP link, then an edge `internet → load_balancer` exists.
22. Given a load balancer with tag `kubernetes.io/service-name` equal to `<ns>/<name>`, when built, then a `k8s_service` node with id `svc:<ns>/<name>` exists and an edge `load_balancer → k8s_service` exists.
23. Given a v2 target group linked to a load balancer and an instance target with `Target/Port` and `TargetHealth/State`, when built, then an edge `load_balancer → instance` exists labelled `<port> <health state>`.
24. Given a Classic load balancer with `Instances/member/InstanceId`, when built, then an edge `load_balancer → instance` exists labelled `registered`.
25. Given a volume with an `attachmentSet/item/instanceId` linking it to an included instance, when built, then an edge `instance → volume` exists.
26. Given an included instance with tag `eks:cluster-name` matching an included EKS cluster, when built, then an edge `instance → eks_cluster` exists.
27. Given a resource whose linking AWS field is absent, when built, then the resource remains as a node, no edge is created from that absent field, and any approved flag that applies is set.
28. Given all approved AWS calls succeed, when `build_graph` returns, then `errors` is `[]`.
29. Given any approved AWS call raises `AwsError`, when `build_graph` runs, then the remaining approved calls still run, their nodes and edges are present, and `errors` contains a `{"step", "error"}` entry with string values.
30. Given EC2 or ELB responses that include `nextToken` or `NextMarker`, when `build_graph` runs, then it follows paging and includes resources from every page.
31. Given more than 20 load balancer ARNs or Classic load balancer names needing tags, when tags are fetched, then each ELB v2 `DescribeTags` request uses at most 20 `ResourceArns.member.N` values and each Classic `DescribeTags` request uses at most 20 `LoadBalancerNames.member.N` values, and all returned tags are applied.
32. Given `collect(client, regions)` with a non-empty list, when it returns, then it has keys `generated`, `regions`, `graphs`; `generated` is a UTC ISO 8601 string; `regions` equals the input list; and `graphs` has one `build_graph` result per input region in the same order.
33. Given `collect(client, [])`, when it returns, then `regions` is `[]`, `graphs` is `[]`, and no AWS call is made.
34. Given two requested regions where one region's AWS calls fail, when `collect` returns, then both regions have a graph, the failing region's graph has the error entry, and the other graph is still produced.
35. Given the repository's existing test suite, when run offline, then it still passes.

## Interfaces
In `aws-assist-ui/graph.py`:
```python
def build_graph(client, region)
def collect(client, regions)
```
- `client` is the existing `pod-inspector/aws.py` `AwsClient`; `region` is a region string; `regions` is a list of region strings.
- `build_graph` returns `{"region": str, "nodes": list[dict], "edges": list[dict], "errors": list[dict]}`.
- Each `errors` entry is `{"step": str, "error": str}`.
- `collect` returns `{"generated": str, "regions": list[str], "graphs": list[dict]}`; `generated` is a UTC ISO 8601 timestamp, `regions` is the requested list, and `graphs` contains one `build_graph` result per region in the same order.
- Node shape: `{"id": str, "kind": str, "label": str, "detail": dict[str, str], "flags": list[str]}`.
- Supported node kinds and ids: `internet` (`internet`), `eip` (`eip:<allocationId>`), `load_balancer` (`lb:<name>`), `nat_gateway` (`nat:<id>`), `k8s_service` (`svc:<ns>/<name>`), `instance` (`i:<id>`), `volume` (`vol:<id>`), `eks_cluster` (`eks:<name>`).
- Specified `detail` keys: `load_balancer` has `type`, `scheme`, `dns`, `state`; `instance` has `type`, `state`, `private_ip`, `nodegroup`; `volume` has `size_gib`, `type`. Other detail keys are under Open questions.
- Specified labels: `instance` uses the `Name` tag value when present, else the id; `volume` uses `<pvc namespace>/<pvc name>` when both PVC tags are present, else the id. Other labels are under Open questions.
- Edge shape: `{"from": str, "to": str, "label": str}`.
- Approved edge directions: `internet → eip`, `internet → load_balancer` for internet-facing load balancers with no EIP link, `eip → load_balancer`, `eip → nat_gateway`, `eip → instance`, `load_balancer → k8s_service`, `load_balancer → instance`, `instance → volume`, `instance → eks_cluster`.
- Approved flags: `idle`, `unattached`, `no targets`, `unhealthy`, `stopped`.
- Approved AWS calls only: EC2 `DescribeAddresses`, `DescribeNetworkInterfaces`, `DescribeInstances`, `DescribeVolumes`, `DescribeNatGateways`; ELB v2 `DescribeLoadBalancers`, `DescribeTags`, `DescribeTargetGroups`, `DescribeTargetHealth`; Classic ELB `DescribeLoadBalancers`, `DescribeTags`; EKS `ListClusters`.

In `tests/test_aws_assist_ui_graph.py`:
- New pytest module using the existing fake from `tests/test_pod_inspector_aws.py` (`from test_pod_inspector_aws import _FakeAws, KEYS`).
- Covers the approved fake account, exact edges and flags, paging, 20-ARN tag batches, error isolation, and unique node ids.
- No changes to `pod-inspector/aws.py`; its existing `AwsClient`, `AwsError`, `find_all` and `text` are reused unchanged.

## Out of scope
- The web server, HTML page, browser rendering, SVG drawing, or any `aws-assist-ui/app.py`, `index.html` or `README.md`.
- Deployment to the cluster, public NLB, login, IAM or Terraform changes for the UI.
- Cost Explorer, Kubernetes API calls, LLM use, cost calculation, or any resource mutation.
- New GitHub secrets or variables; changes to AWS resources.
- Changes to `pod-inspector/aws.py`, new AWS client methods, or AWS calls outside the approved describe/list list.
- New node kinds, edge directions, labels, flags, or resource filters beyond those in this specification.
- Deciding or exposing deployment region configuration; `collect` receives the region list from its caller.

## Open questions
- The approved design gives labels for `instance` and `volume` only. For `internet`, `eip`, `load_balancer`, `nat_gateway`, `k8s_service` and `eks_cluster`, assumption: labels are `internet`, `allocationId`, `LoadBalancerName`, `natGatewayId`, `<ns>/<name>`, and cluster name respectively.
- The approved design gives `detail` keys for `load_balancer`, `instance` and `volume` only. For `internet`, `eip`, `nat_gateway`, `k8s_service` and `eks_cluster`, assumption: `detail` is `{}`.
- The approved design gives an edge label only for `load_balancer → instance`. Assumption: every other edge label is `""`.
- Classic ELB responses have no `State`, but `load_balancer` detail includes `state`. Assumption: Classic load balancers use `""` for `state`.
- Optional tag/detail values with no AWS field use `""`; a volume uses `<pvc namespace>/<pvc name>` only when both PVC tags are present, otherwise the volume id.
- The exact `step` and `error` string values in `errors` are not given. Assumption: `step` is the approved AWS action name that failed and `error` is the AWS error message string.
