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

## Routes

All `GET`; any other method gets `405`. Errors are JSON `{"error": "..."}`.

| Route | Answer |
| :-- | :-- |
| `/` | the page |
| `/healthz` | `ok`, never needs a login |
| `/api/namespaces` | `{"namespaces": [...]}`, sorted |
| `/api/pods?namespace=...` | `{"pods": [{"name", "status", "ready", "restarts", "node", "created", "containers"}]}`, sorted by name |
| `/api/logs?namespace=...&pod=...&container=...&tail=...&previous=...` | the log as text; `tail` 1 to 5000 (default 500), `previous` `1`/`true` for the previous container |

A Kubernetes API answer of 400 to 404 keeps its status; anything else, or an unreachable API, is `502`.

## Code

`app.py` reads top to bottom: `Settings`/`load_settings`, `KubeClient` (the only code that talks to Kubernetes),
`summarize_pod`, then `make_handler`, where each route is a small function registered with `@route(path)`. A new
read-only view is a new route plus a section in `index.html`. Tests: `tests/test_pod_inspector_app.py`.
