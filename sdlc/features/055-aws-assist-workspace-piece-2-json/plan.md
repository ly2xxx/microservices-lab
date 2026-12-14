<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-2@59f87f9 -->
## Approach
Extend the shared `jsonlog` formatter, wrap the tools server’s `FastMCP.call_tool` with one JSON `"tool"` record and switch its `__main__` to uvicorn with JSON-only logging, forward the current request id from the UI through `mcptools`, and replace the pod inspector’s plain access/startup output with shared JSON records plus an `X-Request-Id` response header. Build it in three reviewable phases, adding to `tests/test_aws_assist_workspace_2.py` each time and updating only the one existing pod-inspector test the spec names.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The shared JSON logger carries `tool` and `outcome`; the tools server writes one INFO `"tool"` record per MCP tool call with `tool`, `duration_ms`, `outcome` (`ok`/`error`, re-raising), and the incoming `X-Request-Id` when present (absent outside a request). | 1, 2, 3, 4, 5 | Phase 1 |
| The tools server’s `__main__` sets up shared JSON logging and serves through uvicorn with `log_config=None` and `access_log=False` (confirmed by source check), so stdout is JSON lines only; its Docker image includes the shared `jsonlog.py`, and the existing Dockerfile contract test still passes. | 6, 7, 8 | Phase 1 |
| `mcptools.call_tool` forwards an optional request id as `X-Request-Id`, and `tutor.ask` supplies the current request’s id, so a tutor question’s id appears on the tools server’s tool record. | 9, 10, 11 | Phase 2 |
| The pod inspector’s `main` sets up shared JSON logging and logs its startup line; its access log is a JSON `"request"` record (method, query-free path, status, duration_ms, request_id), and it returns the valid/new `X-Request-Id`. The existing `test_access_log_omits_query_and_shows_method_path_status` is updated to read that record through `caplog` with the same path/status/no-query assertions. | 12, 13, 14, 15, 16 | Phase 3 |
| `tests/test_aws_assist_workspace_2.py` covers the tool record, the serving source check, the `mcptools` header and the pod inspector JSON record/header; the piece’s whole Python suite is run with `python -m pytest -q` and its result is logged. | 17, 18 | Phase 1–3 (workspace tests); final verification (whole suite) |
| The existing tests still pass. | 8, 16, 18 | All phases; final verification |

## Phase 1: Shared logger and tools-server tool records

<!-- phase: 1 -->
<!-- targets: pod-inspector/jsonlog.py, aws-assist-tools/server.py, aws-assist-tools/Dockerfile, tests/test_aws_assist_workspace_2.py -->
<!-- frozen: tests/test_aws_assist_companion_4_deploy.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_errors.py, tests/test_pod_inspector_app.py, aws-assist-ui/**, pod-inspector/app.py -->

**Goal:** A reviewer can see that `jsonlog` carries `tool`/`outcome`, the tools server logs one JSON `"tool"` record per call, and its `__main__`/Dockerfile use the shared JSON logging path.

**Changes:**
- `pod-inspector/jsonlog.py`: extend the existing `_EXTRA_FIELDS` tuple with `"tool"` and `"outcome"` (append after the current last field). Keep `JsonFormatter.__init__(self, service: str) -> None`, `JsonFormatter.format(self, record: logging.LogRecord) -> str`, `setup(service: str) -> None`, and `new_request_id() -> str` unchanged. The formatter must continue to add each `_EXTRA_FIELDS` entry with `getattr(record, field, None)`.
- `aws-assist-tools/server.py`:
  - Add `import logging`, `import time`, and `import uvicorn`. Add the shared-logger import with the same fallback pattern as the UI:
    ```python
    try:
        import jsonlog
    except ImportError:
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pod-inspector"))
        import jsonlog
    ```
  - Add `LOGGER = logging.getLogger("aws-assist-tools")`.
  - Add a private `FastMCP` subclass with exact methods:
    ```python
    class _LoggingFastMCP(FastMCP):
        def _request_id(self) -> str | None:
            try:
                context = self.get_context()
            except Exception:
                return None
            request_context = getattr(context, "request_context", None)
            request = getattr(request_context, "request", None)
            if request is None:
                return None
            return request.headers.get("x-request-id")

        async def call_tool(self, name: str, arguments: dict):
            started = time.perf_counter()
            request_id = self._request_id()
            try:
                result = await super().call_tool(name, arguments)
            except Exception:
                LOGGER.info(
                    "tool",
                    extra={
                        "tool": name,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                        "outcome": "error",
                        "request_id": request_id,
                    },
                )
                raise
            LOGGER.info(
                "tool",
                extra={
                    "tool": name,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "outcome": "ok",
                    "request_id": request_id,
                },
            )
            return result
    ```
    Do not add a return annotation; return exactly the awaited `super().call_tool(...)` result.
  - Replace the existing `server = FastMCP(...)` assignment with `server = _LoggingFastMCP(...)`, preserving the current constructor arguments exactly.
  - Replace the `__main__` block body with:
    ```python
    if __name__ == "__main__":
        jsonlog.setup("aws-assist-tools")
        uvicorn.run(
            server.streamable_http_app(),
            host="0.0.0.0",
            port=8080,
            log_config=None,
            access_log=False,
        )
    ```
    Remove the `server.run(...)` call. Do not add plain `print`/stderr access output.
- `aws-assist-tools/Dockerfile`: add `COPY pod-inspector/jsonlog.py /app/jsonlog.py` before or after the existing `COPY aws-assist-tools/server.py /app/server.py`. Do not change `.dockerignore`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_jsonlog_formatter_carries_tool_and_outcome`: load `pod-inspector/jsonlog.py` with `importlib.util.spec_from_file_location`, build `record = logging.LogRecord("svc", logging.INFO, __file__, 1, "hello", (), None)`, set `record.tool = "describe_node"` and `record.outcome = "ok"`, format with `jsonlog.JsonFormatter("svc")`, parse with `json.loads`, assert `payload["tool"] == "describe_node"` and `payload["outcome"] == "ok"`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_tools_server_call_tool_logs_ok_and_returns_super_result`: load `aws-assist-tools/server.py`; monkeypatch `server_module.FastMCP.call_tool` with `unittest.mock.AsyncMock(return_value={"content": []})`; set `caplog.set_level(logging.INFO, logger="aws-assist-tools")`; run `asyncio.run(server_module.server.call_tool("describe_node", {}))`; assert the result equals `{"content": []}` and exactly one `record.name == "aws-assist-tools"` / `record.getMessage() == "tool"` exists with `record.tool == "describe_node"`, `record.outcome == "ok"`, `isinstance(record.duration_ms, (int, float))`, and `record.request_id is None`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_tools_server_call_tool_logs_error_and_reraises`: monkeypatch `server_module.FastMCP.call_tool` with `AsyncMock(side_effect=RuntimeError("boom"))`; assert `pytest.raises(RuntimeError, match="boom")` around `asyncio.run(server_module.server.call_tool("describe_node", {}))`; assert exactly one `"tool"` record with `record.outcome == "error"`, `record.tool == "describe_node"`, numeric `duration_ms`, and `request_id is None`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_tools_server_call_tool_logs_request_id_from_context`: monkeypatch `server_module.server.get_context` to return `SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(headers={"x-request-id": "abc"})))`; monkeypatch `server_module.FastMCP.call_tool` with `AsyncMock(return_value={})`; assert the one `"tool"` record has `request_id == "abc"`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_tools_server_main_uses_json_logging_and_uvicorn`: read `aws-assist-tools/server.py` text and assert it contains `jsonlog.setup("aws-assist-tools")`, `uvicorn.run(`, `server.streamable_http_app()`, `host="0.0.0.0"`, `port=8080`, `log_config=None`, and `access_log=False`; assert `server.run(` is absent.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_tools_server_dockerfile_copies_shared_jsonlog`: read `aws-assist-tools/Dockerfile` and assert `COPY pod-inspector/jsonlog.py /app/jsonlog.py` is present.
- [ ] Existing observable check: `tests/test_aws_assist_companion_4_deploy.py::test_dockerfile_contract` still passes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_2.py tests/test_aws_assist_companion_4_deploy.py::test_dockerfile_contract -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request-id propagation through the tools client

<!-- phase: 2 -->
<!-- targets: aws-assist-ui/mcptools.py, aws-assist-ui/app.py, tests/test_aws_assist_workspace_2.py -->
<!-- frozen: aws-assist-tools/**, pod-inspector/**, aws-assist-ui/tutor.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_errors.py, tests/test_pod_inspector_app.py, tests/test_aws_assist_companion_4_deploy.py -->

**Goal:** A reviewer can see that `mcptools.call_tool` sends `X-Request-Id` only when given, and that the tutor toolbox call site passes `self.request_id`.

**Changes:**
- `aws-assist-ui/mcptools.py`:
  - Change the exact signatures to:
    ```python
    async def _call_tool(url: str, name: str, args: dict, request_id: str | None = None) -> dict:
        ...
    def call_tool(url: str, name: str, args: dict, timeout: int = 60, request_id: str | None = None) -> dict:
        ...
    ```
  - In `_call_tool`, keep the existing context-manager body but choose the client like this:
    ```python
    if request_id is not None:
        client = streamablehttp_client(url, headers={"X-Request-Id": request_id})
    else:
        client = streamablehttp_client(url)
    async with client as (read_stream, write_stream, _):
        ...
    ```
    Do not send an `X-Request-Id` header when `request_id is None`.
  - In `call_tool`, keep the existing timeout handling and pass `request_id=request_id` into `_call_tool(...)`. Do not move `request_id` before `timeout`; existing positional `timeout` callers must keep working.
- `aws-assist-ui/app.py`: locate the toolbox callable passed to `tutor.ask(...)` and append `request_id=self.request_id` to its `mcptools.call_tool(...)` call as a keyword argument. Do not change `tutor.ask` itself, do not add a public signature, and do not change other `mcptools.call_tool` call sites.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_mcptools_call_tool_forwards_request_id`: load `aws-assist-ui/mcptools.py`; monkeypatch `module._call_tool` with an async fake recording `(url, name, args, request_id)` and returning `{}`; call `module.call_tool("http://mcp", "describe_node", {"x": 1}, timeout=5, request_id="abc")`; assert the fake saw `request_id == "abc"` and the same `url`, `name`, and `args`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_mcptools_call_tool_sends_request_id_header`: monkeypatch `module.streamablehttp_client` with a fake that records `args`/`kwargs` and returns an async context manager whose `__aenter__` raises a local `_Stop()`; call `asyncio.run(module._call_tool("http://mcp", "describe_node", {}, request_id="abc"))` inside `pytest.raises(_Stop)`; assert the recorded kwargs are `{"headers": {"X-Request-Id": "abc"}}` and the positional args are `("http://mcp",)`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_mcptools_call_tool_omits_request_id_header_when_none`: use the same fake; call `asyncio.run(module._call_tool("http://mcp", "describe_node", {}, request_id=None))` inside `pytest.raises(_Stop)`; assert the recorded kwargs are `{}` and the positional args are `("http://mcp",)`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_tutor_toolbox_passes_current_request_id_source_check`: read `aws-assist-ui/app.py` text and assert `re.search(r"mcptools\.call_tool\([^)]*request_id=self\.request_id", source, re.S)` is not `None`; also assert `tutor.ask` appears in the source. This proves the existing toolbox call site now passes the handler’s per-request id.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_2.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Pod-inspector JSON request records and response header

<!-- phase: 3 -->
<!-- targets: pod-inspector/app.py, tests/test_pod_inspector_app.py, tests/test_aws_assist_workspace_2.py -->
<!-- frozen: pod-inspector/jsonlog.py, aws-assist-tools/**, aws-assist-ui/**, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_companion_4_deploy.py -->

**Goal:** A reviewer can see that pod-inspector startup uses `jsonlog.setup("pod-inspector")`, every response logs one query-free JSON `"request"` record, and the same valid/new request id is returned in `X-Request-Id`.

**Changes:**
- `pod-inspector/app.py`:
  - Add `import logging`, `import time`, `from urllib.parse import urlsplit` (if not already imported), and `import jsonlog`. Add `LOGGER = logging.getLogger("pod-inspector")`.
  - In the existing `Handler` class, add `handle_one_request`:
    ```python
    def handle_one_request(self) -> None:
        self._t0 = time.perf_counter()
        self._request_id = None
        self._status = 0
        super().handle_one_request()
    ```
  - Add `send_response`:
    ```python
    def send_response(self, code: int, message: str | None = None) -> None:
        self._status = code
        super().send_response(code, message)
        request_id = getattr(self, "_request_id", None)
        if request_id is not None:
            self.send_header("X-Request-Id", request_id)
    ```
  - Replace `log_message` with the exact signature and body:
    ```python
    def log_message(self, format: str, *args) -> None:
        path = urlsplit(self.path).path
        request_id = getattr(self, "_request_id", None)
        if request_id is None:
            incoming = self.headers.get("X-Request-Id") if getattr(self, "headers", None) else None
            if incoming and jsonlog.REQUEST_ID_RE.fullmatch(incoming):
                request_id = incoming
            else:
                request_id = jsonlog.new_request_id()
            self._request_id = request_id
        duration_ms = round(
            (time.perf_counter() - getattr(self, "_t0", time.perf_counter())) * 1000,
            3,
        )
        LOGGER.info(
            "request",
            extra={
                "request_id": request_id,
                "method": self.command,
                "path": path,
                "status": getattr(self, "_status", 0),
                "duration_ms": duration_ms,
            },
        )
    ```
    Do not log `self.path` with its query string, and do not log any other header value.
  - In `main() -> None`, add `jsonlog.setup("pod-inspector")` as the first statement. Replace the existing startup `print(<startup text>)` with `LOGGER.info(<same startup text>)`; keep the existing startup text unchanged. Leave the nested `run_cost_audit()` and serving logic otherwise unchanged.
- `tests/test_pod_inspector_app.py`: update only `test_access_log_omits_query_and_shows_method_path_status`. Keep its existing server setup and request path. Replace any stderr/plain-line assertion with `caplog`: set `caplog.set_level(logging.INFO, logger="pod-inspector")`, find records with `record.name == "pod-inspector"` and `record.getMessage() == "request"`, assert exactly one, then assert `record.method == "GET"`, `record.path == "/api/logs"` (no query string), `record.status == 200`, `isinstance(record.duration_ms, (int, float))`, and `record.request_id` is a string matching `jsonlog.REQUEST_ID_RE`.

**Definition of done:**
- [ ] `tests/test_pod_inspector_app.py`, `test_access_log_omits_query_and_shows_method_path_status`: updated as above; it proves the existing GET path/status/no-query assertions against the JSON `"request"` record through `caplog`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_pod_inspector_request_record_omits_query_and_returns_request_id`: load `pod-inspector/app.py` after inserting `ROOT / "pod-inspector"` into `sys.path`; create `settings = app.load_settings({})`; define `class FakeClient: def get_text(self, path: str) -> str: return "log line\n"`; start `ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(FakeClient(), settings, "<html></html>"))` in a daemon thread; set `caplog.set_level(logging.INFO, logger="pod-inspector")`; send `GET /api/logs?namespace=ns&pod=p` with header `X-Request-Id: abc` using `http.client.HTTPConnection`; assert HTTP `200`, response header `X-Request-Id == "abc"`, and exactly one `"request"` record with `method == "GET"`, `path == "/api/logs"`, `status == 200`, numeric `duration_ms`, and `request_id == "abc"`. Tear down in `finally` with `httpd.shutdown()`, `httpd.server_close()`, and `thread.join(timeout=2)`.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_pod_inspector_request_record_generates_request_id_when_missing_or_invalid`: reuse the same server/teardown pattern and `caplog`; for both a request to `/healthz` with no `X-Request-Id` and a request with `X-Request-Id: bad`, assert the response `X-Request-Id` matches `jsonlog.REQUEST_ID_RE.fullmatch(...)`, and the one `"request"` record’s `request_id` equals that response header.
- [ ] `tests/test_aws_assist_workspace_2.py`, `test_pod_inspector_main_sets_up_json_logging_and_logs_startup`: monkeypatch `app.jsonlog.setup` to record the service name; monkeypatch every server class attribute present in the module (`ThreadingHTTPServer` and/or `HTTPServer`) to a tiny class whose `__init__(self, address, handler)` stores nothing, whose `serve_forever` raises a local `_Stop()`, and whose `server_close` is a no-op; set `caplog.set_level(logging.INFO, logger="pod-inspector")`; call `app.main()` inside `pytest.raises(_Stop)`; assert the recorded service list is `["pod-inspector"]` and at least one `"pod-inspector"` INFO record was emitted for the unchanged startup text.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_2.py tests/test_pod_inspector_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- FastMCP context API shape may differ from the assumed `get_context().request_context.request.headers`: Phase 1’s `_request_id` helper catches missing context and Phase 1 tests monkeypatch `get_context`, so the tool-record tests catch a broken extraction path.
- A missed `server.run(...)` or wrong uvicorn keyword would keep plain logs: Phase 1’s source-check test fails on any missing `log_config=None`/`access_log=False` or remaining `server.run(`.
- The Dockerfile line may be placed differently than the existing contract expects: Phase 1 runs the existing `test_dockerfile_contract` plus a new exact `COPY` assertion.
- The tutor toolbox source can be reformatted by an automated edit: Phase 2’s multiline regex is intentionally broad over the `mcptools.call_tool(...)` argument list, but it will still fail if `request_id=self.request_id` is missing.
- Pod-inspector access logging can duplicate or omit the header if `send_response`/`log_message` ordering is wrong: Phase 3’s live HTTP tests assert both the JSON record and the response header for valid, missing, and invalid incoming ids.
- The existing pod-inspector access-log test is the only existing test the spec allows changing: Phase 3 targets it explicitly and freezes the other existing tests.

## Open questions
- The approved design does not name the private `FastMCP` subclass; assumption: it is `_LoggingFastMCP` inside `aws-assist-tools/server.py` and its `call_tool` returns exactly the awaited `super().call_tool` result with no return annotation.
- The approved design does not name `FastMCP.call_tool`’s exact return type; assumption: the subclass preserves it by returning the awaited base result unchanged.
- The approved design abbreviates `mcptools.call_tool` without `timeout`; assumption: `request_id` is appended after `timeout: int = 60` so existing positional `timeout` callers keep working.
- The approved design does not give a new public `tutor.ask` signature; assumption: only the existing toolbox call site in `aws-assist-ui/app.py` changes and `tutor.ask` itself is untouched.
- The approved design does not give the pod-inspector startup text or timing hook; assumption: keep the existing startup text and start `duration_ms` in `Handler.handle_one_request`.
- The pod-inspector module’s server class name is not shown in the facts; assumption: the test patches whichever of `ThreadingHTTPServer`/`HTTPServer` the module exposes, without changing production serving code.
- The spec’s open question says the tool record carries `request_id: null` outside a request while the intent says “absent”; assumption: follow the spec open question and emit `request_id=None`, serialized as `null`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/055-aws-assist-workspace-piece-2-json/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/055-aws-assist-workspace-piece-2-json`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

