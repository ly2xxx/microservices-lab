<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/pod-inspector.md#rules-for-every-piece,docs/pod-inspector.md#facts-the-plan-must-not-guess,docs/pod-inspector.md#piece-1@e3a12df -->
## Approach
Add the self-contained `pod-inspector/` app in four reviewable slices: first the pure settings, Kubernetes client and pod-summary logic; then the HTTP server, auth and namespace/pod routes; then the logs route and upstream error mapping; finally the complete inline HTML/JS UI and README. Each slice adds pytest coverage in `tests/test_pod_inspector_app.py`, and no existing source or test file is changed.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py` serves `http://127.0.0.1:8080/`; the page lets a person pick a namespace, see pods with status and restarts, and read the selected pod's logs. | 1, 2, 11–28, 34, 36–38 | 2–4 |
| `pod-inspector/` contains `app.py`, `index.html` and `README.md`; the app uses only the Python standard library, the page loads no CDN, and the README states what it is, the local run, the settings table, the routes and that it is read-only. | 1, 35–41; standard-library/no-CDN constraints | 2, 4 |
| `/healthz` returns `200 ok` without login; when `INSPECTOR_TOKEN` is set every other route needs Basic auth whose password is that token, with `401` and `WWW-Authenticate: Basic realm="pod-inspector"` otherwise; `/api/namespaces` returns sorted names, `/api/pods` returns name-sorted summaries with exactly `name`, `status`, `ready`, `restarts`, `node`, `created` and `containers` (status: first container waiting/terminated reason, else `status.reason`, else `status.phase`), and `/api/logs` returns the requested container log, with `400` validation errors, upstream 400–404 statuses, `502` for an unreachable API, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. | 2–15, 21–34 | 2, 3 |
| `index.html` remembers the namespace in `localStorage`, highlights non-`Running`/`Succeeded` statuses, and provides container, tail (100/500/2000/5000), previous, refresh, auto-refresh every 5 s, filter and visible API error controls, with a phone-width layout. | 36–40 | 4 |
| `tests/test_pod_inspector_app.py` covers the summary cases (running, CrashLoopBackOff, completed, unscheduled), every route against a fake API including sorting and `previous=true`, login on/off and wrong password, `/healthz` open, every validation error, an upstream 404, an unreachable API, and that `index.html` exists and references the three API routes. | 16–34, 35; route cases 1–15, 21–34 | 1–4 |
| The existing tests still pass. | — regression constraint from Out of scope | 4; no existing file is targeted, and final whole-suite verification proves it |

## Phase 1: Settings, Kubernetes client and pod summaries
<!-- phase: 1 -->
<!-- targets: pod-inspector/app.py, tests/test_pod_inspector_app.py -->
<!-- frozen: README.md, docs/settings.md, docs/pod-inspector.md, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_litellm_ui.py, tests/test_settings_doc.py -->

**Goal:** `load_settings`, `KubeClient` and `summarize_pod` behave exactly as the spec names them, before any HTTP server route exists.

**Changes:**
- `pod-inspector/app.py`: create the module with standard-library imports only (`base64`, `dataclasses`, `hmac`, `json`, `os`, `pathlib`, `ssl`, `urllib.error`, `urllib.request`). Define:
  - `@dataclass class Settings:` with fields `port: int`, `token: str`, `api_url: str`, `token_file: str`, `ca_file: str`.
  - `def load_settings(env) -> Settings:` reading exactly `PORT` (default `"8080"`), `INSPECTOR_TOKEN` (default `""`), `K8S_API_URL` (default `https://{env.get("KUBERNETES_SERVICE_HOST", "")}:{env.get("KUBERNETES_SERVICE_PORT", "")}`), `K8S_TOKEN_FILE` (default `/var/run/secrets/kubernetes.io/serviceaccount/token`) and `K8S_CA_FILE` (default `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`); `port=int(env.get("PORT", "8080"))`.
  - `class KubeError(Exception):` with `def __init__(self, status: int, message: str) -> None:` storing `self.status`, `self.message`, and calling `super().__init__(message)`.
  - `class KubeClient:` with `def __init__(self, api_url, token_file, ca_file) -> None:` storing `api_url.rstrip("/")`, `token_file`, `ca_file`. Implement `def get_json(self, path):` and `def get_text(self, path):` by calling an internal `_get(path) -> bytes`.
  - `_get` must use `urllib.request.Request(self.api_url + path, method="GET")`, 15 s timeout. Read `token_file` on every call; if it exists and its stripped text is non-empty, add `Authorization: Bearer <token>`. A missing token file must be skipped, not raised. For `https://` with an existing `ca_file`, pass `ssl.create_default_context(cafile=ca_file)` as `context`; a missing CA file uses the default context. Catch `urllib.error.HTTPError`: read the body, parse JSON `message` or `error` if present, else use the body text or exception text, and raise `KubeError(exc.code, message)`. Catch `urllib.error.URLError` and `OSError`: raise `KubeError(502, str(reason))`.
  - `get_json` returns `json.loads(body.decode("utf-8"))`; `get_text` returns `body.decode("utf-8", "replace")`.
  - `def summarize_pod(pod) -> dict:` returning exactly keys `name`, `status`, `ready`, `restarts`, `node`, `created`, `containers` in that order. Read `metadata=pod.get("metadata") or {}`, `spec=pod.get("spec") or {}`, `status=pod.get("status") or {}`, `containers=[c.get("name","") for c in spec.get("containers") or []]`, `statuses=status.get("containerStatuses") or []`. Take the first status container’s `state.waiting.reason` or `state.terminated.reason`; if empty use `status.get("reason")`; if empty use `status.get("phase")`; if empty use `""`. `ready` is `f"{sum(1 for cs in statuses if cs.get('ready') is True)}/{len(containers) if containers else len(statuses)}"`. `restarts` is the sum of `int(cs.get("restartCount") or 0)` over statuses. `node` is `spec.get("nodeName") or ""`. `created` is `metadata.get("creationTimestamp") or ""`.
- `tests/test_pod_inspector_app.py`: create the test module. Load the hyphenated path with `importlib.util.spec_from_file_location("pod_inspector_app", ROOT / "pod-inspector" / "app.py")` where `ROOT = Path(__file__).resolve().parents[1]`. Add a `_FakeKube` fixture using `ThreadingHTTPServer(("127.0.0.1", 0), _FakeKubeHandler)` in a daemon thread; the handler records `{"path": self.path, "headers": dict(self.headers)}` and replies from a list of `(status, body_bytes, content_type)`; teardown calls `server.shutdown()`, `server.server_close()` and `thread.join(timeout=5)`. Add `_unused_loopback_url()` that binds `127.0.0.1:0`, records the port, closes the socket and returns the URL.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_load_settings_defaults_and_overrides`: proves the exact settings names/defaults/overrides. Assert default `port == 8080`, `token == ""`, default service-account paths, and with `KUBERNETES_SERVICE_HOST=10.0.0.1`, `KUBERNETES_SERVICE_PORT=443` the default API URL is `https://10.0.0.1:443`; then assert every explicit override is read.
- [ ] `tests/test_pod_inspector_app.py`, `test_summarize_running_pod`: proves spec 16. Use the exact `web-1` pod from the spec and assert equality with `{"name": "web-1", "status": "Running", "ready": "1/2", "restarts": 3, "node": "node-a", "created": "2026-01-02T03:04:05Z", "containers": ["app", "sidecar"]}`.
- [ ] `tests/test_pod_inspector_app.py`, `test_summarize_crashloop_pod`: proves spec 17. First `status.containerStatuses` entry has `state.waiting.reason == "CrashLoopBackOff"`; assert `status == "CrashLoopBackOff"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_summarize_completed_pod`: proves spec 18. First status entry has `state.terminated.reason == "Completed"`; assert `status == "Completed"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_summarize_reason_overrides_phase`: proves spec 19. No waiting/terminated reason, `status.reason == "Evicted"`, `status.phase == "Failed"`; assert `status == "Evicted"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_summarize_unscheduled_pod`: proves spec 20. One spec container, no `status.containerStatuses`, no `spec.nodeName`, `status.phase == "Pending"`; assert `node == ""`, `status == "Pending"`, `ready == "0/1"`, `restarts == 0`.
- [ ] `tests/test_pod_inspector_app.py`, `test_kube_client_reads_token_file_each_call`: proves spec 32. Write `A` to a `tmp_path` token file, call `get_json("/api/v1/namespaces")` against the fake, assert the fake saw `Authorization: Bearer A`; rewrite with `B`, call again, assert `Bearer B`.
- [ ] `tests/test_pod_inspector_app.py`, `test_kube_client_missing_token_file_still_calls_api`: proves spec 33. Point `token_file` at a missing `tmp_path` path, call `get_json`, assert the fake saw the request and no `Authorization` header, and no local missing-file exception escaped.
- [ ] `tests/test_pod_inspector_app.py`, `test_kube_client_http_error_raises_kube_error`: proves the client half of spec 29. Fake replies `(404, b'{"message": "missing"}', "application/json")`; assert `KubeError.status == 404` and `str(exc) == "missing"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_kube_client_unreachable_api_raises_502`: proves the client half of spec 31. Use `_unused_loopback_url()`; assert `KubeError.status == 502`.
- [ ] Any other observable check: `python -m pytest tests/test_pod_inspector_app.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: HTTP server, auth, namespaces and pods
<!-- phase: 2 -->
<!-- targets: pod-inspector/app.py, pod-inspector/index.html, tests/test_pod_inspector_app.py -->
<!-- frozen: README.md, docs/settings.md, docs/pod-inspector.md, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_litellm_ui.py, tests/test_settings_doc.py -->

**Goal:** the app serves `/`, `/healthz`, `/api/namespaces` and `/api/pods` with the exact headers, auth, validation and sorting rules, and still has a minimal `index.html` that makes `main()` runnable.

**Changes:**
- `pod-inspector/app.py`: add imports `http.server.BaseHTTPRequestHandler`, `http.server.ThreadingHTTPServer`, `re`, `sys`, `urllib.parse`. Add `_NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?$")`.
- Add `def make_handler(client, settings, page):` returning a `BaseHTTPRequestHandler` subclass. The closure captures `client`, `settings`, `page`.
  - Implement `do_GET`, `do_POST`, `do_PUT`, `do_DELETE`, `do_PATCH`, `do_HEAD`, `do_OPTIONS`; all call `_handle(method)`.
  - `_handle`: parse with `urllib.parse.urlsplit(self.path)` into `path` and `query`. If `path != "/healthz"` and `settings.token` is non-empty, call `_authorized()`; on failure send `401` JSON `{"error": "login required"}` with `WWW-Authenticate: Basic realm="pod-inspector"`. Then if `method != "GET"` send `405` JSON `{"error": "method not allowed"}`. Then dispatch the route.
  - `_authorized`: read `Authorization`; require `Basic `; base64-decode credentials; split at the first `:`; ignore the username; compare the password to `settings.token` with `hmac.compare_digest`; return `False` on any parse failure.
  - `_send(status: int, body: bytes, content_type: str, extra_headers: dict[str, str] | None = None)`: set `self._last_status = status` before `self.send_response(status)`, send `Content-Type`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, optional extra headers, `Content-Length`, then write the body.
  - `_send_json(status: int, obj)`: `json.dumps(obj).encode("utf-8")` with `Content-Type: application/json`.
  - `log_message(self, format, *args)`: write exactly one line to `sys.stderr` as `f"{self.command} {urllib.parse.urlsplit(self.path).path} {getattr(self, '_last_status', '-')}\n"`. Do not include query strings or headers.
  - Routes: `/healthz` -> `_send(200, b"ok", "text/plain; charset=utf-8")`; `/` -> `_send(200, page.encode("utf-8"), "text/html; charset=utf-8")`; `/api/namespaces` -> call `client.get_json("/api/v1/namespaces")`, build `[item.get("metadata", {}).get("name", "") for item in data.get("items", [])]`, sort, send `{"namespaces": names}`; `/api/pods` -> read `namespace = parse_qs(query, keep_blank_values=True).get("namespace", [None])[0]`, require `_NAME_RE.fullmatch(namespace)` else send `400` JSON with an `error` string and make no client call, then call `client.get_json(f"/api/v1/namespaces/{namespace}/pods")`, map `data.get("items", [])` through `summarize_pod`, sort by `item["name"]`, send `{"pods": pods}`; anything else -> `404` JSON `{"error": "not found"}`.
  - Wrap all client calls in `try: ... except KubeError as exc:`; map `exc.status` to the same status when it is `400`, `401`, `403` or `404`, otherwise `502`; body is `{"error": exc.message}`.
- Add `def main() -> None:`: `settings = load_settings(os.environ)`, read `Path(__file__).with_name("index.html").read_text(encoding="utf-8")`, create `client = KubeClient(settings.api_url, settings.token_file, settings.ca_file)`, create `handler = make_handler(client, settings, page)`, serve `ThreadingHTTPServer(("0.0.0.0", settings.port), handler)` with `serve_forever()`. Guard with `if __name__ == "__main__": main()`.
- `pod-inspector/index.html`: create a minimal placeholder page with `<!doctype html>`, `<html lang="en">`, `<meta charset="utf-8">`, `<title>Pod Inspector</title>`, `<h1>Pod Inspector</h1>`. Phase 4 replaces it with the full UI.
- `tests/test_pod_inspector_app.py`: add a context-manager fixture `_run_app(client, settings, page)` that starts `ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(...))` in a daemon thread and yields the base URL; teardown calls `shutdown()`, `server_close()` and `thread.join(timeout=5)`. Use `urllib.request.urlopen` for success responses and `urllib.error.HTTPError` for 4xx/5xx responses.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_root_serves_page_with_html_content_type_and_security_headers`: proves spec 1 and 8. Start the app with `page = "<html>PAGE-BODY</html>"`; assert status `200`, `Content-Type == "text/html; charset=utf-8"`, body equals the page, `Cache-Control == "no-store"`, `X-Content-Type-Options == "nosniff"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_healthz_is_open_when_token_set`: proves spec 2. `settings.token = "secret"`; `GET /healthz` with no `Authorization`; assert `200` and body `b"ok"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_no_login_required_when_token_empty`: proves spec 3. `settings.token = ""`; fake returns namespaces; `GET /api/namespaces` without auth; assert not `401` and status `200`.
- [ ] `tests/test_pod_inspector_app.py`, `test_every_other_route_requires_basic_auth_when_token_set`: proves spec 4. Parametrize `["/", "/api/namespaces", "/api/pods?namespace=default", "/unknown"]`; no `Authorization`; assert `401`, JSON body `{"error": "login required"}`, and exact `WWW-Authenticate == 'Basic realm="pod-inspector"'`.
- [ ] `tests/test_pod_inspector_app.py`, `test_correct_basic_auth_any_username_is_accepted`: proves spec 5. Use `Authorization: Basic base64("alice:secret")`; assert `/` returns `200`.
- [ ] `tests/test_pod_inspector_app.py`, `test_wrong_password_returns_401_with_www_authenticate`: proves spec 6. Use `Authorization: Basic base64("alice:wrong")`; assert `401`, JSON error, exact `WWW-Authenticate`.
- [ ] `tests/test_pod_inspector_app.py`, `test_token_never_appears_in_bodies_or_logs`: proves spec 7. Use sentinel token `TOKEN_SENTINEL_7f3a`; capture `sys.stderr` with `contextlib.redirect_stderr(io.StringIO())` around one unauthorized and one authorized request; assert the sentinel appears in neither response body nor captured stderr.
- [ ] `tests/test_pod_inspector_app.py`, `test_non_get_returns_405`: proves spec 9. Send `POST /healthz` with no token; assert status `405`.
- [ ] `tests/test_pod_inspector_app.py`, `test_unknown_path_returns_404_json`: proves spec 10. `settings.token = ""`; `GET /nope`; assert `404` and JSON `{"error": "not found"}`.
- [ ] `tests/test_pod_inspector_app.py`, `test_namespaces_sorted_and_empty`: proves spec 11 and 12. Fake replies `{"items":[{"metadata":{"name":"zeta"}},{"metadata":{"name":"alpha"}}]}`; assert upstream path is `/api/v1/namespaces`, status `200`, body `{"namespaces": ["alpha", "zeta"]}`. Then fake replies `{"items": []}` and assert `{"namespaces": []}`.
- [ ] `tests/test_pod_inspector_app.py`, `test_pods_validation_missing_or_invalid_namespace_makes_no_upstream_call`: proves spec 13. Parametrize `/api/pods`, `/api/pods?namespace=Default`, `/api/pods?namespace=default/evil`; assert `400`, JSON body has an `error` string, and `fake.requests == []`.
- [ ] `tests/test_pod_inspector_app.py`, `test_pods_returns_summaries_sorted_by_name`: proves spec 14. Fake returns pods `web-2` and `web-1` out of order; assert upstream path is `/api/v1/namespaces/default/pods`; assert `200`, pod names `["web-1", "web-2"]`, and the `web-1` entry has all seven summary keys with the expected values.
- [ ] `tests/test_pod_inspector_app.py`, `test_pods_empty`: proves spec 15. Fake returns `{"items": []}`; assert `{"pods": []}`.
- [ ] `tests/test_pod_inspector_app.py`, `test_access_log_omits_query_and_shows_method_path_status`: proves spec 34. Capture stderr around `GET /api/pods?namespace=default&extra=1`; assert the captured text contains `GET /api/pods 200` and does not contain `namespace=default` or `extra=1`.
- [ ] `tests/test_pod_inspector_app.py`, `test_security_headers_on_error_responses`: proves spec 8 on error paths. Assert `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` on a `401`, a `404` and a `405`.
- [ ] Any other observable check: `python -m pytest tests/test_pod_inspector_app.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Logs route and upstream error mapping
<!-- phase: 3 -->
<!-- targets: pod-inspector/app.py, tests/test_pod_inspector_app.py -->
<!-- frozen: README.md, docs/settings.md, docs/pod-inspector.md, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_litellm_ui.py, tests/test_settings_doc.py -->

**Goal:** `/api/logs` returns container logs with the exact upstream query, validates `tail` and `previous` before any upstream call, and maps upstream 400–404 and 500/unreachable failures correctly.

**Changes:**
- `pod-inspector/app.py`: in the handler’s `/api/logs` branch, parse `namespace`, `pod`, `container`, `tail`, `previous` from `parse_qs(query, keep_blank_values=True)`.
  - Require `namespace`, `pod` and `container` to be present and to match `_NAME_RE`; otherwise send `400` JSON with an `error` string and make no client call.
  - `tail`: default `"500"`; parse `int`; require `1 <= tail <= 5000`; otherwise `400` JSON error and no client call.
  - `previous`: use `None` when absent; accept only `"1"` or `"true"` as true; any other value including `""`, `"0"` or `"yes"` is `400` JSON error and no client call.
  - Build the upstream path exactly as `f"/api/v1/namespaces/{namespace}/pods/{pod}/log?container={container}&tailLines={tail}&timestamps=true"`; append `"&previous=true"` only when `previous` is `"1"` or `"true"`.
  - Call `client.get_text(path)` and send `200` with `Content-Type: text/plain; charset=utf-8` and the returned text encoded as UTF-8, including when the text is empty.
  - Keep the existing `KubeError` wrapper: statuses `400`, `401`, `403`, `404` are returned unchanged; every other `KubeError.status` becomes `502`; body is `{"error": exc.message}`.
- `tests/test_pod_inspector_app.py`: extend the route tests with log-route cases. Reuse `_run_app`, `_FakeKube`, and the fake’s recorded `path`. For validation-only tests, assert `fake.requests == []` after the request.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_default_tail_and_no_previous`: proves spec 21 and 23. Fake returns `(200, b"line1\nline2\n", "text/plain")`; request `/api/logs?namespace=default&pod=web-1&container=app`; assert upstream path equals `/api/v1/namespaces/default/pods/web-1/log?container=app&tailLines=500&timestamps=true`, status `200`, `Content-Type == "text/plain; charset=utf-8"`, body `b"line1\nline2\n"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_tail_parameter`: proves spec 22. Request `tail=2000`; assert upstream path contains `tailLines=2000`.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_previous_true`: proves spec 24. Parametrize `previous=1` and `previous=true`; assert upstream path ends with `&previous=true`.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_empty_body`: proves spec 28. Fake returns `(200, b"", "text/plain")`; assert response body is empty.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_validation_missing_or_invalid_namespace_pod_container`: proves spec 25. Parametrize missing namespace, `namespace=Default`, missing pod, `pod=web/1`, missing container, `container=APP`; assert `400`, JSON body has an `error` string, and `fake.requests == []`.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_validation_tail`: proves spec 26. Parametrize `tail=0`, `tail=5001`, `tail=abc`; assert `400`, JSON body has an `error` string, and `fake.requests == []`.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_validation_previous`: proves spec 27. Parametrize `previous=`, `previous=yes`, `previous=0`; assert `400`, JSON body has an `error` string, and `fake.requests == []`.
- [ ] `tests/test_pod_inspector_app.py`, `test_upstream_400_401_403_404_are_preserved`: proves spec 29. Parametrize fake replies `(400, b'{"message":"bad"}', "application/json")`, `(401, b'{"message":"unauthorized"}', "application/json")`, `(403, b'{"message":"forbidden"}', "application/json")`, `(404, b'{"message":"missing"}', "application/json")`; request `/api/logs?namespace=default&pod=web-1&container=app`; assert the app returns the same status and JSON `{"error": message}`.
- [ ] `tests/test_pod_inspector_app.py`, `test_upstream_500_returns_502`: proves spec 30. Fake replies `(500, b'{"message":"boom"}', "application/json")`; assert app returns `502` and JSON `{"error": "boom"}`.
- [ ] `tests/test_pod_inspector_app.py`, `test_unreachable_api_returns_502`: proves spec 31. Start the app with `KubeClient(_unused_loopback_url(), "", "")`; request `/api/namespaces`; assert `502` and JSON has an `error` string.
- [ ] `tests/test_pod_inspector_app.py`, `test_logs_security_headers`: proves spec 8 on the logs response. Assert `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
- [ ] Any other observable check: `python -m pytest tests/test_pod_inspector_app.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Browser UI and README
<!-- phase: 4 -->
<!-- targets: pod-inspector/index.html, pod-inspector/README.md, tests/test_pod_inspector_app.py -->
<!-- frozen: README.md, docs/settings.md, docs/pod-inspector.md, tests/test_deploy_workflow.py, tests/test_eks_cleanup.py, tests/test_litellm_ui.py, tests/test_settings_doc.py -->

**Goal:** `index.html` is the complete phone-width, no-CDN browser UI with localStorage namespace persistence, highlighted pod statuses, log controls, filtering and visible errors; `README.md` documents the app exactly as requested.

**Changes:**
- `pod-inspector/index.html`: replace the placeholder with one self-contained HTML file. Include `<!doctype html>`, `<html lang="en">`, `<meta charset="utf-8">`, and `<meta name="viewport" content="width=device-width, initial-scale=1">`. Put all CSS in one inline `<style>` block and all JavaScript in one inline `<script>` block; no external script, stylesheet, font or `@import`.
  - Namespace control: `<select id="namespace"></select>`. JavaScript constant `const LAST_NAMESPACE_KEY = "pod-inspector.namespace";`; initialize with `localStorage.getItem(LAST_NAMESPACE_KEY) || "default"`; on change call `localStorage.setItem(LAST_NAMESPACE_KEY, value)` then load pods.
  - Pods table: `<table id="pods">` with `<thead>` columns `Name`, `Status`, `Ready`, `Restarts`, `Age`, `Node`. For each pod, create a row with `data-pod` set to the pod name; clicking the row selects that pod and populates the container `<select>`. Compute age from `created` and render a short age string. Apply CSS class `status-bad` and a visible background when `pod.status` is not exactly `"Running"` or `"Succeeded"`; use an inline CSS rule `.status-bad { background: #fee; color: #900; }`.
  - Log controls: `<select id="container"></select>`; `<select id="tail">` with options `100`, `500`, `2000`, `5000` and default selected `500`; `<input type="checkbox" id="previous">` labeled `Previous container`; `<button id="refresh">Refresh</button>`; `<input type="checkbox" id="auto-refresh">` labeled `Auto-refresh every 5 s`; `<input type="search" id="filter" placeholder="Filter log lines">`; `<pre id="logs"></pre>`; `<div id="error" role="alert"></div>`.
  - JavaScript: fetch `/api/namespaces`, `/api/pods?namespace=<encoded>`, and `/api/logs?namespace=<encoded>&pod=<encoded>&container=<encoded>&tail=<tail>` plus `&previous=true` when checked. Render logs by splitting text on `"\n"`, keeping lines whose `line.includes(filterValue)` is true, and joining with `"\n"`. On fetch failure or non-OK response, read JSON `error` when possible and write it with `error.textContent`; never call `alert(`. When auto-refresh is checked, call log refresh every `5000` ms with `setInterval`.
  - CSS: make the page usable at phone width with `@media (max-width: 640px) { ... }`, `table { width: 100%; }`, wrapping controls and a readable monospace log area.
- `pod-inspector/README.md`: create the document. It must contain:
  - a title and a sentence that this is a self-contained, read-only browser app for reading Kubernetes pod logs after `kubectl proxy`;
  - the exact local run line `K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py`;
  - a settings table with columns `Name | Default | What it does` containing rows for `PORT` (`8080`), `INSPECTOR_TOKEN` (empty means no login), `K8S_API_URL` (default `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT`), `K8S_TOKEN_FILE` (default `/var/run/secrets/kubernetes.io/serviceaccount/token`) and `K8S_CA_FILE` (default `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`);
  - a routes list including `/`, `/healthz`, `/api/namespaces`, `/api/pods?namespace=...` and `/api/logs?namespace=...&pod=...&container=...&tail=...&previous=...`;
  - the phrase `read-only`, stating it only sends Kubernetes `GET` requests and never changes, deletes, execs or port-forwards.
- `tests/test_pod_inspector_app.py`: extend with text-level UI and README checks using `(ROOT / "pod-inspector" / "index.html").read_text(encoding="utf-8")` and `(ROOT / "pod-inspector" / "README.md").read_text(encoding="utf-8")`. Add `test_root_serves_the_real_index_html` using `_run_app` and the real file content, asserting the response body equals the file and content type is `text/html; charset=utf-8`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_index_html_exists_and_references_three_api_routes`: proves spec 35. Assert the file exists and text contains `/api/namespaces`, `/api/pods` and `/api/logs`.
- [ ] `tests/test_pod_inspector_app.py`, `test_namespace_select_uses_localstorage_and_default`: proves spec 36. Assert the text contains `id="namespace"`, `localStorage.getItem("pod-inspector.namespace")`, `localStorage.setItem("pod-inspector.namespace"` and `"default"`.
- [ ] `tests/test_pod_inspector_app.py`, `test_pods_table_columns_and_status_highlighting`: proves spec 37. Assert the text contains `Name`, `Status`, `Ready`, `Restarts`, `Age`, `Node`, `status-bad`, `Running` and `Succeeded`.
- [ ] `tests/test_pod_inspector_app.py`, `test_log_controls_present`: proves spec 38. Assert the text contains `id="container"`, `id="tail"`, `value="100"`, `value="500"`, `value="2000"`, `value="5000"`, `id="previous"`, `id="refresh"`, `id="auto-refresh"`, `id="filter"`, `Auto-refresh every 5 s` and `5000`.
- [ ] `tests/test_pod_inspector_app.py`, `test_filter_hides_nonmatching_lines_and_errors_are_visible`: proves spec 39. Assert the text contains `id="filter"`, `id="error"`, `role="alert"`, and `split("\n")` filtering by `includes(filter`; assert the text does not contain `alert(`.
- [ ] `tests/test_pod_inspector_app.py`, `test_index_html_has_no_external_cdn_and_phone_viewport`: proves spec 40. Assert `<meta name="viewport"` and `width=device-width`; assert no `<script src=`, no `<link rel="stylesheet"`, no `@import url(`, no `fonts.googleapis` and no `cdn.`.
- [ ] `tests/test_pod_inspector_app.py`, `test_readme_documents_purpose_run_settings_routes_and_read_only`: proves spec 41. Assert the README contains `read-only`, the exact local run line, `PORT`, `INSPECTOR_TOKEN`, `K8S_API_URL`, `K8S_TOKEN_FILE`, `K8S_CA_FILE`, `/healthz`, `/api/namespaces`, `/api/pods` and `/api/logs`.
- [ ] `tests/test_pod_inspector_app.py`, `test_root_serves_the_real_index_html`: proves spec 1 against the real file. Start `_run_app` with the real file content; assert status `200`, content type `text/html; charset=utf-8`, body equals the file text.
- [ ] Any other observable check: `test -z "$(git diff --name-only sdlc/024-pod-inspector-piece-1-pod-log/approved -- README.md docs/settings.md tests/test_deploy_workflow.py tests/test_eks_cleanup.py tests/test_litellm_ui.py tests/test_settings_doc.py)"` prints nothing, so no existing test or referenced doc changed.
- [ ] Any other observable check: `python -m pytest tests/test_pod_inspector_app.py -v` exits `0`.

**Verify:**
```bash
python -m pytest tests/test_pod_inspector_app.py -v
test -z "$(git diff --name-only sdlc/024-pod-inspector-piece-1-pod-log/approved -- README.md docs/settings.md tests/test_deploy_workflow.py tests/test_eks_cleanup.py tests/test_litellm_ui.py tests/test_settings_doc.py)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- A malformed `KubeClient` request or token-file read could break every route; Phase 1’s fake-API tests catch the client contract before the server exists.
- Auth logging could leak the sentinel token through `BaseHTTPRequestHandler`’s default log line; Phase 2’s `test_token_never_appears_in_bodies_or_logs` catches this.
- The access log could accidentally include query strings; Phase 2’s `test_access_log_omits_query_and_shows_method_path_status` catches it.
- Log validation could be applied after calling the API, or `previous` could be sent when absent; Phase 3’s no-upstream-call assertions and exact-path assertions catch both.
- Upstream HTTP errors could be flattened to `500` instead of preserving 400–404 or mapping 5xx to 502; Phase 3’s parametrized upstream tests catch it.
- The final UI tests read HTML as text, so formatting drift can fail them; the phase names exact IDs, labels and strings to keep the contract stable.
- Existing tests are untouched, but the final whole-suite verification is the backstop for any accidental repository-wide behaviour change.

## Open questions
None blocking. Assumptions made where the spec leaves a detail open: the `localStorage` key is `pod-inspector.namespace`; the access-log line is `METHOD PATH STATUS`; Phase 2 creates a minimal placeholder `index.html` that Phase 4 replaces; no dependency file is added because the app uses only the Python standard library.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/024-pod-inspector-piece-1-pod-log/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/024-pod-inspector-piece-1-pod-log`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

