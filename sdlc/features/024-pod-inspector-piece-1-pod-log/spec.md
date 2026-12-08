<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/pod-inspector.md#rules-for-every-piece,docs/pod-inspector.md#facts-the-plan-must-not-guess,docs/pod-inspector.md#piece-1@93ac3ea -->
## Summary
Adds the self-contained, read-only `pod-inspector/` browser app (`app.py`, `index.html`, `README.md`) and its pytest coverage in `tests/test_pod_inspector_app.py`. A person running `kubectl proxy` can start the app locally, pick a namespace, see pods with status and restarts, and read container logs with tail, previous, refresh, auto-refresh and filter controls. The app uses only the Python standard library, loads no CDN, and leaves the existing test suite passing.

## Behaviour
1. Given `K8S_API_URL` points at a fake Kubernetes API on `127.0.0.1` with an ephemeral port, when the app is started with `python3 pod-inspector/app.py`, then `GET /` returns `200` with `Content-Type: text/html; charset=utf-8` and the contents of `pod-inspector/index.html`.
2. Given the app is running, when `GET /healthz` is made without credentials, then it returns `200` with body `ok` even when `INSPECTOR_TOKEN` is set.
3. Given `INSPECTOR_TOKEN` is empty, when a route other than `/healthz` is requested without `Authorization`, then it is served without a `401`.
4. Given `INSPECTOR_TOKEN` is set, when any route other than `/healthz` is requested without `Authorization`, then it returns `401` with `{"error": "login required"}` and `WWW-Authenticate: Basic realm="pod-inspector"`.
5. Given `INSPECTOR_TOKEN` is set, when a request uses HTTP Basic auth with any user name and a password equal to the token, then the route is served.
6. Given `INSPECTOR_TOKEN` is set, when a request uses HTTP Basic auth with a wrong password, then it returns `401` with `{"error": "login required"}` and `WWW-Authenticate: Basic realm="pod-inspector"`.
7. Given `INSPECTOR_TOKEN` is a sentinel value, when authorized and unauthorized requests are handled, then the sentinel does not appear in response bodies or captured server output.
8. Given any response is received, when inspected, then it has `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
9. Given a request whose method is not `GET`, when handled, then it returns `405`.
10. Given `INSPECTOR_TOKEN` is empty, when an unknown path is requested with `GET`, then it returns `404` with `{"error": "not found"}`.
11. Given the fake Kubernetes API returns namespaces in unsorted order, when `GET /api/namespaces` is handled, then the app sends `GET /api/v1/namespaces` and returns `200` with `{"namespaces": [names sorted]}`.
12. Given the fake Kubernetes API returns no namespaces, when `GET /api/namespaces` is handled, then it returns `200` with `{"namespaces": []}`.
13. Given `/api/pods` is requested with a missing or regex-invalid `namespace`, when handled, then it returns `400` with a JSON body containing an `error` string and makes no upstream call.
14. Given `GET /api/pods?namespace=default` is handled and the fake Kubernetes API returns pods out of name order, then the app sends `GET /api/v1/namespaces/default/pods` and returns `200` with `{"pods": [summaries sorted by name]}`.
15. Given the fake Kubernetes API returns no pods, when `GET /api/pods?namespace=default` is handled, then it returns `200` with `{"pods": []}`.
16. Given a pod with `metadata.name` `web-1`, `metadata.creationTimestamp` `2026-01-02T03:04:05Z`, `spec.nodeName` `node-a`, `spec.containers` named `app` and `sidecar` in that order, and `status.containerStatuses` where `app` has `ready: true`, `restartCount: 1`, no `state.waiting.reason` and no `state.terminated.reason`, `sidecar` has `ready: false`, `restartCount: 2`, and `status.phase` is `Running`, when `summarize_pod` is called, then it returns exactly `{"name": "web-1", "status": "Running", "ready": "1/2", "restarts": 3, "node": "node-a", "created": "2026-01-02T03:04:05Z", "containers": ["app", "sidecar"]}`.
17. Given a pod whose first container in `status.containerStatuses` has `state.waiting.reason` `CrashLoopBackOff`, when `summarize_pod` is called, then `status` is `CrashLoopBackOff`.
18. Given a pod whose first container in `status.containerStatuses` has `state.terminated.reason` `Completed`, when `summarize_pod` is called, then `status` is `Completed`.
19. Given a pod with no waiting or terminated container reason and `status.reason` `Evicted`, when `summarize_pod` is called, then `status` is `Evicted`.
20. Given a pod with one spec container, no `status.containerStatuses`, no `spec.nodeName`, and `status.phase` `Pending`, when `summarize_pod` is called, then `node` is `""`, `status` is `Pending`, `ready` is `"0/1"`, and `restarts` is `0`.
21. Given `GET /api/logs` with valid `namespace`, `pod` and `container` and with no `tail` or `previous`, when handled, then the app sends `GET /api/v1/namespaces/{ns}/pods/{pod}/log?container={c}&tailLines=500&timestamps=true` and returns `200` with `Content-Type: text/plain; charset=utf-8` and the upstream log text.
22. Given `GET /api/logs` with a valid `tail`, when handled, then the upstream `tailLines` equals that value.
23. Given `GET /api/logs` with `previous` omitted, when handled, then the upstream request contains no `previous` parameter.
24. Given `GET /api/logs` with `previous=1` or `previous=true`, when handled, then the upstream request contains `&previous=true`.
25. Given `/api/logs` is requested with a missing or regex-invalid `namespace`, `pod` or `container`, when handled, then it returns `400` with a JSON body containing an `error` string and makes no upstream call.
26. Given `/api/logs` is requested with `tail` that is not an integer or is outside `1` to `5000`, when handled, then it returns `400` with a JSON body containing an `error` string and makes no upstream call.
27. Given `/api/logs` is requested with `previous` other than absent, `1` or `true`, when handled, then it returns `400` with a JSON body containing an `error` string and makes no upstream call.
28. Given the fake Kubernetes API returns an empty log body, when `GET /api/logs` is handled, then it returns `200` with an empty `text/plain; charset=utf-8` body.
29. Given the fake Kubernetes API returns `400`, `401`, `403` or `404`, when a route is handled, then the app returns that same status with `{"error": message}`.
30. Given the fake Kubernetes API returns `500`, when a route is handled, then the app returns `502` with `{"error": message}`.
31. Given the Kubernetes API is unreachable on loopback, when a route is handled, then the app returns `502` with `{"error": message}`.
32. Given `K8S_TOKEN_FILE` contains token `A`, when a `KubeClient` call is made, then the fake API receives `Bearer A`; after the file is rewritten with token `B`, the next call receives `Bearer B`.
33. Given `K8S_TOKEN_FILE` points to a missing file, when a `KubeClient` call is made, then the request is attempted without an `Authorization` token and without a local missing-file error.
34. Given a request to `/api/pods?namespace=default`, when handled, then the access log line contains the method, `/api/pods` without the query string, and the status, and does not contain the query string.
35. Given `pod-inspector/index.html` is read as text, when checked, then it exists and references `/api/namespaces`, `/api/pods` and `/api/logs`.
36. Given `pod-inspector/index.html` is read as text, when checked, then its namespace `<select>` reads and writes the last choice in `localStorage` and falls back to `default`.
37. Given `pod-inspector/index.html` is read as text, when checked, then its pods table has columns for name, status, ready, restarts, age from `created`, and node, and statuses other than `Running` or `Succeeded` are highlighted.
38. Given `pod-inspector/index.html` is read as text, when checked, then clicking a pod row exposes a container `<select>`, a tail `<select>` with options `100`, `500`, `2000`, `5000`, a previous container checkbox, `Refresh`, an auto-refresh-every-5-seconds checkbox, and a filter box.
39. Given `pod-inspector/index.html` is read as text, when checked, then the filter box hides non-matching log lines and API errors are shown in a visible in-page message, not with `alert`.
40. Given `pod-inspector/index.html` is read as text, when checked, then it loads no external CDN script, style or font, and it contains a viewport meta tag with a phone-width layout.
41. Given `pod-inspector/README.md` is read as text, when checked, then it states what the app is, the local run `K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py`, a settings table for `PORT`, `INSPECTOR_TOKEN`, `K8S_API_URL`, `K8S_TOKEN_FILE` and `K8S_CA_FILE`, the routes, and that the app is read-only.

## Interfaces
In `pod-inspector/app.py`:

```python
@dataclass
class Settings: ...

def load_settings(env) -> Settings: ...

class KubeError(Exception):
    def __init__(self, status: int, message: str) -> None: ...

class KubeClient:
    def __init__(self, api_url, token_file, ca_file) -> None: ...
    def get_json(self, path): ...   # returns the decoded JSON body
    def get_text(self, path): ...   # returns the response body as text

def summarize_pod(pod) -> dict: ...

def make_handler(client, settings, page): ...  # returns a BaseHTTPRequestHandler subclass

def main() -> None: ...
```

`Settings` and `load_settings(env)` read these environment names exactly: `PORT` (default `8080`), `INSPECTOR_TOKEN` (empty means no login), `K8S_API_URL` (default `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT`), `K8S_TOKEN_FILE` (default `/var/run/secrets/kubernetes.io/serviceaccount/token`), and `K8S_CA_FILE` (default `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`); a missing token or CA file is skipped.

`KubeClient(api_url, token_file, ca_file)` uses a 15 s timeout, reads the token file on each call, and raises `KubeError(status, message)` on an HTTP error or a connection failure, with status `502` for the latter.

`summarize_pod(pod)` returns exactly the keys `name`, `status`, `ready`, `restarts`, `node`, `created`, `containers`. `status` is the first container’s `state.waiting.reason` or `state.terminated.reason`, else `status.reason`, else `status.phase`; `ready` is in `"ready/total"` form; `restarts` is the sum; `node` is `""` when unscheduled; `created` is the timestamp string; `containers` are names in `spec.containers` order.

`make_handler(client, settings, page)` returns a `BaseHTTPRequestHandler` subclass. `page` is the `index.html` content. `main()` serves that handler with `ThreadingHTTPServer` on `0.0.0.0:PORT`. Access log lines show the method, path without query, and status only.

HTTP routes, all `GET`; any other method returns `405`:

| Route | Response |
| :-- | :-- |
| `/healthz` | `200`, body `ok`, never needs login |
| `/` | `index.html`, `text/html; charset=utf-8` |
| `/api/namespaces` | `{"namespaces": [names, sorted]}` |
| `/api/pods?namespace=` | `{"pods": [summarize_pod(...), sorted by name]}` |
| `/api/logs?namespace=&pod=&container=&tail=&previous=` | log text, `text/plain; charset=utf-8` |
| anything else | `404`, `{"error": "not found"}` |

Upstream Kubernetes paths are `/api/v1/namespaces`, `/api/v1/namespaces/{ns}/pods`, and `/api/v1/namespaces/{ns}/pods/{pod}/log?container={c}&tailLines={n}&timestamps=true` plus `&previous=true` when `previous` is `1` or `true`.

When `INSPECTOR_TOKEN` is set, every route except `/healthz` requires HTTP Basic auth whose password equals the token (`hmac.compare_digest`, any user name); otherwise `401`, `{"error": "login required"}`, `WWW-Authenticate: Basic realm="pod-inspector"`.

Validation errors return `400` with `{"error": "<what is wrong>"}`: `namespace`, `pod` and `container` are required where used and must match `^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$`; `tail` is an integer `1` to `5000`, default `500`; `previous` is `1`/`true` or absent. A `KubeError` becomes `{"error": message}` with the API’s status for `400`–`404`, else `502`. Every response sets `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.

In `pod-inspector/index.html`: serve as `page`; include a namespace `<select>` that remembers the last choice in `localStorage` and falls back to `default`; a pods table with name, status, ready, restarts, age from `created`, and node, highlighting statuses other than `Running`/`Succeeded`; row-click log controls with container `<select>`, tail `<select>` options `100`, `500`, `2000`, `5000`, previous container checkbox, `Refresh`, auto-refresh-every-5-seconds checkbox, and a filter box that shows only matching lines; visible API error message, not `alert`; no CDN; phone-width layout.

In `pod-inspector/README.md`: what it is, the local run above, the settings table, the routes, and that it is read-only.

In `tests/test_pod_inspector_app.py`: pytest tests that start the app and a fake Kubernetes API on `127.0.0.1` ephemeral ports and cover the summary cases (running, CrashLoopBackOff, completed, unscheduled), each route against the fake API including sorting and `previous=true`, login on/off and wrong password, `/healthz` open, validation errors, an upstream 404, an unreachable API, and that `index.html` exists and references the three API routes.

## Out of scope
No exec, shell, port-forward, pod deletion or restart, edits, events, metrics, or websocket log streaming. No TLS, domain name, image build, ECR repository, Terraform change, `gco-dev.yaml`, gco code, new GitHub secret or variable, workflow change, or deploying/exposing the browser in the cluster. No third-party Python dependency, `requirements.txt`, build step, Dockerfile, or CDN. No changes to existing tests; they must keep passing. No update to `docs/settings.md` in this piece.

## Open questions
None.
