<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/pod-inspector.md#rules-for-every-piece,docs/pod-inspector.md#facts-the-plan-must-not-guess,docs/pod-inspector.md#piece-1@6e0431a -->
# Intent: Pod log browser app

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
A person debugging a workload on the cluster has to leave the browser, remember the namespace, pod and container names, and run `kubectl` commands to read logs. Each hop is slow and error-prone, especially when a pod has restarted or is crash-looping.

## Outcome
The `pod-inspector/` module is a self-contained, read-only browser app that a person starts locally after `kubectl proxy`; it lists namespaces and pods with status and restarts, and shows a pod's container logs with tail, previous, refresh, auto-refresh and filter controls. It uses only the Python standard library and no CDN, follows the specified read-only Kubernetes API calls, and stays usable at phone width.

## Done when
- `K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py` serves `http://127.0.0.1:8080/`; the page lets a person pick a namespace, see pods with status and restarts, and read the selected pod's logs.
- `pod-inspector/` contains `app.py`, `index.html` and `README.md`; the app uses only the Python standard library, the page loads no CDN, and the README states what it is, the local run, the settings table, the routes and that it is read-only.
- `/healthz` returns `200 ok` without login; when `INSPECTOR_TOKEN` is set every other route needs Basic auth whose password is that token, with `401` and `WWW-Authenticate: Basic realm="pod-inspector"` otherwise; `/api/namespaces` returns sorted names, `/api/pods` returns name-sorted summaries with exactly `name`, `status`, `ready`, `restarts`, `node`, `created` and `containers` (status: first container waiting/terminated reason, else `status.reason`, else `status.phase`), and `/api/logs` returns the requested container log, with `400` validation errors, upstream 400–404 statuses, `502` for an unreachable API, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
- `index.html` remembers the namespace in `localStorage`, highlights non-`Running`/`Succeeded` statuses, and provides container, tail (100/500/2000/5000), previous, refresh, auto-refresh every 5 s, filter and visible API error controls, with a phone-width layout.
- `tests/test_pod_inspector_app.py` covers the summary cases (running, CrashLoopBackOff, completed, unscheduled), every route against a fake API including sorting and `previous=true`, login on/off and wrong password, `/healthz` open, every validation error, an upstream 404, an unreachable API, and that `index.html` exists and references the three API routes.
- The existing tests still pass.

## Not in scope
No exec, shell, port-forward, pod deletion or restart, edits, events, metrics, websocket log streaming, TLS or a domain name, image build or ECR repository, Terraform change, `gco-dev.yaml`, gco code, or new GitHub secret or variable. Deploying or exposing the browser in the cluster is left to a later piece.

## Open questions
None

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/pod-inspector.md#rules-for-every-piece`
- `docs/pod-inspector.md#facts-the-plan-must-not-guess`
- `docs/pod-inspector.md#piece-1`

