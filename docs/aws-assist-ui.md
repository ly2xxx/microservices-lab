# AWS assist UI

A new module, `aws-assist-ui/`, that draws the cluster's AWS infrastructure as a diagram of real connections, to
open side by side with the pod inspector. It shows the internet, public IPs, load balancers and the Kubernetes
Services they serve, nodes, volumes and the EKS cluster. Every link comes from AWS's own records (network
interfaces, target groups, tags), never from a guess. It is the first part of an "AWS assist" family: a later
`aws-assist-mcp` module (not in this epic) will let an admin manage the cluster, with retrieval over what
aws-assist-ui collects. Built in 3 pieces, in order, merged into `epic/aws-assist-ui`.

## Rules for every piece

- **Module layout.** `aws-assist-ui/graph.py` (collect and build the graph), `aws-assist-ui/app.py` (web server),
  `aws-assist-ui/index.html` (the page: inline HTML, CSS, JavaScript and SVG, no CDN), `aws-assist-ui/README.md`.
  Python standard library only. The AWS client is `pod-inspector/aws.py` (`AwsClient`, `AwsError`, `find_all`,
  `text`), reused as it is, not copied. `app.py` imports `aws` from its own directory (it is in the ConfigMap there)
  and otherwise from `../pod-inspector`. It is to move to a shared place when `aws-assist-mcp` arrives.
- **Read-only, free calls only.** EC2 `DescribeAddresses`, `DescribeNetworkInterfaces`, `DescribeInstances`,
  `DescribeVolumes`, `DescribeNatGateways`; ELB v2 `DescribeLoadBalancers`, `DescribeTags`, `DescribeTargetGroups`,
  `DescribeTargetHealth`; Classic ELB `DescribeLoadBalancers`, `DescribeTags`; EKS `ListClusters`. No Cost
  Explorer, no Kubernetes API, no LLM.
- **Facts only.** An edge exists only when an AWS field links the two resources. Anything that can't be linked
  is still drawn, unconnected and flagged.
- **Errors stay local**: a failing call adds `{"step", "error"}` to its region's `errors`, and the rest is drawn.
- **Same deployment pattern as the pod inspector** (`docs/pod-inspector.md`): code in a ConfigMap on the pinned
  python image, HTTP Basic login with `LITELLM_MASTER_KEY`, a public NLB only with `DEPLOY_PROFILE` dev and a key,
  a read-only Pod Identity role, deployed and removed by `deploy.yaml`. No new GitHub secret or variable.
- **Tests**: pytest, offline; AWS is the fake in `tests/test_pod_inspector_aws.py` (`from test_pod_inspector_aws
  import _FakeAws, KEYS`; `_FakeAws().respond = callable(request) -> (status, body, content type)`, request has
  `form`, `headers`, `path`, `body`); page logic is tested in Node like `tests/test_pod_inspector_app.py` does.

## Facts the plan must not guess

Read on 2026-12-08. Use these exactly.

- `pod-inspector/aws.py`: `AwsClient(env)` with `query(service, region, params)` (form POST; returns the XML root;
  raises `AwsError(status, code, message)`) and `rest(service, region, path)` (GET JSON); `find_all(element, name)`
  and `text(element, name)` ignore namespaces; `AWS_ENDPOINT_URL` sends every call to one host (tests). Signing name
  `elasticloadbalancing` for both ELB APIs, versions `2015-12-01` (v2) and `2012-06-01` (Classic); EC2 `2016-11-15`.
- AWS answers (direct children; EC2 lists are `.../item`, ELB lists are `.../member`):
  `DescribeAddresses` `addressesSet/item`: `publicIp`, `allocationId`, `associationId`, `networkInterfaceId`,
  `instanceId`. `DescribeNetworkInterfaces` (params `NetworkInterfaceId.N`) `networkInterfaceSet/item`:
  `networkInterfaceId`, `description`, `interfaceType`, `attachment/instanceId`. ELB ENI descriptions are `ELB
  net/<name>/<id>` (NLB), `ELB app/<name>/<id>` (ALB), `ELB <name>` (Classic); a NAT gateway's is `Interface for NAT
  Gateway <nat-id>`. `DescribeInstances` `reservationSet/item/instancesSet/item`: `instanceId`, `instanceType`,
  `instanceState/name`, `privateIpAddress`, `tagSet/item` `key`/`value` (`Name`, `eks:cluster-name`,
  `eks:nodegroup-name`). `DescribeVolumes` `volumeSet/item`: `volumeId`, `size`, `volumeType`, `status`,
  `attachmentSet/item/instanceId`, `tagSet/item` (`kubernetes.io/created-for/pvc/namespace` and `.../pvc/name`).
  `DescribeNatGateways` `natGatewaySet/item`: `natGatewayId`, `state`, `vpcId`. ELB v2 `DescribeLoadBalancers`
  `DescribeLoadBalancersResult/LoadBalancers/member`: `LoadBalancerArn`, `LoadBalancerName`, `Type`, `Scheme`,
  `DNSName`, `State/Code`; `DescribeTags` (params `ResourceArns.member.N`, at most 20)
  `DescribeTagsResult/TagDescriptions/member`: `ResourceArn`, `Tags/member` `Key`/`Value`; `DescribeTargetGroups`
  `TargetGroups/member`: `TargetGroupArn`, `TargetGroupName`, `Port`, `TargetType`, `LoadBalancerArns/member`;
  `DescribeTargetHealth` (param `TargetGroupArn`) `TargetHealthDescriptions/member`: `Target/Id`, `Target/Port`,
  `TargetHealth/State`. Classic `DescribeLoadBalancers` `LoadBalancerDescriptions/member`: `LoadBalancerName`,
  `DNSName`, `Scheme`, `Instances/member/InstanceId`; Classic `DescribeTags` (params `LoadBalancerNames.member.N`,
  at most 20) `TagDescriptions/member`: `LoadBalancerName`, `Tags/member`. Paging: EC2 `nextToken`, ELB
  `NextMarker`. EKS `GET /clusters` → `{"clusters": [...]}`. Load balancers made for Kubernetes Services carry the
  tag `kubernetes.io/service-name` = `<namespace>/<name>` (`scripts/sweep-litellm-ui-lb.sh` relies on it).
- Pod inspector patterns to mirror (read them): `pod-inspector/app.py` (`load_settings`, `make_handler` with
  `@route`, Basic login, `_send`/`_send_json`, `Cache-Control: no-store`, `nosniff`, `log_message`),
  `kubernetes/pod-inspector.yaml` and `-public.yaml`, `scripts/pod-inspector-up.sh` (`APP_FILES`, `indent`, `|-`,
  checksum, regions check, public or port-forward) and `-down.sh`, `terraform/iam.tf` `pod_inspector` resources,
  and `tests/test_pod_inspector_deploy.py` (fake kubectl, `_job_block`, `_step_names`, `_step_block`).
- `.github/workflows/deploy.yaml`: deploy steps end `... Deploy LiteLLM gateway`, `Deploy pod inspector`, `Seed
  database fixture (idempotent)`. Destroy steps include `Delete pod inspector (releases its load balancer)` and
  `Sweep orphaned pod inspector load balancer` (directly before `Delete node groups (EKS refuses to delete a cluster
  that has them)`). Tests pin those neighbours. `tests/test_settings_doc.py` `ALLOWED_USERS` holds `pod-inspector`.

## Done

- Piece 1 (#235, follow-up #236): `aws-assist-ui/graph.py` — `build_graph(client, region)` → `{"region", "nodes",
  "edges", "errors"}` and `collect(client, regions)` → `{"generated", "regions", "graphs"}`; node kinds and ids as in
  Piece 1; an EIP's label is its public IP (`detail.allocation` holds the id); a Classic ELB failure is step
  `DescribeLoadBalancers (Classic)`; "no targets" only when targets were read. Tests:
  `tests/test_aws_assist_ui_graph.py` (`_GraphAccount` fake account; `from test_pod_inspector_aws import KEYS,
  _client, _FakeAws`). Whole suite: 703.
- Piece 2 (#241, follow-up #242): `aws-assist-ui/app.py` (`Settings(port, token, regions)`, `load_settings` reading
  `PORT`, `ASSIST_UI_TOKEN`, `REGIONS`, `make_handler(settings, page, collect=None)` with `/healthz`, `/`,
  `/api/graph`, `CACHE_SECONDS = 60.0`; a refresh that waited gets the result just collected; `main()` imports `aws`
  from beside it or `../pod-inspector`, then `graph`); `aws-assist-ui/index.html` (`layout`, `neighbours`,
  `graphForRegion`, `subtitle`; columns only for kinds present; edge labels on selection); `aws-assist-ui/README.md`.
  Tests: `tests/test_aws_assist_ui_app.py`. Whole suite: 737.
- Piece 3 (#248, follow-up #249): `terraform/iam.tf` `aws_iam_role.aws_assist_ui`, `aws_iam_role_policy.aws_assist_ui` (the
  10 actions `graph.py` calls), `aws_eks_pod_identity_association.aws_assist_ui`; `kubernetes/aws-assist-ui.yaml`
  (namespace `aws-assist`, no RBAC) and `-public.yaml`; `scripts/aws-assist-ui-up.sh` / `-down.sh`; `deploy.yaml` steps
  `Deploy AWS assist UI`, `Delete AWS assist UI (releases its load balancer)`, `Sweep orphaned AWS assist UI load
  balancer`; README `## AWS assist UI`; `docs/settings.md` rows `ASSIST_UI_TOKEN`, `REGIONS`. Tests:
  `tests/test_aws_assist_ui_deploy.py`. Whole suite: 772.

## Piece 1: The infrastructure graph

`aws-assist-ui/graph.py` turns a region's AWS resources into `{"region", "nodes", "edges", "errors"}`.

- Node: `{"id", "kind", "label", "detail": {str: str}, "flags": [str]}`. Kinds and ids: `internet` (`internet`),
  `eip` (`eip:<allocationId>`), `load_balancer` (`lb:<name>`, detail `type` `network`/`application`/`classic`,
  `scheme`, `dns`, `state`), `nat_gateway` (`nat:<id>`), `k8s_service` (`svc:<ns>/<name>`), `instance` (`i:<id>`,
  label the `Name` tag or the id, detail `type`, `state`, `private_ip`, `nodegroup`), `volume` (`vol:<id>`, label
  `<pvc namespace>/<pvc name>` when tagged, else the id; detail `size_gib`, `type`), `eks_cluster` (`eks:<name>`).
- Edges `{"from", "to", "label"}`, always pointing this way: `internet → eip`; `internet → load_balancer` for an
  internet-facing load balancer with no EIP; `eip → load_balancer` / `→ nat_gateway` / `→ instance`, found through
  the address's network interface (description or attachment); `load_balancer → k8s_service` (tag); `load_balancer
  → instance`, labelled `<port> <health state>` (v2 target groups, instance targets) or `registered` (Classic);
  `instance → volume` (attachment); `instance → eks_cluster` (`eks:cluster-name` tag).
- Flags: `idle` (EIP without `associationId`), `unattached` (volume `available`), `no targets` (load balancer
  without any), `unhealthy` (a target whose state isn't `healthy`), `stopped` (instance not `running`).
- `build_graph(client, region)` makes each AWS call in its own `try`; `collect(client, regions)` returns
  `{"generated": "<UTC ISO>", "regions": [...], "graphs": [<one per region>]}`. Only running and stopped
  instances, volumes, addresses, NAT gateways in `available`/`pending`, every load balancer, every EKS cluster.
- Tests `tests/test_aws_assist_ui_graph.py`: one fake account with an NLB with 3 EIPs (ENI descriptions `ELB net/…`),
  a target group with a healthy and an unhealthy instance target, a Classic ELB with an instance, the
  `kubernetes.io/service-name` tags, a PVC volume and an unattached one, an idle EIP, a NAT gateway EIP, and
  `eks:cluster-name` tags; assert the exact edges and flags, paging of instances and tags, the 20-ARN tag batches,
  error isolation, and that no node id repeats.

## Piece 2: The diagram page

A person runs `AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 aws-assist-ui/app.py`, opens
`http://127.0.0.1:8080/`, and sees the diagram.

- `app.py`: `Settings` (`port` from `PORT`, default 8080; `token` from `ASSIST_UI_TOKEN`; `regions` from `REGIONS`,
  default `eu-west-1`, same check as the pod inspector's `AUDIT_REGIONS`), `make_handler(settings, page,
  collect=None)` with `/healthz` (open), `/`, `/api/graph` (`refresh=1` forces; otherwise cached 60 s; one run
  at a time; 503 when `collect` is None), the pod inspector's login, headers and access log; `main()`.
- `index.html`: a region `<select>`, Refresh, the generated time and per-region errors. An SVG diagram lays out one
  column per kind in the order internet, eip, load_balancer + nat_gateway, k8s_service, instance, volume,
  eks_cluster, with nodes sorted by label and edges drawn as curves with their labels. Flagged nodes are outlined in
  the warning colour. Clicking a node highlights its edges and shows its detail in a side panel. There is a legend.
  It works at phone width (the SVG scrolls), and values are written with `textContent` and SVG `textContent` only.
  Pure functions `layout(graph)` (→ node positions and edge paths) and `neighbours(graph, id)` are tested in Node.
- `README.md`: what it is, local run, settings, routes, the IAM actions, and that aws-assist-mcp comes next.
- Tests `tests/test_aws_assist_ui_app.py`: the routes, login, cache, 503, regions parsing, and in Node
  `layout` (columns, no overlap, edge endpoints) and `neighbours`; page text (no CDN, no `innerHTML`).

## Piece 3: Deploy and destroy with the cluster

- Terraform `terraform/iam.tf`: `aws_iam_role.aws_assist_ui` (`${var.app_name}-aws-assist-ui-role`, trusted like
  `pod_inspector`), `aws_iam_role_policy.aws_assist_ui` with exactly the Rules' actions (`ec2:Describe…`,
  `elasticloadbalancing:Describe…`, `eks:ListClusters`), `aws_eks_pod_identity_association.aws_assist_ui`
  (namespace `aws-assist`, service account `aws-assist-ui`).
- `kubernetes/aws-assist-ui.yaml`: Namespace `aws-assist`, ServiceAccount, Deployment and ClusterIP Service
  `aws-assist-ui` (no Kubernetes RBAC: it never calls the Kubernetes API), env `ASSIST_UI_TOKEN` (Secret
  `aws-assist-ui` key `token`) and `REGIONS` (`__REGIONS__`), the pod inspector's security settings.
  `kubernetes/aws-assist-ui-public.yaml`: Service `aws-assist-ui-public`, internet-facing NLB.
- `scripts/aws-assist-ui-up.sh` (env `AWS_ASSIST_UI_TOKEN`, `DEPLOY_PROFILE`, `REGIONS`): ConfigMap
  `aws-assist-ui-app` = `aws-assist-ui/*.py`, `index.html` and `pod-inspector/aws.py`; otherwise as the pod
  inspector's, printing `AWS assist UI: http://<host>/`. `scripts/aws-assist-ui-down.sh` deletes the namespace.
- `deploy.yaml`: `Deploy AWS assist UI` right after `Deploy pod inspector` (env `AWS_ASSIST_UI_TOKEN: ${{
  secrets.LITELLM_MASTER_KEY }}`, `DEPLOY_PROFILE`, `REGIONS: ${{ env.AWS_REGION }},${{ env.S3_AWS_REGION }}`);
  destroy `Delete AWS assist UI (releases its load balancer)` right after `Delete pod inspector …`, and `Sweep
  orphaned AWS assist UI load balancer` right after the pod inspector sweep (`if: always()`, `SERVICE_NAME:
  aws-assist/aws-assist-ui-public`).
- Docs: README `## AWS assist UI`; `docs/settings.md` rows `ASSIST_UI_TOKEN`, `REGIONS`, `aws-assist-ui` added to
  `LITELLM_MASTER_KEY`, `DEPLOY_PROFILE` and `PORT`; `ALLOWED_USERS` gets `aws-assist-ui`.
- Tests `tests/test_aws_assist_ui_deploy.py`: the Terraform blocks and exact actions (equal to the calls `graph.py`
  makes), manifests, the up script (ConfigMap includes `aws.py`, regions check, public or port-forward, no token
  leak), the down script, the workflow positions, the docs.
