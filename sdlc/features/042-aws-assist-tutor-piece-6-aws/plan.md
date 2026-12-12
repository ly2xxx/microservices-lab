<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-6@878a456 -->
## Approach
Add one small stdlib-backed `aws-assist-mcp/server.py` FastMCP module that wraps the existing aws-assist-ui HTTP API, pin `mcp==1.30.0`, prove the tool surface and error/auth contract with offline tests, then prove every tool against the real `app.make_handler` with `MemoryStore` and fixed graph data, and finish with the README and dependency wiring checks.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| An MCP client can start the server on stdio with the two environment variables and sees exactly the five named tools. | 1 | 1 |
| `cluster_graph` returns per-region node counts and flagged nodes, optionally limited to one region; `search_notes` returns the API’s results; `list_learners`, `create_learner`, and `learner_progress` return the admin data shapes from the design. | 9–18 | 2 |
| Authentication uses HTTP Basic as user `admin` with the configured token; a wrong token, a missing environment variable, or an unreachable URL produces a clear error that never includes the token. | 2–8 | 1 |
| The README and setup documentation describe the server, its tools, and the `claude mcp add aws-assist` command; the dependency and root README changes are present. | 19–22 | 3 |
| Automated tests cover the five-tool listing and each tool against the real app handler with a `MemoryStore` and a fixed graph, plus the authentication and error cases. | 23 | 1, 2, 3 |
| The existing tests still pass. | 24 | All phases (final full suite) |

## Phase 1: MCP server skeleton, auth, and error plumbing
<!-- phase: 1 -->
<!-- targets: aws-assist-mcp/server.py, aws-assist-mcp/requirements.txt, requirements-dev.txt, tests/test_aws_assist_mcp.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/graph.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py -->

**Goal:** A reviewer can load `aws-assist-mcp/server.py`, list exactly five MCP tools, and prove `_api` sends admin Basic auth with a 60-second timeout and never leaks the token in the documented error cases.

**Changes:**
- `aws-assist-mcp/server.py`: create the stdio MCP server and shared API client.
  ```python
  from __future__ import annotations

  import base64
  import json
  import os
  import urllib.error
  import urllib.parse
  import urllib.request

  from mcp.server.fastmcp import FastMCP

  server = FastMCP("aws-assist")


  def _redact(message: str, token: str) -> str:
      return message.replace(token, "[redacted]") if token else message


  def _api(method: str, path: str, body: dict | None = None) -> dict | list:
      """Call the aws-assist-ui API as admin and return its JSON payload."""
      base = os.environ.get("AWS_ASSIST_URL")
      if not base:
          raise RuntimeError("AWS_ASSIST_URL is not set")
      token = os.environ.get("AWS_ASSIST_TOKEN")
      if not token:
          raise RuntimeError("AWS_ASSIST_TOKEN is not set")

      url = base.rstrip("/") + path
      headers = {
          "Authorization": "Basic "
          + base64.b64encode(f"admin:{token}".encode("utf-8")).decode("ascii"),
          "Accept": "application/json",
      }
      data = None
      if body is not None:
          data = json.dumps(body).encode("utf-8")
          headers["Content-Type"] = "application/json"

      request = urllib.request.Request(url, data=data, headers=headers, method=method)
      try:
          with urllib.request.urlopen(request, timeout=60) as response:
              raw = response.read()
      except urllib.error.HTTPError as exc:
          raw = exc.read()
          error = None
          try:
              payload = json.loads(raw)
              if isinstance(payload, dict):
                  error = payload.get("error")
          except (ValueError, TypeError):
              pass
          if error is None:
              error = exc.reason or exc.msg
          raise RuntimeError(_redact(f"{exc.code}: {error}", token)) from None
      except (urllib.error.URLError, TimeoutError, OSError) as exc:
          reason = getattr(exc, "reason", exc)
          raise RuntimeError(_redact(f"cannot reach {base}: {reason}", token)) from None

      if not raw:
          return {}
      return json.loads(raw)


  @server.tool()
  def cluster_graph(region: str | None = None) -> dict:
      """Return per-region node counts and flagged nodes from the AWS assist UI graph."""
      payload = _api("GET", "/api/graph")
      graphs = payload.get("graphs", []) if isinstance(payload, dict) else []
      regions: list[dict] = []
      for graph in graphs:
          nodes: dict[str, int] = {}
          flagged: list[dict] = []
          for node in graph.get("nodes", []):
              kind = node.get("kind")
              if kind:
                  nodes[kind] = nodes.get(kind, 0) + 1
              if node.get("flags"):
                  flagged.append({
                      "id": node.get("id"),
                      "label": node.get("label"),
                      "flags": node.get("flags"),
                  })
          regions.append({
              "region": graph.get("region"),
              "nodes": nodes,
              "flagged": flagged,
              "errors": graph.get("errors", []),
          })
      if region is not None:
          regions = [item for item in regions if item["region"] == region]
      return {"regions": regions}


  @server.tool()
  def search_notes(query: str, k: int = 5) -> dict:
      """Search the AWS assist notes and return the API's result payload."""
      query_string = urllib.parse.urlencode({"q": query, "k": k})
      return _api("GET", f"/api/search?{query_string}")


  @server.tool()
  def list_learners() -> dict:
      """List learners from the AWS assist UI admin API."""
      learners = _api("GET", "/api/admin/learners")
      if not isinstance(learners, list):
          learners = []
      return {"learners": learners}


  @server.tool()
  def create_learner(name: str) -> dict:
      """Create a learner and return the API's name and one-time token."""
      return _api("POST", "/api/admin/learners", {"name": name})


  @server.tool()
  def learner_progress(name: str) -> dict:
      """Return a learner's progress from the AWS assist UI admin API."""
      query_string = urllib.parse.urlencode({"learner": name})
      return _api("GET", f"/api/progress?{query_string}")


  if __name__ == "__main__":
      server.run()
  ```
- `aws-assist-mcp/requirements.txt`: create exactly one line, `mcp==1.30.0`.
- `requirements-dev.txt`: keep the existing `-r aws-assist-ui/requirements.txt` line and add `-r aws-assist-mcp/requirements.txt`.
- `tests/test_aws_assist_mcp.py`: create the offline test module. Import `app` and `store` after inserting `aws-assist-ui` on `sys.path`; load `aws-assist-mcp/server.py` with `importlib.util.spec_from_file_location("aws_assist_mcp_server", path)`. Add these helpers:
  ```python
  def _call(name: str, args: dict) -> dict:
      result = asyncio.run(server.call_tool(name, args))
      return json.loads(result[0].text)


  @contextlib.contextmanager
  def _app_server(token: str, store, collect=None):
      settings = app.load_settings({"ASSIST_UI_TOKEN": token})
      handler = app.make_handler(settings, "<html></html>", collect=collect, store=store)
      httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
      thread = threading.Thread(target=httpd.serve_forever, daemon=True)
      thread.start()
      try:
          yield f"http://127.0.0.1:{httpd.server_port}"
      finally:
          httpd.shutdown()
          httpd.server_close()
          thread.join(timeout=5)
  ```
  Add a recording local HTTP server helper whose `do_GET` stores `self.headers.get("Authorization")` in a class attribute and returns `{}`. Add tests named `test_server_lists_exactly_five_tools`, `test_api_uses_basic_auth_and_60_second_timeout`, `test_api_missing_url_names_variable_without_token`, `test_api_missing_token_names_variable`, `test_api_http_error_uses_json_error_and_no_token`, `test_api_unreachable_url_starts_with_cannot_reach`, `test_api_sends_admin_basic_header`, and `test_api_wrong_token_against_real_app_is_401_without_token`.

**Definition of done:**
- [ ] `tests/test_aws_assist_mcp.py`, test `test_server_lists_exactly_five_tools`: `tools = asyncio.run(server.list_tools())`; assert `{tool.name for tool in tools} == {"cluster_graph", "search_notes", "list_learners", "create_learner", "learner_progress"}` and `len(tools) == 5`. Proves spec 1.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_uses_basic_auth_and_60_second_timeout`: monkeypatch `server_module.urllib.request.urlopen` with a fake returning a context manager whose `read()` returns `b'{"ok": true}'`; set `AWS_ASSIST_URL=http://example.test` and `AWS_ASSIST_TOKEN=tok`; call `_api("GET", "/x")`; assert result `{"ok": True}`, `isinstance(captured_request, urllib.request.Request)`, `captured_request.headers["Authorization"] == "Basic " + base64.b64encode(b"admin:tok").decode()`, and `captured_timeout == 60`. Proves spec 2 and 8.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_missing_url_names_variable_without_token`: delete `AWS_ASSIST_URL`, set `AWS_ASSIST_TOKEN=secret`, call `_api("GET", "/x")`, assert `RuntimeError` message contains `AWS_ASSIST_URL` and does not contain `secret`. Proves spec 3.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_missing_token_names_variable`: set `AWS_ASSIST_URL=http://example.test`, delete `AWS_ASSIST_TOKEN`, call `_api("GET", "/x")`, assert `RuntimeError` message contains `AWS_ASSIST_TOKEN`. Proves spec 4.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_http_error_uses_json_error_and_no_token`: monkeypatch `urlopen` to raise `urllib.error.HTTPError(url, 502, "Bad Gateway", {}, io.BytesIO(b'{"error": "boom"}'))`; set token `secret`; assert `RuntimeError` message is exactly `502: boom` and does not contain `secret`. Proves spec 5.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_unreachable_url_starts_with_cannot_reach`: set `AWS_ASSIST_URL=http://127.0.0.1:1`, set `AWS_ASSIST_TOKEN=secret`, call `_api("GET", "/x")`, assert message starts `cannot reach` and does not contain `secret`. Proves spec 7.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_sends_admin_basic_header`: start the recording local HTTP server, set env to its base URL and token `tok`, call `_api("GET", "/check")`, assert recorded header is `Basic <base64("admin:tok")>`. Proves spec 2’s username half.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_api_wrong_token_against_real_app_is_401_without_token`: use `_app_server("right-token", store.MemoryStore())`; set env URL to the server base and token `wrong-token`; call `_api("GET", "/api/admin/learners")`; assert `RuntimeError` starts with `401`, contains the API’s JSON `error` text fetched directly from the same URL with the wrong header, and does not contain `wrong-token`. The `_app_server` context manager shuts down the HTTP server and joins the thread in `finally`. Proves spec 6.
- [ ] `python -m pytest tests/test_aws_assist_mcp.py -v -k "server_lists or api_"` passes without network access, secrets, or manual steps.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_mcp.py -v -k "server_lists or api_"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Tool behaviour against the real app handler
<!-- phase: 2 -->
<!-- targets: aws-assist-mcp/server.py, tests/test_aws_assist_mcp.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/graph.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py -->

**Goal:** A reviewer can see each of the five MCP tools called through `server.call_tool` against the real `app.make_handler`, a `MemoryStore`, and a fixed graph, with the documented request and response shapes.

**Changes:**
- `aws-assist-mcp/server.py`: keep the phase 1 signatures. If a phase 2 test exposes a defect, fix only the body of the affected tool or `_api`; do not add AWS, Kubernetes, or new dependencies.
- `tests/test_aws_assist_mcp.py`: add `FIXED_GRAPH`:
  ```python
  FIXED_GRAPH = {
      "generated": "2026-01-01T00:00:00Z",
      "regions": ["eu-west-1", "us-east-1", "us-west-2"],
      "graphs": [
          {
              "region": "eu-west-1",
              "nodes": [
                  {"id": "i-1", "kind": "instance", "label": "web", "detail": {}, "flags": ["public"]},
                  {"id": "i-2", "kind": "instance", "label": "db", "detail": {}, "flags": []},
                  {"id": "vol-1", "kind": "volume", "label": "data", "detail": {}, "flags": []},
              ],
              "edges": [],
              "errors": [],
          },
          {
              "region": "us-east-1",
              "nodes": [
                  {"id": "lb:one", "kind": "load_balancer", "label": "lb", "detail": {}, "flags": ["unused"]},
              ],
              "edges": [],
              "errors": ["boom"],
          },
          {
              "region": "us-west-2",
              "nodes": [],
              "edges": [],
              "errors": [],
          },
      ],
  }
  ```
  Add tests named `test_tool_cluster_graph_counts_flagged_and_empty_region`, `test_tool_cluster_graph_filters_region`, `test_tool_search_notes_returns_api_dict_with_explicit_k`, `test_tool_search_notes_defaults_to_k_5`, `test_tool_list_learners_returns_wrapped_learner_list`, `test_tool_list_learners_empty`, `test_tool_create_learner_posts_and_returns_api_dict`, `test_tool_learner_progress_returns_api_domains`, and `test_tool_learner_progress_empty`.

**Definition of done:**
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_cluster_graph_counts_flagged_and_empty_region`: with `_app_server("right-token", store.MemoryStore(), collect=lambda: FIXED_GRAPH)` and env set, call `_call("cluster_graph", {})`; assert result `{"regions": [{"region": "eu-west-1", "nodes": {"instance": 2, "volume": 1}, "flagged": [{"id": "i-1", "label": "web", "flags": ["public"]}], "errors": []}, {"region": "us-east-1", "nodes": {"load_balancer": 1}, "flagged": [{"id": "lb:one", "label": "lb", "flags": ["unused"]}], "errors": ["boom"]}, {"region": "us-west-2", "nodes": {}, "flagged": [], "errors": []}]}`; also assert every region object has exactly keys `{"region", "nodes", "flagged", "errors"}` and the flagged object has exactly `{"id", "label", "flags"}`. Proves spec 9 and 11.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_cluster_graph_filters_region`: call `_call("cluster_graph", {"region": "eu-west-1"})`; assert the result has only the `eu-west-1` object; call `_call("cluster_graph", {"region": "nope"})` and assert `{"regions": []}`. Proves spec 10 and the spec’s Open question 1 assumption.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_search_notes_returns_api_dict_with_explicit_k`: with `_app_server("right-token", store.MemoryStore(), collect=lambda: FIXED_GRAPH)`, set env, call `_call("search_notes", {"query": "vpc", "k": 3})`; fetch `_get_json(base, "right-token", "/api/search?q=vpc&k=3")`; assert the tool result equals that dict and `"results" in result`. Proves spec 12 and 23.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_search_notes_defaults_to_k_5`: call `_call("search_notes", {"query": "vpc"})`; fetch `_get_json(base, "right-token", "/api/search?q=vpc&k=5")`; assert equality. Proves spec 13.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_list_learners_returns_wrapped_learner_list`: create `store_module.MemoryStore()`, call `memory_store.create_learner("alice")`, start `_app_server("right-token", memory_store)`, call `_call("list_learners", {})`; fetch `_get_json(base, "right-token", "/api/admin/learners")`; assert result equals `{"learners": expected_list}` and the first learner’s `name` is `alice`. Proves spec 14.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_list_learners_empty`: start `_app_server("right-token", store_module.MemoryStore())`; call `_call("list_learners", {})`; assert `{"learners": []}`. Proves spec 15.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_create_learner_posts_and_returns_api_dict`: start `_app_server("right-token", memory_store)`; call `_call("create_learner", {"name": "alice"})`; assert `set(result) == {"name", "token"}`, `result["name"] == "alice"`, `result["token"]` is truthy, and `memory_store.learner_by_name("alice") is not None`. Proves spec 16 and the spec’s Open question 2 assumption.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_learner_progress_returns_api_domains`: create `memory_store = store_module.MemoryStore()`, call `memory_store.create_learner("alice")`, replace the instance method with `memory_store.progress = lambda learner_id: [{"domain": "secure"}]`, start `_app_server("right-token", memory_store)`, call `_call("learner_progress", {"name": "alice"})`; fetch `_get_json(base, "right-token", "/api/progress?learner=alice")`; assert the tool result equals that dict and `result["domains"] == [{"domain": "secure"}]`. This avoids relying on an unshown `Learner.id` field. Proves spec 17.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_tool_learner_progress_empty`: create a new `MemoryStore`, create learner `alice`, start `_app_server("right-token", memory_store)`, call `_call("learner_progress", {"name": "alice"})`; assert `{"domains": []}`. Proves spec 18.
- [ ] The `_app_server` context manager shuts down `httpd` and joins the thread in `finally` for every tool test.
- [ ] `python -m pytest tests/test_aws_assist_mcp.py -v -k "tool_"` passes offline and starts only 127.0.0.1 test servers that are stopped in the same test.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_mcp.py -v -k "tool_"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: README, setup docs, and dependency assertions
<!-- phase: 3 -->
<!-- targets: aws-assist-mcp/README.md, README.md, tests/test_aws_assist_mcp.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/graph.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py -->

**Goal:** A reviewer can read the new MCP README, the root AWS assist UI pointer, and automated assertions that the pinned dependency and root dev requirements are present.

**Changes:**
- `aws-assist-mcp/README.md`: create a setup/use README explaining the local stdio server, `AWS_ASSIST_URL`, `AWS_ASSIST_TOKEN`, the five tools, and the command:
  ```bash
  claude mcp add aws-assist \
    -e AWS_ASSIST_URL=http://127.0.0.1:8080 \
    -e AWS_ASSIST_TOKEN=<token> \
    -- python3 aws-assist-mcp/server.py
  ```
  Include the literal strings `-e AWS_ASSIST_URL=`, `-e AWS_ASSIST_TOKEN=`, and `-- python3 aws-assist-mcp/server.py`. Mention the NLB URL or `kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`, admin Basic auth with user `admin`, and that the server makes no AWS or Kubernetes calls.
- `README.md`: inside the existing `## AWS assist UI` section, add a pointer sentence containing `aws-assist-mcp/README.md`, for example: `See [aws-assist-mcp/README.md](aws-assist-mcp/README.md) for the local MCP server, its five tools, and setup.`
- `tests/test_aws_assist_mcp.py`: add `test_requirements_pin_mcp_and_dev_requirements_include_both`, `test_mcp_readme_documents_env_tools_and_claude_command`, and `test_root_readme_aws_assist_ui_points_to_mcp_readme`.

**Definition of done:**
- [ ] `tests/test_aws_assist_mcp.py`, test `test_requirements_pin_mcp_and_dev_requirements_include_both`: assert `(ROOT / "aws-assist-mcp/requirements.txt").read_text().splitlines() == ["mcp==1.30.0"]`; read `(ROOT / "requirements-dev.txt").read_text().splitlines()` and assert it contains both `-r aws-assist-ui/requirements.txt` and `-r aws-assist-mcp/requirements.txt`. Proves spec 19 and 20.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_mcp_readme_documents_env_tools_and_claude_command`: read `aws-assist-mcp/README.md`; assert it contains `AWS_ASSIST_URL`, `AWS_ASSIST_TOKEN`, `cluster_graph`, `search_notes`, `list_learners`, `create_learner`, `learner_progress`, `claude mcp add aws-assist`, `-e AWS_ASSIST_URL=`, `-e AWS_ASSIST_TOKEN=`, and `-- python3 aws-assist-mcp/server.py`. Proves spec 21.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_root_readme_aws_assist_ui_points_to_mcp_readme`: read root `README.md`; take the text after `## AWS assist UI` up to the next `\n## ` heading; assert `aws-assist-mcp/README.md` is in that section. Proves spec 22.
- [ ] `python -m pytest tests/test_aws_assist_mcp.py -v -k "requirements or readme"` passes offline.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_mcp.py -v -k "requirements or readme"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `mcp==1.30.0` may not install or may expose a different `FastMCP` import shape; phase 1’s `test_server_lists_exactly_five_tools` catches import or registration failures.
- `app.load_settings` might not accept only `{"ASSIST_UI_TOKEN": token}` or may need a default regions value; phase 1’s real-app wrong-token test and phase 2’s `_app_server` tests catch this immediately.
- The real `/api/graph` payload key is `graphs` in the facts, while the MCP result key is `regions`; phase 2’s `cluster_graph` tests pin both.
- `urllib` error handling can accidentally include a token or fail to read an HTTP error body; phase 1’s HTTP-error and wrong-token tests catch this.
- Threaded local test servers can leak; every `_app_server` and recording-server test uses a `finally` shutdown and thread join.
- The root README heading or MCP README command could drift; phase 3’s text assertions catch that.
- Existing tests could be affected by new dependency installation or path imports; the final full-suite verification catches regressions, and this plan does not modify existing aws-assist-ui source or existing tests.

## Open questions
None. The spec’s Open questions 1 and 2 are adopted: `cluster_graph` returns `{"regions": []}` when no region matches, and `create_learner` sends JSON `{"name": <name>}`. The non-empty progress test replaces `MemoryStore.progress` on the instance, so it does not depend on an unshown `Learner.id` field.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/042-aws-assist-tutor-piece-6-aws/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/042-aws-assist-tutor-piece-6-aws`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

