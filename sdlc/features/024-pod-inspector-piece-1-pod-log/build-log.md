# Build log: 024-pod-inspector-piece-1-pod-log

## Phase 1: Settings, Kubernetes client and pod summaries

- Files: `pod-inspector/app.py`, `tests/test_pod_inspector_app.py` (PR #180).
- Verify: `python -m pytest tests/test_pod_inspector_app.py -v` — passed (10).
- Deviations: the test registers the module in `sys.modules` before running it (a `@dataclass` in a module loaded
  from a path needs it). The unreachable-API message is `Kubernetes API unreachable: <reason>`.

## Phase 2: HTTP server, auth, namespaces and pods

- Files: `pod-inspector/app.py`, `pod-inspector/index.html` (placeholder), `tests/test_pod_inspector_app.py` (PR #181).
- Verify: `python -m pytest tests/test_pod_inspector_app.py -v` — passed (31).
- Deviations: routes are small functions registered with `@route(path)` inside `make_handler` (same behaviour, one
  place to add a route); the access line is written by `log_message`, which `send_response` calls, so there is one
  line per request. The auth tests also assert no upstream call; an empty `namespace=` is an extra 400 case.

## Phase 3: Logs route and upstream error mapping

- Files: `pod-inspector/app.py`, `tests/test_pod_inspector_app.py` (PR #182).
- Verify: `python -m pytest tests/test_pod_inspector_app.py -v` — passed (58).
- Deviations: `tail` must be 1 to 4 ASCII digits before `int()` (a Unicode digit such as `²` would otherwise pass
  `isdigit()` and fail in `int()`), with extra 400 cases `-1`, empty and `²`. The test servers poll every 50 ms, so
  the file runs in about 5 s instead of 45 s.

## Phase 4: Browser UI and README

- Files: `pod-inspector/index.html`, `pod-inspector/README.md`, `tests/test_pod_inspector_app.py` (PR #183).
- Verify: `python -m pytest tests/test_pod_inspector_app.py -v` and the frozen-files check — passed (66); the whole
  suite passes (548).
- Deviations: none in behaviour. The page also has a "Reload pods" button, a pod count and a matching-line count;
  `localStorage` calls are wrapped in `try`, and pod data is written with `textContent` only.
- Checked by hand: the page in Chromium (Playwright) against the app and a fake Kubernetes API, at 1280 px and
  390 px: namespaces load, the CrashLoopBackOff pod is highlighted, logs load, the filter keeps 9 of 60 lines,
  "Previous container" asks for `previous=true`, a wrong password gets 401, no console errors, and the access log
  holds only `METHOD PATH STATUS` lines (no token).
- Not testable here: the real cluster API (TLS with the service-account CA, RBAC); piece 2 deploys it.
