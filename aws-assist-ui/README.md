# AWS assist UI

A small, self-contained, **read-only** web page that draws the cluster's AWS infrastructure as a diagram of real
connections: the internet, public IPs, load balancers and the Kubernetes Services they serve, NAT gateways, nodes,
their volumes and the EKS cluster. Open it side by side with the pod inspector to see what each pod runs behind.

Every line in the diagram is a link AWS records, never a guess from names: a public IP's network interface (whose
description names the load balancer or NAT gateway that owns it), a target group's registered targets and their
health, a Classic ELB's instances, a volume's attachment, and the `kubernetes.io/service-name` and `eks:cluster-name`
tags. Something nothing links to is still drawn, unconnected. Flags mark what bills without doing anything: an idle
public IP, an unattached volume, a load balancer with no targets, an unhealthy target, a stopped instance. It makes
no AWS writes.

It is three files: `graph.py` (collects and builds the graph), `app.py` (web server) and `index.html` (inline HTML,
CSS, JavaScript and SVG, no CDN), on the Python standard library. The AWS client (SigV4, credentials) is the pod
inspector's `pod-inspector/aws.py`.

## Run it locally

With read-only AWS keys in the environment (`AWS_SESSION_TOKEN` too, for temporary keys):

```bash
AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 aws-assist-ui/app.py
# open http://127.0.0.1:8080/
```

## Settings

| Name | Default | What it does |
| :-- | :-- | :-- |
| `PORT` | `8080` | Port the page is served on. |
| `ASSIST_UI_TOKEN` | empty (no login) | When set, `/` and `/api/graph` need HTTP Basic auth with this as the password (any user name). |
| `REGIONS` | `eu-west-1` | Regions to draw, comma-separated; checked like the pod inspector's `AUDIT_REGIONS`. |
| `AWS_ENDPOINT_URL` | none | Sends every AWS call to this address instead (tests and local fakes). |

## Routes

All `GET`; any other method gets `405`.

| Route | Answer |
| :-- | :-- |
| `/healthz` | `{"status": "ok"}`, never needs a login |
| `/` | the page |
| `/api/graph` | `{"generated", "regions", "graphs": [{"region", "nodes", "edges", "errors"}]}`; cached 60 seconds, `refresh=1` collects again; `503` when no collector is configured |

## AWS calls (the IAM actions it needs)

All read-only and free: EC2 `DescribeAddresses`, `DescribeNetworkInterfaces`, `DescribeInstances`,
`DescribeVolumes`, `DescribeNatGateways`; ELB v2 `DescribeLoadBalancers`, `DescribeTags`, `DescribeTargetGroups`,
`DescribeTargetHealth`; Classic ELB `DescribeLoadBalancers`, `DescribeTags`; EKS `ListClusters`. No Cost Explorer,
no Kubernetes API, no model. A failing call shows its error above the diagram and the rest is still drawn.

## Next

`aws-assist-mcp` comes next: an MCP server that lets an admin manage the cluster, with retrieval over what this
module collects. When it arrives, the shared AWS client moves out of `pod-inspector/` into a common place.
