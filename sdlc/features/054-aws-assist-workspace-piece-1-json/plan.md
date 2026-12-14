<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#piece-1@4d23392 -->
## Approach
Add a shared stdlib-only `pod-inspector/jsonlog.py`, wire the AWS assist UI server to validate/generate request ids, return them, emit one JSON access line per request, log errors with tracebacks, and include `request_id` in JSON error bodies; then update the page’s pure `errorText`/`api` logic and README. The phases keep existing `access_log` list behaviour and update only the existing assertions that pin error bodies exactly.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `pod-inspector/jsonlog.py` provides `setup(service)`, `new_request_id()`, and `REQUEST_ID_RE`, sends root INFO logging to stdout through `JsonFormatter` with the specified fields, and is copied into the AWS assist UI image without a new dependency, setting, secret, or log file. | 1–4, 20–21 | 1 |
| Every AWS assist UI request takes a valid incoming `X-Request-Id` or a new one, returns `X-Request-Id` on every response, emits one access JSON line with the required request fields at INFO/WARNING/ERROR, logs errors with `error` and `traceback` instead of `print_exc`, includes `request_id` in JSON error bodies, keeps `access_log` lists receiving `"<METHOD> <path> <status>"`, and logs no secrets or query strings. | 5–19 | 3 |
| The page’s `api()` copies a body’s `request_id` onto the thrown error, `errorText(error)` returns the message plus `(request <id>)` when present, and the error displays use `errorText`. | 22–26 | 4 |
| README `## Logs` documents the JSON line format and `kubectl logs -n aws-assist deploy/aws-assist-ui \| grep <request id>`. | 27 | 4 |
| `tests/test_aws_assist_workspace_1.py` covers this piece, and `python -m pytest -q` is run and its result logged. | 28 | 4 |
| The existing tests still pass. | 28 | 4 |

## Phase 1: Shared JSON logging module and image copy
<!-- phase: 1 -->
<!-- targets: pod-inspector/jsonlog.py, tests/test_aws_assist_workspace_1.py, aws-assist-ui/Dockerfile, .dockerignore -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py -->

**Goal:** `pod-inspector/jsonlog.py` emits one JSON object per root log record with the required fields, and the AWS assist UI image build inputs copy it without adding a dependency.

**Changes:**
- `pod-inspector/jsonlog.py` (new):
  - Imports: `from __future__ import annotations`, `json`, `logging`, `re`, `sys`, `uuid`, and `from datetime import datetime, timezone`.
  - `REQUEST_ID_RE: re.Pattern[str] = re.compile(r"^[A-Za-z0-9-]{8,64}$")`.
  - `def new_request_id() -> str: return uuid.uuid4().hex`.
  - `class JsonFormatter(logging.Formatter):`
    - `def __init__(self, service: str) -> None`: call `super().__init__()` and store `self.service = service`.
    - `def format(self, record: logging.LogRecord) -> str`: build `payload = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"), "level": record.levelname, "service": self.service, "logger": record.name, "msg": record.getMessage()}`. For each key in `("request_id", "method", "path", "status", "duration_ms", "error", "traceback")`, if `hasattr(record, key)`, set `payload[key] = getattr(record, key)`. Return `json.dumps(payload, ensure_ascii=False, separators=(",", ":"))`.
  - `def setup(service: str) -> None`: `root = logging.getLogger()`, `handler = logging.StreamHandler(sys.stdout)`, `handler.setFormatter(JsonFormatter(service))`, replace root handlers with exactly `[handler]`, and set `root.setLevel(logging.INFO)`.
- `aws-assist-ui/Dockerfile`: add the exact line `COPY pod-inspector/jsonlog.py /app/jsonlog.py`.
- `.dockerignore`: append at the end, in this order: `!pod-inspector/` and `!pod-inspector/jsonlog.py`.
- `tests/test_aws_assist_workspace_1.py` (new): module-level `ROOT = Path(__file__).resolve().parent.parent`, insert `str(ROOT / "pod-inspector")` on `sys.path`, and `import jsonlog`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_setup_writes_one_json_line_with_required_fields`: call `jsonlog.setup("aws-assist-ui")`, then `logging.getLogger("demo").info("hello")`; parse exactly one stdout JSON object and assert `ts` matches `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$`, `level == "INFO"`, `service == "aws-assist-ui"`, `logger == "demo"`, `msg == "hello"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_json_formatter_includes_extra_fields`: log with `extra={"request_id": "abc12345", "method": "GET", "path": "/x", "status": 200, "duration_ms": 12, "error": "RuntimeError", "traceback": "tb"}` and assert every value appears in the JSON line.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_warning_and_error_levels_and_no_log_file`: after `setup`, emit `WARNING` and `ERROR`; assert levels `"WARNING"` and `"ERROR"`, and assert every root handler is `logging.StreamHandler` with `stream is sys.stdout` and no `logging.FileHandler`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_new_request_id_is_32_lowercase_hex_matching_regex`: call `new_request_id()` 100 times; assert each value matches `[0-9a-f]{32}` and `jsonlog.REQUEST_ID_RE.fullmatch(value)`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_aws_assist_ui_image_copies_jsonlog_without_new_dependency`: read `aws-assist-ui/Dockerfile`, `.dockerignore`, and `pod-inspector/jsonlog.py`; assert the exact Dockerfile `COPY` line and both `.dockerignore` lines exist, and use `ast.parse` to assert all top-level imports are within `{"__future__", "json", "logging", "re", "sys", "uuid", "datetime"}`.
- [ ] `python -m pytest tests/test_aws_assist_workspace_1.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request ids and access JSON lines in the AWS assist UI
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_workspace_1.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py -->

**Goal:** Every AWS assist UI response carries a valid `X-Request-Id`, and every completed request appends the existing `access_log` line and emits one structured access JSON line with the request fields.

**Changes:**
- `aws-assist-ui/app.py`:
  - Add imports: `logging`, `time`, `from urllib.parse import urlsplit`, and the shared module with this exact fallback:
    ```python
    try:
        import jsonlog
    except ModuleNotFoundError:
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pod-inspector"))
        import jsonlog
    ```
  - Add module-level `logger = logging.getLogger("aws-assist-ui")`.
  - In `make_handler(...)`’s `Handler._dispatch(self, method: str) -> None`, before the existing `_handle` call, set:
    ```python
    incoming = self.headers.get("X-Request-Id")
    self.request_id = incoming if incoming and jsonlog.REQUEST_ID_RE.fullmatch(incoming) else jsonlog.new_request_id()
    self._started = time.monotonic()
    self._log_path = urlsplit(self.path).path
    ```
  - In `Handler._send(self, status: int, payload, content_type=..., extra_headers=None) -> None`, before `end_headers()`, call `self.send_header("X-Request-Id", self.request_id)`. If `self.request_id` is absent, set it to `jsonlog.new_request_id()` first.
  - Change the existing `_access_log` call inside `_send` to use `getattr(self, "_log_path", urlsplit(self.path).path)`.
  - `def _access_log(self, path: str, status: int) -> None`: keep the existing stderr fallback, but when `isinstance(getattr(self.server, "access_log", None), list)`, append exactly `f"{self.command} {path} {status}"`. Then compute `level = logging.INFO if status < 400 else logging.WARNING if status < 500 else logging.ERROR`, `duration_ms = max(0, int((time.monotonic() - getattr(self, "_started", time.monotonic())) * 1000))`, and call `logger.log(level, "request", extra={"request_id": self.request_id, "method": self.command, "path": path, "status": status, "duration_ms": duration_ms})`.
  - Leave `Handler.log_message(self, format: str, *args) -> None` as a no-op.
- `tests/test_aws_assist_workspace_1.py`: add a `_json_lines(stdout: str) -> list[dict]` helper, a `_request(base_url, path, method="GET", headers=None, body=None)` helper using `urllib.request` and catching `urllib.error.HTTPError`, and a `ui_server` fixture that loads `aws-assist-ui/app.py` with `importlib.util.spec_from_file_location`, calls `app.load_settings({})`, calls `app.make_handler(settings, "<html>PAGE-BODY</html>")`, wraps it in `http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)`, sets `httpd.access_log = []`, starts a daemon thread, and tears down with `httpd.shutdown()`, `httpd.server_close()`, and `thread.join(timeout=5)`. Use a `json_stdout` fixture that saves and restores root logger handlers and level around `jsonlog.setup("aws-assist-ui")`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_request_id_generated_when_missing`: `GET /` without `X-Request-Id`; assert response header matches `jsonlog.REQUEST_ID_RE`, `httpd.access_log[-1] == "GET / 200"`, and the parsed JSON line has `msg == "request"`, `request_id` equal to the response header, `method == "GET"`, `path == "/"`, `status == 200`, and integer `duration_ms >= 0`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_request_id_uses_valid_incoming`: send `X-Request-Id: abc12345`; assert the response header equals `abc12345` and the access JSON line uses it.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_request_id_replaces_invalid_incoming`: send `X-Request-Id: bad!`; assert the response header matches `jsonlog.REQUEST_ID_RE` and differs from `bad!`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_every_response_has_request_id_header`: call `_send` directly on an `object.__new__(Handler)` with captured `wfile`, `send_response`, `send_header`, and `end_headers`, for statuses `200`, `401`, `404`, `405`, `500`, and `503`; assert `("X-Request-Id", request_id)` is sent every time.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_access_log_levels_and_list`: call `_access_log("/x", status)` directly for `200`, `404`, and `500`; assert `httpd.access_log` receives `"GET /x 200"`, `"GET /x 404"`, `"GET /x 500"` and the JSON lines have levels `INFO`, `WARNING`, `ERROR` respectively.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_access_log_omits_query_and_secrets`: request `/?token=topsecret` with headers `Authorization: Bearer topsecret`, `Cookie: session=topsecret`, and `X-Secret: topsecret`; assert `httpd.access_log[-1] == "GET / 200"`, the access JSON line has `path == "/"`, and no captured JSON line contains `topsecret`.
- [ ] `python -m pytest tests/test_aws_assist_workspace_1.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Error logging, error bodies, and startup line
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_ui_app.py -->
<!-- frozen: tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py -->

**Goal:** AWS assist UI errors produce JSON `ERROR` log lines with `error`/`traceback`, every JSON error body carries the response `request_id`, and `main()` logs the startup line as JSON.

**Changes:**
- `aws-assist-ui/app.py`:
  - In `Handler._send`, after the existing response setup and before serializing a dict payload, add:
    ```python
    if status >= 400 and isinstance(payload, dict) and "error" in payload:
        payload = {**payload, "request_id": self.request_id}
    ```
    This adds `request_id` to 404, 405, 401, 502, 503, and 500 JSON error bodies while preserving their existing `error` values.
  - In every existing `except ... as exc:` branch in `Handler._dispatch` that currently calls `traceback.print_exc()`, replace that call with:
    ```python
    logger.error("request failed", extra={"request_id": self.request_id, "error": type(exc).__name__, "traceback": traceback.format_exc()})
    ```
    Keep the existing status and `{"error": ...}` payload construction; `_send` adds `request_id`.
  - In `main()`, call `jsonlog.setup("aws-assist-ui")` before server startup. Replace the existing `print(...)` startup line with `logger.info("aws-assist-ui listening on port %s", port)` using the existing port value, so the JSON `msg` is exactly `aws-assist-ui listening on port <n>`.
- `tests/test_aws_assist_ui_app.py`: update only exact JSON-error-body assertions in `test_unknown_path_returns_404_json`, `test_api_graph_returns_503_when_collect_none`, `test_api_graph_collect_failure_is_502`, and `test_token_never_appears_in_bodies_or_logs`. Parse the body, assert the existing `error` value is unchanged, and assert `body["request_id"] == response.headers["X-Request-Id"]`; do not compare against a dict lacking `request_id`. Leave `test_access_log_omits_query_and_shows_method_path_status` and all other tests in this file unchanged.
- `tests/test_aws_assist_workspace_1.py`: add tests for error bodies, error logs, startup logging, and secret non-leakage.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_bodies_include_request_id`: for 404 via `GET /missing`, 405 via `POST /`, 503 via `GET /api/graph` with `collect=None`, and 500 by monkeypatching `httpd.RequestHandlerClass._handle` to raise `RuntimeError("boom")`, parse each body and assert `body["request_id"] == response.headers["X-Request-Id"]`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_503_body_exact_shape`: `GET /api/graph` with `collect=None`; assert body keys are exactly `{"error", "request_id"}`, `body["error"].startswith("history store error: ")`, and `body["request_id"] == response.headers["X-Request-Id"]`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_500_body_exact_shape`: monkeypatch `Handler._handle` to raise `RuntimeError("boom")`; assert body is exactly `{"error": "internal error: RuntimeError", "request_id": response.headers["X-Request-Id"]}`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_log_has_error_and_traceback_without_print_exc`: monkeypatch `app.traceback.print_exc` to record calls, monkeypatch `Handler._handle` to raise `RuntimeError("boom")`, request `/`; parse JSON lines and assert an `ERROR` line has `error == "RuntimeError"` and `"RuntimeError: boom"` in `traceback`, and assert the `print_exc` replacement was not called.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_startup_logs_json_info`: monkeypatch `app.load_settings` to return `types.SimpleNamespace(port=8123)`, monkeypatch `app.make_handler` to return a dummy object, monkeypatch `app.ThreadingHTTPServer` and `app.HTTPServer` (with `raising=False`) to a fake server whose `serve_forever` and `server_close` return immediately, call `app.main()`, and assert stdout contains one JSON `INFO` line with `service == "aws-assist-ui"` and `msg == "aws-assist-ui listening on port 8123"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_logs_do_not_leak_query_headers_or_body`: force a 500 with query `?token=topsecret`, headers `Authorization: Bearer topsecret`, `Cookie: session=topsecret`, and `X-Secret: topsecret`; assert no captured JSON line contains `topsecret`.
- [ ] `python -m pytest tests/test_aws_assist_workspace_1.py -v` passes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Page request-id errors, README Logs, and whole-suite proof
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/index.html, README.md, tests/test_aws_assist_workspace_1.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py, aws-assist-ui/app.py, pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore -->

**Goal:** The page shows `(request <id>)` for API failures, the README documents the JSON log line and exact `kubectl logs` lookup, and the whole suite passes.

**Changes:**
- `aws-assist-ui/index.html`:
  - Add the pure function near the top of the page script:
    ```javascript
    function errorText(error) {
      const message = error && error.message ? error.message : String(error);
      const requestId = error && error.request_id;
      return requestId ? `${message} (request ${requestId})` : message;
    }
    ```
  - In `api(path, options)`, when constructing and throwing the HTTP error, preserve the existing message/fallback and `.status`, and add `if (body && body.request_id) error.request_id = body.request_id;` before throwing. Keep `.status = response.status`.
  - In every user-visible API error display in `.catch` handlers for `api(...)`, replace direct `.message` rendering with `errorText(err)` / `errorText(error)`; leave non-API error text unchanged.
- `README.md`: add a `## Logs` section documenting one JSON object per line with `ts`, `level`, `service`, `logger`, `msg`, `request_id` for requests, `method`, `path`, `status`, `duration_ms`, and `error`/`traceback` for errors, including the exact command `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
- `tests/test_aws_assist_workspace_1.py`: add page and README tests. Copy the existing `_node` helper from `tests/test_aws_assist_ui_app.py` into this module and use it to evaluate the page’s pure functions.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_text_appends_request_id`: evaluate `const e = new Error("boom"); e.request_id = "abc12345"; console.log(JSON.stringify(errorText(e)));` and assert `"boom (request abc12345)"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_text_omits_missing_or_empty_request_id`: evaluate the same with no `request_id` and with `e.request_id = ""`; assert both return `"boom"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_api_copies_request_id_and_status`: mock `globalThis.fetch` to return `{ ok: false, status: 502, headers: { get: () => "application/json" }, json: async () => ({ error: "boom", request_id: "abc12345" }) }`, catch the thrown error, and assert `{ message, status, request_id }` equals `{ "boom", 502, "abc12345" }`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_api_without_request_id_keeps_error_text_plain`: mock a JSON error body `{"error": "boom"}` with status `502`; assert the thrown error has message `"boom"`, status `502`, no `request_id`, and `errorText(error) == "boom"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_index_html_api_errors_use_error_text`: read `aws-assist-ui/index.html` and assert `errorText(` appears at least twice and a `textContent = errorText(` assignment exists for an API error display.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_readme_logs_section_documents_json_and_lookup`: read `README.md`; assert it contains `## Logs`, `request_id`, `duration_ms`, `traceback`, and the exact command `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
- [ ] `python -m pytest tests/test_aws_assist_workspace_1.py -v` passes.
- [ ] `python -m pytest -q` passes, proving the new module and existing tests together; record the result in the phase build log.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The repository path `pod-inspector` is not importable as a package. Phase 2’s exact `try/except ModuleNotFoundError` fallback in `app.py` and phase 1’s test path insertion are the main guards; phase 2 tests would fail if the import path is wrong.
- Adding `request_id` to JSON error bodies can break existing exact-body assertions. Phase 3 explicitly updates only the named assertions in `tests/test_aws_assist_ui_app.py`, and the phase 4 `python -m pytest -q` run catches any missed exact-body test.
- Root logging setup is global. Phase 1 and phase 2/3 tests restore root handlers and level in fixtures; the full suite in phase 4 catches leaks.
- `.dockerignore` allowlist ordering is easy to get wrong. Phase 1 checks the exact `!pod-inspector/` and `!pod-inspector/jsonlog.py` lines.
- The exact history-store exception class is not quoted in the facts. Phase 3 edits the existing 503 branch in `_dispatch` rather than introducing a new class, and tests assert the `history store error: ` prefix plus `request_id`.
- Page DOM wiring can drift from pure-function tests. Phase 4 includes a source assertion that API error displays call `errorText(...)`; the builder still checks the page in Chromium per the approved design.

## Open questions
None. The plan follows the approved spec assumptions: README is repository root `README.md`, page errors carry `request_id`, `REQUEST_ID_RE` is a compiled regex, `JsonFormatter(service)` is used only by `setup`, `error` is the exception class name, `duration_ms` is integer milliseconds, and the startup `print` is replaced by the JSON `INFO` line.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/054-aws-assist-workspace-piece-1-json`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

