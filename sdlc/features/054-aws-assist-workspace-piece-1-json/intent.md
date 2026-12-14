<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,intent.md@c676e27 -->
# Intent: JSON logs and request ids in the AWS assist UI

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
When the AWS assist UI fails, the page does not give the operator a request identifier, and the server's request and error logging is not one structured JSON line per request. Developers diagnosing a failure in `kubectl logs` cannot reliably connect the page error to that request, its status, duration, or traceback. This costs time and makes incidents harder to hand off.

## Outcome
A failure on the page names a request id, and `kubectl logs` shows that request as one JSON line, with its traceback for errors. AWS assist UI requests use a valid incoming `X-Request-Id` or a generated one, return it in the `X-Request-Id` response header on every response, log it with the request fields at the appropriate level, and keep JSON bodies unchanged—the request id travels only in the header. The shared stdlib-only logging code lives in `pod-inspector/jsonlog.py`, the AWS assist UI server uses it in `aws-assist-ui/app.py`, the page's pure `errorText` logic in `aws-assist-ui/index.html` shows request ids, and the README's Logs section explains the format and lookup command.

## Done when
- `pod-inspector/jsonlog.py` provides `setup(service)`, `new_request_id()`, and `REQUEST_ID_RE`, sends root INFO logging to stdout through `JsonFormatter` with the specified fields, and is copied into the AWS assist UI image without a new dependency, setting, secret, or log file.
- Every AWS assist UI request takes a valid incoming `X-Request-Id` or a new one, returns `X-Request-Id` on every response, and emits one access JSON line with `msg` `"request"`, `request_id`, `method`, `path`, `status`, and `duration_ms` at INFO/WARNING/ERROR; errors log `error` and `traceback` instead of `print_exc`, JSON bodies do not change (the request id travels only in the `X-Request-Id` header), test `access_log` lists still receive `"<METHOD> <path> <status>"`, and no query string, header value, token, password, cookie, or request body is logged (paths only).
- The page's `api()` copies the response's `X-Request-Id` header onto the thrown error as `request_id`, `errorText(error)` returns the message plus `(request <id>)` when present, and the error displays use `errorText`; JSON bodies are not used to carry the id.
- README `## Logs` documents the JSON line format and `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.
- `tests/test_aws_assist_workspace_1.py` covers this piece, and `python -m pytest -q` is run and its result logged.
- The existing tests still pass.

## Not in scope
This does not cover the other AWS assist workspace pieces, logging changes in `pod-inspector/app.py` or `aws-assist-tools/server.py`, a log collector or retention system, log files, new dependencies, settings, or secrets, or any change to the tutor/tab layout beyond the error display and request-id flow described here. It also leaves JSON response bodies unchanged; the request id is carried only in the `X-Request-Id` header.

## Open questions
- **README location:** the design says README `## Logs`; assume the repository root `README.md`, since that is where cross-service operational docs live.
- **Page error field:** the design says `api()` copies the response's `X-Request-Id` header onto the thrown error and `errorText` reads it; assume the page error carries it as `request_id` while the UI text renders `(request <id>)`.
- **Changed in this revision:** the request id now travels only in the `X-Request-Id` response header; JSON bodies and their exact assertions remain unchanged, and the page reads the id from that header rather than from a body field.

## Read with this
The idea names these files. Follow them where they are more exact than this intent.
- `docs/aws-assist-workspace.md`

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-workspace.md#rules-for-every-piece`
- `docs/aws-assist-workspace.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-workspace.md#piece-1`

