<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#piece-1@169d93e -->
## Summary
The AWS assist UI will emit one JSON log line per request and use a validated `X-Request-Id` on every response, in error bodies, and in the page’s error text. Operators can match a page failure to the request in `kubectl logs` through the shared stdlib-only `pod-inspector/jsonlog.py`.

## Behaviour
1. Given `pod-inspector/jsonlog.py` and a call to `setup("aws-assist-ui")`, when a root `INFO` record is emitted, then stdout contains one JSON object with `ts` in UTC RFC 3339 with milliseconds, `level` `"INFO"`, `service` `"aws-assist-ui"`, `logger`, and `msg`.
2. Given a log record is emitted with any of `request_id`, `method`, `path`, `status`, `duration_ms`, `error`, or `traceback` passed as `extra`, when `JsonFormatter` formats it, then each supplied key appears in the JSON line with its value.
3. Given `jsonlog.setup("aws-assist-ui")` has run, when a `WARNING` or `ERROR` record is emitted, then its JSON line has `level` `"WARNING"` or `"ERROR"` respectively and no log file is created.
4. Given `new_request_id()` is called, when it returns, then the value is a 32-character lowercase hexadecimal string matching `REQUEST_ID_RE`.
5. Given an AWS assist UI request with no `X-Request-Id`, when it receives a response, then the response has an `X-Request-Id` matching `^[A-Za-z0-9-]{8,64}$` and the same id appears in that request’s access log line.
6. Given an AWS assist UI request with a valid `X-Request-Id`, when it receives a response, then the response’s `X-Request-Id` equals the incoming value and the access log line uses it.
7. Given an AWS assist UI request with an invalid `X-Request-Id` (wrong length or a character outside `[A-Za-z0-9-]`), when it receives a response, then the response’s `X-Request-Id` matches the valid pattern and differs from the invalid value.
8. Given any AWS assist UI response, including a 404, 405, 401, 503, or 500, when it is sent, then it includes an `X-Request-Id` header.
9. Given a completed AWS assist UI request, when the access log line is emitted, then the JSON line has `msg` `"request"`, `request_id`, `method`, `path` without a query string, `status`, and a non-negative numeric `duration_ms`.
10. Given a completed request with status below 400, when the access log line is emitted, then its `level` is `"INFO"`.
11. Given a completed request with status 400 through 499, when the access log line is emitted, then its `level` is `"WARNING"`.
12. Given a completed request with status 500 or higher, when the access log line is emitted, then its `level` is `"ERROR"`.
13. Given a request whose URL has a query string and whose headers or body contain token, password, cookie, or other secret values, when access and error logs are emitted, then no logged JSON line contains those values and the logged `path` is the request path only.
14. Given `self.server.access_log` is a list, when a request completes, then that list receives exactly `"<METHOD> <path> <status>"` with the path excluding any query string.
15. Given `_dispatch` handles an exception, when it logs the failure, then an `ERROR` JSON line carries `error` as the exception class and `traceback` containing the traceback, and the traceback is not emitted by `print_exc` outside the JSON line.
16. Given a request produces a JSON error response, when the body is parsed, then it retains the existing `error` value and adds `request_id` equal to the response’s `X-Request-Id`.
17. Given a history store error, when `_dispatch` sends its 503, then the body is `{"error": "history store error: <Class>", "request_id": "<id>"}`.
18. Given an unexpected exception, when `_dispatch` sends its 500, then the body is `{"error": "internal error: <Class>", "request_id": "<id>"}`.
19. Given `main()` starts the AWS assist UI, when startup logging runs, then stdout contains one JSON `INFO` line with `service` `"aws-assist-ui"` and `msg` `"aws-assist-ui listening on port <n>"`.
20. Given the AWS assist UI image build inputs, when the Dockerfile and `.dockerignore` are inspected, then `pod-inspector/jsonlog.py` is copied to `/app/jsonlog.py` and allowed in the build context.
21. Given the change, when dependency files, deployment manifests, and runtime files are inspected, then `jsonlog` adds no new dependency, setting, secret, or log file.
22. Given an `Error` with message `"boom"` and `request_id` `"abc12345"`, when `errorText(error)` is called, then it returns `"boom (request abc12345)"`.
23. Given an `Error` with no `request_id` or an empty one, when `errorText(error)` is called, then it returns only the error message.
24. Given `api(path, options)` receives a JSON error body with `error` and `request_id`, when it throws, then the thrown error has the body’s `error` as its message, the HTTP status as `.status`, and the body’s `request_id` as `.request_id`.
25. Given `api(path, options)` receives a JSON error body without a `request_id`, when it throws, then the thrown error still has its message and `.status` and `errorText` returns only the message.
26. Given `aws-assist-ui/index.html`, when its user-visible API error display code is inspected, then it renders errors through `errorText(error)`.
27. Given repository root `README.md`, when it is inspected, then it has a `## Logs` section documenting the JSON line format and the exact command `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
28. Given the repository, when `python -m pytest -q` runs, then `tests/test_aws_assist_workspace_1.py` passes, the existing tests still pass, and the run result is recorded in the build log.

## Interfaces
**`pod-inspector/jsonlog.py` (new)**
```python
REQUEST_ID_RE: re.Pattern[str]  # matches ^[A-Za-z0-9-]{8,64}$

def setup(service: str) -> None
def new_request_id() -> str

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str
```

**`aws-assist-ui/app.py`**
```python
def make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)

    class Handler(BaseHTTPRequestHandler)
        def _dispatch(self, method: str) -> None
        def _send(self, status: int, payload, content_type=..., extra_headers=None) -> None
        def _access_log(self, path: str, status: int) -> None
        def log_message(self, format: str, *args) -> None

def main() -> None
```
- `_send` adds `X-Request-Id` to every response.
- `_access_log` keeps appending `"<METHOD> <path> <status>"` to `self.server.access_log` when that is a list, and emits the JSON access line.
- `_dispatch` logs exceptions at `ERROR` with `error` and `traceback` instead of `print_exc`.
- Every JSON error body adds `"request_id": "<id>"`; the 503 body is `{"error": "history store error: <Class>", "request_id": "<id>"}` and the 500 body is `{"error": "internal error: <Class>", "request_id": "<id>"}`.
- `main()` calls `jsonlog.setup("aws-assist-ui")` and logs the startup line.

**`aws-assist-ui/index.html`**
```javascript
function errorText(error)
function api(path, options)
```
- `api` copies a JSON error body’s `request_id` onto the thrown `Error` as `.request_id`.
- `errorText(error)` returns the message plus `" (request <id>)"` when `.request_id` is present.
- The page’s user-visible API error displays call `errorText`.

**`README.md`**
- Add a `## Logs` section documenting the JSON line format and `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.

**`aws-assist-ui/Dockerfile` and `.dockerignore`**
- `aws-assist-ui/Dockerfile` copies `pod-inspector/jsonlog.py` to `/app/jsonlog.py`.
- `.dockerignore` allows `pod-inspector/jsonlog.py` in the AWS assist UI build context.

**`tests/test_aws_assist_workspace_1.py` (new)**
- New test module covering this piece.

## Out of scope
This change does not cover other AWS assist workspace pieces, logging changes in `pod-inspector/app.py` or `aws-assist-tools/server.py`, a log collector or retention system, log files, new dependencies, settings, or secrets, or any tutor/tab layout change beyond the error display and request-id flow described here.

## Open questions
- README location: assume repository root `README.md`.
- Page error field: assume the thrown `Error` carries `request_id` and `errorText` renders ` (request <id>)` with one leading space.
- `REQUEST_ID_RE` Python type: the design gives the pattern but not whether it is a compiled regex or a string; assume `re.Pattern[str]`.
- `JsonFormatter` constructor: the design names the class but not its constructor; assume `JsonFormatter(service: str)`, used only by `setup`.
- `error` log value: assume the exception class name string, for example `"RuntimeError"`.
- `duration_ms`: assume integer milliseconds.
- Startup line: assume the existing bare print in `main()` is replaced by the JSON `INFO` log line so stdout remains one JSON object per line.
