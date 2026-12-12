<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-3@d0c6ca3 -->
## Approach
Add a session table and store methods first, then the login/logout API with a `LoginRequest` and cookie-first authentication, then the cross-site header/challenge and open-root rules. Reuse the existing handler, store, and test helpers; add no dependencies and update only the two existing tests that pin `/` behaviour.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A session can be created for a learner or an admin, resolved to that identity, and deleted; expired sessions are rejected, and disabling a learner or resetting their token ends their sessions. | 1-7 | 1 |
| `POST /api/login` accepts a valid `LoginRequest` and returns `{"name", "admin"}` with an `aws_assist_session` cookie (`HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`); malformed bodies are 400, invalid credentials are 401 `{"error": "invalid credentials"}`, and no history store is 503. | 8-16 | 2 |
| `POST /api/logout` deletes the current session, returns `200 {"ok": true}`, and clears the cookie with `Max-Age=0`. | 17-19 | 2 |
| A session cookie authenticates `/api/me`; a cookie-authenticated non-GET request without `X-Requested-With: aws-assist-ui` gets 403 `{"error": "missing X-Requested-With"}`, and a 401 carries `WWW-Authenticate` only when that header is absent. | 20-22, 25, 27-28 | 2, 3 |
| Basic auth still works; `GET /` serves the page to anyone, whatever the credentials; `/api/graph` still requires a login; and the `## Routes` table in `aws-assist-ui/README.md` lists the new routes. | 23-24, 26, 29-32 | 2, 3 |
| The existing tests still pass. | 33 | 1-3 |

## Phase 1: Session store and schema
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/schema.sql, aws-assist-ui/store.py, tests/test_aws_assist_accounts_3.py -->
<!-- frozen: tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_history.py, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py -->

**Goal:** A reviewer can create, resolve, expire and delete sessions in `MemoryStore` and `PostgresStore`, and disabling/resetting a learner removes their sessions.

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
  Do not add row-level security for `sessions`.
- `aws-assist-ui/store.py`:
  - Add `import secrets` and `import time`.
  - Add `SESSION_SECONDS = 43200` at module level.
  - Add to `Store`:
    ```python
    def create_session(self, learner_id: int | None, admin: bool) -> str: ...
    def session(self, token: str) -> tuple[Learner | None, bool] | None: ...
    def delete_session(self, token: str) -> None: ...
    ```
    Each raises `NotImplementedError` in the base class.
  - In `MemoryStore.__init__`, add `self._sessions: dict[str, tuple[int | None, bool, float]] = {}` keyed by `_hash(token)`; value is `(learner_id, admin, expires_at_epoch_seconds)`.
  - `MemoryStore.create_session(learner_id, admin) -> str`: delete entries where `expires_at <= time.time()`, generate `secrets.token_urlsafe(24)`, store `_hash(token)` with `time.time() + SESSION_SECONDS`, and return the token.
  - `MemoryStore.session(token) -> tuple[Learner | None, bool] | None`: look up `_hash(token)`. Remove and return `None` if missing or `expires_at <= time.time()`. If `admin` return `(None, True)`. Otherwise look up `learner_id` in `_learners`; remove and return `None` if missing or `learner.disabled`; else return `(learner, False)`.
  - `MemoryStore.delete_session(token) -> None`: pop `_hash(token)` from `_sessions`.
  - Extend `MemoryStore._end_sessions(learner_id)` to also remove every `_sessions` entry whose stored learner id equals `learner_id`.
  - `PostgresStore.create_session(learner_id, admin) -> str`: generate `token = secrets.token_urlsafe(24)`; inside `with self._tx(None, True) as cur:` execute `DELETE FROM sessions WHERE expires_at <= now()` then:
    ```sql
    INSERT INTO sessions (token_sha256, learner_id, admin, expires_at)
    VALUES (%s, %s, %s, now() + (%s * interval '1 second'))
    ```
    with parameters `(_hash(token), learner_id, admin, SESSION_SECONDS)`. Return `token`.
  - `PostgresStore.session(token) -> tuple[Learner | None, bool] | None`: inside `with self._tx(None, True) as cur:` execute:
    ```sql
    SELECT s.admin, l.id, l.name, l.disabled, l.created_at
    FROM sessions s
    LEFT JOIN learners l ON l.id = s.learner_id
    WHERE s.token_sha256 = %s AND s.expires_at > now()
    ```
    with `(_hash(token),)`. `fetchone()`; `None` -> return `None`; `row["admin"]` -> `(None, True)`; missing/disabled learner -> `None`; otherwise build `Learner` using the same row mapping already used by `learner_by_name`.
  - `PostgresStore.delete_session(token) -> None`: inside `with self._tx(None, True) as cur:` execute `DELETE FROM sessions WHERE token_sha256 = %s` with `(_hash(token),)`.
  - `PostgresStore.disable_learner(name)`: after the existing `UPDATE ... RETURNING` obtains the learner, execute `DELETE FROM sessions WHERE learner_id = %s` with the learner id inside the same `_tx` block, then return the learner.
  - `PostgresStore.reset_token(name)`: keep exactly one `cursor.execute(...)` call. Wrap the existing `UPDATE learners ... RETURNING` as a CTE named `updated`, add `cleared AS (DELETE FROM sessions WHERE learner_id IN (SELECT id FROM updated))`, and select the same learner columns from `updated`. Return the same `(Learner, new_token)` tuple as before.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_schema_has_sessions_table_without_rls`: read `aws-assist-ui/schema.sql` as text; assert the exact `CREATE TABLE IF NOT EXISTS sessions` block is present, and assert `"ALTER TABLE sessions ENABLE ROW LEVEL SECURITY"` is not in the lowercased text. No teardown.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_create_session_for_learner_returns_identity`: create `MemoryStore`, create learner `alice`, call `create_session(learner.id, False)`, assert `store.session(token) == (learner, False)`. No teardown.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_create_session_for_admin_returns_admin`: call `create_session(None, True)`, assert `store.session(token) == (None, True)`. No teardown.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_session_unknown_returns_none`: assert `MemoryStore().session("missing") is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_expired_session_returns_none(monkeypatch)`: import `store` as `store_module`; create a learner session, then `monkeypatch.setattr(store_module.time, "time", lambda: start + store_module.SESSION_SECONDS + 1)`; assert `store.session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_delete_session_removes_it`: create a learner session, call `delete_session(token)`, assert `session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_disable_learner_ends_sessions`: create learner, create session for `learner.id`, call `disable_learner(learner.name)`, assert `session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_memory_store_reset_token_ends_sessions`: create learner, create session for `learner.id`, call `reset_token(learner.name)`, assert `session(token) is None`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_postgres_store_create_session_hashes_token_and_sets_expiry`: use a `FakeCursor` whose `execute(sql, params)` appends `(sql, params)` and whose `fetchone()` is unused; monkeypatch `PostgresStore._tx` with a context manager yielding that cursor; call `token = PostgresStore("postgresql://unused").create_session(7, False)`; assert `_hash(token)` is in a captured `params`, `SESSION_SECONDS` is in the same or a captured `params`, the captured SQL contains `INSERT INTO sessions`, and `token != _hash(token)`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_postgres_store_reset_token_deletes_sessions_in_same_execute`: same fake cursor pattern; call `reset_token("alice")` with a `fetchone()` returning a learner row; assert exactly one `execute` call was captured, its SQL contains both `UPDATE learners` and `DELETE FROM sessions`, and the returned tuple is `(Learner(...), new_token)`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_3.py -k 'schema or memory_store or postgres_store' -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Login and logout API
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/models.py, aws-assist-ui/app.py, aws-assist-ui/README.md, tests/test_aws_assist_accounts_3.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_accounts_2.py -->

**Goal:** A reviewer can log in as a learner or admin, receive the exact session cookie, call `/api/me` with that cookie or Basic, and log out with the cookie cleared.

**Changes:**
- `aws-assist-ui/models.py`: add
  ```python
  class LoginRequest(BaseModel):
      model_config = ConfigDict(extra="forbid")
      name: str = Field(min_length=1, max_length=64)
      password: str = Field(min_length=1, max_length=256)
  ```
  Import `ConfigDict` from `pydantic` alongside the existing imports.
- `aws-assist-ui/app.py`:
  - Implement `_session_token_from_cookie(header: str | None) -> str | None`: `None` -> `None`; split `header` on `;`; for each stripped part starting with `aws_assist_session=`, return the substring after the first `=` (empty value -> `None`); otherwise `None`.
  - Add `_check_credentials(settings: Settings, store: Store | None, name: str, password: str) -> Auth`: if `settings.token` is truthy and `hmac.compare_digest(password, settings.token)` then return `Auth(None, True, True)`. If `store` is not `None`, call `store.verify_token(name, password)`; if it returns a non-`None`, non-disabled learner return `Auth(learner, False, True)`. Otherwise return `Auth(None, False, False)`.
  - Change signature to `def authenticate(settings: Settings, store: Store | None, authorization: str | None, cookie: str | None = None) -> Auth:`. If `store` is not `None` and `cookie` contains a session token, call `store.session(token)`; if it returns `(learner, admin)` return `Auth(learner, admin, True)`. Otherwise parse Basic with `_parse_basic(authorization)`; if absent return `Auth(None, False, False)`; else return `_check_credentials(settings, store, name, password)`.
  - In `Handler._auth()`, call `authenticate(self.settings, self.store, self.headers.get("Authorization"), self.headers.get("Cookie"))`.
  - Add `Handler._login(self) -> None`: if `self.store is None`, call `self._history_unavailable()` and return. Call `body = self._read_json_body()`; if `None`, return. Validate with `LoginRequest.model_validate(body)`; on `ValidationError` send `400 {"error": "invalid request body"}` and return. Call `_check_credentials(self.settings, self.store, req.name, req.password)`. If invalid, send `401 {"error": "invalid credentials"}`. If admin, call `self.store.create_session(None, True)` and set payload `{"name": req.name, "admin": True}`. If learner, call `self.store.create_session(auth.learner.id, False)` and set payload `{"name": auth.learner.name, "admin": False}`. Send `200` with payload and `extra_headers={"Set-Cookie": f"aws_assist_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200"}`.
  - Add `Handler._logout(self) -> None`: `token = _session_token_from_cookie(self.headers.get("Cookie"))`; if `self.store is not None` and `token is not None`, call `self.store.delete_session(token)`; always send `200 {"ok": true}` with `extra_headers={"Set-Cookie": "aws_assist_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"}`.
  - In `Handler._handle(method)`, before the existing non-GET 405 branch, dispatch `POST /api/login` to `self._login()` and `POST /api/logout` to `self._logout()`, each followed by `return`.
- `aws-assist-ui/README.md`: add exactly two rows to the `## Routes` table: `POST /api/login` and `POST /api/logout`, with short descriptions matching the existing table style.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_login_learner_returns_name_admin_false_and_cookie(server)`: use the local in-process `server` fixture and `_create(base, "alice")`; `POST base + "/api/login"` with JSON `{"name": "alice", "password": token}` and `Content-Type: application/json`; assert status 200, body equals `{"name": "alice", "admin": False}`, and `Set-Cookie` starts `aws_assist_session=` and contains each of `HttpOnly`, `SameSite=Strict`, `Path=/`, `Max-Age=43200`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_login_admin_returns_submitted_name_admin_true_and_cookie(server)`: settings token is `admin-secret`; `POST /api/login` with `{"name": "admin-name", "password": "admin-secret"}`; assert 200 `{"name": "admin-name", "admin": True}` and the same cookie attributes.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_login_bad_request_returns_400_without_cookie(server, raw)`: parametrize `raw` with empty body, malformed JSON, `{}`, missing `password`, extra field, empty `name`, and empty `password`; send with `Content-Type: application/json`; assert status 400, body has an `error` key, and no `Set-Cookie` header contains `aws_assist_session=`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_login_invalid_credentials_returns_401_without_cookie(server)`: send well-formed JSON for an unknown learner and for a known learner with the wrong token; assert 401 body equals `{"error": "invalid credentials"}` and no `Set-Cookie` contains `aws_assist_session=`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_login_without_store_returns_503(server)`: use a no-store server fixture; `POST /api/login` with any JSON body; assert 503 body equals `{"error": "history store unavailable"}`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_logout_deletes_session_returns_ok_and_clears_cookie(server)`: log in as a learner, capture the cookie, then `POST /api/logout` with `Cookie` and `X-Requested-With: aws-assist-ui`; assert 200 `{"ok": true}` and `Set-Cookie` contains `aws_assist_session=` and `Max-Age=0`; then `GET /api/me` with the old cookie returns 401.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_logout_without_session_returns_ok_and_clears_cookie(server)`: `POST /api/logout` with `X-Requested-With: aws-assist-ui` and no cookie; assert 200 `{"ok": true}` and `Set-Cookie` contains `Max-Age=0`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_readme_routes_lists_login_and_logout()`: read `aws-assist-ui/README.md`; locate the `## Routes` section; assert the table has a row containing `POST /api/login` and a row containing `POST /api/logout`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_api_me_uses_session_cookie_before_basic(server)`: create learner `alice`, log in, then `GET /api/me` with the session cookie and a conflicting admin Basic header; assert 200 `{"name": "alice", "admin": False}`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_api_me_admin_session_returns_null_name(server)`: log in with admin credentials, then `GET /api/me` with the cookie; assert 200 `{"name": null, "admin": true}`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_api_me_basic_still_works(server)`: `GET /api/me` with learner Basic returns `{"name": learner_name, "admin": false}`; with admin Basic returns `{"name": null, "admin": true}`.
- [ ] Teardown: use the same in-process server fixture teardown as `tests/test_aws_assist_accounts_2.py::ui_server` so every handler thread is stopped after each test; do not leave a background server running.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_3.py -k 'login or logout or readme or api_me' -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Header, challenge, and open root rules
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py -->
<!-- frozen: aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-ui/schema.sql, aws-assist-ui/README.md, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_ui_history.py -->

**Goal:** A reviewer can see that cookie-authenticated non-GET requests need the UI header, 401 challenges are suppressed for the page, and `/` is public while `/api/graph` is not.

**Changes:**
- `aws-assist-ui/app.py`:
  - Add `Handler._challenge_headers(self) -> dict[str, str] | None`: return `None` when `self.headers.get("X-Requested-With") == "aws-assist-ui"`; otherwise return `{"WWW-Authenticate": 'Basic realm="aws-assist-ui"'}`.
  - Add `Handler._session_auth(self) -> Auth | None`: if `self.store is None` return `None`; call `authenticate(self.settings, self.store, None, self.headers.get("Cookie"))`; return that `Auth` when `auth.valid`, else `None`.
  - In `Handler._handle(method)`, before the existing non-GET 405 branch and before route dispatch, add: if `method not in ("GET", "HEAD")` and `self._session_auth() is not None` and `self.headers.get("X-Requested-With") != "aws-assist-ui"`, send `403 {"error": "missing X-Requested-With"}` and return.
  - Replace every protected-route 401 `WWW-Authenticate` extra header in `_require_admin`, `_learner_only`, `_reader`, and any other authentication challenge with `extra_headers=self._challenge_headers()`. Also use `extra_headers=self._challenge_headers()` for `_login`'s invalid-credentials 401 so the rule is uniform.
  - Move the existing `GET /` page-serving branch in `Handler._handle` above the `if self.settings.token ...` authentication gate so `GET /` always sends the existing page body and security headers, regardless of credentials.
- `tests/test_aws_assist_ui_app.py`: update `test_root_and_api_graph_require_basic_auth_when_token_set` so `GET /` with no login and with a wrong password both return 200 with the page body, while `GET /api/graph` without login remains 401 with `WWW-Authenticate: Basic realm="aws-assist-ui"`.
- `tests/test_aws_assist_ui_learners.py`: update `test_root_and_api_graph_reject_disabled_learner` so the three `GET /` requests (disabled learner, wrong password, none) are 200 with the page body, while the three `GET /api/graph` requests remain 401.
- `tests/test_aws_assist_accounts_3.py`: add the tests below, reusing `_request`, `_login`, and the local `server` fixture.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_cookie_authenticated_non_get_without_header_returns_403(server)`: log in as a learner, capture the cookie, `POST /api/logout` with that cookie and no `X-Requested-With`; assert status 403 and body equals `{"error": "missing X-Requested-With"}`; then `GET /api/me` with the same cookie returns 200 (session not deleted).
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_basic_authenticated_non_get_without_header_is_not_missing_header(server)`: `POST /api/admin/learners` with admin Basic and JSON `{"name": "bob"}` and no `X-Requested-With`; assert status 201, body has `name == "bob"` and a `token`, and the body is not `{"error": "missing X-Requested-With"}`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_protected_route_401_has_challenge_without_ui_header(server)`: `GET /api/graph` with no credentials and no `X-Requested-With`; assert 401 and header `WWW-Authenticate: Basic realm="aws-assist-ui"`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_protected_route_401_has_no_challenge_with_ui_header(server)`: same request with `X-Requested-With: aws-assist-ui`; assert 401 and `"WWW-Authenticate" not in headers`.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_root_serves_page_without_credentials_or_bad_basic(server)`: with `ASSIST_UI_TOKEN` set, `GET /` with no credentials returns 200 and the page body; `GET /` with `Authorization: Basic` for wrong credentials returns 200 and the page body.
- [ ] `tests/test_aws_assist_accounts_3.py`, test `test_api_graph_still_requires_login_with_token(server)`: with `ASSIST_UI_TOKEN` set, `GET /api/graph` with no credentials returns 401 and `WWW-Authenticate: Basic realm="aws-assist-ui"`.
- [ ] `tests/test_aws_assist_ui_app.py`, existing test `test_root_and_api_graph_require_basic_auth_when_token_set`: updated and passing with the new `/` 200 expectations and unchanged `/api/graph` 401 challenge.
- [ ] `tests/test_aws_assist_ui_learners.py`, existing test `test_root_and_api_graph_reject_disabled_learner`: updated and passing with `/` 200 for all three credentials and `/api/graph` 401 for all three.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_3.py -k 'missing_header or challenge or root or graph' -v
python -m pytest tests/test_aws_assist_ui_app.py::test_root_and_api_graph_require_basic_auth_when_token_set tests/test_aws_assist_ui_learners.py::test_root_and_api_graph_reject_disabled_learner -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `PostgresStore.reset_token` is pinned by `tests/test_aws_assist_accounts_1.py` to one `execute`; phase 1’s CTE change and the final whole-suite run catch accidental second statements or broken return shape.
- Cookie parsing and cookie-first `authenticate` could change Basic behavior; phase 2’s `/api/me` tests and the frozen existing app/learner tests catch regressions.
- The header rule and challenge suppression depend on where `_handle` checks session auth; phase 3’s 403/401 header tests and the two updated existing tests catch ordering mistakes.
- Moving `GET /` above the token gate could accidentally open `/api/graph`; phase 3’s graph test and the updated existing tests pin the distinction.
- `MemoryStore` expiry uses `time.time()` and tests monkeypatch that function; phase 1’s expiry test catches a missing import or wrong comparison.

## Open questions
None.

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

