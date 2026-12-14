<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#piece-1@c21d209 -->
## Summary
The AWS assist UI gains structured JSON logging with a per-request `X-Request-Id`, emitted by a shared stdlib-only `pod-inspector/jsonlog.py` and used by `aws-assist-ui/app.py`. Operators see `X-Request-Id` on every response, page errors include `(request <id>)`, and the root README documents the log format and lookup command.

## Behaviour
1. Given `pod-inspector/jsonlog.py` is used with `setup("aws-assist-ui")`, when a record at INFO or above is emitted to the root logger, then stdout receives one JSON object per line with `ts` as UTC RFC 3339 with milliseconds, `level`, `service`, `logger`, `msg`, and any supplied `request_id`, `method`, `path`, `status`, `duration_ms`, `error`, or `traceback` fields, and no log file is written.
2. Given `new_request_id()` is called, when it returns, then it returns a uuid4 hex string matching `REQUEST_ID_RE`.
3. Given an AWS assist UI request whose incoming `X-Request-Id` value fully matches `REQUEST_ID_RE`, when it is handled, then the response `X-Request-Id` equals that incoming value and the access line uses that same `request_id`.
4. Given an AWS assist UI request with a missing, empty, or invalid `X-Request-Id` value, when it is handled, then the server generates a new id with `new_request_id()`, returns it in `X-Request-Id`, and uses it in the access line.
5. Given any AWS assist UI request, when its response is sent, then the response includes an `X-Request-Id` header matching `REQUEST_ID_RE`, including on 2xx, 4xx, 5xx, authentication failures, 404, 405, graph 503/502, and history 503 responses.
6. Given any AWS assist UI request that returns a JSON body, when the response is sent, then the body shape and content are unchanged from the current routes and do not carry the request id; the id appears only in the `X-Request-Id` header.
7. Given an AWS assist UI request completes, when its access line is emitted, then there is exactly one JSON access line with `msg` `"request"`, `request_id`, `method`, `path`, `status`, and numeric `duration_ms`; `path` has no query string, and the line contains no header value, token, password, cookie, or request body.
8. Given an AWS assist UI access line, when its status is 2xx or 3xx then `level` is `INFO`, when 4xx then `WARNING`, and when 5xx then `ERROR`.
9. Given an exception caught by `Handler._dispatch`, when the 503 history-store or 500 internal-error response is sent, then the ERROR request line includes `error` as the exception class and `traceback` as the formatted traceback, and `traceback.print_exc()` is not used.
10. Given a test server with `httpd.access_log = []`, when an AWS assist UI request finishes, then the list receives exactly `"<METHOD> <path> <status>"` with no query string appended.
11. Given `main()` starts the AWS assist UI, when it initializes, then it calls `jsonlog.setup("aws-assist-ui")` and logs the existing startup text `aws-assist-ui listening on port <n>` as a JSON log line rather than printing it.
12. Given an `api(path, options)` call receives an error response with a non-empty `X-Request-Id` header, when it throws, then the thrown `Error` has `request_id` equal to that header and keeps its existing `status` and server `error` message; if the header is missing or empty, no `request_id` is added.
13. Given pure `errorText(error)`, when `error.request_id` is present and non-empty, then it returns the message followed by ` (request <id>)`; when `request_id` is absent or empty, then it returns only the message.
14. Given an existing place in `aws-assist-ui/index.html` renders an API error, when it displays the error, then it uses `errorText(error)` rather than the raw message alone.
15. Given the AWS assist UI image context, when Docker builds it, then `pod-inspector/jsonlog.py` is copied to `/app/jsonlog.py`, `.dockerignore` contains exactly one additional allow line `!pod-inspector/jsonlog.py`, and no new requirement, setting, secret, or log file is added.
16. Given the repository root `README.md`, when `## Logs` is read, then it documents the JSON line format and includes the lookup command `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
17. Given `tests/test_aws_assist_workspace_1.py`, when run without network access, then it covers the jsonlog, request-id, access-log, page `errorText`, image-context, and README behaviours, and the handoff log records the result of `python -m pytest -q`.
18. Given the full test suite, when `python -m pytest -q` runs, then it passes, with only `tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context` updated to expect the added `!pod-inspector/jsonlog.py` line.

## Interfaces
**`pod-inspector/jsonlog.py`**
- `REQUEST_ID_RE` — module-level pattern with value `^[A-Za-z0-9-]{8,64}$`.
- `class JsonFormatter` — formatter installed by `setup`, producing one JSON object per record with `ts`, `level`, `service`, `logger`, `msg`, and any supplied `request_id`, `method`, `path`, `status`, `duration_ms`, `error`, or `traceback`.
- `def setup(service: str) -> None`
- `def new_request_id() -> str`

**`aws-assist-ui/app.py`**
- `make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)` — unchanged signature; returns the `Handler` class as today, with request-id handling in `Handler`.
- `Handler._send(status, payload, content_type=..., extra_headers=None)` — unchanged signature; always adds `X-Request-Id`.
- `Handler._dispatch(method)` — unchanged signature; logs caught exceptions with `error` and `traceback` at ERROR and no `traceback.print_exc()`.
- `main() -> None` — unchanged signature; calls `jsonlog.setup("aws-assist-ui")` and logs the startup line.

**`aws-assist-ui/index.html`**
- `function api(path, options)` — unchanged call signature; the thrown `Error` gains `request_id: string` when the response has a non-empty `X-Request-Id` header.
- `function errorText(error) -> string` — new pure function at the top of the script; returns the message, plus ` (request <id>)` when `error.request_id` is present and non-empty.

**`aws-assist-ui/Dockerfile`**
- Add `COPY pod-inspector/jsonlog.py /app/jsonlog.py`.

**`.dockerignore`**
- Add exactly one line, `!pod-inspector/jsonlog.py`; do not allow the whole `pod-inspector/` folder.

**`README.md`**
- Add a `## Logs` section documenting the JSON line format and the lookup command.

**`tests/`**
- Add `tests/test_aws_assist_workspace_1.py`.
- Update `tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context` to include `!pod-inspector/jsonlog.py`.

## Out of scope
- Other AWS assist workspace pieces.
- Logging changes in `pod-inspector/app.py` or `aws-assist-tools/server.py`.
- Any log collector, retention system, or log files.
- New dependencies, settings, or secrets.
- Changes to HTTP routes, JSON response bodies, or JSON schemas.
- Any change to the tutor/tab layout beyond the error display and request-id flow described here.

## Open questions
- `JsonFormatter` is named but its constructor/`format` signature is not shown; assumption: it is a `logging.Formatter` subclass used only by `setup`.
- `REQUEST_ID_RE`’s concrete type is not shown; assumption: it is the module-level pattern used for a full match against header values.
- The design suggests `_t0` for the request start time but does not require it; assumption: a private attribute such as `_t0` may hold it and is not part of the public interface.
- The design requires one access line per request and also error fields; assumption: `error` and `traceback` are fields on the single ERROR request line, not a second log line.
- `main()`’s startup log text is not restated; assumption: `msg` is the existing `aws-assist-ui listening on port <n>` text.
- README location is not restated; assumption: the repository root `README.md`, as stated in the intent.
