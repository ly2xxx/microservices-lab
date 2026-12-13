<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-3@0178b5b -->
## Approach
Add `aws-assist-tools/server.py` as a new `FastMCP` server with exactly five read-only tools, stdlib `urllib.request` backend calls, required-token checks, token-safe backend errors, and fake-backend pytest coverage; then add pinned requirements, the root dev-requirements include, and a README documenting tools and settings. No existing service, manifest, workflow, Terraform, `docs/settings.md`, or existing test changes are needed.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| An MCP client can connect to the tools server at `/mcp` and list exactly the five documented tools named in this intent. | 1 | 2 |
| `cluster_graph` filters by region when asked, `search_notes` passes its query and `k`, and fake-backend tests record each tool's path, query and `Authorization` header. | 2-7, 10-16 | 1-2 |
| `node_details` returns a known node with its links and `{"error": "unknown node"}` for an unknown id; `pod_logs` enforces `tail` 1-5000; `cost_report` maps `refresh` to the backend's refresh control. | 8-15 | 1-2 |
| A missing required environment variable raises `RuntimeError` naming it, and a backend 401 becomes a `RuntimeError` of the form `"<status>: <error>"` that never contains a token. | 17-19 | 1-2 |
| `aws-assist-tools/requirements.txt` pins `mcp==1.30.0`, root `requirements-dev.txt` includes it, and `aws-assist-tools/README.md` lists the tools, environment and settings rows. | 20-22 | 3 |
| The existing tests still pass. | 23 | All phases; final whole-suite verification |

## Phase 1: AWS assist UI read tools
<!-- phase: 1 -->
<!-- targets: aws-assist-tools/server.py, tests/test_aws_assist_companion_3.py -->
<!-- frozen: tests/test_aws_assist_companion_1.py, tests/test_aws_assist_mcp.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, aws-assist-mcp/server.py, aws-assist-ui/app.py, aws-assist-ui/tutor.py, pod-inspector/app.py, docs/settings.md, requirements-dev.txt -->

**Goal:** A reviewer can call `cluster_graph`, `search_notes` and `node_details` against a fake AWS assist UI and see the exact GET request, query, Basic auth header, region filtering, optional query passing, node shape and token-safe errors.

**Changes:**
- `aws-assist-tools/server.py` (new): create the module with imports `base64`, `json`, `os`, `typing.cast`, `urllib.error.HTTPError`, `urllib.error.URLError`, `urllib.parse.urlencode`, `urllib.request.Request`, `urllib.request.urlopen`, and `mcp.server.fastmcp.FastMCP`.
- `aws-assist-tools/server.py`: add constants `AWS_ASSIST_URL_DEFAULT = "http://aws-assist-ui.aws-assist.svc.cluster.local"`, `POD_INSPECTOR_URL_DEFAULT = "http://pod-inspector.pod-inspector.svc.cluster.local"`, `TIMEOUT = 60`, and:
  ```python
  server = FastMCP(
      "aws-assist-tools",
      host="0.0.0.0",
      port=8080,
      streamable_http_path="/mcp",
      stateless_http=True,
      json_response=True,
  )
  ```
- `aws-assist-tools/server.py`: add exact helpers:
  - `def _required(name: str) -> str` — returns `os.environ.get(name)` when non-empty; otherwise raises `RuntimeError(f"{name} is not set")`.
  - `def _base_url(name: str, default: str) -> str` — returns `os.environ.get(name, default).rstrip("/")`.
  - `def _basic_auth(token: str) -> str` — returns `"Basic " + base64.b64encode(f"admin:{token}".encode("utf-8")).decode("ascii")`.
  - `def _redact(message: str, token: str) -> str` — returns `message.replace(token, "***")` when `token` is truthy, otherwise `message`.
  - `def _http_error_message(exc: HTTPError, token: str) -> str` — reads `exc.read()`; if the body is JSON object with a string `error`, uses that; otherwise uses the decoded stripped body; if empty, uses `str(exc.reason)`; always passes through `_redact(..., token)`.
  - `def _request(path: str, *, base_url: str, token: str, params: dict | None = None, want_json: bool = True) -> dict | str` — builds `base_url + path`, appends `urlencode(params)` only when `params` is truthy, sends `Request(url, headers={"Authorization": _basic_auth(token)}, method="GET")` through `urlopen(..., timeout=TIMEOUT)`, reads the body, decodes with `response.headers.get_content_charset() or "utf-8"`, returns `json.loads(text)` when `want_json` else `text`; on `HTTPError` raises `RuntimeError(f"{exc.code}: {_http_error_message(exc, token)}") from None`; on `URLError` raises `RuntimeError(f"cannot reach {base_url}: {exc.reason}") from None`.
  - `def _assist_json(path: str, params: dict | None = None) -> dict` — calls `_required("ASSIST_UI_TOKEN")`, `_base_url("AWS_ASSIST_URL", AWS_ASSIST_URL_DEFAULT)`, and returns `cast(dict, _request(..., want_json=True))`.
  - `def _node_ref(node: dict) -> dict` — returns `{"id": node["id"], "kind": node["kind"], "label": node["label"]}`.
- `aws-assist-tools/server.py`: add exactly these three registered tools with docstrings:
  - `@server.tool()` `def cluster_graph(region: str | None = None) -> dict` — calls `_assist_json("/api/graph")`; without `region`, returns that JSON unchanged; with `region`, returns `{**data, "graphs": [g for g in data.get("graphs", []) if g.get("region") == region]}`; never sends a `region` query parameter.
  - `@server.tool()` `def search_notes(query: str, k: int = 5) -> dict` — returns `_assist_json("/api/search", {"q": query, "k": k})` unchanged.
  - `@server.tool()` `def node_details(node_id: str) -> dict` — calls `_assist_json("/api/graph")`; finds the first node with `node["id"] == node_id` across `data.get("graphs", [])`; if absent returns exactly `{"error": "unknown node"}`; if found returns `{"id", "kind", "label", "detail", "flags", "links"}` where links iterate every graph and every edge in graph order, appending `{"label": edge.get("label"), "direction": "out", "node": _node_ref(target)}` for `edge.get("from") == node_id` and `{"label": edge.get("label"), "direction": "in", "node": _node_ref(source)}` for `edge.get("to") == node_id`.
- `aws-assist-tools/server.py`: add `if __name__ == "__main__": server.run(transport="streamable-http")`.
- `tests/test_aws_assist_companion_3.py` (new): load `aws-assist-tools/server.py` by path with `importlib.util.spec_from_file_location("aws_assist_tools_server", ROOT / "aws-assist-tools" / "server.py")`; add a `_Backend` fake using `ThreadingHTTPServer(("127.0.0.1", 0), Handler)` in a daemon thread. `Handler.do_GET` records `{"method": self.command, "path": parsed.path, "query": dict(parse_qsl(parsed.query, keep_blank_values=True)), "authorization": self.headers.get("Authorization")}` and replies from `backend.responses[parsed.path]` defaulting to `(200, "application/json", b"{}")`. Fixture `backend` yields `_Backend`, then calls `httpd.shutdown()`, `httpd.server_close()`, and `thread.join(timeout=5)`. Fixture `env(monkeypatch, backend)` sets `AWS_ASSIST_URL=backend.url`, `ASSIST_UI_TOKEN=assist-token`, `POD_INSPECTOR_URL=backend.url`, `INSPECTOR_TOKEN=inspector-token`. Add `_basic(token)` and `_call_json(name, args)` using `asyncio.run(SERVER.server.call_tool(name, args))[0].text` then `json.loads`.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_3.py`, `test_cluster_graph_filters_region_and_records_basic_auth`: fake `/api/graph` returns `eu-west-1` and `us-east-1`; call `cluster_graph(region="eu-west-1")` through `call_tool`; assert one record with method `GET`, path `/api/graph`, query `{}`, authorization `Basic base64("admin:assist-token")`; assert result `graphs` equals only the `eu-west-1` entry.
- [ ] `test_cluster_graph_without_region_returns_backend_graphs_unchanged`: call `cluster_graph()`; assert recorded query is `{}` and result equals the full fake backend JSON.
- [ ] `test_cluster_graph_missing_region_returns_empty_graphs`: call `cluster_graph(region="missing")`; assert result `{"graphs": []}`.
- [ ] `test_search_notes_passes_query_and_k_and_records_basic_auth`: fake `/api/search` returns `{"chunks": [{"id": "c1"}]}`; call `search_notes(query="vpc", k=3)`; assert recorded path `/api/search`, query `{"q": "vpc", "k": "3"}`, authorization `Basic base64("admin:assist-token")`, result equals backend JSON unchanged.
- [ ] `test_search_notes_defaults_to_k_5`: call `search_notes(query="vpc")`; assert recorded query includes `q=vpc` and `k=5`.
- [ ] `test_search_notes_returns_empty_backend_result_unchanged`: fake `/api/search` returns `{}`; call `search_notes(query="no-match")`; assert result `{}`.
- [ ] `test_node_details_returns_node_and_links_in_graph_order`: fake graph has node `i-1` and edges `{"from":"i-1","to":"lb-1","label":"serves"}` then `{"from":"lb-1","to":"i-1","label":"targets"}`; call `node_details("i-1")`; assert recorded path `/api/graph`, query `{}`, authorization `Basic base64("admin:assist-token")`; assert node fields `id`, `kind`, `label`, `detail`, `flags`; assert link order `["serves", "targets"]`; assert every link has only keys `label`, `direction`, `node`; assert each `node` has only `id`, `kind`, `label`; assert each `direction` is one of `{"in", "out"}`.
- [ ] `test_node_details_unknown_id_returns_error`: call `node_details("missing")`; assert result is exactly `{"error": "unknown node"}`.
- [ ] `test_assist_ui_tools_require_token_without_leaking_it`: parametrized over `cluster_graph({})`, `search_notes({"query": "vpc"})`, `node_details({"node_id": "i-1"})`; delete `ASSIST_UI_TOKEN`; call the underlying function directly with `pytest.raises(RuntimeError, match="ASSIST_UI_TOKEN")`; assert `backend.records == []`; assert `"assist-token"` is not in `str(exc.value)`.
- [ ] `test_assist_ui_backend_401_is_runtime_error_without_token`: fake `/api/graph` returns status 401, content type `application/json`, body `{"error": "unauthorized"}`; call the underlying `cluster_graph()` with `pytest.raises(RuntimeError) as exc`; assert `str(exc.value) == "401: unauthorized"` and `"assist-token"` is not in that string.
- [ ] `test_assist_ui_tools_only_make_get_requests`: call `cluster_graph()`, `search_notes(query="vpc")`, `node_details("missing")`; assert every recorded request has `method == "GET"` and no write request was recorded.
- [ ] Observable: `python -m pytest tests/test_aws_assist_companion_3.py -v` passes with this phase's tests.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Pod inspector tools and the five-tool server
<!-- phase: 2 -->
<!-- targets: aws-assist-tools/server.py, tests/test_aws_assist_companion_3.py -->
<!-- frozen: tests/test_aws_assist_companion_1.py, tests/test_aws_assist_mcp.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, aws-assist-mcp/server.py, aws-assist-ui/app.py, aws-assist-ui/tutor.py, pod-inspector/app.py, docs/settings.md, requirements-dev.txt -->

**Goal:** The server exposes exactly the five documented tools, and the fake-backend tests prove `pod_logs` tail validation, `cost_report` refresh mapping, inspector auth, missing-token errors and token-safe 401 handling.

**Changes:**
- `aws-assist-tools/server.py`: add `def _inspector_json(path: str, params: dict | None = None) -> dict` — calls `_required("INSPECTOR_TOKEN")`, `_base_url("POD_INSPECTOR_URL", POD_INSPECTOR_URL_DEFAULT)`, and returns `cast(dict, _request(..., want_json=True))`.
- `aws-assist-tools/server.py`: add `def _inspector_text(path: str, params: dict | None = None) -> str` — calls `_required("INSPECTOR_TOKEN")`, `_base_url("POD_INSPECTOR_URL", POD_INSPECTOR_URL_DEFAULT)`, and returns `cast(str, _request(..., want_json=False))`.
- `aws-assist-tools/server.py`: add exactly these two registered tools with docstrings:
  - `@server.tool()` `def pod_logs(namespace: str, pod: str, container: str, tail: int = 200) -> str` — first validates `if not 1 <= tail <= 5000: raise ValueError("tail must be between 1 and 5000")`; then returns `_inspector_text("/api/logs", {"namespace": namespace, "pod": pod, "container": container, "tail": tail})`.
  - `@server.tool()` `def cost_report(refresh: bool = False) -> dict` — returns `_inspector_json("/api/audit", {"refresh": "1"})` when `refresh` is true, otherwise `_inspector_json("/api/audit")`.
- `tests/test_aws_assist_companion_3.py`: add imports `os`, `socket`, `subprocess`, `sys`, `time`, `from mcp import ClientSession`, and `from mcp.client.streamable_http import streamablehttp_client`. Add `_wait_for_port(host: str, port: int, timeout: float = 10.0) -> None` looping with `socket.socket()` and `connect_ex`, or raising `AssertionError(f"server did not listen on {host}:{port}")`. Add `_call_text(name, args)` returning `asyncio.run(SERVER.server.call_tool(name, args))[0].text`.
- `tests/test_aws_assist_companion_3.py`: add the tests below.

**Definition of done:**
- [ ] `test_mcp_client_connects_and_lists_exactly_five_tools`: set `ASSIST_UI_TOKEN=assist-token` and `INSPECTOR_TOKEN=inspector-token`; start `subprocess.Popen([sys.executable, str(ROOT / "aws-assist-tools" / "server.py")], cwd=ROOT, env=os.environ.copy())`; wait for `127.0.0.1:8080`; run async client code using `streamablehttp_client("http://127.0.0.1:8080/mcp")`, `ClientSession(read, write)`, `initialize()`, and `list_tools()`; assert exactly five names `{cluster_graph, search_notes, node_details, pod_logs, cost_report}`; in `finally`, call `proc.terminate()`, `proc.wait(timeout=10)`, and on `subprocess.TimeoutExpired` call `proc.kill()` then `proc.wait(timeout=10)`.
- [ ] `test_pod_logs_records_query_and_basic_auth_and_returns_text`: fake `/api/logs` returns plain text `line1\nline2`; call `pod_logs(namespace="ns", pod="p", container="c", tail=100)` through `_call_text`; assert recorded method `GET`, path `/api/logs`, query `{"namespace": "ns", "pod": "p", "container": "c", "tail": "100"}`, authorization `Basic base64("admin:inspector-token")`; assert result text equals the fake body.
- [ ] `test_pod_logs_defaults_tail_to_200`: call `pod_logs(namespace="ns", pod="p", container="c")`; assert recorded query includes `tail=200`.
- [ ] `test_pod_logs_returns_empty_text`: fake `/api/logs` returns empty bytes; call with valid tail; assert result is exactly `""`.
- [ ] `test_pod_logs_rejects_tail_outside_1_to_5000_without_backend_request`: parametrize `tail` over `0` and `5001`; call the underlying `pod_logs` with `pytest.raises(ValueError, match="1.*5000")`; assert `backend.records == []`.
- [ ] `test_cost_report_records_no_refresh_by_default`: fake `/api/audit` returns `{"total": 7}`; call `cost_report()` through `_call_json`; assert recorded method `GET`, path `/api/audit`, query `{}`, authorization `Basic base64("admin:inspector-token")`, result equals backend JSON unchanged.
- [ ] `test_cost_report_refresh_maps_to_refresh_1`: call `cost_report(refresh=True)`; assert recorded query is `{"refresh": "1"}`, authorization `Basic base64("admin:inspector-token")`, result equals backend JSON unchanged.
- [ ] `test_all_tools_only_make_get_requests`: set fake responses for `/api/graph`, `/api/search`, `/api/logs`, `/api/audit`; call all five tools once; assert every recorded request has `method == "GET"`, exactly five records were made, and no write request was recorded.
- [ ] `test_inspector_tools_require_token_without_leaking_it`: delete `INSPECTOR_TOKEN`; call underlying `pod_logs(namespace="ns", pod="p", container="c")` and `cost_report()` with `pytest.raises(RuntimeError, match="INSPECTOR_TOKEN")`; assert `backend.records == []`; assert `"inspector-token"` is not in either error string.
- [ ] `test_inspector_backend_401_is_runtime_error_without_token`: fake `/api/audit` returns status 401, content type `application/json`, body `{"error": "unauthorized"}`; call underlying `cost_report()` with `pytest.raises(RuntimeError) as exc`; assert `str(exc.value) == "401: unauthorized"` and `"inspector-token"` is not in that string.
- [ ] Observable: `python -m pytest tests/test_aws_assist_companion_3.py -v` passes, including the MCP client connection test and the existing Phase 1 tests.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Requirements and README
<!-- phase: 3 -->
<!-- targets: aws-assist-tools/requirements.txt, aws-assist-tools/README.md, requirements-dev.txt, tests/test_aws_assist_companion_3.py -->
<!-- frozen: tests/test_aws_assist_companion_1.py, tests/test_aws_assist_mcp.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, aws-assist-mcp/server.py, aws-assist-ui/app.py, aws-assist-ui/tutor.py, pod-inspector/app.py, docs/settings.md -->

**Goal:** The new module declares its pinned MCP dependency, the root dev requirements install it, and its README lists the five tools and four settings rows.

**Changes:**
- `aws-assist-tools/requirements.txt` (new): contain exactly one line `mcp==1.30.0`.
- `requirements-dev.txt`: append exactly `-r aws-assist-tools/requirements.txt` on its own line; keep every existing line unchanged.
- `aws-assist-tools/README.md` (new): document the module title, `/mcp`, and:
  - a `## Tools` table listing `cluster_graph`, `search_notes`, `node_details`, `pod_logs`, `cost_report`;
  - a `## Settings` table with exact rows `| \`AWS_ASSIST_URL\` | \`http://aws-assist-ui.aws-assist.svc.cluster.local\` | no |`, `| \`ASSIST_UI_TOKEN\` | — | yes |`, `| \`POD_INSPECTOR_URL\` | \`http://pod-inspector.pod-inspector.svc.cluster.local\` | no |`, and `| \`INSPECTOR_TOKEN\` | — | yes |`.
- `tests/test_aws_assist_companion_3.py`: add tests reading these files with `Path`.

**Definition of done:**
- [ ] `test_requirements_pin_mcp`: read `aws-assist-tools/requirements.txt`; assert `"mcp==1.30.0"` is in `text.splitlines()`.
- [ ] `test_root_requirements_dev_includes_tools_requirements`: read root `requirements-dev.txt`; assert `"-r aws-assist-tools/requirements.txt"` is in `text.splitlines()`.
- [ ] `test_readme_documents_tools_environment_and_settings_rows`: read `aws-assist-tools/README.md`; assert all five tool names appear; assert `## Settings` appears; assert the four exact setting names `AWS_ASSIST_URL`, `ASSIST_UI_TOKEN`, `POD_INSPECTOR_URL`, `INSPECTOR_TOKEN` appear in the settings table; assert `ASSIST_UI_TOKEN` and `INSPECTOR_TOKEN` rows say `yes`.
- [ ] Observable: `python -m pytest tests/test_aws_assist_companion_3.py -v` passes with all earlier tests plus the new file-content tests.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- FastMCP import or constructor mismatch could prevent the server from starting; Phase 1 direct `call_tool` tests and Phase 2's real MCP client connection test catch it.
- A backend error body that is not JSON, or an error that accidentally includes the token, could violate the token-safety rule; Phase 1 and Phase 2 401 tests assert the exact `"401: unauthorized"` message and token absence.
- `node_details` link direction literals are not named in the approved text; Phase 1 asserts link order, keys and node shape, and the open question records the chosen `"out"`/`"in"` assumption.
- `pod_logs` might call the backend before validating `tail`; Phase 2's no-record test catches that.
- The real MCP client test binds port 8080; if the port is busy the test fails clearly, and the `finally` block terminates the subprocess. The final whole-suite run catches any regression caused by adding the root requirements include.

## Open questions
- The approved text does not name the `direction` string literals for `node_details` links. Assumption: `"out"` for `edge.from` and `"in"` for `edge.to`; tests assert membership and order rather than pinning those literals.
- The approved text does not name the exact empty `/api/search` JSON shape. Assumption: the tests use `{}`; the implementation returns any backend JSON unchanged.
- The approved text names `ClientSession` and `streamablehttp_client` but not their import paths. Assumption: use `from mcp import ClientSession` and `from mcp.client.streamable_http import streamablehttp_client`, the standard exports for `mcp==1.30.0`.
- The README “settings rows” requirement is satisfied by a four-row `## Settings` table in `aws-assist-tools/README.md`; `docs/settings.md` remains unchanged until piece 4, as the spec states.
- `cluster_graph` is assumed to filter client-side and never send a `region` query parameter, because the required request is recorded as `GET /api/graph` and the no-region behaviour asserts no backend query parameter filters results.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/050-aws-assist-companion-piece-3-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/050-aws-assist-companion-piece-3-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

