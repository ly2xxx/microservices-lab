# Build log: 054-aws-assist-workspace-piece-1-json

## Phase 1: Shared JSON logging and image context

- Status: built. Files: `pod-inspector/jsonlog.py`, `aws-assist-ui/Dockerfile`, `.dockerignore`, `tests/test_aws_assist_ui_image.py`, `tests/test_aws_assist_workspace_1.py`.
- `jsonlog.setup(service)` puts one stdout handler with `JsonFormatter` on the root logger at INFO; `JsonFormatter` writes `ts`, `level`, `service`, `logger`, `msg` and any request/error fields; `new_request_id()`; `REQUEST_ID_RE`. The UI image copies it to `/app/jsonlog.py`; `.dockerignore` allows exactly that file.
- Verify: `python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context -v`: passed (the whole image test file: 14 passed with the new tests).
- Deviations: none.

## Phase 2: Request ids, access logs, and error fields

- Status: built. Files: `aws-assist-ui/app.py`, `tests/test_aws_assist_workspace_1.py`, `tests/test_aws_assist_ui_errors.py`.
- `_dispatch` takes a valid incoming `X-Request-Id` or a new one; `_send` returns it on every response; `_access_log` writes one JSON `"request"` line (INFO, WARNING for 4xx, ERROR for 5xx; path only) and still fills the tests' `access_log` lists; a caught exception puts `error` and `traceback` on that line (no `print_exc`), and one that happens after the response started gets its own ERROR line; `main()` calls `jsonlog.setup("aws-assist-ui")` and logs the startup line. JSON bodies are unchanged.
- Verify: `python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_errors.py -v`: 29 passed. Whole Python suite: 1288 passed.
- Real check: the app run from the repository; `GET /missing?token=secret` answered 404 with `X-Request-Id`, and stdout had only JSON lines: the startup line, a WARNING `request` line with that id, path `/missing` (no query) and `duration_ms`, and an INFO line reusing the incoming id `trace-abc12345`.
- Deviations: the exception handling is one `except Exception` branch that picks 503 (a `psycopg.Error`) or 500, so the stand-ins in `tests/test_aws_assist_ui_errors.py`, which call `Handler._dispatch` directly, need no new method; a failure after the response started logs its own ERROR line (it has no access line to carry the error). `test_dispatch_after_response_started_logs_only` reads that record through `caplog` (as the two named route tests do) besides getting `headers = {}`. The plain stderr access line is gone: production logs only JSON.

## Phase 3: Page request ids and errorText

- Status: built. Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_workspace_1.py`.
- Pure `errorText(error)`; `api()` copies a non-empty `X-Request-Id` header onto the thrown error as `request_id`; the error displays (quiz result, ask status, learner panel, add-learner, login error, the graph's error banner) use `errorText`.
- Verify: `python -m pytest tests/test_aws_assist_workspace_1.py -v`: 18 passed. Whole Python suite: 1291 passed.
- Real check in Chromium (admin login through the form, then adding an invalid learner name): the page shows `invalid name (request 1df0138a…)`, the same id as the response's `X-Request-Id`; no page errors.
- Deviations: the graph request (a direct `fetch` in `load()`) also copies the header, so its error banner shows the id too. The logout-failure line keeps `"Log out failed: " + failure.message`: the frozen `tests/test_aws_assist_accounts_4.py::test_logout_failure_keeps_the_page_and_says_so` pins that exact text. The `api()` test runs `api` in its own node process with stand-ins (the page script's own `document` check prevents redefining it in the same script).

## Phase 4: README Logs and handoff verification

- Status: built. Files: `README.md`, `tests/test_aws_assist_workspace_1.py`.
- A `## Logs` section (before Prerequisites): the JSON line, its fields, that every response carries `X-Request-Id` and the page shows `(request <id>)`, and `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
- Verify: `python -m pytest tests/test_aws_assist_workspace_1.py -v`: 19 passed; `python -m pytest -q`: 1292 passed, 3 warnings.
- Deviations: none.

## Review follow-up (phase 2 targets)

- A failure after the response started logs its ERROR line with the request's `request_id`, `method`, `path` and `duration_ms` beside `error` and `traceback` (its access line had already gone out with the response's status, so this is the one place the failure can be told). New test `test_failure_after_response_started_names_the_request`; `test_every_response_has_request_id` now reads the history-store 503's header and body.
- `python -m pytest tests/test_aws_assist_workspace_1.py tests/test_aws_assist_ui_errors.py -q`: 34 passed.

## Review follow-up (phase 3 targets)

- The special-case messages keep the request id: "duplicate learner" (409) and "invalid credentials" (401) go through `errorText` with the error's `request_id`, and the logout failure appends ` (request <id>)` after the pinned `"Log out failed: " + failure.message`. The `api()` test also covers an empty `X-Request-Id`; new test `test_special_case_error_texts_keep_the_request_id`.
- `python -m pytest -q`: 1294 passed.
