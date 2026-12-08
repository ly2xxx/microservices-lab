<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#done,docs/aws-assist-ui.md#piece-2@8d1249b -->
## Approach
Build the smallest complete change in three phases: first the stdlib HTTP server with settings, auth, headers, access log and the cached `/api/graph` endpoint; second replace the placeholder page with the inline SVG diagram and its pure `layout`/`neighbours` functions; third add the README and the existing-suite guard. Each phase extends the same pytest file, so the repository stays runnable and every phase’s Verify block proves its own work.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/app.py` provides `Settings` and `make_handler(settings, page, collect=None)` with `/healthz` open, `/`, `/api/graph`, the pod inspector's Basic login, headers and access log; `PORT` defaults to 8080, `ASSIST_UI_TOKEN` supplies the token, and `REGIONS` defaults to `eu-west-1` with the pod inspector's region check. | 1–19 | Phase 1 |
| `/api/graph` returns the graph, caches for 60 seconds, `refresh=1` forces a fresh collection, allows one run at a time, and returns 503 when `collect` is None. | 20–24 | Phase 1 |
| `aws-assist-ui/index.html` has a region select, Refresh, generated time and per-region errors; its SVG uses one column per kind in the approved order, nodes sorted by label, curved labelled edges, warning outlines for flagged nodes, click-to-highlight with a detail side panel, a legend, phone-width scrolling, and writes values only through `textContent`. | 25–38 | Phase 2 |
| `aws-assist-ui/README.md` documents what it is, local run, settings, routes, IAM actions and that `aws-assist-mcp` comes next. | 39 | Phase 3 |
| `tests/test_aws_assist_ui_app.py` covers routes, login, cache, 503, region parsing, and Node tests for `layout` (columns, no overlap, edge endpoints), `neighbours`, and page text (no CDN, no `innerHTML`). | 25–38, 40 | Phase 1, 2, 3 |
| The existing tests still pass. | 40 (existing-suite clause) | Phase 3 |

## Phase 1: Server, settings, auth and graph cache
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/app.py, aws-assist-ui/index.html, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_deploy_workflow.py -->

**Goal:** A fresh checkout can run `app.py`, serve a placeholder page, enforce the pod-inspector login rules, and return a cached `/api/graph` response without starting any external service.

**Changes:**
- `aws-assist-ui/app.py`: create the stdlib-only server module. Imports: `base64`, `json`, `os`, `sys`, `threading`, `time`, `dataclass` from `dataclasses`, `BaseHTTPRequestHandler` and `ThreadingHTTPServer` from `http.server`, `Path` from `pathlib`, `parse_qs` and `urlsplit` from `urllib.parse`.
  - `@dataclass(frozen=True) class Settings` with exactly `port: int`, `token: str`, `regions: list[str]`.
  - `def load_settings(env) -> Settings`: read `PORT` default `"8080"`, coerce with `int`, raise `ValueError` for non-integers or values outside `0..65535`; read `ASSIST_UI_TOKEN` default `""`; read `REGIONS` default `"eu-west-1"` through `_parse_regions`.
  - `def _parse_regions(value: str) -> list[str]`: copy the exact body of `pod-inspector/app.py:_audit_regions` verbatim, renamed; it returns a stripped, non-empty, validated comma-separated list and raises `ValueError` on empty or bad region names.
  - `CACHE_SECONDS = 60.0`.
  - `def make_handler(settings: Settings, page: str, collect=None)`: return a `BaseHTTPRequestHandler` subclass. `collect` is `None` or a zero-argument callable returning the `aws-assist-ui/graph.py` object `{"generated", "regions", "graphs"}`. Capture one `threading.Lock` and a cache dict `{"value": None, "at": 0.0}`.
  - `make_handler` handler methods: implement `do_GET`, `do_HEAD`, `do_POST`, `do_PUT`, `do_DELETE`, `do_PATCH`, `do_OPTIONS`. All non-GET methods call the same `_handle` path and return `405` JSON `{"error": "method not allowed"}`.
  - `_handle`: parse `self.path` with `urlsplit`; `path = parsed.path`. If path is not `/healthz`, `/`, or `/api/graph`, return `404` JSON `{"error": "not found"}` without auth. If path is `/healthz`, return `200` JSON `{"status": "ok"}` without auth. For `/` and `/api/graph`, when `settings.token` is non-empty and `_authorized()` is false, return `401` JSON `{"error": "unauthorized"}` with header `("WWW-Authenticate", 'Basic realm="aws-assist-ui"')`. If `/` is authorized/open, return `200` with `page`, content type `text/html; charset=utf-8`. If `/api/graph` is authorized/open and `collect is None`, return `503` JSON `{"error": "collection unavailable"}`. Otherwise parse `parse_qs(parsed.query).get("refresh", [""])[0] == "1"`; under the lock, if not refresh and cache is fresh (`time.monotonic() - cache["at"] < CACHE_SECONDS`), return the cached object; otherwise call `collect()`, replace cache value and timestamp, and return the new object. If `collect()` raises, return `502` JSON `{"error": "collection failed"}`.
  - `_authorized`: read `Authorization`; require `Basic ` prefix; base64-decode; split on the first `:`; accept any username; return true only when the separator exists and the password equals `settings.token`. Never include the token in a body or log line.
  - `_send(status, payload, content_type="application/json; charset=utf-8", extra_headers=None)`: JSON-encode `dict`/`list` payloads, encode strings as UTF-8, always send `Content-Length`, `Cache-Control: no-store`, and `X-Content-Type-Options: nosniff`, then any `extra_headers`, then the body.
  - `_access_log(path, status)`: append `f"{self.command} {path} {status}"` to `self.server.access_log` when that list exists, otherwise write it to `sys.stderr`. Override `log_message` to do nothing, so the default BaseHTTPRequestHandler line is suppressed.
  - `def main() -> None`: `settings = load_settings(os.environ)`; `here = Path(__file__).resolve().parent`; try `import aws`, and on `ModuleNotFoundError` insert `str(here.parent / "pod-inspector")` at `sys.path[0]` and import `aws`; `import graph`; create `client = aws.AwsClient(os.environ)`; read `page = (here / "index.html").read_text(encoding="utf-8")`; create `handler = make_handler(settings, page, lambda: graph.collect(client, settings.regions))`; create `ThreadingHTTPServer(("", settings.port), handler)` and `serve_forever()`. Guard with `if __name__ == "__main__": main()`.
- `aws-assist-ui/index.html`: create a minimal placeholder so `main()` can read a page in this phase: `<!doctype html><html><body><h1>AWS assist UI</h1></body></html>`. Phase 2 replaces it with the real page.
- `tests/test_aws_assist_ui_app.py`: create the pytest file. Load `app.py` with `importlib.util.spec_from_file_location("aws_assist_ui_app", ROOT / "aws-assist-ui" / "app.py")`; do not import `aws`/`graph` at module top level, so test import stays offline. Add `_get(url, method="GET", auth=None)` using `urllib.request.Request` and `urlopen(..., timeout=5)`, returning `HTTPError` as a response-like object. Add a `server` pytest fixture that accepts `(settings, page="<html>PAGE-BODY</html>", collect=None)`, calls `make_handler`, starts `ThreadingHTTPServer(("127.0.0.1", 0), handler)`, sets `httpd.access_log = []`, starts a daemon thread, yields a starter, and on teardown calls `httpd.shutdown()`, `httpd.server_close()`, and `thread.join(timeout=2)` for every started server.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_load_settings_defaults_and_overrides`: proves behaviours 1–6. `load_settings({})` gives `port == 8080`, `token == ""`, `regions == ["eu-west-1"]`; `load_settings({"PORT": "9090", "ASSIST_UI_TOKEN": "tok", "REGIONS": "eu-west-1,us-east-1"})` gives `9090`, `"tok"`, and the ordered list.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_load_settings_rejects_bad_regions`: proves behaviour 7. `with pytest.raises(ValueError): load_settings({"REGIONS": "eu-west-1,not-a-region"})`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_root_serves_page_and_security_headers_without_token`: proves behaviours 8 and 17. Start with `Settings(8080, "", ["eu-west-1"])`; `GET /` returns 200, content type starts `text/html`, body contains `PAGE-BODY`, `Cache-Control == "no-store"`, `X-Content-Type-Options == "nosniff"`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_api_graph_is_open_without_token_when_collect_provided`: proves behaviour 9. `collect` returns `{"generated": "2026-01-01T00:00:00Z", "regions": ["eu-west-1"], "graphs": []}`; `GET /api/graph` returns 200 and JSON equals that object.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_healthz_is_open_when_token_set`: proves behaviour 10. Start with token `"tok"`; `GET /healthz` returns 200 without `Authorization`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_root_and_api_graph_require_basic_auth_when_token_set`: proves behaviours 11–12. With token `"tok"`, unauthenticated `GET /` and `GET /api/graph` both return 401, both have a non-empty `WWW-Authenticate` header, and neither body contains `"tok"`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_correct_basic_auth_any_username_is_accepted`: proves behaviours 13–14. With token `"tok"`, `GET /` with `Authorization: Basic base64("alice:tok")` returns 200 and `PAGE-BODY`; `GET /api/graph` with `Authorization: Basic base64("bob:tok")` returns 200 JSON.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_non_get_returns_405`: proves behaviour 15. `POST /`, `PUT /`, `DELETE /`, `PATCH /` each return 405.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_unknown_path_returns_404_json`: proves behaviour 16. `GET /missing` returns 404 and JSON body `{"error": "not found"}`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_security_headers_on_error_responses`: proves behaviour 17. `GET /missing` and `POST /` both carry `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_access_log_omits_query_and_shows_method_path_status`: proves behaviour 18. Token empty; `GET /?x=tok&y=1`; after the response, `httpd.access_log[-1] == "GET / 200"`; no log line contains `tok` or `?`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_token_never_appears_in_bodies_or_logs`: proves behaviour 19. Token `"s3cr3t"`; unauthenticated `GET /` and `GET /api/graph`; assert `"s3cr3t"` is absent from both response bodies and from every `httpd.access_log` line.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_api_graph_returns_503_when_collect_none`: proves behaviour 20. Token empty; `GET /api/graph` with `collect=None` returns 503 JSON.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_api_graph_returns_collect_object_and_caches`: proves behaviours 21–22. `collect` increments a counter and returns an object; first `GET /api/graph` returns it unchanged; second `GET /api/graph` returns the same JSON and the counter is still 1.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_api_graph_refresh_forces_collection`: proves behaviour 23. First `GET /api/graph` returns collection A; `GET /api/graph?refresh=1` calls `collect` again and returns collection B; counter is 2.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_cache_expires_after_sixty_seconds`: proves the 60-second cache. Monkeypatch the loaded module’s `time` object with a fake exposing `monotonic()` returning `100.0`; first request collects; `159.9` still returns cache; `160.1` collects again.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_api_graph_does_not_collect_concurrently`: proves behaviour 24. `collect` increments `active`, records `max_active`, sleeps `0.15`, decrements `active`, and returns `{"ok": True}`. Start two threads behind a `threading.Barrier(2)`, each doing `GET /api/graph?refresh=1`; join both; assert both statuses are 200 and `max_active == 1`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Diagram page
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_deploy_workflow.py -->

**Goal:** The placeholder becomes the real single-file diagram page, and Node proves the pure layout/neighbour functions and the page’s no-CDN/no-`innerHTML` rules.

**Changes:**
- `aws-assist-ui/index.html`: replace the placeholder with one inline HTML/CSS/JavaScript/SVG page. Keep every dynamic value out of `innerHTML`; use `textContent` and, for SVG text, set `textContent` on `document.createElementNS("http://www.w3.org/2000/svg", "text")`.
  - Markup IDs: `id="region"` on a `<select>`, `id="refresh"` on a `<button type="button">Refresh</button>`, `id="generated"`, `id="errors"`, `id="diagram-wrap"` containing `<svg id="diagram" xmlns="http://www.w3.org/2000/svg"></svg>`, `id="detail"` containing `id="detail-body"`, and `id="legend"`.
  - CSS: `#diagram-wrap { overflow-x: auto; }`, `#diagram { display: block; min-width: max-content; }`, a phone-width media query stacking the detail panel, `.node.flagged rect { stroke: #b00020; stroke-width: 3; }`, `.node.selected rect { stroke-width: 4; }`, `.edge { fill: none; stroke: #666; }`, `.edge.highlight { stroke: #0057b8; stroke-width: 3; }`, and a static legend with warning/edge swatches.
  - Script constants: `const COLUMN_ORDER = ["internet", "eip", "load_balancer", "nat_gateway", "k8s_service", "instance", "volume", "eks_cluster"];`, `NODE_WIDTH = 180`, `NODE_HEIGHT = 44`, `COLUMN_GAP = 80`, `ROW_GAP = 24`, `MARGIN = 24`.
  - `function layout(graph)`: group `graph.nodes || []` by `node.kind` into `COLUMN_ORDER`; sort each column by `String(node.label).localeCompare(String(other.label))`, then by id as a tie-break; place nodes with centre coordinates `x = MARGIN + NODE_WIDTH / 2 + columnIndex * (NODE_WIDTH + COLUMN_GAP)` and `y = MARGIN + NODE_HEIGHT / 2 + rowIndex * (NODE_HEIGHT + ROW_GAP)`. Return `{width, height, nodeWidth: NODE_WIDTH, nodeHeight: NODE_HEIGHT, nodes, edges}`. Each `nodes` entry is `{id, kind, label, x, y, flags: node.flags || [], detail: node.detail || {}}`. For each `graph.edges || []`, look up both endpoints; skip missing endpoints; return `{from, to, label: edge.label || "", d: "M x1 y1 C c1x y1, c2x y2, x2 y2", labelX, labelY}` where the first two numbers are the source centre, the last two are the target centre, `c1x = x1 + Math.max(40, Math.abs(x2 - x1) / 2)`, and `c2x = x2 - Math.max(40, Math.abs(x2 - x1) / 2)`.
  - `function neighbours(graph, id)`: iterate `graph.edges || []`, collect the other endpoint into a `Set` when `edge.from === id` or `edge.to === id`, and return `Array.from(ids)`.
  - `function graphForRegion(data, region)`: if `data.graphs` is an array, return the graph whose `region` matches, else the graph at `data.regions.indexOf(region)`, else `null`; if `data.graphs` is an object, return `data.graphs[region] || null`.
  - DOM rendering: `renderRegionSelect(regions, selected)` clears the select and creates one `<option>` per region with `option.value = region` and `option.textContent = region`; `renderErrors(graph)` clears `#errors` and appends one `<div>` per `{step, error}` with `div.textContent = entry.step + ": " + entry.error`; `render(graph)` clears the SVG, creates an edges `<g>` and nodes `<g>`, draws each edge as `<path class="edge" d="...">` with `data-from`/`data-to`, draws edge labels as SVG `<text>` with `textContent`, draws each node as `<g class="node" data-id="...">` containing a `<rect>` and a `<text>` with `textContent = node.label`, adds class `flagged` when `node.flags.length > 0`, and attaches a click handler that calls `selectNode(node.id)`. `selectNode(id)` toggles `highlight` on incident paths, toggles `selected` on node groups, and writes the selected node’s label, kind, id, flags and pretty `JSON.stringify(node.detail || {}, null, 2)` into `#detail-body` using `textContent` only.
  - Wiring: `load(refresh)` fetches `refresh ? "/api/graph?refresh=1" : "/api/graph"`, checks `response.ok`, reads JSON, picks `selectedRegion`, calls `renderRegionSelect`, sets `#generated.textContent = data.generated ? "Generated " + data.generated : ""`, and calls `renderRegion()`. `#refresh` click calls `load(true)`; region change updates `selectedRegion` and re-renders. All DOM wiring is inside `if (typeof document !== "undefined") { ... }` so Node can execute the script without a DOM.
- `tests/test_aws_assist_ui_app.py`: append Node helpers and tests. Add `import re`, `import subprocess`, and `_node(extra)` that reads `tests/../aws-assist-ui/index.html`, extracts the single `<script>(.*?)</script>` body with `re.S`, appends `extra`, runs `subprocess.run(["node", "-e", code], cwd=ROOT, text=True, capture_output=True)`, and asserts `returncode == 0` with `stderr` in the assertion message.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_layout_places_each_kind_in_approved_columns`: proves behaviour 30. Node graph contains one node of every kind in `COLUMN_ORDER`; `layout(graph).nodes` has 8 nodes; for each consecutive kind in the approved order, the matching node’s `x` is strictly greater than the previous matching node’s `x`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_layout_sorts_by_label_and_does_not_overlap`: proves behaviours 31. Node graph has two `instance` nodes labelled `"b"` and `"a"`; after `layout(graph)`, the instance nodes appear in label order `["a", "b"]`, share the same `x`, and have `Math.abs(y2 - y1) >= out.nodeHeight`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_layout_edge_path_is_curve_with_source_and_target_endpoints_and_label`: proves behaviour 32. Node graph has two nodes and one edge labelled `"depends"`; `out.edges[0].d` contains `"C"`; extract numbers with `/-?\d+(?:\.\d+)?/g`; first two equal the source node `x,y`; last two equal the target node `x,y`; `out.edges[0].label === "depends"`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_layout_empty_graph`: proves behaviour 27. `layout({region: "eu-west-1", nodes: [], edges: [], errors: []})` returns empty `nodes` and `edges`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_neighbours_returns_connected_ids`: proves behaviour 33. Node graph has edges `A→B`, `B→C`, `C→A`; `neighbours(graph, "B").sort()` equals `["A", "C"]`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_index_html_has_required_controls_and_legend`: proves behaviours 25, 35, 36 and 38 at the markup level. Read `index.html`; assert it contains `id="region"`, `id="refresh"`, `id="generated"`, `id="errors"`, `id="diagram"`, `id="detail"`, `id="detail-body"`, `id="legend"`, `overflow-x: auto`, `<meta name="viewport"`, `/api/graph?refresh=1`, and `addEventListener("click"`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_index_html_has_no_cdn_no_innerhtml_and_uses_textcontent`: proves behaviour 37. Read `index.html`; assert no regex `<script[^>]+src=` and no regex `<link[^>]+href=`, assert `"innerHTML"` is absent, and assert `"textContent"` appears at least 5 times.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_index_html_warning_outline_and_flagged`: proves behaviour 29 at the styling level. Assert `index.html` contains `flagged` and `#b00020`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_index_html_keeps_unconnected_nodes`: proves behaviour 28. Node graph has two nodes and no edges; `layout(graph).nodes.length === 2` and `layout(graph).edges.length === 0`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: README and existing-suite guard
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/README.md, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/index.html, aws-assist-ui/graph.py, tests/test_aws_assist_ui_graph.py, tests/test_pod_inspector_app.py, tests/test_pod_inspector_aws.py, tests/test_pod_inspector_deploy.py, tests/test_settings_doc.py, tests/test_deploy_workflow.py -->

**Goal:** The module has its operator-facing README, and the phase runs the existing AWS/pod-inspector tests that share the imported modules.

**Changes:**
- `aws-assist-ui/README.md`: create sections with exactly these facts.
  - What it is: a read-only AWS assist page showing collected AWS graph facts; it makes no AWS writes.
  - Local run: `AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 aws-assist-ui/app.py`, then open `http://127.0.0.1:8080/`.
  - Settings table: `PORT` default `8080`; `ASSIST_UI_TOKEN` optional Basic-auth token, empty means no login; `REGIONS` default `eu-west-1`, comma-separated and validated with the same region check as the pod inspector.
  - Routes table: `GET /healthz` open 200; `GET /` HTML, Basic auth when `ASSIST_UI_TOKEN` is set; `GET /api/graph` JSON, Basic auth when set, `refresh=1` forces collection, otherwise cached 60 seconds, 503 when no collector is configured.
  - IAM actions, read-only and free: EC2 `DescribeAddresses`, `DescribeNetworkInterfaces`, `DescribeInstances`, `DescribeVolumes`, `DescribeNatGateways`; ELB v2 `DescribeLoadBalancers`, `DescribeTags`, `DescribeTargetGroups`, `DescribeTargetHealth`; Classic ELB `DescribeLoadBalancers`, `DescribeTags`; EKS `ListClusters`.
  - Next: state that `aws-assist-mcp` comes next.
- `tests/test_aws_assist_ui_app.py`: append `test_readme_documents_purpose_run_settings_routes_iam_and_next`. Read `aws-assist-ui/README.md` and assert it contains `python3 aws-assist-ui/app.py`, `http://127.0.0.1:8080/`, `PORT`, `ASSIST_UI_TOKEN`, `REGIONS`, `/healthz`, `/api/graph`, each IAM action name above, and `aws-assist-mcp`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_readme_documents_purpose_run_settings_routes_iam_and_next`: proves behaviour 39. The assertions above fail if any required run command, setting, route, IAM action, or the `aws-assist-mcp` next-step note is missing.
- [ ] The Verify block below runs the new app test file and the existing AWS/pod-inspector tests that share `pod-inspector/aws.py` and the handler patterns; it proves the existing tests still pass for the touched area.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py tests/test_aws_assist_ui_graph.py tests/test_pod_inspector_app.py tests/test_pod_inspector_aws.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Region validation diverges from the pod inspector: Phase 1 `test_load_settings_rejects_bad_regions` fails if `_parse_regions` does not match the copied `_audit_regions`.
- Token leakage through bodies or logs: Phase 1 `test_token_never_appears_in_bodies_or_logs` and `test_access_log_omits_query_and_shows_method_path_status`.
- Cache race or concurrent collection: Phase 1 `test_api_graph_does_not_collect_concurrently` and `test_cache_expires_after_sixty_seconds`.
- Layout coordinates do not match the page’s drawing assumptions: Phase 2 `test_layout_edge_path_is_curve_with_source_and_target_endpoints_and_label` and the no-overlap test.
- Node extraction executes DOM code: Phase 2 wraps DOM wiring in `if (typeof document !== "undefined")`; if that guard is removed, all Node tests fail.
- README omits an IAM action or the next-step note: Phase 3 `test_readme_documents_purpose_run_settings_routes_iam_and_next`.

## Open questions
- `/healthz` body is not specified. Assumption: return JSON `{"status": "ok"}`; tests only require the open 200.
- `collect()`’s `graphs` container is not shown in the facts. Assumption: the page accepts either a list ordered like `regions` or an object keyed by region; `graphForRegion` handles both.
- Overlapping `refresh=1` requests are not specified. Assumption from the spec: the later request waits for the in-flight collection and returns that result; `collect` never runs concurrently.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/031-aws-assist-ui-piece-2-diagram/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/031-aws-assist-ui-piece-2-diagram`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

