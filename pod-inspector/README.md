# Pod inspector

A small, self-contained, **read-only** web page for investigating pod issues on the EKS cluster: pick a
namespace, see its pods the way `kubectl get pods` shows them (status, ready, restarts, age, node), click one and
read a container's logs, current or previous (the crashed container's), with a line filter and auto-refresh.

It is two files, `app.py` (Python standard library only, no install step) and `index.html` (inline HTML, CSS and
JavaScript, no CDN). It only sends Kubernetes `GET` requests and never changes, deletes, execs into or
port-forwards to anything.

## Run it locally

With a kubeconfig for the cluster (`aws eks update-kubeconfig --region <region> --name <cluster>`):

```bash
kubectl proxy &                                   # the API on http://127.0.0.1:8001, using your credentials
K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py
# open http://127.0.0.1:8080/
```

## Settings

| Name | Default | What it does |
| :-- | :-- | :-- |
| `PORT` | `8080` | Port the page is served on. |
| `INSPECTOR_TOKEN` | empty (no login) | When set, every route but `/healthz` needs HTTP Basic auth with this as the password (any user name). |
| `K8S_API_URL` | `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT` | Kubernetes API address; in a pod the default is the cluster's API. |
| `K8S_TOKEN_FILE` | `/var/run/secrets/kubernetes.io/serviceaccount/token` | Bearer token, read on every call; skipped when the file is missing. |
| `K8S_CA_FILE` | `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt` | CA for an `https` API; the system CAs when the file is missing. |
| `AUDIT_REGIONS` | `eu-west-1` | Regions of the AWS cost audit's inventory, comma-separated. |
| `AWS_ENDPOINT_URL` | none | Sends every AWS call of the audit to this address instead (tests and local fakes). |

## Routes

All `GET`; any other method gets `405`. Errors are JSON `{"error": "..."}`.

| Route | Answer |
| :-- | :-- |
| `/` | the page |
| `/healthz` | `ok`, never needs a login |
| `/api/namespaces` | `{"namespaces": [...]}`, sorted |
| `/api/pods?namespace=...` | `{"pods": [{"name", "status", "ready", "restarts", "node", "created", "containers"}]}`, sorted by name |
| `/api/logs?namespace=...&pod=...&container=...&tail=...&previous=...` | the log as text; `tail` 1 to 5000 (default 500), `previous` `1`/`true` for the previous container |
| `/api/audit` (`?refresh=1`) | the AWS cost audit report plus `cached` and `age_seconds`; cached for an hour (see below) |

A Kubernetes API answer of 400 to 404 keeps its status; anything else, or an unreachable API, is `502`.

## AWS cost audit

The page's second view, **AWS cost audit**, does what `scripts/aws-cost-audit.ps1` does: the account identity,
daily usage by service for the last 8 days and today so far, a
side-by-side usage-type table for yesterday and today so far (Cost Explorer), and for each region
in `AUDIT_REGIONS` an inventory of what bills by the hour (running EC2, load balancers, Classic ELBs, unattached EBS
volumes, Elastic IPs, NAT gateways, EKS clusters), each check a collapsible section with its count.

Costs are **before credits**: both tables leave out `Credit` and `Refund` records (`audit.USAGE_ONLY`), because on an
account with credits (the AWS Free plan) each service's usage is cancelled by an equal credit and the bill alone reads
$0. A summary line above the service table, `Usage … · credits … · refunds … · you pay …`
(refunds only when non-zero), comes from one more query grouped by `RECORD_TYPE` (`credit_summary`). Amounts under a
cent show as `<$0.01`.

Dates are inclusive: each section shows one column per day, `–` means no amount for that day, and today is labelled
**so far**. Cost Explorer updates a few times a day, so today's figures fill in (until it has any, a note says
so). Dates are UTC, as Cost Explorer's are.

The **Run audit** button calls `GET /api/audit`. Cost Explorer charges $0.01 per request, and a run makes
3 Cost Explorer requests ($0.03), so a report is cached for 3600 seconds; **Refresh audit** (`/api/audit?refresh=1`)
runs it again. Each section reports its own error (access denied, a region not enabled) and the rest still shows.

In the cluster, credentials come from the EKS Pod Identity association `pod-inspector`/`pod-inspector` (role
`aws_iam_role.pod_inspector` in `terraform/iam.tf`); there are no AWS keys in the pod. Run it locally with read-only
keys in the environment:

```bash
AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 pod-inspector/app.py   # AWS_SESSION_TOKEN too, for temporary keys
```

The role's policy allows exactly `sts:GetCallerIdentity`, `ce:GetCostAndUsage`, `ec2:DescribeInstances`,
`ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`,
`elasticloadbalancing:DescribeLoadBalancers` and `eks:ListClusters`.

**Adding a check:** append a `Check(id, title, run)` to `CHECKS` in `audit.py` (`run(client, region)` returns a list
of dicts of strings), add its IAM action to the role, and add it to `scripts/aws-cost-audit.ps1` if you keep both.
The page renders any check without changes. `tests/test_pod_inspector_deploy.py` fails if an action the audit
calls is missing from the role.

## Code

`app.py` reads top to bottom: `Settings`/`load_settings`, `KubeClient` (the only code that talks to Kubernetes),
`summarize_pod`, then `make_handler`, where each route is a small function registered with `@route(path)`.
`aws.py` is the AWS client (SigV4, credentials) and `audit.py` the cost audit's checks and report. A new
read-only view is a new route plus a section in `index.html`. Tests: `tests/test_pod_inspector_app.py`,
`tests/test_pod_inspector_aws.py`.
