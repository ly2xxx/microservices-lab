<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-2@c2eb90d -->
# Intent: AWS assist workspace piece 2 — JSON logs in the tools server and pod inspector

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators and tutors cannot reliably follow one tutor question across the AWS assist UI, the tools server and the pod inspector, and cannot collect the tools server and pod inspector logs as structured JSON. The tools server's plain uvicorn/access output and the pod inspector's plain access line carry no shared request id and use fields a collector cannot map, so troubleshooting costs manual log matching and loses the link between a question and its tool call.

## Outcome
The tools server and pod inspector emit the same JSON log records as the AWS assist UI, using the shared `pod-inspector/jsonlog.py` module extended with `tool` and `outcome`. A tutor question's request id is accepted by the tools client, passed to the tools server and shown on its tool record; pod inspector request records are JSON, query-free and carry the request id back to the caller. The tools server image ships the shared logging module so deployed logs have the same shape.

## Done when
- The shared JSON logger carries `tool` and `outcome`; the tools server writes one INFO `"tool"` record per MCP tool call with `tool`, `duration_ms`, `outcome` (`ok`/`error`, re-raising), and the incoming `X-Request-Id` when present (absent outside a request).
- The tools server's `__main__` sets up shared JSON logging and serves through uvicorn with `log_config=None` and `access_log=False` (confirmed by source check), so stdout is JSON lines only; its Docker image includes the shared `jsonlog.py`, and the existing Dockerfile contract test still passes.
- `mcptools.call_tool` forwards an optional request id as `X-Request-Id`, and `tutor.ask` supplies the current request's id, so a tutor question's id appears on the tools server's tool record.
- The pod inspector's `main` sets up shared JSON logging and logs its startup line; its access log is a JSON `"request"` record (method, query-free path, status, duration_ms, request_id), and it returns the valid/new `X-Request-Id`. The existing `test_access_log_omits_query_and_shows_method_path_status` is updated to read that record through `caplog` with the same path/status/no-query assertions.
- `tests/test_aws_assist_workspace_2.py` covers the tool record, the serving source check, the `mcptools` header and the pod inspector JSON record/header; the piece's whole Python suite is run with `python -m pytest -q` and its result is logged.
- The existing tests still pass.

## Not in scope
No new dependency, log file, setting or secret; no logging of query strings, sensitive header values, tokens, passwords, cookies or request bodies — request ids are the only header-derived value logged. No changes to tool semantics, endpoints, UI page layout or tab behaviour, or to pod inspector/tools server features beyond log records and request-id propagation. No deployment or manifest changes beyond shipping the shared logging module in the tools server image.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-workspace.md#rules-for-every-piece`
- `docs/aws-assist-workspace.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-workspace.md#done`
- `docs/aws-assist-workspace.md#piece-2`

