# aws-assist-tools

This cluster's read-only answers over MCP, so a tutor or an IDE asks one server instead of the AWS assist UI and
pod-inspector separately. It serves the streamable-HTTP endpoint at `/mcp` on port 8080 (Service port 80).

It only reads: every backend call is a GET, and nothing here writes to Kubernetes, AWS or the history store. The AWS
assist UI calls use HTTP Basic `admin:<ASSIST_UI_TOKEN>`; the pod-inspector calls use `admin:<INSPECTOR_TOKEN>`.

## Tools

| Tool | Answers |
| :-- | :-- |
| `cluster_graph` | Every region's AWS resources and edges; pass `region` to keep one region. |
| `search_notes` | The best `k` sections of the tutor's notes for a query, best first. |
| `node_details` | One resource by graph id, with the links that touch it in graph order. |
| `pod_logs` | One container's log, `tail` lines from 1 to 5000 (default 200). |
| `cost_report` | The AWS cost audit; `refresh=True` runs the audit again. |

## Settings

| Variable | Default | Required |
| :-- | :-- | :-- |
| `AWS_ASSIST_URL` | `http://aws-assist-ui.aws-assist.svc.cluster.local` | no |
| `ASSIST_UI_TOKEN` | — | yes |
| `POD_INSPECTOR_URL` | `http://pod-inspector.pod-inspector.svc.cluster.local` | no |
| `INSPECTOR_TOKEN` | — | yes |

A missing required variable raises a `RuntimeError` that names it; a backend error becomes
`RuntimeError("<status>: <error>")`, and neither message ever carries a token.

## Run it

```bash
pip install -r aws-assist-tools/requirements.txt
ASSIST_UI_TOKEN=... INSPECTOR_TOKEN=... python3 aws-assist-tools/server.py
```

## Running in the cluster

The deploy runs it after the AWS assist UI, which creates the `aws-assist` namespace. Inside the cluster it answers at
`http://aws-assist-tools.aws-assist.svc.cluster.local/mcp` (the Service is `aws-assist-tools` in `aws-assist`, port 80
to 8080).

From an IDE on your machine, either forward the port:

```bash
kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80
```

or read the NLB hostname the Service's load balancer gets:

```bash
kubectl get service aws-assist-tools -n aws-assist -o jsonpath="{.status.loadBalancer.ingress[0].hostname}"
```

Then register it with Claude Code over streamable HTTP, against the forwarded port:

```bash
claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp
```
