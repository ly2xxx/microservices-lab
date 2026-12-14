<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#piece-1@462bd67 -->
## Approach
Add the shared stdlib-only JSON formatter and request-id helpers, copy that module into the AWS assist UI image, then wire the handler to parse or generate `X-Request-Id`, return it on every response, and emit one JSON access line while preserving existing error bodies and `access_log` list lines; finally read the header in the page, render it through `errorText`, and document the lookup in the root README.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `pod-inspector/jsonlog.py` provides `setup(service)`, `new_request_id()`, and `REQUEST_ID_RE`, sends root INFO logging to stdout through `JsonFormatter` with the specified fields, and is copied into the AWS assist UI image without a new dependency, setting, secret, or log file. | 1, 2, 15 | 1 |
| Every AWS assist UI request takes a valid incoming `X-Request-Id` or a new one, returns `X-Request-Id` on every response, and emits one access JSON line with `msg` `"request"`, `request_id`, `method`, `path`, `status`, and `duration_ms` at INFO/WARNING/ERROR; errors log `error` and `traceback` instead of `print_exc`, JSON bodies do not change (the request id travels only in the `X-Request-Id` header), test `access_log` lists still receive `"<METHOD> <path> <status>"`, and no query string, header value, token, password, cookie, or request body is logged (paths only). | 3, 4, 5, 6, 7, 8, 9, 10, 11 | 2 |
| The page's `api()` copies the response's `X-Request-Id` header onto the thrown error as `request_id`, `errorText(error)` returns the message plus `(request <id>)` when present, and the error displays use `errorText`; JSON bodies are not used to carry the id. | 12, 13, 14 | 3 |
| README `## Logs` documents the JSON line format and `kubectl logs -n aws-assist deploy/aws-assist-ui \| grep <request id>`. | 16 | 3 |
| `tests/test_aws_assist_workspace_1.py` covers this piece, and `python -m pytest -q` is run and its result logged. | 17, 18 | 3 |
| The existing tests still pass. | 18 | 1, 2, 3 |

## Phase 1: Shared JSON logging and image allow line
<!-- phase: 1 -->
<!-- targets: pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_ui_image.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/index.html, README.md, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_*.py -->

**Goal:** `pod-inspector/jsonlog.py` exists with the shared formatter/request-id API and the AWS assist UI image allows and copies it.

**Changes:**
- `pod-inspector/jsonlog.py`: create the module with stdlib imports only:
  ```python
  from __future__ import annotations

  import json
  import logging
  import re
  import sys
  import uuid
  from datetime import datetime, timezone

  REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
  _EXTRA_FIELDS = ("request_id", "method", "path", "status", "duration_ms", "error", "traceback")

  class JsonFormatter(logging.Formatter):
      def __init__(self, service: str) -> None:
          super().__init__()
          self.service = service

      def format(self, record: logging.LogRecord) -> str:
          entry: dict[str, object] = {
              "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
              "level": record.levelname,
              "service": self.service,
              "logger": record.name,
              "msg": record.getMessage(),
          }
          for name in _EXTRA_FIELDS:
              if hasattr(record, name):
                  entry[name] = getattr(record, name)
          return json.dumps(entry, separators=(",", ":"), ensure_ascii=False)

  def setup(service: str) -> None:
      root = logging.getLogger()
      root.setLevel(logging.INFO)
      for handler in list(root.handlers):
          root.removeHandler(handler)
          handler.close()
      handler = logging.StreamHandler(sys.stdout)
      handler.setFormatter(JsonFormatter(service))
      root.addHandler(handler)

  def new_request_id() -> str:
      return uuid.uuid4().hex
  ```
- `aws-assist-ui/Dockerfile`: add exactly `COPY pod-inspector/jsonlog.py /app/jsonlog.py` next to the existing `pod-inspector/aws.py` copy. Do not add requirements, settings, secrets, or log files.
- `.dockerignore`: append exactly one line, `!pod-inspector/jsonlog.py`. Do not add `!pod-inspector/` or any other allow line.
- `tests/test_aws_assist_ui_image.py`: update `test_dockerignore_allows_only_image_context` so its expected list includes `!pod-inspector/jsonlog.py` in the same position as `.dockerignore`. Change no other assertion.
- `tests/test_aws_assist_workspace_1.py`: add the phase tests below.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_jsonlog_setup_writes_one_json_object_per_record_to_stdout`: in a `try/finally`, save `logging.getLogger().handlers[:]` and `logging.getLogger().level`; call `jsonlog.setup("aws-assist-ui")`; emit `logging.getLogger("test").info("hello", extra={"request_id": "abc12345", "method": "GET", "path": "/x", "status": 200, "duration_ms": 1.5})`; flush handlers; read `capsys.readouterr().out.strip().splitlines()`; assert the last line parses to a dict with `level == "INFO"`, `service == "aws-assist-ui"`, `logger == "test"`, `msg == "hello"`, the supplied extra keys, and `ts` matching `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$`; assert no `logging.FileHandler` is installed. In `finally`, remove/close the new root handlers and restore the saved handlers and level.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_new_request_id_matches_request_id_re`: call `jsonlog.new_request_id()` 100 times; assert every value is `jsonlog.REQUEST_ID_RE.fullmatch(value)` and `len(set(values)) == 100`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_dockerfile_and_dockerignore_include_jsonlog`: assert `COPY pod-inspector/jsonlog.py /app/jsonlog.py` is in `aws-assist-ui/Dockerfile`; assert `.dockerignore` lines contain `!pod-inspector/jsonlog.py` and do not contain `!pod-inspector/`.
- [ ] `tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context` passes with the new expected line.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_image.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request ids and JSON access lines in the AWS assist UI server
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_workspace_1.py -->
<!-- frozen: pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore, aws-assist-ui/index.html, README.md, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_*.py -->

**Goal:** Every AWS assist UI response carries `X-Request-Id` and emits exactly one JSON access line, with error fields on 5xx and unchanged JSON bodies.

**Changes:**
- `aws-assist-ui/app.py`: add `import logging`, `import time`, `import traceback`, and load the shared module. Because the Docker image copies it to `/app/jsonlog.py` and tests run from the repository root, use:
  ```python
  try:
      import jsonlog
  except ModuleNotFoundError:
      import importlib.util
      from pathlib import Path

      _jsonlog_path = Path(__file__).resolve().parent.parent / "pod-inspector" / "jsonlog.py"
      _spec = importlib.util.spec_from_file_location("jsonlog", _jsonlog_path)
      if _spec is None or _spec.loader is None:
          raise
      jsonlog = importlib.util.module_from_spec(_spec)
      _spec.loader.exec_module(jsonlog)
  ```
- `aws-assist-ui/app.py`: add a module-level helper:
  ```python
  def _request_id_from_header(value: str | None) -> str | None:
      if value is None:
          return None
      if jsonlog.REQUEST_ID_RE.fullmatch(value) is None:
          return None
      return value
  ```
- `aws-assist-ui/app.py`, `Handler._dispatch(method)`: unchanged signature. Insert these three assignments at the top of `_dispatch` before the existing `try:`:
  ```python
  self._t0 = time.monotonic()
  self._request_id = _request_id_from_header(self.headers.get("X-Request-Id")) or jsonlog.new_request_id()
  self._log_error: tuple[str, str] | None = None
  self._access_logged = False
  ```
  In every existing `except` block that currently calls `traceback.print_exc()`, replace that call with:
  ```python
  self._log_error = (exc.__class__.__name__, traceback.format_exc())
  ```
  Keep the existing `_send(...)` call and payload exactly as it is, so the existing 503/500 JSON bodies do not change.
- `aws-assist-ui/app.py`, `Handler._send(...)`: unchanged signature. Immediately before `self.end_headers()`, after any existing `extra_headers` loop, add:
  ```python
  if not hasattr(self, "_request_id"):
      self._request_id = jsonlog.new_request_id()
  self.send_header("X-Request-Id", self._request_id)
  ```
  Do not change body/content-type/security-header logic.
- `aws-assist-ui/app.py`, `Handler._access_log(path, status)`: keep the existing list/stderr behaviour and extend it:
  ```python
  if getattr(self, "_access_logged", False):
      return
  self._access_logged = True
  clean_path = path.split("?", 1)[0]
  line = f"{self.command} {clean_path} {status}"
  if isinstance(getattr(self.server, "access_log", None), list):
      self.server.access_log.append(line)
  else:
      print(line, file=sys.stderr)
  duration_ms = round((time.monotonic() - getattr(self, "_t0", time.monotonic())) * 1000, 3)
  request_id = getattr(self, "_request_id", None) or jsonlog.new_request_id()
  extra = {
      "request_id": request_id,
      "method": self.command,
      "path": clean_path,
      "status": status,
      "duration_ms": duration_ms,
  }
  if getattr(self, "_log_error", None):
      extra["error"], extra["traceback"] = self._log_error
  level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
  logging.getLogger("aws-assist-ui").log(level, "request", extra=extra)
  ```
- `aws-assist-ui/app.py`, `main() -> None`: call `jsonlog.setup("aws-assist-ui")` before starting the server, and replace the existing startup `print` with:
  ```python
  logging.getLogger("aws-assist-ui").info("aws-assist-ui listening on port %s", port)
  ```
- `tests/test_aws_assist_workspace_1.py`: add a `server` fixture and a `log_stream` fixture:
  - `server`: `handler_cls = make_handler(load_settings({}), "<html>PAGE</html>")`; `httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)`; `httpd.access_log = []`; start `threading.Thread(target=httpd.serve_forever, daemon=True)`; yield `httpd`; in `finally`, call `httpd.shutdown()`, `httpd.server_close()`, and `thread.join(timeout=5)`.
  - `log_stream`: install one root `logging.StreamHandler(io.StringIO())` with `jsonlog.JsonFormatter("aws-assist-ui")`, set root level to `INFO`, yield the stream, then restore the previous root handlers and level.
  - Add a `_serve(handler_cls)` context manager for the monkeypatched-handler test, with the same teardown.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_access_line_for_valid_request_id_uses_it_and_keeps_access_log_list(server, log_stream)`: request `GET /healthz` with `X-Request-Id: abc12345`; assert `200`, response `X-Request-Id == "abc12345"`, `server.access_log == ["GET /healthz 200"]`, and the captured JSON entry with `msg == "request"` and `request_id == "abc12345"` has `level == "INFO"`, `method == "GET"`, `path == "/healthz"`, `status == 200`, and numeric `duration_ms`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_missing_or_invalid_request_id_is_generated(server, log_stream, request_id)` parametrized with `[None, "", "bad", "x" * 65]`: request `GET /healthz` with or without the header; assert the response `X-Request-Id` fully matches `jsonlog.REQUEST_ID_RE`; for non-`None` invalid/empty values assert the response id differs; assert the access list is `["GET /healthz 200"]` and the JSON entry uses the same response id.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_request_id_header_on_404_405_and_graph_503(server)`: `GET /missing` raises `HTTPError` 404 with a matching `X-Request-Id`; `POST /healthz` raises `HTTPError` 405 with a matching header; `GET /api/graph` raises `HTTPError` 503 with a matching header and body exactly `{"error": "collection unavailable"}`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_access_log_levels_and_redaction(server, log_stream)`: request `GET /missing?token=secret` with `X-Request-Id: abc12345`, `Authorization: Bearer secret`, and `Cookie: session=secret`; assert `server.access_log == ["GET /missing 404"]`; the JSON entry has `level == "WARNING"`, `path == "/missing"`, `status == 404`; and `json.dumps(entry)` contains neither `"secret"`, `"Authorization"`, nor `"Cookie"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_internal_error_logs_error_and_traceback(log_stream, monkeypatch, capsys)`: build `handler_cls = make_handler(load_settings({}), "<html>PAGE</html>")`, monkeypatch `handler_cls._handle` to `def _boom(self, method): raise RuntimeError("boom")`, start `_serve(handler_cls)` with `access_log = []`, request `GET /healthz`; assert 500 body exactly `{"error": "internal error: RuntimeError"}`, response header matches, access list is `["GET /healthz 500"]`, JSON entry has `level == "ERROR"`, `status == 500`, `error == "RuntimeError"`, `traceback` contains `"RuntimeError: boom"` and `"Traceback (most recent call last)"`, and `capsys.readouterr().err` does not contain `"Traceback (most recent call last)"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_main_uses_jsonlog_setup_and_logs_startup_text`: read `aws-assist-ui/app.py`; assert it contains `jsonlog.setup("aws-assist-ui")`, contains `logging.getLogger("aws-assist-ui").info("aws-assist-ui listening on port %s", port)`, and does not contain `print(f"aws-assist-ui listening`.
- [ ] Existing `tests/test_aws_assist_ui_app.py` and `tests/test_aws_assist_accounts_2.py` still pass, especially the `access_log` list assertions.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_app.py tests/test_aws_assist_accounts_2.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Page request id display and README Logs section
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, README.md, tests/test_aws_assist_workspace_1.py, sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md -->
<!-- frozen: aws-assist-ui/app.py, pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_*.py -->

**Goal:** Page errors render `(request <id>)` from the response header, and the root README documents the JSON log line and lookup command.

**Changes:**
- `aws-assist-ui/index.html`: add this pure function at the top of the `<script>` block:
  ```javascript
  function errorText(error) {
    const message = error && error.message ? error.message : String(error);
    const id = error && error.request_id ? String(error.request_id) : "";
    return id ? `${message} (request ${id})` : message;
  }
  ```
- `aws-assist-ui/index.html`, `api(path, options)`: in the existing non-OK branch, after the server error message is read and before `throw`, add:
  ```javascript
  const requestId = res.headers.get("X-Request-Id");
  if (requestId) error.request_id = requestId;
  ```
  where `error` is the existing `Error` object that already has `.status` and the server `error` message. Do not change the existing message/status assignment and do not add the id to any JSON body.
- `aws-assist-ui/index.html`: in every existing API error display that currently assigns `textContent = err.message` or `textContent = error.message`, change it to use `errorText(err)` or `errorText(error)`. Keep all existing ids, tab layout, and `textContent` usage; do not use `innerHTML`.
- `README.md`: add a `## Logs` section with the JSON line format and the exact lookup command:
  ```markdown
  ## Logs

  The AWS assist UI writes one JSON object per line to stdout. Fields: `ts` (UTC RFC 3339 with milliseconds), `level`, `service`, `logger`, `msg`; request lines add `request_id`, `method`, `path`, `status`, `duration_ms`; errors add `error` (exception class) and `traceback`. Paths omit query strings and no headers, tokens, passwords, cookies, or request bodies are logged.

  Look up a request id from the page in the logs:

  ```bash
  kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>
  ```
  ```
- `tests/test_aws_assist_workspace_1.py`: add `_node(script: str) -> dict` and `_function_source(html: str, name: str) -> str` helpers following the existing `tests/test_aws_assist_ui_app.py::_node` pattern: read `aws-assist-ui/index.html`, extract the named top-level function, run `node -e <script>` with `subprocess.run(..., check=True, capture_output=True, text=True)`, and `json.loads` its stdout.
- `sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md`: create or append the phase handoff entry with the result of `python -m pytest -q`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_text_appends_request_id_only_when_present`: extract `errorText` from `aws-assist-ui/index.html`; run a node script that calls it with `{message:"boom", request_id:"abc12345"}`, `{message:"boom"}`, `{message:"boom", request_id:""}`, and `new Error("plain")`; assert the results are exactly `["boom (request abc12345)", "boom", "boom", "plain"]`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_api_copies_x_request_id_header_onto_thrown_error`: extract `api`; run node with `global.fetch = async () => ({ ok:false, status:503, statusText:"Service Unavailable", headers:{ get:(name) => name === "X-Request-Id" ? "abc12345" : null }, json: async () => ({error:"history store unavailable"}), text: async () => JSON.stringify({error:"history store unavailable"}) })`; call `await api("/api/x")` in `try/catch`; assert the thrown error has `message == "history store unavailable"`, `status == 503`, and `request_id == "abc12345"`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_api_does_not_add_request_id_when_header_missing`: same node pattern but `headers.get` returns `null`; assert the thrown error has `message == "history store unavailable"`, `status == 503`, and `!("request_id" in error)`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_error_displays_use_error_text`: read `aws-assist-ui/index.html`; assert it contains `textContent = errorText(` or `textContent=errorText(`, and does not contain `textContent = err.message` or `textContent = error.message`.
- [ ] `tests/test_aws_assist_workspace_1.py`, test `test_readme_logs_section_documents_format_and_lookup`: read root `README.md`; assert `## Logs` is present, assert the exact command `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>` is present, and assert the section mentions `ts`, `level`, `service`, `logger`, `msg`, `request_id`, `method`, `path`, `status`, `duration_ms`, `error`, and `traceback`.
- [ ] Run `python -m pytest -q` from the repository root and append the command and pass/fail summary to `sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `jsonlog.setup()` replaces root handlers; if a test forgets to restore them, later tests lose logging capture. Phase 1’s handler-restoration `finally` and Phase 2’s `log_stream` teardown catch this.
- The `jsonlog` import fallback must find `pod-inspector/jsonlog.py` in tests and `/app/jsonlog.py` in the image. Phase 1’s Dockerfile/image test and Phase 2’s app-server tests catch a broken import.
- A response path that bypasses `_send` could omit `X-Request-Id`. Phase 2 tests 404, 405, and graph 503; existing auth/error tests run in the same Verify block.
- `_send` could be called more than once for one request, causing duplicate access lines. The `_access_logged` guard and Phase 2’s exact-one-line assertions catch this.
- Logging `self.path` directly would leak query strings. Phase 2’s `?token=secret` redaction test catches this.
- Changing `api()` or error display code could break the existing tutor/tab layout. Phase 3’s Verify runs `tests/test_aws_assist_ui_app.py`, which pins the tab ids and page wiring.
- Adding `!pod-inspector/` instead of exactly `!pod-inspector/jsonlog.py` would widen the image context. Phase 1’s updated `test_dockerignore_allows_only_image_context` catches this.
- The README command could drift from the required text. Phase 3’s README test catches this.

## Open questions
None. The spec’s open questions are resolved by the stated assumptions: `JsonFormatter` is a `logging.Formatter` subclass used only by `setup`, `REQUEST_ID_RE` is a compiled regex used with `fullmatch`, `_t0` is private, `error` and `traceback` are fields on the single ERROR request line, the startup `msg` is the existing `aws-assist-ui listening on port <n>` text, and the README is the repository root `README.md`. Existing `_dispatch` exception classes and error bodies are preserved by changing only the `traceback.print_exc()` calls and leaving every `_send` payload untouched.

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

