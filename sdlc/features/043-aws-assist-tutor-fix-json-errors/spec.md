<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor-fix.md#fix,docs/aws-assist-tutor-fix.md#facts-the-plan-must-not-guess@71934af -->
## Summary
This change makes `aws-assist-ui` return JSON error bodies that name only the exception class for handled request errors, log the full traceback to the pod log, and bound Postgres connection attempts with a 10-second timeout. It also makes `up.sh` stamp the Deployment pod template with a Secret-derived SHA-256 annotation so a changed Secret restarts the pod, and documents the error/restart troubleshooting in the README. Existing successful responses and the existing no-`DATABASE_URL` 503 behavior are unchanged.

## Behaviour
1. Given a request whose history-store call raises a `psycopg.Error` before a response has started, when the handler processes it, then the response is HTTP 503 with JSON body `{"error": "history store error: <Class>"}`, where `<Class>` is the exception class's `__name__`.
2. Given a request whose history-store call raises a `psycopg.Error` before a response has started, when the response is produced, then the full traceback is written to stderr/pod log and the exception message does not appear in the response body.
3. Given a request with no `DATABASE_URL`, when a history route is called, then it still returns HTTP 503 JSON `{"error": "history store unavailable"}` unchanged.
4. Given a handled request raises an unexpected `Exception` other than `psycopg.Error` before a response has started, when the handler processes it, then the response is HTTP 500 with JSON body `{"error": "internal error: <Class>"}`, where `<Class>` is the exception class's `__name__`.
5. Given a handled request raises an unexpected `Exception` before a response has started, when the response is produced, then the full traceback is written to stderr/pod log and the exception message does not appear in the response body.
6. Given a response has already started (`_started` is true) when a handled request raises, then only the traceback is printed, no second response is attempted, and no exception is re-raised.
7. Given a `PostgresStore` operation opens a database connection, when `psycopg.connect` is called, then it receives `connect_timeout=CONNECT_TIMEOUT` with `CONNECT_TIMEOUT` set to 10 seconds, bounding an unreachable database to a 10-second failure instead of a hang.
8. Given an existing successful page or API request, when it is handled, then its response status and body are unchanged.
9. Given `up.sh` applies the Deployment with empty or non-empty token and database URL inputs, when the applied Deployment document is read, then its pod template has an `aws-assist-ui/secret-sha256` annotation whose value is 64 hex characters and does not contain `__SECRET_SHA256__`.
10. Given two `up.sh` runs whose `AWS_ASSIST_UI_TOKEN` inputs differ or whose database URL inputs differ, when their applied Deployment annotations are compared, then their `aws-assist-ui/secret-sha256` values differ.
11. Given two `up.sh` runs with identical `AWS_ASSIST_UI_TOKEN` and database URL inputs, when their applied Deployment annotations are compared, then their `aws-assist-ui/secret-sha256` values are identical.
12. Given an `up.sh` run with a non-empty raw token value, when the applied Deployment annotation is read, then the raw token value does not appear in the `aws-assist-ui/secret-sha256` annotation.
13. Given `up.sh` runs, when its standard output and standard error are captured, then the computed `secret_sha256` value is not printed.
14. Given `aws-assist-ui/README.md`, when it is read, then it has a `## Troubleshooting` section explaining that a 503 `history store error: <Class>` or 500 `internal error: <Class>` means the full traceback is in `kubectl logs -n aws-assist deploy/aws-assist-ui`, and that a redeploy restarts the pod when the Secret changes.
15. Given the existing test suite, when it is run, then no existing test fails.

## Interfaces

### `aws-assist-ui/app.py`
- Add top-level imports `psycopg` and `traceback`.
- `Handler._dispatch(self, method: str) -> None`: new method that calls `self._handle(method)` inside `try` and handles `psycopg.Error` and `Exception` as described in Behaviour.
- `Handler.__getattr__(self, name: str) -> Callable[[], None]`: returns `lambda: self._dispatch(name[3:])`.
- `Handler._started: bool`: new attribute set to `True` by `_send` before `send_response`.
- `Handler._send(self, status, payload, content_type=..., extra_headers=None)`: existing signature unchanged; it sets `_started` before `send_response`.

### `aws-assist-ui/store.py`
- Add module constant `CONNECT_TIMEOUT = 10` (seconds).
- `PostgresStore.__init__(self, url: str) -> None`: signature unchanged.
- `PostgresStore._apply_schema(self) -> None`: signature unchanged.
- `PostgresStore._tx(self, learner_id: int | None, admin: bool)`: signature unchanged.
- Both `psycopg.connect(...)` calls in `PostgresStore` pass `connect_timeout=CONNECT_TIMEOUT`.

### `aws-assist-ui/deploy/aws-assist-ui.yaml`
- Add under `spec.template.metadata.annotations`: `aws-assist-ui/secret-sha256: "__SECRET_SHA256__"`.

### `aws-assist-ui/deploy/up.sh`
- Add shell variable `secret_sha256` (string, 64 lowercase hex characters) computed from `token_b64` and `database_url_b64` with SHA-256.
- Extend the existing `sed` invocation with `-e "s|__SECRET_SHA256__|${secret_sha256}|g"`.
- Do not print `secret_sha256`.

### `aws-assist-ui/README.md`
- Add a `## Troubleshooting` section with the content specified in Behaviour item 14.

## Out of scope
- Changing the page or its existing `body.error` display.
- Changing routes beyond wrapping their error handling, or adding routes.
- Altering successful response bodies or the existing no-`DATABASE_URL` 503 behavior.
- Adding retries, fallbacks, or database connection behavior beyond the 10-second timeout.
- Changing how `db.sh` creates passwords or introducing a new secret-rotation process.
- Adding dependencies, settings, secrets, variables, or tests that read git history.

## Open questions
None.
