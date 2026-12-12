<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#piece-1@9683737 -->
## Summary
Admins can reset an AWS assist learner’s token from the AWS assist page or the MCP server. A reset issues a new one-time token, stores only its SHA-256, invalidates the old token, re-enables the learner, and returns `None` for an unknown name.

## Behaviour
1. Given a `MemoryStore` with a known learner and old token, when `reset_token(name)` is called, then it returns that learner with `disabled` false and a new token string different from the old token.
2. Given the token returned by `MemoryStore.reset_token(name)`, when `verify_token(name, token)` is called, then it returns the learner.
3. Given a learner whose token was reset by `MemoryStore.reset_token(name)`, when `verify_token(name, old_token)` is called, then it returns `None`.
4. Given a disabled learner in `MemoryStore`, when `reset_token(name)` is called, then `list_learners()` reports that learner with `disabled` false.
5. Given a name that is not an existing learner in `MemoryStore`, including an empty name, when `reset_token(name)` is called, then it returns `None`.
6. Given `MemoryStore.reset_token(name)` returns a token, when the learner’s stored token hash is read, then it equals the SHA-256 hex digest of the returned token and is not the token itself.
7. Given admin credentials and a known learner, when `POST /api/admin/learners/<name>/token` is called, then it returns `200` with JSON `{"name": <name>, "token": <new token>, "disabled": false}`, including when the learner was disabled.
8. Given admin credentials and a valid name with no matching learner, when `POST /api/admin/learners/<name>/token` is called, then it returns `404` with JSON `{"error": "learner not found"}`.
9. Given a learner’s name and token as credentials, when `POST /api/admin/learners/<name>/token` is called, then it returns `403` with JSON `{"error": "forbidden"}`.
10. Given no Authorization header, when `POST /api/admin/learners/<name>/token` is called, then it returns `401` with `WWW-Authenticate: Basic realm="aws-assist-ui"`.
11. Given no store is configured, when an admin calls `POST /api/admin/learners/<name>/token`, then it returns `503` with JSON `{"error": "history store unavailable"}`.
12. Given `aws-assist-ui/README.md`, when its `## Routes` table is read, then it contains an entry for `POST /api/admin/learners/<name>/token` documenting the admin `200`, unknown `404`, learner `403`, no-login `401`, and no-store `503` answers.
13. Given `tokenMessage(name, token)`, when called, then it returns exactly `New token for <name> (shown once, give it to them now): <token>`.
14. Given a learner row produced by `learnerRow()` for an enabled learner, when rendered, then it contains a button labelled `New token`.
15. Given a learner row produced by `learnerRow()` for a disabled learner, when rendered, then it contains a button labelled `New token`.
16. Given a learner’s `New token` button, when clicked, then `confirm` is called with exactly `Give <name> a new token? The old one stops working.`
17. Given the `New token` confirmation is cancelled, when the button handler continues, then no token-reset request is made and `#learner-token` is unchanged.
18. Given the `New token` confirmation is accepted, when the handler continues, then the page calls the existing `api(path, options)` helper with a `POST` to `/api/admin/learners/<name>/token`.
19. Given a successful token-reset response, when the page handles it, then `#learner-token` textContent equals `tokenMessage(name, token)`.
20. Given a successful token-reset response, when the page handles it, then that learner’s row is redrawn with `disabled: false`.
21. Given `reset_learner_token(name)` in `aws-assist-mcp/server.py`, when called against the real handler, then it sends `POST /api/admin/learners/<name>/token` and returns the response dict.
22. Given the MCP server’s tool list, when read, then it contains exactly six tools and includes `reset_learner_token`.
23. Given `aws-assist-mcp/README.md`, when its tool table is read, then it documents `reset_learner_token(name) -> dict`.
24. Given `tests/test_aws_assist_accounts_1.py`, when run offline, then it covers `MemoryStore` reset behavior, the route’s `200/404/403/401`, `tokenMessage`, and the MCP tool against the real handler.
25. Given the repository’s offline test suite, when run, then existing tests still pass and the two pinned MCP tests expect six tools.

## Interfaces
- `aws-assist-ui/store.py`:
```python
class Store:
    def reset_token(self, name: str) -> tuple[Learner, str] | None

class MemoryStore(Store):
    def reset_token(self, name: str) -> tuple[Learner, str] | None

class PostgresStore(Store):
    def reset_token(self, name: str) -> tuple[Learner, str] | None
```
`PostgresStore.reset_token` uses the approved statement: `UPDATE learners SET token_sha256 = %s, disabled = false WHERE name = %s RETURNING id, name, disabled, created_at`.

- `aws-assist-ui/app.py`:
```python
_TOKEN_RE = re.compile(r"/api/admin/learners/([a-z][a-z0-9-]{1,31})/token")
```
`POST /api/admin/learners/<name>/token` is handled in `_handle(method)` with the other admin POST routes.

- `aws-assist-ui/index.html`:
```javascript
function tokenMessage(name, token)
```
The function returns the exact text from criterion 13. The learner row’s button is labelled `New token`, and the row redraw uses the token-reset response with `disabled: false`.

- `aws-assist-mcp/server.py`:
```python
@server.tool()
def reset_learner_token(name: str) -> dict
```
The tool calls `_api("POST", "/api/admin/learners/<name>/token")`.

- `aws-assist-ui/README.md`: add `POST /api/admin/learners/<name>/token` to the `## Routes` table.
- `aws-assist-mcp/README.md`: add `reset_learner_token` to the tool table.
- `tests/test_aws_assist_accounts_1.py`: new test file covering the reset behaviour and route/tool cases named in the intent.
- `tests/test_aws_assist_mcp.py`: update the two pinned tool-list tests to expect six tools.

## Out of scope
Other account-management pieces beyond token reset; token expiry or rotation policy; audit logging; changes to the existing login scheme or token storage format; new dependencies, settings, secrets or environment variables; a Postgres-backed test setup; UI changes outside the learner-row `New token` button and the `#learner-token` message.

## Open questions
None.
