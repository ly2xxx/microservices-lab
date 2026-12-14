<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#piece-1@7c1090f -->
## Approach
Add a stdlib-only `pod-inspector/jsonlog.py`, copy it into the AWS assist UI image, then wire `aws-assist-ui/app.py` so every request validates or generates an `X-Request-Id`, returns it on every response, and emits exactly one JSON access line with error details on caught exceptions. Then update the page’s pure `api()`/`errorText()` logic and every error display, document the format and lookup command in the root README, and prove the whole piece with `tests/test_aws_assist_workspace_1.py` plus the pinned existing tests.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `pod-inspector/jsonlog.py` provides `setup(service)`, `new_request_id()`, and `REQUEST_ID_RE`, sends root INFO logging to stdout through `JsonFormatter` with the specified fields, and is copied into the AWS assist UI image without a new dependency, setting, secret, or log file. | 1, 2, 15, 18 (image-test update) | Phase 1 |
| Every AWS assist UI request takes a valid incoming `X-Request-Id` or a new one, returns `X-Request-Id` on every response, and emits one access JSON line with `msg` `"request"`, `request_id`, `method`, `path`, `status`, and `duration_ms` at INFO/WARNING/ERROR; errors log `error` and `traceback` instead of `print_exc`, JSON bodies do not change, test `access_log` lists still receive `"<METHOD> <path> <status>"`, and no query string, header value, token, password, cookie, or request body is logged. | 3, 4, 5, 6, 7, 8, 9, 10, 11, 18 (errors-test updates) | Phase 2 |
| The page’s `api()` copies the response’s `X-Request-Id` header onto the thrown error as `request_id`, `errorText(error)` returns the message plus `(request <id>)` when present, and the error displays use `errorText`; JSON bodies are not used to carry the id. | 12, 13, 14 | Phase 3 |
| README `## Logs` documents the JSON line format and `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`. | 16 | Phase 4 |
| `tests/test_aws_assist_workspace_1.py` covers this piece, and `python -m pytest -q` is run and its result logged. | 17 | Phase 1-4 (completed Phase 4) |
| The existing tests still pass. | 18 | Phase 1, Phase 2, Phase 4 |

## Phase 1: Shared JSON logging and image context
<!-- phase: 1 -->
<!-- targets: pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_ui_image.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/index.html, aws-assist-ui/requirements.txt, requirements-dev.txt, README.md, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_errors.py -->

**Goal:** `pod-inspector/jsonlog.py` emits one JSON object per log record to stdout, and the AWS assist UI image allow-lists exactly that shared file.

**Changes:**
- `pod-inspector/jsonlog.py`: create a new stdlib-only module.
  - Imports: `json`, `logging`, `re`, `sys`, `uuid`, `from datetime import datetime, timezone`.
  - `REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")`.
  - `class JsonFormatter(logging.Formatter)` with `def __init__(self, service: str) -> None` storing `self.service`.
  - `def format(self, record: logging.LogRecord) -> str`: build a dict with exactly `ts`, `level`, `service`, `logger`, `msg`, and then any of `request_id`, `method`, `path`, `status`, `duration_ms`, `error`, `traceback` present on the record. Use:
    - `ts = datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")`
    - `level = record.levelname`
    - `service = self.service`
    - `logger = record.name`
    - `msg = record.getMessage()`
    - Return `json.dumps(payload, ensure_ascii=False)`.
  - `def setup(service: str) -> None`: get `logging.getLogger()`, replace `root.handlers[:]` with one `logging.StreamHandler(sys.stdout)` whose formatter is `JsonFormatter(service)`, and set `root.setLevel(logging.INFO)`. Do not add a `FileHandler`.
  - `def new_request_id() -> str`: return `uuid.uuid4().hex`.
- `aws-assist-ui/Dockerfile`: add exactly `COPY pod-inspector/jsonlog.py /app/jsonlog.py` next to the existing `pod-inspector/aws.py` copy. Do not add packages, settings, secrets, or log files.
- `.dockerignore`: add exactly one line, `!pod-inspector/jsonlog.py`, immediately after the existing `!pod-inspector/aws.py` allow line. Do not add `!pod-inspector/` or any other `pod-inspector` line.
- `tests/test_aws_assist_ui_image.py`: update `test_dockerignore_allows_only_image_context` so its expected allow-list contains exactly one additional line, `!pod-inspector/jsonlog.py`, after `!pod-inspector/aws.py`. Keep all other expected lines unchanged.
- `tests/test_aws_assist_workspace_1.py`: create the file with a `restore_root` fixture that saves `logging.getLogger().handlers[:]` and `.level`, yields, then restores both. Add tests:
  - `test_new_request_id_matches_request_id_re`: call `jsonlog.new_request_id()` and assert `jsonlog.REQUEST_ID_RE.fullmatch(value)` is truthy and `len(value) == 32`.
  - `test_jsonlog_setup_emits_one_json_line_with_fields`: call `jsonlog.setup("unit-service")`, emit `logging.getLogger("unit.test").info("hello", extra={"request_id": "abc12345", "method": "GET", "path": "/x", "status": 200, "duration_ms": 1.5})`, assert `capsys.readouterr().out.strip().splitlines()` has exactly one line, parse it with `json.loads`, assert `payload["level"] == "INFO"`, `payload["service"] == "unit-service"`, `payload["logger"] == "unit.test"`, `payload["msg"] == "hello"`, all extra keys/values match, and `payload["ts"]` matches `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$`.
  - `test_dockerfile_copies_jsonlog`: read `aws-assist-ui/Dockerfile` and assert the exact line `COPY pod-inspector/jsonlog.py /app/jsonlog.py` is present.
  - `test_dockerignore_allows_only_jsonlog_file`: read `.dockerignore` lines, assert exactly one `!pod-inspector/jsonlog.py`, and assert `!pod-inspector/` is absent.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py::test_new_request_id_matches_request_id_re` proves `new_request_id()` returns a valid `REQUEST_ID_RE` value.
- [ ] `tests/test_aws_assist_workspace_1.py::test_jsonlog_setup_emits_one_json_line_with_fields` proves `setup()` configures root INFO logging to stdout through `JsonFormatter` with `ts`, `level`, `service`, `logger`, `msg`, and extra fields, and writes no log file.
- [ ] `tests/test_aws_assist_workspace_1.py::test_dockerfile_copies_jsonlog` and `::test_dockerignore_allows_only_jsonlog_file`, plus updated `tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context`, prove `pod-inspector/jsonlog.py` is copied to `/app/jsonlog.py` without allowing the whole `pod-inspector/` folder.
- [ ] Review diff confirms no new dependency, setting, secret, log file, or change to `aws-assist-ui/requirements.txt` or `requirements-dev.txt`.
- [ ] Run the Verify block and confirm it passes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request ids, access logs, and error fields
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_ui_errors.py -->
<!-- frozen: pod-inspector/jsonlog.py, aws-assist-ui/Dockerfile, .dockerignore, aws-assist-ui/index.html, aws-assist-ui/requirements.txt, requirements-dev.txt, README.md, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_image.py -->

**Goal:** Every AWS assist UI response carries `X-Request-Id`, and every finished request emits exactly one JSON access line with the right level and error fields.

**Changes:**
- `aws-assist-ui/app.py`:
  - Add imports `jsonlog`, `logging`, `time`, and `urllib.parse` if not already present; keep `traceback`. Add `LOGGER = logging.getLogger("aws-assist-ui")`. Do not call `jsonlog.setup()` at import time.
  - Keep `make_handler(settings, page, collect=None, store=None)` and `Handler` signatures unchanged.
  - In `Handler._dispatch(self, method: str) -> None`, before the existing `try`:
    - `self._started = False`
    - `self._t0 = time.monotonic()`
    - `self._method = method`
    - `self._path = urllib.parse.urlsplit(getattr(self, "path", "")).path`
    - `self._log_error = None`
    - `self._log_traceback = None`
    - `headers = getattr(self, "headers", {})`
    - `incoming = headers.get("X-Request-Id") if headers else None`
    - `self.request_id = incoming if incoming and jsonlog.REQUEST_ID_RE.fullmatch(incoming) else jsonlog.new_request_id()`
  - Keep the existing `_dispatch` exception branches and 503/500 JSON bodies exactly as they are. Before each `_send` from an exception branch, set:
    - `self._log_error = type(exc).__name__`
    - `self._log_traceback = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))`
    - Remove every `traceback.print_exc()` call.
  - Keep `Handler._send(self, status: int, payload, content_type: str = "application/json", extra_headers: dict | None = None) -> None` with its current default `content_type`. If `self.request_id` is missing, set it to `jsonlog.new_request_id()`. Build a local `headers = dict(extra_headers or {})`, set `headers["X-Request-Id"] = self.request_id`, and send that header on every response. Keep the existing body bytes and content type unchanged. Ensure `_send` calls `self._access_log(self._path, status)` exactly once.
  - Implement `Handler._access_log(self, path: str, status: int) -> None`:
    - `method = getattr(self, "_method", getattr(self, "command", ""))`
    - If `isinstance(getattr(self.server, "access_log", None), list)`, append exactly `f"{method} {path} {status}"`. Do not append a query string.
    - Choose level: `logging.INFO` for `200 <= status < 400`, `logging.WARNING` for `400 <= status < 500`, `logging.ERROR` for `status >= 500`, otherwise `logging.INFO`.
    - Build `extra = {"request_id": self.request_id, "method": method, "path": path, "status": status, "duration_ms": round((time.monotonic() - getattr(self, "_t0", time.monotonic())) * 1000, 3)}`.
    - If `getattr(self, "_log_error", None)` and `getattr(self, "_log_traceback", None)` are set, add `extra["error"]` and `extra["traceback"]`.
    - Call `LOGGER.log(level, "request", extra=extra)`. Do not write the old plain access line to stderr.
  - In `main() -> None`, call `jsonlog.setup("aws-assist-ui")` before startup logging. Replace the startup `print(...)` with `LOGGER.info("aws-assist-ui listening on port %s", port)` using the same port value.
- `tests/test_aws_assist_ui_errors.py`: update exactly these four tests:
  - `test_history_store_psycopg_error_returns_503_class_only`: replace `capsys` with `caplog`, add `caplog.set_level(logging.ERROR)`, and assert the single `msg == "request"` record has `status == 503`, `error` equal to the exception class, and `traceback` containing that class. Keep the exact body assertion and no-leak assertion.
  - `test_unexpected_exception_returns_500_class_only`: same pattern for the 500 response and `error` class.
  - `test_dispatch_after_response_started_logs_only`: on the `Fake` object set `headers = {}`; keep the existing assertions.
  - `test_dispatch_resets_started_for_each_request`: on each stand-in set `headers = {}`; keep the existing assertions.
- `tests/test_aws_assist_workspace_1.py`: extend the file:
  - Add imports `base64`, `json`, `logging`, `threading`, `urllib.error`, `urllib.request`, `from http.server import ThreadingHTTPServer`, `pytest`, `app`, and `jsonlog`. Use `from test_aws_assist_ui_app import _settings` for settings.
  - Add `_request(url, method="GET", headers=None, data=None, auth=None)` returning `(status: int, headers: dict[str, str], body: bytes)`; catch `urllib.error.HTTPError` and return its code, headers, and body.
  - Add a `ui_server` fixture with `start(settings, page="<html>PAGE-BODY</html>", collect=None, store=None)` that creates `app.make_handler(...)`, wraps it in `ThreadingHTTPServer(("127.0.0.1", 0), handler)`, sets `httpd.access_log = []`, starts a daemon thread running `serve_forever`, returns `(base_url, httpd)`, and tears down with `shutdown()`, `server_close()`, and `thread.join(timeout=5)`.
  - `test_valid_incoming_request_id_is_reused`: GET `/` with `X-Request-Id: abc12345`; assert response header equals `abc12345` and the `msg == "request"` caplog record has the same `request_id`.
  - `test_missing_empty_or_invalid_request_id_is_generated`: parameterize `None`, `""`, `"bad!"`, `"short"`; request with the header when not `None`; assert response `X-Request-Id` matches `jsonlog.REQUEST_ID_RE.fullmatch` and the access record uses the same id.
  - `test_every_response_has_request_id`: cover `GET /` 200, `GET /missing` 404, `POST /` 405, unauthenticated `GET /` with `_settings(token="secret")` 401, `GET /api/graph` with `collect=None` 503, and the history-store 503 using the same helper/route as `tests/test_aws_assist_ui_errors.py::_post_learner`. Assert each response has a valid `X-Request-Id`.
  - `test_access_log_has_one_json_line_and_no_secret_values`: clear caplog, GET `/?token=secret` with an `Authorization` header and `Cookie: session=secret`; assert exactly one `msg == "request"` record, `path == "/"`, `method == "GET"`, `status == 200`, numeric `duration_ms`, and the serialized record contains no `"secret"` token/cookie/query value. Assert `httpd.access_log[-1] == "GET / 200"`.
  - `test_access_levels`: clear caplog for each request; `GET /` gives an INFO `"request"` record, `GET /missing` gives WARNING, `GET /api/graph` with no collector gives ERROR.
  - `test_error_line_has_error_and_traceback`: start a server with `store=PsycopgCreateStore()` imported from `tests/test_aws_assist_ui_errors.py`, call its `_post_learner(base)` helper, assert 503, and assert the ERROR `"request"` record has `error` equal to the exception class and `traceback` containing both `"Traceback"` and that class.
  - `test_app_source_has_no_print_exc`: read `aws-assist-ui/app.py` and assert `"traceback.print_exc()"` is absent.
  - `test_main_sets_up_jsonlog_and_logs_startup`: monkeypatch `app.jsonlog.setup` to record its argument, monkeypatch `app.load_settings` to return `_settings()`, monkeypatch any `ThreadingHTTPServer` or `HTTPServer` attribute on `app` to a fake server whose `serve_forever` returns immediately, call `app.main()`, assert setup was called with `"aws-assist-ui"`, and assert a caplog record whose `msg` starts with `"aws-assist-ui listening on port "`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py::test_valid_incoming_request_id_is_reused` proves acceptance of a valid incoming id.
- [ ] `::test_missing_empty_or_invalid_request_id_is_generated` proves generation for missing, empty, and invalid ids.
- [ ] `::test_every_response_has_request_id` proves the header on 2xx, 4xx, 401, graph 503, and history 503 responses.
- [ ] `::test_access_log_has_one_json_line_and_no_secret_values` proves exactly one JSON access line, path-only logging, no query string, no token/cookie/body leak, and the unchanged `access_log` list string.
- [ ] `::test_access_levels` proves INFO/WARNING/ERROR by status.
- [ ] `::test_error_line_has_error_and_traceback` and `::test_app_source_has_no_print_exc` prove caught errors include `error` and `traceback` and do not use `traceback.print_exc()`.
- [ ] `::test_main_sets_up_jsonlog_and_logs_startup` proves `main()` configures `jsonlog` and logs the startup text as a JSON log line rather than printing it.
- [ ] Updated `tests/test_aws_assist_ui_errors.py` tests pass with `caplog` and the `headers = {}` stand-ins.
- [ ] Existing JSON response bodies are unchanged; review diff shows no payload key added for `request_id`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_errors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Page request ids and errorText
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_workspace_1.py -->
<!-- frozen: pod-inspector/jsonlog.py, aws-assist-ui/app.py, aws-assist-ui/Dockerfile, .dockerignore, aws-assist-ui/requirements.txt, requirements-dev.txt, README.md, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py -->

**Goal:** Page API failures carry the response `X-Request-Id` as `error.request_id`, and every API error display uses `errorText(error)` to append `(request <id>)`.

**Changes:**
- `aws-assist-ui/index.html`:
  - At the top of the script, add pure `function errorText(error)`: return `error.message` when `error.request_id` is absent or empty; otherwise return `` `${error.message} (request ${error.request_id})` ``. Guard `error.message` with `String(error && error.message || error || "")`.
  - In `api(path, options)`, after the response is received and before throwing for a non-OK response, read `const requestId = response.headers.get("X-Request-Id");`. Keep the existing `Error` message from the server `error` field and `.status`. If `requestId` is non-empty, set `error.request_id = requestId`; otherwise do not add the property. Do not read or write the id in any JSON body.
  - Replace every API error display that currently assigns `<error>.message` to a `textContent` with `errorText(<error>)`. This includes at least the `#ask-status` display used by the tutor ask flow and any other status element that renders an API failure. Do not change the tutor/tab layout or DOM ids.
- `tests/test_aws_assist_workspace_1.py`: extend the file:
  - `test_error_text_appends_request_id`: use `_node` imported from `tests/test_aws_assist_ui_app.py`; assert `errorText({message: "boom", request_id: "abc12345"})` yields `"boom (request abc12345)"`, and absent/empty `request_id` yields `"boom"`.
  - `test_api_copies_x_request_id_header_on_error`: use `_node` with a self-invoking async expression that stubs `globalThis.fetch` to return a `Response` with status 400, JSON body `{"error": "bad"}`, and header `X-Request-Id: abc12345`; call `await api("/x")`, catch the thrown error, and print a JSON line containing `message`, `status`, and `request_id`. The test asserts that JSON line has `message == "bad"`, `status == 400`, and `request_id == "abc12345"`. Add a second case with no header and assert `request_id` is absent from the JSON.
  - `test_index_error_displays_use_error_text`: read `aws-assist-ui/index.html`, assert at least two occurrences of `errorText(` in error display assignments, and assert no `.textContent = error.message` or `.textContent = err.message` remains. Do not assert against unrelated non-error message text.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py::test_error_text_appends_request_id` proves the pure `errorText` formatting.
- [ ] `::test_api_copies_x_request_id_header_on_error` proves `api()` copies a non-empty `X-Request-Id` header onto the thrown error and leaves it absent when the header is missing.
- [ ] `::test_index_error_displays_use_error_text` proves the page’s API error displays call `errorText` rather than raw `.message`.
- [ ] Review diff confirms no JSON response shape, route, tab layout, or DOM id changes.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: README Logs and handoff verification
<!-- phase: 4 -->
<!-- targets: README.md, tests/test_aws_assist_workspace_1.py -->
<!-- frozen: pod-inspector/jsonlog.py, aws-assist-ui/app.py, aws-assist-ui/index.html, aws-assist-ui/Dockerfile, .dockerignore, aws-assist-ui/requirements.txt, requirements-dev.txt, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py -->

**Goal:** The root README documents the JSON log format and the `kubectl logs` lookup command, and the full Python suite passes with the result recorded in the phase handback.

**Changes:**
- `README.md`: add a `## Logs` section. It must state that AWS assist UI and the shared `pod-inspector/jsonlog.py` write one JSON object per line to stdout; list the fields `ts`, `level`, `service`, `logger`, `msg`, `request_id`, `method`, `path`, `status`, `duration_ms`, `error`, `traceback`; state that a request log has `msg` `"request"` and a page error shows `(request <id>)`; and include the exact fenced command:
  ```bash
  kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>
  ```
- `tests/test_aws_assist_workspace_1.py`: add `test_readme_logs_documents_format_and_lookup`. Read the repository root `README.md`, assert it contains `## Logs`, each field name, `msg` `"request"`, `(request <id>)`, and the exact command string `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
- Run `python -m pytest -q` and record the exact result in the phase handback/build log.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_1.py::test_readme_logs_documents_format_and_lookup` proves the README documents the JSON format and the lookup command.
- [ ] `tests/test_aws_assist_workspace_1.py` covers jsonlog, request-id, access-log, page `errorText`, image-context, and README behaviours.
- [ ] `python -m pytest -q` passes and the exact result is recorded in the phase handback.
- [ ] Existing tests pass, including the updated image and errors tests.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_1.py -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Replacing all root logging handlers in `jsonlog.setup()` could hide pytest’s `caplog` if `main()` is exercised with the real setup. Phase 2’s startup test monkeypatches `jsonlog.setup`, and Phase 1’s fixture restores root handlers.
- `_send` could accidentally call `_access_log` twice if the existing code path already calls it. Phase 2’s “exactly one `msg == "request"` record” test catches this.
- Existing error tests may still read stderr from the removed `traceback.print_exc()`. Phase 2 updates the four named tests and runs the whole `tests/test_aws_assist_ui_errors.py` file.
- The `.dockerignore` allow-list test is order-sensitive. Phase 1 inserts exactly one line after `!pod-inspector/aws.py` and runs the updated image test.
- Node extraction for `api()` could be fragile. Phase 3 reuses the existing `_node` helper and keeps a separate source assertion for error displays.

## Open questions
- `JsonFormatter` constructor signature is assumed to be `__init__(self, service: str)`; the spec only names the class. The plan uses that signature only through `setup()` and Phase 1 tests.
- `REQUEST_ID_RE` is assumed to be a compiled `re.Pattern`; tests use `.fullmatch()`.
- The exact history-store 503 route is not restated in the facts. Phase 2 reuses the existing `_post_learner` helper and `PsycopgCreateStore` from `tests/test_aws_assist_ui_errors.py` rather than inventing a route.
- `jsonlog.setup()` is assumed to replace all root handlers to guarantee one JSON line. Phase 1 restores handlers in its fixture.
- The page test helper `_node` is assumed to be importable from `tests/test_aws_assist_ui_app.py`; Phase 3 reuses it rather than duplicating its extraction logic.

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

