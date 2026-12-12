<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#piece-1@2eade43 -->
# Intent: AWS assist learner token reset

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins managing AWS assist learners need a way to issue a fresh token when a learner’s token is lost or exposed. Without it, the old credential keeps working or a disabled learner stays locked out, which forces manual workarounds and weakens access control.

## Outcome
An admin can reset a learner’s token from the AWS assist page or the MCP server, the old token stops working immediately, the learner is re-enabled, and the new token is shown once. The change belongs in `aws-assist-ui/` and `aws-assist-mcp/`.

## Done when
- `Store.reset_token(name)` is implemented for `Store`, `MemoryStore`, and `PostgresStore`: resetting issues a new token stored only as SHA-256, makes the old token fail, re-enables a disabled learner, and returns `None` for an unknown name.
- `POST /api/admin/learners/<name>/token` returns `200 {"name", "token", "disabled": false}` for an admin, `404` for an unknown learner, `403` for a learner, `401` without a login, and `503` without a store; the new route appears in `aws-assist-ui/README.md`’s `## Routes` table.
- Every learner row, including disabled rows, has a “New token” button that confirms, shows the one-time token in `#learner-token` via `tokenMessage(name, token)`, and redraws the row as enabled.
- `aws-assist-mcp` exposes `reset_learner_token(name) -> dict` calling the new route, documents it in the README tool table, and its pinned tests expect six tools.
- A new `tests/test_aws_assist_accounts_1.py` covers the `MemoryStore` reset behavior, the route’s `200/404/403/401`, `tokenMessage`, and the MCP tool against the real handler.
- The existing tests still pass.

## Not in scope
Other account-management pieces beyond token reset, token expiry or rotation policy, audit logging, changes to the existing login scheme or token storage format, new dependencies/settings/secrets/environment variables, a Postgres-backed test setup, and UI changes outside the learner-row button and token message.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-accounts.md#rules-for-every-piece`
- `docs/aws-assist-accounts.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-accounts.md#piece-1`

