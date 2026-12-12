<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-3@3167b70 -->
## Summary
This change adds session-cookie authentication to `aws-assist-ui`: `POST /api/login` creates a time-limited session for a learner or admin, `POST /api/logout` deletes it, and requests authenticate by session cookie before falling back to Basic. It keeps Basic auth working for scripts and the MCP server, serves `/` without login, and adds the session store, login model, README routes, and the named test updates.

## Behaviour
1. Given a learner in the store, when `create_session(learner.id, False)` is called, then `session(returned_token)` returns `(learner, False)`.
2. Given the store, when `create_session(None, True)` is called, then `session(returned_token)` returns `(None, True)`.
3. Given no session exists for a token, when `session(token)` is called, then it returns `None`.
4. Given a session created more than `SESSION_SECONDS` ago, when `session(token)` is called, then it returns `None`.
5. Given a valid session, when `delete_session(token)` is called, then `session(token)` returns `None`.
6. Given a learner with a valid session, when `disable_learner(name)` is called, then `session(token)` returns `None`.
7. Given a learner with a valid session, when `reset_token(name)` is called, then `session(token)` returns `None`.
8. Given a learner and a store, when `POST /api/login` is sent with a valid `LoginRequest` for that learner, then the response is 200 `{"name": learner.name, "admin": false}`.
9. Given a learner and a store, when `POST /api/login` is sent with a valid `LoginRequest` for that learner, then the response has `Set-Cookie: aws_assist_session=<token>; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`.
10. Given `ASSIST_UI_TOKEN` and a store, when `POST /api/login` is sent with a valid `LoginRequest` for admin credentials, then the response is 200 `{"name": <submitted LoginRequest.name>, "admin": true}`.
11. Given `ASSIST_UI_TOKEN` and a store, when `POST /api/login` is sent with valid admin credentials, then the response has `Set-Cookie: aws_assist_session=<token>; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`.
12. Given a store, when `POST /api/login` is sent with an invalid `LoginRequest` (empty body, malformed JSON, missing required fields, extra fields, or empty `name`/`password`), then the response is 400 `{"error": "..."}`.
13. Given a store, when `POST /api/login` is rejected with 400, then the response has no `Set-Cookie` for `aws_assist_session`.
14. Given a store, when `POST /api/login` is sent with a well-formed `LoginRequest` with invalid credentials, then the response is 401 `{"error": "invalid credentials"}`.
15. Given a store, when `POST /api/login` is rejected with 401 invalid credentials, then the response has no `Set-Cookie` for `aws_assist_session`.
16. Given no history store, when `POST /api/login` is sent, then the response is 503 `{"error": "history store unavailable"}`.
17. Given a valid session cookie and `X-Requested-With: aws-assist-ui`, when `POST /api/logout` is sent, then the response is 200 `{"ok": true}`.
18. Given a valid session cookie and `X-Requested-With: aws-assist-ui`, when `POST /api/logout` is sent, then `session(token)` returns `None`.
19. Given a valid session cookie and `X-Requested-With: aws-assist-ui`, when `POST /api/logout` is sent, then the response's `Set-Cookie` for `aws_assist_session` has `Max-Age=0`.
20. Given a valid learner session cookie, when `GET /api/me` is sent, then the response is 200 `{"name": learner.name, "admin": false}`.
21. Given a valid admin session cookie, when `GET /api/me` is sent, then the response is 200 `{"name": null, "admin": true}`.
22. Given a valid session cookie and a conflicting Basic `Authorization`, when `GET /api/me` is sent, then the session identity is returned.
23. Given a valid learner Basic credential, when `GET /api/me` is sent, then the response is 200 `{"name": learner.name, "admin": false}`.
24. Given a valid admin Basic credential, when `GET /api/me` is sent, then the response is 200 `{"name": null, "admin": true}`.
25. Given a cookie-authenticated non-GET request without `X-Requested-With: aws-assist-ui`, when it is sent, then the response is 403 `{"error": "missing X-Requested-With"}`.
26. Given a Basic-authenticated non-GET request without `X-Requested-With: aws-assist-ui`, when it is sent to a protected route, then it is not rejected with `{"error": "missing X-Requested-With"}`.
27. Given no valid login and no `X-Requested-With: aws-assist-ui`, when a protected route is requested, then the 401 response includes `WWW-Authenticate: Basic realm="aws-assist-ui"`.
28. Given no valid login and `X-Requested-With: aws-assist-ui`, when a protected route is requested, then the 401 response has no `WWW-Authenticate` header.
29. Given `ASSIST_UI_TOKEN` is set, when `GET /` is sent with no credentials, then the response is 200 with the page body.
30. Given `ASSIST_UI_TOKEN` is set, when `GET /` is sent with wrong or malformed credentials, then the response is 200 with the page body.
31. Given `ASSIST_UI_TOKEN` is set and no login, when `GET /api/graph` is sent, then the response is 401 with `WWW-Authenticate: Basic realm="aws-assist-ui"`.
32. Given `aws-assist-ui/README.md`, when its `## Routes` table is read, then it has rows for `POST /api/login` and `POST /api/logout`.
33. Given the repository's offline test suite, when it is run, then all tests pass, with `tests/test_aws_assist_ui_app.py::test_root_and_api_graph_require_basic_auth_when_token_set` updated to expect `/` 200 with the page and `/api/graph` 401 with `WWW-Authenticate` without a login.

## Interfaces

**`aws-assist-ui/schema.sql`**
Add the `sessions` table with no row-level security:

```sql
CREATE TABLE IF NOT EXISTS sessions (
    token_sha256 text PRIMARY KEY,
    learner_id integer REFERENCES learners(id) ON DELETE CASCADE,
    admin boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CHECK (admin OR learner_id IS NOT NULL)
);
```

**`aws-assist-ui/store.py`**
Add `SESSION_SECONDS` and the session methods to `Store`, `MemoryStore`, and `PostgresStore`. `create_session` returns a `secrets.token_urlsafe(24)` token, stores only its SHA-256, expires it in `SESSION_SECONDS`, and deletes expired session rows.

```python
SESSION_SECONDS = 43200

class Store:
    def create_session(self, learner_id: int | None, admin: bool) -> str: ...
    def session(self, token: str) -> tuple[Learner | None, bool] | None: ...
    def delete_session(self, token: str) -> None: ...

    # Existing signatures; behaviour changes:
    def disable_learner(self, name: str) -> Learner | None: ...  # also deletes that learner's sessions
    def reset_token(self, name: str) -> tuple[Learner, str] | None: ...  # also deletes that learner's sessions

class MemoryStore(Store):
    def create_session(self, learner_id: int | None, admin: bool) -> str: ...
    def session(self, token: str) -> tuple[Learner | None, bool] | None: ...
    def delete_session(self, token: str) -> None: ...

class PostgresStore(Store):
    def create_session(self, learner_id: int | None, admin: bool) -> str: ...
    def session(self, token: str) -> tuple[Learner | None, bool] | None: ...
    def delete_session(self, token: str) -> None: ...
```

**`aws-assist-ui/models.py`**
Add `LoginRequest` with `extra="forbid"`:

```python
class LoginRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    # extra="forbid"
```

**`aws-assist-ui/app.py`**
Change `authenticate` to check a valid session cookie first, then Basic:

```python
def authenticate(settings, store, authorization, cookie=None) -> Auth
```

Add these routes in `Handler._handle(method)` before the existing non-GET 405 branch:

```text
POST /api/login
  body: LoginRequest
  200: {"name": str, "admin": bool}
       Set-Cookie: aws_assist_session=<token>; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200
  400: {"error": "..."}
  401: {"error": "invalid credentials"}
  503: {"error": "history store unavailable"}

POST /api/logout
  200: {"ok": true}
       Set-Cookie: aws_assist_session=<cleared>; Max-Age=0
```

**`aws-assist-ui/README.md`**
Add rows to the `## Routes` table for exactly `POST /api/login` and `POST /api/logout`.

**Tests**
Add `tests/test_aws_assist_accounts_3.py` for the criteria above. Update `tests/test_aws_assist_ui_app.py::test_root_and_api_graph_require_basic_auth_when_token_set` as described in criterion 33.

## Out of scope
- No login/logout form or any other page UI for session handling.
- No changes to the MCP server’s tools or its Basic-auth client.
- No new dependencies, settings, secrets, or environment variables.
- No password, OAuth, identity-provider, session-refresh, remember-me, or multi-device session features.
- No row-level security on the `sessions` table.

## Open questions
- The design does not state which `name` an admin login returns, and the `sessions` row stores no name. Assumed `POST /api/login` with admin credentials returns the submitted `LoginRequest.name` with `admin: true`, while a cookie-authenticated admin `GET /api/me` returns `{"name": null, "admin": true}`.
