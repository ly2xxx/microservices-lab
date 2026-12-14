<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#piece-1@5f536ae -->
## Approach
Add the shared stdlib-only `pod-inspector/jsonlog.py`, wire the AWS assist UI server to validate or generate one `X-Request-Id` per request, return it on every response, emit one JSON access line per request, log exceptions as JSON instead of `print_exc`, and add `request_id` to JSON error bodies as the intent/spec require. The page gets pure `errorText`/`apiError` helpers, every API error display uses `errorText`, README documents the log lookup, and each phase is proved by `tests/test_aws_assist_workspace_1.py` plus the existing tests it touches.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `pod-inspector/jsonlog.py` provides `setup(service)`, `new_request_id()`, and `REQUEST_ID_RE`, sends root INFO logging to stdout through `JsonFormatter` with the specified fields, and is copied into the AWS assist UI image without a new dependency, setting, secret, or log file. | 1, 2, 3, 4, 20, 21 | 1 |
| Every AWS assist UI request takes a valid incoming `X-Request-Id` or a new one, returns `X-Request-Id` on every response, and emits one access JSON line with `msg` `"request"`, `request_id`, `method`, `path`, `status`, and `duration_ms` at INFO/WARNING/ERROR; errors log `error` and `traceback` instead of `print_exc`, JSON error bodies carry `request_id`, test `access_log` lists still receive `"<METHOD> <path> <status>"`, and no query string, header value, token, password, cookie, or request body is logged (paths only). | 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21 | 2-3 |
| The page's `api()` copies a body's `request_id` onto the thrown error, `errorText(error)` returns the message plus `(request <id>)` when present, and the error displays use `errorText`. | 22, 23, 24, 25, 26 | 4 |
| README `## Logs` documents the JSON line format and `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`. | 27 | 4 |
| `tests/test_aws_assist_workspace_1.py` covers this piece, and `python -m pytest -q` is run and its result logged. | 28 | 1-4 |
| The existing tests still pass. | 28 | 1-4 |

## Phase 1: Shared JSON logger and image context
<!-- phase: 1 -->
<!-- targets: pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_ui_image.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_2.py -->

**Goal:** A root INFO log is one JSON line on stdout through `JsonFormatter`, request ids are 32 lowercase hex, and the AWS assist UI image contains `/app/jsonlog.py` without adding dependencies or log files.

**Changes:**
- `pod-inspector/jsonlog.py` (new): add stdlib-only imports `json`, `logging`, `re`, `sys`, `uuid`, and `datetime`. Define:
  - `REQUEST_ID_RE: re.Pattern[str] = re.compile(r"^[A-Za-z0-9-]{8,64}$")`
  - `_EXTRA_KEYS = ("request_id", "method", "path", "status", "duration_ms", "error", "traceback")`
  - `class JsonFormatter(logging.Formatter)` with `def __init__(self, service: str) -> None` storing `self.service`, and `def format(self, record: logging.LogRecord) -> str` returning `json.dumps(payload, separators=(",", ":"), ensure_ascii=False)`. Build `payload` with `ts` = `datetime.datetime.fromtimestamp(record.created, tz=datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")`, `level` = `record.levelname`, `service` = `self.service`, `logger` = `record.name`, `msg` = `record.getMessage()`. Copy every present `_EXTRA_KEYS` attribute from `record` into `payload`; if `record.exc_info` exists and no `traceback` extra was supplied, set `payload["traceback"] = self.formatException(record.exc_info)`.
  - `def setup(service: str) -> None`: get the root logger, set level `logging.INFO`, remove existing root handlers, add one `logging.StreamHandler(sys.stdout)` with `JsonFormatter(service)`. Do not open files, read env, or create settings/secrets.
  - `def new_request_id() -> str`: return `uuid.uuid4().hex` (32 lowercase hex characters).
- `aws-assist-ui/Dockerfile`: add `COPY pod-inspector/jsonlog.py /app/jsonlog.py` beside the existing `COPY pod-inspector/aws.py /app/aws.py` line, so the container has `/app/jsonlog.py`.
- `.dockerignore`: add exactly one line, `!pod-inspector/jsonlog.py`, next to the existing allowed `pod-inspector/aws.py` entry. Do not allow the whole `pod-inspector/` folder.
- `tests/test_aws_assist_ui_image.py`: update `test_dockerignore_allows_only_image_context` to include exactly `!pod-inspector/jsonlog.py` in the expected list; update `test_dockerfile_uses_pinned_base_and_copies_runtime_files` to assert the line `COPY pod-inspector/jsonlog.py /app/jsonlog.py`.
- `tests/test_aws_assist_workspace_1.py` (new): import `json`, `logging`, `re`, `subprocess` only if needed later, `pytest`, `Path`, and load `pod-inspector/jsonlog.py` via `importlib.util.spec_from_file_location("jsonlog", ROOT / "pod-inspector" / "jsonlog.py")`. Add tests:
  - `test_jsonlog_setup_emits_one_json_info_line`: save `root = logging.getLogger()`, `old_handlers = root.handlers[:]`, `old_level = root.level`; in `try/finally` restore both. Call `jsonlog.setup("aws-assist-ui")`, then `logging.getLogger("probe").info("hello", extra={"request_id": "abc12345"})`. With `capsys`, strip `capsys.readouterr().out`, split lines, assert one line, `json.loads` it, assert `level == "INFO"`, `service == "aws-assist-ui"`, `logger == "probe"`, `msg == "hello"`, `request_id == "abc12345"`, and `ts` matches `r"\.\d{3}Z$"`.
  - `test_jsonlog_formatter_includes_extras_and_levels_without_creating_files`: use `tmp_path` and `monkeypatch.chdir(tmp_path)`; save/restore root logger; call `jsonlog.setup("aws-assist-ui")`; emit one WARNING with `extra={"method": "GET", "path": "/x", "status": 404, "duration_ms": 2}` and one ERROR with `extra={"error": "RuntimeError", "traceback": "TB"}`. Assert both stdout lines are JSON, levels are `"WARNING"` and `"ERROR"`, all supplied keys are present, and `list(tmp_path.iterdir()) == []`.
  - `test_new_request_id_is_32_lower_hex_and_matches_re`: call `jsonlog.new_request_id()` twice; assert each matches `jsonlog.REQUEST_ID_RE.fullmatch(value)`, length 32, and `value == value.lower()`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, tests `test_jsonlog_setup_emits_one_json_info_line`, `test_jsonlog_formatter_includes_extras_and_levels_without_creating_files`, and `test_new_request_id_is_32_lower_hex_and_matches_re`: prove spec behaviours 1-4; restore root handlers and level in `finally`, and assert no file is created in `tmp_path`.
- [ ] `tests/test_aws_assist_ui_image.py`, tests `test_dockerignore_allows_only_image_context` and `test_dockerfile_uses_pinned_base_and_copies_runtime_files`: prove spec behaviours 20-21 by reading the Dockerfile and `.dockerignore` and asserting the exact `COPY` line and exact `!pod-inspector/jsonlog.py` line.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_image.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request ids, headers, and access lines
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_workspace_1.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py, tests/test_aws_assist_ui_image.py -->

**Goal:** Every AWS assist UI response carries a valid `X-Request-Id`, each request emits exactly one JSON access line at INFO/WARNING/ERROR with no query string or secrets, and `access_log` lists still receive `"<METHOD> <path> <status>"`.

**Changes:**
- `aws-assist-ui/app.py`: add imports `http.server` already present, plus `logging`, `time`, `from urllib.parse import urlsplit`, and `jsonlog`. Import `jsonlog` with a local fallback:
  - first `import jsonlog`;
  - on `ImportError`, insert `str(Path(__file__).resolve().parents[1] / "pod-inspector")` into `sys.path` and import `jsonlog`.
  - Add module logger `logger = logging.getLogger("aws-assist-ui")`.
- In `Handler`:
  - Add `self._request_id: str` and `self._t0: float` attributes, initialised in `_dispatch` before `_handle`.
  - `def _dispatch(self, method: str) -> None`: set `self._t0 = time.monotonic()`. Read `incoming = self.headers.get("X-Request-Id")`. Set `self._request_id = incoming` only when `incoming` and `jsonlog.REQUEST_ID_RE.fullmatch(incoming)`; otherwise set `self._request_id = jsonlog.new_request_id()`. Then run the existing `_handle(method)` and existing exception handling unchanged in this phase.
  - `def _send(self, status: int, payload, content_type="application/json", extra_headers=None) -> None`: before `end_headers`, resolve `request_id = getattr(self, "_request_id", None)` and, if absent, set `self._request_id = jsonlog.new_request_id()`. Always call `self.send_header("X-Request-Id", self._request_id)`. Keep the existing body writing and existing `_access_log(path, status)` call exactly once per response.
  - `def _access_log(self, path: str, status: int) -> None`: compute `path_only = urlsplit(path).path` and `method = getattr(self, "command", "")`. Preserve the existing list behaviour: when `isinstance(getattr(self.server, "access_log", None), list)`, append exactly `f"{method} {path_only} {status}"`. Keep the existing non-list stderr fallback but write only `path_only`. For JSON logging, compute `level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO`, `duration_ms = max(0, int((time.monotonic() - getattr(self, "_t0", time.monotonic())) * 1000))`, and call `logger.log(level, "request", extra={"request_id": getattr(self, "_request_id", ""), "method": method, "path": path_only, "status": status, "duration_ms": duration_ms})`.
  - Keep `log_message` a no-op. Do not log `self.headers`, query strings, request bodies, tokens, passwords, cookies, or header values.
- `tests/test_aws_assist_workspace_1.py`: import `contextlib`, `http.server`, `json`, `logging`, `threading`, `urllib.request`, `urllib.error`, `pytest`, `Path`, and load `aws-assist-ui/app.py` via `importlib.util.spec_from_file_location("aws_assist_ui_app", ROOT / "aws-assist-ui" / "app.py")` after inserting `str(ROOT / "aws-assist-ui")` and `str(ROOT / "pod-inspector")` into `sys.path`. Add:
  - `_json_logging()` context manager: save `root = logging.getLogger()`, `old_handlers = root.handlers[:]`, `old_level = root.level`; in `try` call `jsonlog.setup("aws-assist-ui")` and yield; in `finally` restore `root.handlers[:] = old_handlers` and `root.setLevel(old_level)`.
  - `_settings(token="")` helper: `settings = ui_app.load_settings({})`; `object.__setattr__(settings, "token", token)`; return `settings`. This avoids guessing constructor fields beyond the known `token` field.
  - `ui_server` fixture: create `http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_class or ui_app.make_handler(settings, page, collect=collect, store=store))`; set `httpd.access_log = []`; start a daemon `threading.Thread(target=httpd.serve_forever)`; yield `(base_url, httpd)`; in teardown call `httpd.shutdown()`, `httpd.server_close()`, and `thread.join(timeout=5)`.
  - `_get(url, method="GET", headers=None, data=None)` helper: build `urllib.request.Request`; return `(status, response.headers, response.read())`; catch `urllib.error.HTTPError` and return `(exc.code, exc.headers, exc.read())`.
  - `test_generated_request_id_is_echoed_and_access_logged`: with `_json_logging()` and `capsys`, GET `/healthz`; assert response header `X-Request-Id` fullmatches `^[A-Za-z0-9-]{8,64}$`, `httpd.access_log == ["GET /healthz 200"]`, and one stdout JSON line with `msg == "request"`, same `request_id`, `method == "GET"`, `path == "/healthz"`, `status == 200`, `level == "INFO"`, and `isinstance(duration_ms, int)` and `duration_ms >= 0`. Proves spec 5, 9, 10, 14.
  - `test_valid_incoming_request_id_is_echoed_and_logged`: send `X-Request-Id: abc12345`; assert response header equals `abc12345` and the access JSON line uses `abc12345`. Proves spec 6.
  - `test_invalid_incoming_request_id_is_replaced`: send `X-Request-Id: bad!` and separately `short`; assert response header matches the valid pattern and differs from the invalid value, and the access line uses the response header. Proves spec 7.
  - `test_every_response_has_request_id`: use separate servers for GET `/missing` (404), POST `/` with empty body (405), token-set settings with no auth GET `/` (401), and GET `/api/graph` with `collect=None` (503). For each response assert `X-Request-Id` matches `^[A-Za-z0-9-]{8,64}$`. Proves spec 8.
  - `test_access_log_uses_warning_for_4xx`: GET `/missing`; parse the access JSON line and assert `level == "WARNING"` and `status == 404`. Proves spec 11.
  - `test_query_string_and_secret_headers_are_not_logged`: GET `/healthz?token=supersecret` with headers `Authorization: Bearer topsecret` and `Cookie: session=cookievalue`; assert every non-empty stdout line parses as JSON, no line contains `supersecret`, `topsecret`, or `cookievalue`, the access line `path == "/healthz"`, and `httpd.access_log == ["GET /healthz 200"]`. Proves spec 13 for access logs.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, tests `test_generated_request_id_is_echoed_and_access_logged`, `test_valid_incoming_request_id_is_echoed_and_logged`, `test_invalid_incoming_request_id_is_replaced`, `test_every_response_has_request_id`, `test_access_log_uses_warning_for_4xx`, and `test_query_string_and_secret_headers_are_not_logged`: prove spec behaviours 5-11, 13, 14; every started server is shut down and joined in the fixture teardown, and every root logging handler is restored by `_json_logging`.
- [ ] `tests/test_aws_assist_ui_app.py` still passes unchanged, proving the existing `access_log` list behaviour and existing routes are not broken.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: JSON error logging and error bodies
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_*.py -->
<!-- frozen: tests/test_aws_assist_workspace_1.py is a target; unrelated tests outside tests/test_aws_assist_*.py are frozen -->

**Goal:** Exceptions produce ERROR JSON lines with `error`/`traceback` and no `print_exc`, every JSON error body carries the response `request_id`, the 503/500 body shapes are exact, and startup logs one JSON INFO line.

**Changes:**
- `aws-assist-ui/app.py`: add `import traceback` and keep module logger `logging.getLogger("aws-assist-ui")`.
- In `_send`: after resolving `self._request_id`, when `status >= 400` and `isinstance(payload, dict)` and `"error" in payload`, copy the payload (`payload = dict(payload)`) and set `payload["request_id"] = self._request_id` before writing the body. This is the single place that adds `request_id` to 404, 405, 401, 503, and 500 JSON error bodies.
- In the existing `_dispatch` exception blocks:
  - replace every `traceback.print_exc()` with `logger.error("request error", extra={"request_id": self._request_id, "error": type(exc).__name__, "traceback": traceback.format_exc()})`.
  - keep the existing 503 body `{"error": f"history store error: {type(exc).__name__}"}` and 500 body `{"error": f"internal error: {type(exc).__name__}"}`. `_send` adds `request_id` to both.
  - do not call `print_exc`, `logger.exception`, or `logging.exception` anywhere in `Handler`.
- Add `def _log_startup(port: int) -> None` at module level: `logger.info("aws-assist-ui listening on port %s", port)`. In `main()`, call `jsonlog.setup("aws-assist-ui")` before constructing the server and replace the existing bare startup `print` with `_log_startup(port)` using the same port variable. Keep stdout one JSON object per line.
- Update existing exact-body assertions in `tests/test_aws_assist_*.py` mechanically: for every response whose JSON body is compared exactly to an old `{"error": ...}` dict, parse the body, pop `request_id` into `request_id`, assert `request_id == response.headers["X-Request-Id"]`, then compare the remaining dict to the old expected dict. Do not change expected error text, status, or route behaviour.
- `tests/test_aws_assist_workspace_1.py`: add:
  - `test_unexpected_exception_logs_error_traceback_and_500_body`: build `Handler = ui_app.make_handler(_settings(), "<html>PAGE-BODY</html>")`; define `class BoomHandler(Handler): def _handle(self, method: str) -> None: raise RuntimeError("boom")`; start it through `ui_server(settings=_settings(), handler_cls=BoomHandler)`. With `_json_logging()` and `capsys`, GET `/boom`; assert status 500, parsed body equals `{"error": "internal error: RuntimeError", "request_id": headers["X-Request-Id"]}`, at least one stdout JSON line has `level == "ERROR"`, `error == "RuntimeError"`, and `"RuntimeError: boom" in traceback`, every stdout line is JSON, and no stdout line starts with `Traceback (most recent call last):`. Proves spec 15, 18.
  - `test_json_error_bodies_add_request_id`: GET `/missing`; assert parsed body has `error` and `request_id == headers["X-Request-Id"]`. GET `/api/graph` with `collect=None`; assert body equals `{"error": "collection unavailable", "request_id": headers["X-Request-Id"]}`. Proves spec 16 and the 503 no-collector shape.
  - `test_history_store_error_503_body_has_request_id`: define `class BoomStore: def __getattr__(self, name): def boom(*args, **kwargs): raise RuntimeError("db down"); return boom`; start with `store=BoomStore()` and GET `/api/conversations`; assert status 503 and body equals `{"error": "history store error: RuntimeError", "request_id": headers["X-Request-Id"]}`. Proves spec 17.
  - `test_startup_logging_line_is_json`: with `_json_logging()` and `capsys`, call `ui_app._log_startup(8080)`; parse the one stdout line and assert `level == "INFO"`, `service == "aws-assist-ui"`, and `msg == "aws-assist-ui listening on port 8080"`. Proves spec 19 via the same helper `main()` calls.
  - `test_main_source_calls_jsonlog_setup_and_startup_helper`: read `aws-assist-ui/app.py` and assert `'jsonlog.setup("aws-assist-ui")'` and `"_log_startup(port)"` are present.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, tests `test_unexpected_exception_logs_error_traceback_and_500_body`, `test_json_error_bodies_add_request_id`, `test_history_store_error_503_body_has_request_id`, `test_startup_logging_line_is_json`, and `test_main_source_calls_jsonlog_setup_and_startup_helper`: prove spec behaviours 15-19; the boom server and fake-store server are shut down in `ui_server` teardown, and `_json_logging` restores root handlers/level.
- [ ] Updated `tests/test_aws_assist_*.py` exact-body assertions still prove the old error text and statuses while asserting `request_id == response.headers["X-Request-Id"]`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_*.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Page request-id text, README Logs, and final test record
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/index.html, README.md, tests/test_aws_assist_workspace_1.py, sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md -->
<!-- frozen: tests/test_aws_assist_ui_app.py, aws-assist-ui/app.py, pod-inspector/jsonlog.py -->

**Goal:** The page shows `boom (request abc12345)` for an error carrying `request_id`, `api()` throws errors built from the JSON body's `error`/`request_id`, README documents the JSON line and exact `kubectl logs` lookup, and the final pytest run is recorded.

**Changes:**
- `aws-assist-ui/index.html`: near the existing pure top-of-script functions, add exactly:
  - `function errorText(error) { const message = error && error.message ? error.message : String(error); return error && error.request_id ? message + " (request " + error.request_id + ")" : message; }`
  - `function apiError(body, status) { const message = body && body.error ? body.error : "HTTP " + status; const error = new Error(message); error.status = status; if (body && body.request_id) error.request_id = body.request_id; return error; }`
  - In `api(path, options)`, when the response is not OK and a JSON body has been parsed, throw `apiError(body, response.status)` instead of constructing the error inline. Preserve the existing success path and existing `.status` behaviour. Do not fall back to the `X-Request-Id` header for the page error object; the spec's body-without-`request_id` case must return only the message from `errorText`.
  - Replace every user-visible API error display that currently uses `err.message` or `error.message` with `errorText(err)` or `errorText(error)`. Keep DOM ids and `textContent`; do not use `innerHTML`.
- `README.md`: add a `## Logs` section. Document that the AWS assist UI writes one JSON object per line to stdout, with `ts`, `level`, `service`, `logger`, `msg`, and request fields `request_id`, `method`, `path`, `status`, `duration_ms`, plus `error` and `traceback` for errors. Include the exact command:
  ```bash
  kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>
  ```
- `sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md`: append a `## Verification` line containing the actual `python -m pytest -q` summary after the final Verify run.
- `tests/test_aws_assist_workspace_1.py`: add a helper `_extract_function(source: str, name: str) -> str` using brace counting, `_page_functions() -> str` extracting `errorText` and `apiError` from `aws-assist-ui/index.html`, and `_node(expr: str) -> str` running `subprocess.run(["node", "-e", _page_functions() + "\nconsole.log(JSON.stringify(" + expr + "));"], check=True, capture_output=True, text=True).stdout.strip()`. Add:
  - `test_error_text_appends_request_id`: `_node('(() => { const e = new Error("boom"); e.request_id = "abc12345"; return errorText(e); })()')` equals `"boom (request abc12345)"`. Proves spec 22.
  - `test_error_text_without_or_empty_request_id`: `errorText(new Error("boom"))` equals `"boom"` and an error with `request_id = ""` also equals `"boom"`. Proves spec 23.
  - `test_api_error_copies_body_request_id_and_status`: `_node('(() => { const e = apiError({error:"boom",request_id:"abc12345"}, 500); return {message:e.message,status:e.status,request_id:e.request_id}; })()')` decodes to `{"message": "boom", "status": 500, "request_id": "abc12345"}`. Proves spec 24.
  - `test_api_error_without_body_request_id_keeps_message_and_status`: `_node('(() => { const e = apiError({error:"boom"}, 400); return {message:e.message,status:e.status,request_id:e.request_id || null,text:errorText(e)}; })()')` decodes to `{"message": "boom", "status": 400, "request_id": None, "text": "boom"}`. Proves spec 25.
  - `test_index_html_uses_api_error_and_error_text`: read `aws-assist-ui/index.html`; assert `"throw apiError("` is present and `html.count("errorText(") >= 2` so a definition plus at least one display call exists. Proves spec 26.
  - `test_readme_logs_section_documents_json_and_lookup_command`: read repository-root `README.md`; assert `"## Logs"`, `"request_id"`, `"duration_ms"`, and `"kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>"` are present. Proves spec 27.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py`, tests `test_error_text_appends_request_id`, `test_error_text_without_or_empty_request_id`, `test_api_error_copies_body_request_id_and_status`, `test_api_error_without_body_request_id_keeps_message_and_status`, `test_index_html_uses_api_error_and_error_text`, and `test_readme_logs_section_documents_json_and_lookup_command`: prove spec behaviours 22-27; `_node` runs `node` with the extracted pure functions and does not start a server.
- [ ] `python -m pytest -q` runs after the targeted tests, exits zero, and its summary line is recorded in `sdlc/features/054-aws-assist-workspace-piece-1-json/build-log.md`. This proves spec 28 and the intent's "run and log" item.
- [ ] Existing `tests/test_aws_assist_ui_app.py` page and layout tests still pass unchanged.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_app.py -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `jsonlog.setup` resets root logging and could leak handlers across tests; Phase 1's `try/finally` handler/level restoration catches this.
- `_send` must add `X-Request-Id` before headers are ended, including 401/404/405/503/500; Phase 2's `test_every_response_has_request_id` catches misses.
- Access logging must not include query strings or secret headers; Phase 2's query/secret test catches leakage.
- Adding `request_id` to JSON error bodies breaks the existing exact-body assertions; Phase 3's `python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_*.py -v` catches any un-updated assertion.
- `_dispatch` must log `error` and `traceback` without `print_exc`; Phase 3's boom test checks every stdout line is JSON and the traceback is inside the JSON line.
- Page `apiError` must copy only a body `request_id`, not a header fallback, or spec 25 fails; Phase 4's body-without-id test catches that.
- Node extraction could drift if the page functions are moved; Phase 4's `_extract_function`/`_node` tests fail loudly rather than silently skipping.

## Open questions
- The approved design note for piece 1 says "JSON bodies do not change" and "api() copies the response's X-Request-Id header", while the approved intent and spec behaviours 16-18 and 24-25 require `request_id` in JSON error bodies and the page to copy the body's `request_id`. This plan follows the intent/spec for body content and updates the exact-body assertions. If the design note is authoritative, remove Phase 3 body changes and Phase 4 body copy, and mark those spec behaviours and the corresponding intent clause NOT COVERED.
- `Settings` is assumed to expose a mutable `token` field; the plan sets it with `object.__setattr__(settings, "token", token)` to avoid guessing the full constructor.
- `_log_startup(port)` is added as a private helper so `main()`'s startup JSON line is directly testable without starting a real server; `main()` is also source-checked to call it.
- `duration_ms` is an integer number of milliseconds, as assumed in the spec open questions.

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

