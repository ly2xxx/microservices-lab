<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-2@82a935f -->
## Summary
Admins become `learners` rows with `role = admin` and log in with their own name and token; `/api/me` reports a named admin without a `role` field, while the machine credential remains Basic-only and can no longer start a page session. Account creation/listing carries `role`, self disable/reset is blocked, sessions end on disable/reset/role change, and the first-admin/secure-cookie docs and deploy rules are updated.

## Behaviour
1. Given `schema.sql` is applied to a database with existing `learners`, when it completes, then every existing account has `role = 'learner'` and `role` is `text NOT NULL DEFAULT 'learner'` constrained by `CHECK (role IN ('learner','admin'))`.
2. Given `sessions` rows with `learner_id IS NULL`, when `schema.sql` is applied, then those rows are deleted.
3. Given `Store.create_learner("alice")`, when it returns, then the returned `Learner.role` is `"learner"` and a token is returned.
4. Given `Store.create_learner("alice", "admin")`, when it returns, then the returned `Learner.role` is `"admin"` and a token is returned.
5. Given `Store.create_learner` is called with a role other than `"learner"` or `"admin"`, including an empty string, when it is called, then it raises `ValueError` and creates no account.
6. Given a stored account with `role = "learner"` and its token, when `POST /api/login` is called with that name and token, then the response is `{"name": "<account name>", "admin": false}` with a session cookie, and the session is stored for the account id with `admin = false`.
7. Given a stored account with `role = "admin"` and its token, when `POST /api/login` is called with that name and token, then the response is `{"name": "<account name>", "admin": true}` with a session cookie, and the session is stored for the account id with `admin = true`.
8. Given the machine credential `settings.token`, when `POST /api/login` is called with any name and that token, then the response is `401 {"error": "invalid credentials"}` with no session cookie and no created session.
9. Given Basic credentials whose password equals `settings.token`, when `_check_credentials` is called, then it returns `Auth(learner=None, admin=True, valid=True)` before any account lookup.
10. Given the machine credential as Basic `admin:<settings.token>`, when `GET /api/me` is called, then the response is `{"name": null, "admin": true}`.
11. Given a cookie-authenticated named admin session, when `GET /api/me` is called, then the response is `{"name": "<account name>", "admin": true}` and contains no `role` key.
12. Given a cookie-authenticated learner session, when `GET /api/me` is called, then the response is `{"name": "<account name>", "admin": false}` and contains no `role` key.
13. Given a cookie-authenticated session whose account exists, is enabled, and whose current role matches the session’s admin flag, when `Store.session(token)` is called, then it returns `(account, role == "admin")`.
14. Given a cookie-authenticated session whose account has been disabled, when `Store.session(token)` is called, then it returns `None`.
15. Given a cookie-authenticated session whose account token has been reset, when `Store.session(token)` is called, then it returns `None`.
16. Given a cookie-authenticated admin session whose account role changes to `learner` through the existing account/store path, when `Store.session(token)` is called, then it returns `None`.
17. Given a session token whose account row no longer exists, when `Store.session(token)` is called, then it returns `None`.
18. Given an admin creates an account through `POST /api/admin/learners` with the `role` field omitted, when the operation succeeds and `GET /api/admin/learners` is called, then the new account row includes `"role": "learner"`.
19. Given an admin creates an account through `POST /api/admin/learners` with `"role": "admin"`, when the operation succeeds and `GET /api/admin/learners` is called, then the new account row includes `"role": "admin"`.
20. Given an admin creates an account through `POST /api/admin/learners` with a role other than `"learner"` or `"admin"`, when the request is handled, then the response is `400 {"error": "invalid role"}` and no account is created.
21. Given an admin lists accounts, when `GET /api/admin/learners` is called, then every returned account row includes a `"role"` value of either `"learner"` or `"admin"`.
22. Given the authenticated caller’s own account, when the existing disable-account route is called for that account, then the response is `409 {"error": "cannot change your own account"}` and the account remains enabled.
23. Given the authenticated caller’s own account, when the existing reset-token route is called for that account, then the response is `409 {"error": "cannot change your own account"}` and the account’s token is unchanged.
24. Given a learner stored in `PostgresStore`, when any store method returns that learner, then the returned `Learner.role` is the stored role.
25. Given the MCP `create_learner` tool is called without a role, when it succeeds, then the account is created with `"learner"`; given it is called with `"admin"`, when it succeeds, then the account is created with `"admin"`.
26. Given `up.sh` runs in dev with a token and cert ARN and applies the public Service, when the Deployment is rendered, then `ASSIST_UI_SECURE_COOKIE` is `"1"`.
27. Given the public Service is not applied, including production, no token, or a cert ARN without the full dev-plus-token public-Service condition, when `up.sh` renders the Deployment, then `ASSIST_UI_SECURE_COOKIE` is `"0"`.
28. Given `aws-assist-ui/README.md` is read, when checking the first-admin instructions, then it documents creating the first admin with the machine credential through port-forward and curl or through the MCP tool.
29. Given the repository’s offline pytest suite, when run without network access, secrets, or manual steps, then it passes.

## Interfaces
- `aws-assist-ui/schema.sql`
  - Add exactly: `ALTER TABLE learners ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'learner' CHECK (role IN ('learner','admin'))`
  - Add exactly: `DELETE FROM sessions WHERE learner_id IS NULL`
  - No other schema column or constraint changes are required by this piece.

- `aws-assist-ui/models.py`
  - `Learner` gains `role: str = "learner"`; existing fields `id`, `name`, `disabled`, and `created_at` remain unchanged.

- `aws-assist-ui/store.py`
  - `Store.create_learner(self, name: str, role: str = "learner") -> tuple[Learner, str]`; invalid `role` raises `ValueError`; both `MemoryStore` and `PostgresStore` honour the role.
  - `Store.session(self, token: str) -> tuple[Learner | None, bool] | None` keeps its signature but re-reads the account each call, returns `(account, admin)` only when the account exists, is enabled, and its current role matches the session’s admin flag, and otherwise ends and returns `None`.
  - `Store.create_session(self, learner_id: int | None, admin: bool) -> str` keeps its signature; page login always calls it with `account.id`.
  - `PostgresStore` selects and returns `role` wherever it returns a `Learner`, including `list_learners`, `learner_by_name`, `verify_token`, `disable_learner`, and `reset_token`.

- `aws-assist-ui/app.py`
  - `_check_credentials(settings: Settings, store: Store | None, name: str, password: str) -> Auth` checks the machine token first, returning `Auth(learner=None, admin=True, valid=True)` for Basic tool/MCP access, and otherwise returns `Auth(account, account.role == "admin", True)` for a valid account name/token.
  - `authenticate(settings: Settings, store: Store | None, authorization: str | None, cookie: str | None = None) -> Auth` keeps its signature.
  - `POST /api/login` keeps the existing name/password request body; a named account login returns `{"name": "<account name>", "admin": <role == "admin">}` with the session cookie; the machine token returns `401 {"error": "invalid credentials"}` with no cookie and no session.
  - `GET /api/me` returns `{"name": string | null, "admin": boolean}` and never includes `role`.
  - `POST /api/admin/learners` accepts an optional `"role"` field, defaulting to `"learner"`, and returns `400 {"error": "invalid role"}` for any other value.
  - `GET /api/admin/learners` adds `"role": "learner" | "admin"` to each existing account row.
  - The existing admin disable-account and reset-token routes return `409 {"error": "cannot change your own account"}` when the target account is the authenticated caller’s own account.

- `aws-assist-mcp/server.py`
  - MCP `create_learner(name: str, role: str = "learner")` accepts the optional role and passes it through to account creation; its existing return value is unchanged by this piece.

- `aws-assist-ui/deploy/up.sh`
  - The shell variable `secure_cookie` is `1` only when dev, a token, and a cert ARN together cause the public Service to be applied; otherwise it is `0`, and that value is rendered into `ASSIST_UI_SECURE_COOKIE`.

- `aws-assist-ui/README.md`
  - Document creating the first admin with the machine credential via port-forward plus curl, or via the MCP tool.

## Out of scope
- TypeScript page conversion, page redesign, and the piece-6 identity rework; `canExplain` stays as it is.
- Adding a `role` field to `/api/me`.
- Changing learner tutor access or adding a new admin history screen.
- A new public role-management endpoint or UI beyond account creation/listing and the existing account/store path.
- Public load-balancer or TLS changes beyond the piece-1 secure-cookie review.
- Multi-replica deploys, a bundler or framework, web fonts, and new Python dependencies.
- Pod inspector or LiteLLM console exposure changes.

## Open questions
- The exact paths and handler names for the existing disable-account and reset-token admin routes are not shown in Facts. Assumption: those routes keep their existing paths and only gain the self-account `409` response.
- How an existing account’s role changes after creation is not named. Assumption: role is set at creation, later changes use the existing account/store path, no new public role-update endpoint is added here, and session validation ends stale sessions.
- The MCP `create_learner` return type is not shown in Facts. Assumption: its existing return value is unchanged and only the optional `role` parameter is added.
- “README” is not tied to one file in Facts. Assumption: `aws-assist-ui/README.md` is the required README for the first-admin instructions.
