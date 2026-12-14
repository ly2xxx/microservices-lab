<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-2@3411192 -->
## Summary
The AWS assist tools server and pod inspector will emit the shared JSON log records, with `tool`/`outcome` added to the shared logger and request ids propagated from the UI into the tools server. The pod inspector will log query-free JSON request records, return the request id to the caller, and the tools-server image will ship the shared `jsonlog.py`.

## Behaviour
1. Given a `logging.LogRecord` carrying extra fields `tool="describe_node"` and `outcome="ok"`, when formatted by `jsonlog.JsonFormatter("svc")`, then the JSON line contains `"tool": "describe_node"` and `"outcome": "ok"`.
2. Given the tools-server `FastMCP` subclass assigned to `server` and a fake successful `super().call_tool`, when `await server.call_tool("describe_node", {})` returns, then exactly one INFO record with `msg="tool"`, `tool="describe_node"`, numeric `duration_ms`, and `outcome="ok"` is emitted.
3. Given the tools-server `FastMCP` subclass and a fake `super().call_tool` that raises `RuntimeError`, when `await server.call_tool("describe_node", {})` is called, then exactly one INFO record with `msg="tool"`, `tool="describe_node"`, numeric `duration_ms`, and `outcome="error"` is emitted and the same `RuntimeError` is re-raised.
4. Given a tools-server tool call inside a request whose headers contain `x-request-id: abc`, when the `"tool"` record is emitted, then its `request_id` is `"abc"`.
5. Given a tools-server tool call with no request context or no `x-request-id` header, when the `"tool"` record is emitted, then its `request_id` is `None`.
6. Given `aws-assist-tools/server.py`, when its `__main__` block is inspected, then it calls `jsonlog.setup("aws-assist-tools")` and calls `uvicorn.run(server.streamable_http_app(), host="0.0.0.0", port=8080, log_config=None, access_log=False)`, and it does not call `server.run(...)`.
7. Given `aws-assist-tools/Dockerfile`, when inspected, then it copies `pod-inspector/jsonlog.py` to `/app/jsonlog.py`.
8. Given the existing `tests/test_aws_assist_companion_4_deploy.py::test_dockerfile_contract`, when run, then it passes.
9. Given `mcptools.call_tool` is called with `request_id="abc"` and a fake `streamablehttp_client`, when the MCP call is opened, then the fake receives `headers={"X-Request-Id": "abc"}`.
10. Given `mcptools.call_tool` is called with `request_id=None` and a fake `streamablehttp_client`, when the MCP call is opened, then no `X-Request-Id` header is sent.
11. Given `aws-assist-ui/app.py` handles a tutor request with `self.request_id="abc"`, when the toolbox supplied to `tutor.ask` calls `mcptools.call_tool`, then that call receives `request_id="abc"`.
12. Given `pod-inspector/app.py` `main` is executed with serving stubbed, when startup runs, then `jsonlog.setup("pod-inspector")` is called and the existing startup line is emitted as a shared-logger record.
13. Given a pod-inspector request with method `GET`, path `/api/logs?namespace=ns&pod=p`, status `200`, and valid incoming `X-Request-Id: abc`, when the request is handled, then exactly one JSON `msg="request"` record has `method="GET"`, `path="/api/logs"`, `status=200`, numeric `duration_ms`, and `request_id="abc"`.
14. Given a pod-inspector request with a valid incoming `X-Request-Id: abc`, when the response is sent, then the response header `X-Request-Id` is `abc`.
15. Given a pod-inspector request with no `X-Request-Id` or an invalid `X-Request-Id`, when the response is sent, then the response header `X-Request-Id` matches `jsonlog.REQUEST_ID_RE` and the `"request"` record uses that same id.
16. Given the updated `tests/test_pod_inspector_app.py::test_access_log_omits_query_and_shows_method_path_status`, when run, then it reads the JSON `"request"` record through `caplog` and asserts the same path, status, and no-query conditions.
17. Given `tests/test_aws_assist_workspace_2.py`, when `python -m pytest -q tests/test_aws_assist_workspace_2.py` is run, then all tests pass and cover the tool record, the serving source check, the `mcptools` header, and the pod inspector JSON record/header.
18. Given the whole repository's Python tests, when `python -m pytest -q` is run, then the suite passes and the result is recorded in the piece's build log.

## Interfaces
**`pod-inspector/jsonlog.py`**
- `_EXTRA_FIELDS`: add `"tool"` and `"outcome"` to the existing tuple. No signature changes to `JsonFormatter.__init__(self, service: str) -> None`, `JsonFormatter.format(self, record: logging.LogRecord) -> str`, `setup(service: str) -> None`, or `new_request_id() -> str`.

**`aws-assist-tools/server.py`**
- `server`: replace the direct `FastMCP(...)` instance with an instance of a `FastMCP` subclass. The subclass defines `async def call_tool(self, name: str, arguments: dict) -> <return type of FastMCP.call_tool>`; it wraps `super().call_tool(name, arguments)`, logs one INFO `"tool"` record with `tool`, `duration_ms`, `outcome` (`"ok"`/`"error"`), and `request_id` from `self.get_context().request_context.request.headers.get("x-request-id")` (or `None` when no request context/header exists), and re-raises any exception.
- `__main__` block: call `jsonlog.setup("aws-assist-tools")` and run `uvicorn.run(server.streamable_http_app(), host="0.0.0.0", port=8080, log_config=None, access_log=False)`.
- Import `jsonlog` as `aws-assist-ui/app.py` does, with fallback to `../pod-inspector`.

**`aws-assist-ui/mcptools.py`**
- `async def _call_tool(url: str, name: str, args: dict, request_id: str | None = None) -> dict`
- `def call_tool(url: str, name: str, args: dict, timeout: int = 60, request_id: str | None = None) -> dict`
- When `request_id` is not `None`, `_call_tool` passes `headers={"X-Request-Id": request_id}` to `streamablehttp_client`; otherwise it calls `streamablehttp_client(url)` without that header.

**`aws-assist-ui/app.py`**
- No new public function signature. The toolbox callable passed to `tutor.ask` must call `mcptools.call_tool(..., request_id=self.request_id)` using the existing per-request `Handler.request_id`.

**`pod-inspector/app.py`**
- `Handler.log_message(self, format: str, *args) -> None`: emit the JSON `"request"` record with `method`, `path` without query string, `status`, numeric `duration_ms`, and `request_id`; the same request id is returned in the `X-Request-Id` response header.
- `def main() -> None`: call `jsonlog.setup("pod-inspector")` and emit the existing startup line through the shared logger.

## Out of scope
- No new dependency, log file, setting, or secret.
- No logging of query strings, header values other than the request id, tokens, passwords, cookies, or request bodies.
- No changes to tool semantics or existing tool endpoints.
- No changes to pod inspector routes or tools-server features beyond JSON log records and request-id propagation.
- No changes to AWS assist UI page layout or tab behaviour.
- No deployment or manifest changes beyond copying `pod-inspector/jsonlog.py` into the tools-server image.

## Open questions
- The approved design does not name the `FastMCP` subclass assigned to `server` or its `call_tool` return type; assumption: the subclass is private to `aws-assist-tools/server.py` and `call_tool` returns exactly what `FastMCP.call_tool` returns.
- The approved design abbreviates `mcptools.call_tool` as `(url, name, args, request_id=None)` while existing code has `timeout: int = 60`; assumption: `request_id` is appended after `timeout` so existing positional `timeout` callers keep working.
- The approved design does not give a public signature change for `tutor.ask`; assumption: only the toolbox call site in `aws-assist-ui/app.py` changes and `tutor.ask` itself needs no signature change.
- The approved design does not give the pod inspector startup message or the request-start attribute used for `duration_ms`; assumption: keep the existing startup text and add private per-request timing.
- The approved design says tool `request_id` is `None` outside a request while the intent says "absent"; assumption: the `"tool"` record carries `request_id: null` when no request context or header exists.
