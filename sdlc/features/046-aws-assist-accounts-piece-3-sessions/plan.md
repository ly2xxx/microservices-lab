<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-3@a93cfb3 -->
## Approach
Add the session table and store methods first, then the login/logout API and README rows, then switch request authentication to cookie-first with the UI-header and challenge rules and open `GET /`; each phase adds only the tests needed for its slice and keeps Basic auth and existing routes working.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A session can be created for a learner or an admin, resolved to that identity, and deleted; expired sessions are rejected, and disabling a learner or resetting their token ends their sessions. | 1, 2, 3, 4, 5, 6, 7 | Phase 1 |
| `POST /api/login` accepts a valid `LoginRequest` and returns `{"name", "admin"}` with an `aws_assist_session` cookie (`HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`); malformed bodies are 400, invalid credentials are 401 `{"error": "invalid credentials"}`, and no history store is 503. | 8, 9, 10, 11, 12, 13, 14, 15, 16 | Phase 2 |
| `POST /api/logout` deletes the current session, returns `200 {"ok": true}`, and clears the cookie with `Max-Age=0`. | 17, 18, 19 | Phase 2 |
| A session cookie authenticates `/api/me`; a cookie-authenticated non-GET request without `X-Requested-With: aws-assist-ui` gets 403 `{"error": "missing X-Requested-With"}`, and a 401 carries `WWW-Authenticate` only when that header is absent. | 20, 21, 22, 25, 27, 28 | Phase 3 |
| Basic auth still works; `GET /` serves the page to anyone, whatever the credentials; `/api/graph` still requires a login; and the `## Routes` table in `aws-assist-ui/README.md` lists the new routes. | 23, 24, 26, 29, 30, 31, 32 | Phase 2 (README rows), Phase 3 (Basic, `/`, `/api/graph`, Basic non-GET header exemption) |
| The existing tests still pass. | 33 | Phase 3 updates the one pinned existing test; all phases keep relevant existing tests green. |

## Phase 1: Session store and schema
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/schema.sql, aws-assist-ui/store.py, tests/test_aws_assist_accounts_3.py -->
<!-- frozen: tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py -->

**Goal:** A `MemoryStore` session for a learner or admin can be created, resolved, expired, and deleted, and disable/reset removes that learner’s sessions.

**Changes:**
- `aws-assist-ui/schema.sql`: append exactly:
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
  Do not add row-level security.
- `aws-assist-ui/store.py`: add `SESSION_SECONDS = 43200` at module level. Add `create_session`, `session`, and `delete_session` to `Store`, `MemoryStore`, and `PostgresStore` with these exact signatures:
  ```python
  def create_session(self, learner_id: int | None, admin: bool) -> str: ...
  def session(self, token: str) -> tuple[Learner | None, bool] | None: ...
  def delete_session(self, token: str) -> None: ...
  ```
  Use `secrets.token_urlsafe(24)` for the token and `_hash(token)` as the stored key. Add `import secrets`, `import time`, `from datetime import datetime, timezone`, or `from http.cookies import CookieError, SimpleCookie` only if missing.
- `MemoryStore.__init__`: add `self._sessions: dict[str, tuple[int | None, bool, float]] = {}` keyed by token hash.
- `MemoryStore.create_session`: generate token, compute `now = time.time()`, delete every `_sessions` entry whose expiry `<= now`, store `(learner_id, admin, now + SESSION_SECONDS)`, return token.
- `MemoryStore.session`: hash the token; return `None` when missing; delete and return `None` when `expires_at <= time.time()`; return `(None, True)` when `admin`; otherwise look up `learner_id` in `_learners`, delete and return `None` if missing or `learner.disabled`, else return `(learner, False)`.
- `MemoryStore.delete_session`: `self._sessions.pop(_hash(token), None)`.
- `MemoryStore.disable_learner` and `MemoryStore.reset_token`: after the existing learner mutation, remove all `_sessions` entries whose stored `learner_id` matches the learner’s id.
- `PostgresStore.create_session`: generate token; inside `with self._tx(learner_id, admin) as cur:` execute `DELETE FROM sessions WHERE expires_at <= now()`, then `INSERT INTO sessions (token_sha256, learner_id, admin, expires_at) VALUES (%s, %s, %s, now() + (%s * interval '1 second'))` with `(_hash(token), learner_id, admin, SESSION_SECONDS)`; return token.
- `PostgresStore.session`: inside `with self._tx(None, True) as cur:` execute `SELECT learner_id, admin, expires_at FROM sessions WHERE token_sha256 = %s` with `(_hash(token),)`. If missing, return `None`. If `expires_at <= datetime.now(timezone.utc)`, call `delete_session(token)` and return `None`. If admin, return `(None, True)`. Otherwise load the learner by id by copying the exact learner column list and `Learner(...)` construction already used in `PostgresStore.learner_by_name`, changing only `WHERE name = %s` to `WHERE id = %s`; if missing or disabled, delete the session and return `None`; else return `(learner, False)`.
- `PostgresStore.delete_session`: inside `with self._tx(None, True) as cur:` execute `DELETE FROM sessions WHERE token_sha256 = %s` with `(_hash(token),)`.
- `PostgresStore.disable_learner` and `PostgresStore.reset_token`: keep the existing UPDATE SQL and parameter order exactly as pinned by `tests/test_aws_assist_accounts_1.py`; after `cur.fetchone()` returns a learner row, execute `DELETE FROM sessions WHERE learner_id = %s` with the learner id in the same transaction.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_schema_has_sessions_table_without_rls`: reads `aws-assist-ui/schema.sql`; asserts `CREATE TABLE IF NOT EXISTS sessions`, `token_sha256 text PRIMARY KEY`, `CHECK (admin OR learner_id IS NOT NULL)`, and no `ROW LEVEL SECURITY` in the sessions statement.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_create_session_for_learner_returns_identity`: create `MemoryStore`, `learner, _ = store.create_learner("alice")`, `token = store.create_session(learner.id, False)`; assert `store.session(token)[0].name == "alice"` and `store.session(token)[1] is False`. No server, no cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_create_session_for_admin_returns_admin`: `token = store.create_session(None, True)`; assert `store.session(token) == (None, True)`. No cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_session_unknown_returns_none`: assert `store.session("not-a-session") is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_expired_session_returns_none`: `monkeypatch.setattr("aws_assist_ui.store.SESSION_SECONDS", -1)` before `create_session`, then assert `store.session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_delete_session_removes_it`: create learner session, call `store.delete_session(token)`, assert `store.session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_disable_learner_ends_sessions`: create learner session, call `store.disable_learner("alice")`, assert `store.session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_memory_store_reset_token_ends_sessions`: create learner session, call `store.reset_token("alice")`, assert `store.session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_postgres_store_create_session_hashes_token_and_sets_expiry`: use a local fake `_tx`/cursor that records SQL and parameters; assert the token is not stored raw, the first execute deletes expired sessions, and the insert uses `_hash(token)`, `learner_id`, `admin`, and `SESSION_SECONDS`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_3.py tests/test_aws_assist_accounts_1.py tests/test_aws_assist_ui_store.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Login and logout API
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, aws-assist-ui/models.py, aws-assist-ui/README.md, tests/test_aws_assist_accounts_3.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_ui_store.py -->

**Goal:** `POST /api/login` creates a learner or admin session cookie and `POST /api/logout` deletes the presented session and clears the cookie.

**Changes:**
- `aws-assist-ui/models.py`: add:
  ```python
  from pydantic import BaseModel, ConfigDict, Field

  class LoginRequest(BaseModel):
      model_config = ConfigDict(extra="forbid")
      name: str = Field(min_length=1, max_length=64)
      password: str = Field(min_length=1, max_length=256)
  ```
  If the file already imports `BaseModel` and `Field`, extend that import instead of duplicating it.
- `aws-assist-ui/app.py`: add `import base64`, `from http.cookies import CookieError, SimpleCookie`, `from pydantic import ValidationError`, `from .models import LoginRequest` (match the file’s existing import style), and import `SESSION_SECONDS` from the store module.
- `aws-assist-ui/app.py`: add module-level helper:
  ```python
  def _session_token_from_cookie(header: str | None) -> str | None:
      if not header:
          return None
      cookie = SimpleCookie()
      try:
          cookie.load(header)
      except CookieError:
          return None
      morsel = cookie.get("aws_assist_session")
      return morsel.value if morsel is not None else None
  ```
- `aws-assist-ui/app.py`: in `Handler._handle(method)`, before the existing non-GET 405 branch, dispatch exactly `POST /api/login` to `self._login()` and `POST /api/logout` to `self._logout()`; compare `self.path.split("?", 1)[0]` so query strings do not affect routing.
- `aws-assist-ui/app.py`: add `Handler._login(self) -> None`:
  - If `self.store is None`, call `self._history_unavailable()` and return.
  - Call `body = self._read_json_body()`; if it returns `None`, return without sending another response.
  - Validate with `LoginRequest.model_validate(body)`; catch `ValidationError` and send `400 {"error": str(exc)}`.
  - Build `basic = base64.b64encode(f"{request.name}:{request.password}".encode("utf-8")).decode("ascii")`.
  - Call `auth = authenticate(self.settings, self.store, f"Basic {basic}")`.
  - If `not auth.valid`, send `401 {"error": "invalid credentials"}` with no `Set-Cookie`.
  - If `auth.admin`, call `token = self.store.create_session(None, True)`, payload `{"name": request.name, "admin": True}`.
  - Else call `token = self.store.create_session(auth.learner.id, False)`, payload `{"name": auth.learner.name, "admin": False}`.
  - Send `200` with the payload and `extra_headers=[("Set-Cookie", f"aws_assist_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}")]`.
- `aws-assist-ui/app.py`: add `Handler._logout(self) -> None`:
  - `token = _session_token_from_cookie(self.headers.get("Cookie"))`.
  - If `token is not None` and `self.store is not None`, call `self.store.delete_session(token)`.
  - Send `200 {"ok": true}` with `extra_headers=[("Set-Cookie", "aws_assist_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")]`.
- `aws-assist-ui/README.md`: add two rows to the existing `## Routes` table for exactly `POST /api/login` and `POST /api/logout`, matching the table’s existing column count and formatting.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_login_learner_returns_name_admin_false_and_cookie`: use the imported `server` fixture from `tests/test_aws_assist_ui_learners.py` with a fresh `MemoryStore`; create learner `alice` with `_create`; POST `/api/login` body `{"name": "alice", "password": <token>}`; assert 200, JSON `{"name": "alice", "admin": False}`, `Set-Cookie` matches `^aws_assist_session=([^;]+); HttpOnly; SameSite=Strict; Path=/; Max-Age=43200$`, and `store.session(<cookie-token>)` returns `alice`, `False`. The imported server fixture shuts down the HTTP server and joins its thread.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_login_admin_returns_submitted_name_admin_true_and_cookie`: settings token `admin-secret`; POST `/api/login` body `{"name": "admin-user", "password": "admin-secret"}`; assert 200 `{"name": "admin-user", "admin": True}`, the same cookie attributes, and `store.session(<cookie-token>) == (None, True)`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_login_bad_request_returns_400_without_cookie`: parametrize empty body, malformed JSON, missing `password`, extra field, empty `name`, and empty `password`; each request returns 400 and no `aws_assist_session` `Set-Cookie`. Use a local `_request` helper that returns `(status, headers, text)` and catches `urllib.error.HTTPError`; server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_login_invalid_credentials_returns_401_without_cookie`: create learner `alice`, POST `/api/login` with wrong password; assert 401 JSON `{"error": "invalid credentials"}` and no `aws_assist_session` `Set-Cookie`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_login_without_store_returns_503`: start server with `store=None`, POST `/api/login` with `{"name": "a", "password": "b"}`; assert 503 `{"error": "history store unavailable"}`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_logout_deletes_session_returns_ok_and_clears_cookie`: login a learner, extract cookie token; POST `/api/logout` with headers `Cookie: aws_assist_session=<token>` and `X-Requested-With: aws-assist-ui`; assert 200 `{"ok": true}`, `Set-Cookie` contains `aws_assist_session=;` and `Max-Age=0`, and `store.session(token) is None`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_logout_without_session_returns_ok_and_clears_cookie`: POST `/api/logout` with no cookie and the UI header; assert 200 `{"ok": true}` and cleared cookie. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_readme_routes_lists_login_and_logout`: read `aws-assist-ui/README.md`, extract the `## Routes` section up to the next `##`, and assert both `` `POST /api/login` `` and `` `POST /api/logout` `` appear as table cells. No cleanup.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_3.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Cookie authentication, header rule, and open page
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_ui_app.py -->
<!-- frozen: tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_mcp.py -->

**Goal:** A valid session cookie authenticates before Basic, cookie-authenticated non-GET requests require the UI header, 401 challenges are suppressed for UI requests, and `GET /` is public while `/api/graph` stays protected.

**Changes:**
- `aws-assist-ui/app.py`: change `authenticate` to:
  ```python
  def authenticate(settings: Settings, store: Store | None, authorization: str | None, cookie: str | None = None) -> Auth:
  ```
  At the start, if `store is not None` and `cookie is not None`, parse `_session_token_from_cookie(cookie)`; if a token is present and `store.session(token)` returns `(learner, admin)`, return `Auth(learner=learner, admin=admin, valid=True)`. Otherwise run the existing Basic-auth logic unchanged. Keep the default `cookie=None` so existing direct `authenticate(...)` tests keep working.
- `aws-assist-ui/app.py`: change `Handler._auth()` to pass `self.headers.get("Cookie")` as the new fourth argument to `authenticate`.
- `aws-assist-ui/app.py`: add `Handler._has_valid_session_cookie(self) -> bool`: return `False` when `self.store is None`; parse `_session_token_from_cookie(self.headers.get("Cookie"))`; return `token is not None and self.store.session(token) is not None`.
- `aws-assist-ui/app.py`: add `Handler._challenge_headers(self) -> list[tuple[str, str]]`: return `[]` when `self.headers.get("X-Requested-With") == "aws-assist-ui"`; otherwise return `[("WWW-Authenticate", 'Basic realm="aws-assist-ui"')]`.
- `aws-assist-ui/app.py`: in `Handler._handle(method)`, at the top before route dispatch, add:
  ```python
  path = self.path.split("?", 1)[0]
  if method != "GET" and path != "/api/login":
      if self._has_valid_session_cookie() and self.headers.get("X-Requested-With") != "aws-assist-ui":
          self._send(403, {"error": "missing X-Requested-With"})
          return
  ```
  This makes a cookie-authenticated `POST /api/logout` and any other cookie-authenticated non-GET require the UI header, while Basic-authenticated non-GET requests without a valid session cookie are not rejected.
- `aws-assist-ui/app.py`: replace every 401 response that currently adds `("WWW-Authenticate", 'Basic realm="aws-assist-ui"')` with `extra_headers=self._challenge_headers()`. This includes `_require_admin`, `_learner_only`, `_reader`, and any other protected-route 401. Do not add `WWW-Authenticate` to 403, 404, or 503 responses.
- `aws-assist-ui/app.py`: in the existing `GET /` branch of `Handler._handle`, remove only the authentication guard so the existing page response and security headers are returned without calling `_auth()` or any require helper. Leave the `/api/graph` branch unchanged so it still requires a login.
- `tests/test_aws_assist_ui_app.py`, test `test_root_and_api_graph_require_basic_auth_when_token_set`: update the existing assertions so `GET /` without a login returns 200 with the page body, and `GET /api/graph` without a login stays 401 with `WWW-Authenticate: Basic realm="aws-assist-ui"`. Use the file’s existing `_get` helper and assertion style. Do not change any other test in that file.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_cookie_auth_me_learner`: create learner, login, GET `/api/me` with `Cookie: aws_assist_session=<token>`; assert 200 `{"name": "alice", "admin": False}`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_cookie_auth_me_admin`: login admin, GET `/api/me` with the cookie; assert 200 `{"name": null, "admin": true}`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_cookie_auth_wins_over_conflicting_basic`: login learner, GET `/api/me` with both the learner cookie and admin Basic auth; assert 200 learner identity. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_basic_auth_still_works_on_me`: GET `/api/me` with learner Basic auth returns learner identity; GET `/api/me` with admin Basic auth returns `{"name": null, "admin": true}`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_cookie_non_get_without_ui_header_returns_403`: login learner, POST `/api/logout` with the cookie and no `X-Requested-With`; assert 403 `{"error": "missing X-Requested-With"}`, session still exists; repeat with the header and assert 200 plus session deletion. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_basic_non_get_without_ui_header_is_not_rejected`: POST `/api/admin/learners` with admin Basic auth, no cookie and no `X-Requested-With`; assert 201 and the created learner JSON, not 403 missing header. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_401_challenge_has_www_authenticate_without_ui_header`: GET `/api/graph` with no auth and no `X-Requested-With`; assert 401 and `WWW-Authenticate == 'Basic realm="aws-assist-ui"'`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_401_challenge_omits_www_authenticate_with_ui_header`: GET `/api/graph` with no auth and `X-Requested-With: aws-assist-ui`; assert 401 and no `WWW-Authenticate`. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_root_serves_page_without_credentials`: GET `/` with no auth; assert 200 and the page body. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_root_serves_page_with_wrong_and_malformed_credentials`: GET `/` with wrong Basic auth and with malformed `Authorization`; both return 200 and the page body. Server fixture cleanup.
- [ ] `tests/test_aws_assist_accounts_3.py`, `test_api_graph_still_requires_login`: GET `/api/graph` with no auth; assert 401 with the Basic challenge. Server fixture cleanup.
- [ ] `tests/test_aws_assist_ui_app.py`, `test_root_and_api_graph_require_basic_auth_when_token_set`: prove spec 31 and 33 as described above. Server fixture cleanup.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_3.py tests/test_aws_assist_ui_app.py tests/test_aws_assist_ui_learners.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Adding session `DELETE` to `PostgresStore.reset_token` or `disable_learner` could break the SQL pinned by `tests/test_aws_assist_accounts_1.py`; Phase 1’s Verify runs that existing test and requires keeping the existing UPDATE statement and parameter order unchanged.
- Exact `Set-Cookie` attribute order or missing `Max-Age` would fail Phase 2’s login/logout tests; those tests assert the full cookie string and the cleared cookie.
- The cookie-first auth change could accidentally let an invalid cookie skip Basic auth or let a valid cookie bypass the UI header; Phase 3’s `/api/me` conflict test and non-GET header tests catch both.
- Opening `GET /` could accidentally open `/api/graph`; Phase 3 runs the updated pinned app test plus the new `/api/graph` challenge tests.
- A generic non-GET header guard could reject Basic-authenticated scripts; Phase 3’s `test_basic_non_get_without_ui_header_is_not_rejected` proves Basic non-GET requests without a session cookie are still allowed.
- The admin-login name assumption could diverge from the spec open question; Phase 2’s admin login test pins the approved assumption exactly (`request.name` on login, `null` on cookie `/api/me`).

## Open questions
None unresolved. The spec’s assumption is followed: admin `POST /api/login` returns the submitted `LoginRequest.name` with `admin: true`, while a cookie-authenticated admin `GET /api/me` returns `{"name": null, "admin": true}`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/046-aws-assist-accounts-piece-3-sessions/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/046-aws-assist-accounts-piece-3-sessions`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

