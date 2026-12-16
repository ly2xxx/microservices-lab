<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-2@dcf1131 -->
## Approach
Add `role` to the existing account row, `Learner` model, and store creation/lookup paths first; then switch authentication and session validation to named accounts, update the admin account API and self-account guard, and finally wire the MCP role parameter, first-admin README, and the public-Service-only secure-cookie rule. Each phase updates only the named existing tests that pin changed behaviour and adds `tests/test_aws_assist_frontend_2.py` coverage for the new behaviour.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Accounts have a `learner` or `admin` role; existing accounts default to `learner`; admin account creation accepts an optional role and account listings show it. | 1, 3, 4, 5, 18, 19, 20, 21, 24, 25 | 1, 3, 4 |
| Admins log in with their own name and token, and `/api/me` reports `{"name", "admin"}` without a `role` field; the machine credential cannot start a page session but still works for Basic tool/MCP access. | 6, 7, 8, 9, 10, 11, 12 | 2 |
| An admin cannot disable or reset their own account (409), and sessions end when the account is disabled, its token is reset, or its role changes; old master-key sessions are gone. | 2, 13, 14, 15, 16, 17, 22, 23 | 1, 2, 3 |
| The README explains creating the first admin with the machine credential, and the secure-cookie flag is on only when the public HTTPS service is applied. | 26, 27, 28 | 4 |
| The piece-2 tests and the named existing tests are updated and pass. | 29 and named existing tests in piece 2 | 1, 2, 3, 4 |
| The existing tests still pass. | 29 | 1, 2, 3, 4 |

## Phase 1: Role storage and role-aware learner creation
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/schema.sql, aws-assist-ui/models.py, aws-assist-ui/store.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_ui_store.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-mcp/server.py, aws-assist-ui/deploy/up.sh, aws-assist-ui/README.md, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_frontend_1.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_ui_app.py -->

**Goal:** A reviewer can apply the schema, create learner and admin accounts through the store, and see each returned `Learner.role` without changing login behaviour yet.

**Changes:**
- `aws-assist-ui/schema.sql`: append these two statements, leaving all other schema text unchanged:
  - `ALTER TABLE learners ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'learner' CHECK (role IN ('learner','admin'));`
  - `DELETE FROM sessions WHERE learner_id IS NULL;`
- `aws-assist-ui/models.py`: add `role: str = "learner"` to `Learner`; keep `id`, `name`, `disabled`, and `created_at` unchanged.
- `aws-assist-ui/store.py`:
  - Add a module-level helper `def _check_role(role: str) -> None:`. It must raise `ValueError("invalid role")` unless `role` is exactly `"learner"` or `"admin"`.
  - Change the abstract signature to `def create_learner(self, name: str, role: str = "learner") -> tuple[Learner, str]`.
  - `MemoryStore.create_learner`: call `_check_name(name)` and `_check_role(role)` before creating anything; store and return a `Learner` whose `role` is the requested role.
  - `PostgresStore.create_learner`: call `_check_name(name)` and `_check_role(role)`; insert `role` into `learners` and return a `Learner` built from the returned row with `role=row[4]`. Use select/return order `id, name, disabled, created_at, role` in `list_learners`, `learner_by_name`, `verify_token`, `disable_learner`, `reset_token`, and any `session` path that returns a `Learner`.
  - Do not change `create_session`, `session`, or delete/expiry logic in this phase.
- `tests/test_aws_assist_ui_store.py`: update `test_models_expose_expected_fields` to include `role` in the expected field set and assert a default `Learner(...).role == "learner"`.
- `tests/test_aws_assist_frontend_2.py`: add the phase-1 tests below.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_schema_adds_role_default_and_deletes_master_key_sessions`: read `aws-assist-ui/schema.sql` as text and assert it contains the exact `ALTER TABLE learners ... role ... CHECK (role IN ('learner','admin'))` statement and `DELETE FROM sessions WHERE learner_id IS NULL`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_memory_create_learner_defaults_to_learner_and_returns_token`: `store = MemoryStore()`, `learner, token = store.create_learner("alice")`; assert `learner.role == "learner"`, `learner.name == "alice"`, and `isinstance(token, str) and token`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_memory_create_learner_accepts_admin_role`: create `store.create_learner("victor", "admin")`; assert `learner.role == "admin"` and a token is returned.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_memory_create_learner_rejects_invalid_roles`: parametrize `""`, `"owner"`, and `"ADMIN"`; each call raises `ValueError`, and the store’s `list_learners()` remains empty.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_postgres_store_returns_role_from_learner_methods`: construct `PostgresStore.__new__(PostgresStore)`, monkeypatch `store._tx` to a fake context manager returning a cursor whose `fetchall()`/`fetchone()` returns `[(1, "alice", False, datetime(2024, 1, 1), "admin")]`; assert `list_learners()[0].role == "admin"` and `learner_by_name("alice").role == "admin"`.
- [ ] `tests/test_aws_assist_ui_store.py`, `test_models_expose_expected_fields`: asserts the `Learner` fields include `role` and the default is `"learner"`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_2.py tests/test_aws_assist_ui_store.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Named-account login and session revalidation
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, aws-assist-ui/store.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_frontend_1.py -->
<!-- frozen: aws-assist-ui/schema.sql, aws-assist-ui/models.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_frontend_1_docs.py, aws-assist-mcp/server.py, aws-assist-ui/deploy/up.sh, aws-assist-ui/README.md -->

**Goal:** A reviewer can log in as a named learner or admin, see the named identity from `/api/me`, and observe that the machine token no longer creates a page session but still authenticates Basic `/api/me`.

**Changes:**
- `aws-assist-ui/store.py`:
  - Keep `create_session(self, learner_id: int | None, admin: bool) -> str`.
  - Change `session(self, token: str) -> tuple[Learner | None, bool] | None`: re-read the account on every call. If the session’s `learner_id` is `None`, the account is missing, `account.disabled` is true, or `account.role == "admin"` does not equal the session’s `admin` flag, delete the session and return `None`. Otherwise return `(account, admin)`.
  - `MemoryStore.session` and `PostgresStore.session` must both implement that exact rule. `PostgresStore.session` must select `role` with the account row and construct `Learner(..., role=row[4])`.
- `aws-assist-ui/app.py`:
  - `_check_credentials(settings: Settings, store: Store | None, name: str, password: str) -> Auth`: check the machine token first with `if settings.token and password == settings.token: return Auth(learner=None, admin=True, valid=True)`. Otherwise, if `store` is `None`, return invalid `Auth(learner=None, admin=False, valid=False)`. Otherwise call `store.verify_token(name, password)`; if no account or `account.disabled`, return invalid; else return `Auth(learner=account, admin=account.role == "admin", valid=True)`.
  - `authenticate(settings, store, authorization, cookie=None) -> Auth`: keep the signature. If `cookie` is present and `store.session(cookie)` returns `(account, admin)`, return `Auth(learner=account, admin=admin, valid=True)`. Otherwise fall through to Basic parsing and `_check_credentials`.
  - `POST /api/login`: keep the existing name/password body. If credentials are invalid or `auth.learner is None`, return `401` JSON `{"error": "invalid credentials"}` with no cookie and no `create_session` call. On a named account, call `store.create_session(auth.learner.id, auth.admin)`, set the existing `aws_assist_session` cookie with the existing flags, and return `{"name": auth.learner.name, "admin": auth.admin}`.
  - `GET /api/me`: return exactly `{"name": auth.learner.name if auth.learner is not None else None, "admin": auth.admin}`. Never include `role`.
- `tests/test_aws_assist_accounts_3.py`: update only the named tests:
  - `test_memory_store_create_session_for_admin_returns_admin`: create an admin account with `create_learner("admin", "admin")`, create a session with that account id and `admin=True`, and assert `store.session(token)` returns that account and `True`.
  - `test_login_admin_returns_submitted_name_admin_true_and_cookie`: create an admin account in the test store, log in with that account’s name and token, and assert `{"name": "admin", "admin": true}` with a cookie.
  - `test_api_me_admin_session_returns_null_name`: replace the null-name assertion with a named-admin assertion; the response is `{"name": "admin", "admin": true}` and has no `"role"` key.
- `tests/test_aws_assist_frontend_1.py`: update `_login(base)` so it creates a learner through `POST /api/admin/learners` using Basic `admin:<settings.token>`, reads the returned `"token"`, and then posts `/api/login` with `{"name": <created name>, "password": <token>}`. The logout test keeps using the same helper.
- `tests/test_aws_assist_frontend_2.py`: add the phase-2 tests below.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_check_credentials_machine_token_returns_null_learner_admin`: build `settings = app.load_settings({"ASSIST_UI_TOKEN": "machine-token"})`; call `_check_credentials(settings, MemoryStore(), "any", "machine-token")`; assert `auth.learner is None`, `auth.admin is True`, `auth.valid is True`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_login_learner_returns_name_admin_false_and_cookie`: create a learner account in the server’s `MemoryStore`; `POST /api/login` with its name/token; assert status `200`, body `{"name": "alice", "admin": false}`, and `Set-Cookie` includes `aws_assist_session=`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_login_admin_returns_name_admin_true_and_cookie`: create an admin account; assert status `200`, body `{"name": "victor", "admin": true}`, and a session cookie.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_login_machine_token_returns_401_no_cookie_and_no_session`: `POST /api/login` with any name and `settings.token`; assert status `401`, body `{"error": "invalid credentials"}`, no `Set-Cookie`, and `store.session(any_created_token)` cannot be created because no session was created.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_api_me_machine_basic_returns_null_name_admin_true`: `GET /api/me` with Basic `admin:<settings.token>`; assert `{"name": null, "admin": true}` and no `"role"` key.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_api_me_named_admin_returns_name_admin_true_without_role`: log in as an admin account, call `/api/me` with the cookie; assert `{"name": "victor", "admin": true}` and no `"role"` key.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_api_me_learner_returns_name_admin_false_without_role`: log in as a learner account; assert `{"name": "alice", "admin": false}` and no `"role"` key.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_session_ends_on_disable_reset_role_mismatch_and_missing_account`: using `MemoryStore`, create a learner and session; disable the learner and assert `session(token) is None`. Repeat with a fresh learner and `reset_token`, assert `None`. Create an admin account, create `create_session(admin.id, False)`, assert `session(token) is None` because the session admin flag disagrees with the stored role. Create `create_session(999, False)` and assert `session(token) is None`. Create `create_session(None, True)` and assert `session(token) is None`.
- [ ] `tests/test_aws_assist_frontend_1.py`, `test_cookie_login_secure_only_when_setting_is_1` and `test_cookie_logout_secure_only_when_setting_is_1`: still pass after `_login` logs in as a created account rather than the machine token.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_2.py tests/test_aws_assist_accounts_3.py tests/test_aws_assist_frontend_1.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Admin role API and self-account protection
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_errors.py -->
<!-- frozen: aws-assist-ui/schema.sql, aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-mcp/server.py, aws-assist-ui/deploy/up.sh, aws-assist-ui/README.md, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_frontend_1.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_frontend_1_docs.py -->

**Goal:** A reviewer can create learner/admin accounts through the admin API, see `role` in listings, and receive `409 {"error":"cannot change your own account"}` when a named admin tries to disable or reset their own account.

**Changes:**
- `aws-assist-ui/app.py`:
  - `POST /api/admin/learners`: accept optional `"role"`. If the key is absent, use `"learner"`. If present and not exactly `"learner"` or `"admin"`, return `400` JSON `{"error": "invalid role"}` before calling the store. Call `store.create_learner(name, role)`. Keep the existing successful response shape and token return unchanged.
  - `GET /api/admin/learners`: add `"role": learner.role` to every existing account row dictionary. Keep all existing keys.
  - Existing disable-account route: after resolving the authenticated caller and target name, if `auth.learner is not None and target_name == auth.learner.name`, return `409` JSON `{"error": "cannot change your own account"}` before calling `store.disable_learner`.
  - Existing reset-token route: apply the same self-account guard before calling `store.reset_token`.
- `tests/test_aws_assist_ui_learners.py`: update `test_admin_can_create_list_disable_learner` and `test_admin_can_add_learner_and_token_is_returned` so expected list rows include `"role": "learner"` or `"role": "admin"` as created.
- `tests/test_aws_assist_ui_errors.py`: update every stub store’s `create_learner` method to accept `role: str = "learner"` and return a `Learner` carrying that role.
- `tests/test_aws_assist_frontend_2.py`: add the phase-3 tests below. Use the same existing disable/reset route URL literals that `tests/test_aws_assist_ui_learners.py::test_admin_can_create_list_disable_learner` already uses; do not rename those routes.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_admin_create_learner_defaults_role_and_list_shows_learner`: with Basic `admin:<settings.token>`, `POST /api/admin/learners` body `{"name": "alice"}`, assert success and a token; then `GET /api/admin/learners` and assert the `alice` row has `"role": "learner"`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_admin_create_learner_admin_role_and_list_shows_admin`: create body `{"name": "victor", "role": "admin"}`; assert the listed row has `"role": "admin"`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_admin_create_learner_invalid_role_returns_400_and_no_account`: parametrize `""`, `"owner"`, and `null`; each response is `400 {"error": "invalid role"}` and the name is absent from `GET /api/admin/learners`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_admin_list_rows_each_have_role`: create one default learner and one admin; assert every row has `"role"` equal to `"learner"` or `"admin"`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_admin_cannot_disable_own_account_returns_409`: create a named admin, log in with its own cookie, call the existing disable route for its own name; assert status `409`, body `{"error": "cannot change your own account"}`, and the list row still has `"disabled": false`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_admin_cannot_reset_own_token_returns_409`: create a named admin, log in, call the existing reset route for its own name; assert status `409`, exact body `{"error": "cannot change your own account"}`, and the old token still logs in successfully afterwards.
- [ ] `tests/test_aws_assist_ui_learners.py`, `test_admin_can_create_list_disable_learner` and `test_admin_can_add_learner_and_token_is_returned`: pass with rows carrying `role`.
- [ ] `tests/test_aws_assist_ui_errors.py`: all stub-based error tests pass with `create_learner(name, role="learner")`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_2.py tests/test_aws_assist_ui_learners.py tests/test_aws_assist_ui_errors.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: MCP role, first-admin docs, and secure-cookie rule
<!-- phase: 4 -->
<!-- targets: aws-assist-mcp/server.py, aws-assist-ui/README.md, aws-assist-ui/deploy/up.sh, tests/test_aws_assist_frontend_2.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/models.py, aws-assist-ui/schema.sql, tests/test_aws_assist_accounts_3.py, tests/test_aws_assist_frontend_1.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_errors.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_frontend_1_docs.py -->

**Goal:** A reviewer can call the MCP `create_learner` tool with a role, follow the README to create the first admin with the machine credential, and see `ASSIST_UI_SECURE_COOKIE` set to `"1"` only when the public HTTPS Service is applied.

**Changes:**
- `aws-assist-mcp/server.py`: change `def create_learner(name: str) -> dict` to `def create_learner(name: str, role: str = "learner") -> dict`. Pass the role through to the existing API call body: `_api("POST", "/api/admin/learners", {"name": name, "role": role})`. Keep the existing return value unchanged.
- `aws-assist-ui/README.md`: add first-admin instructions using the machine credential. Include both:
  - port-forward plus curl: `curl -u admin:"$AWS_ASSIST_UI_TOKEN" -H 'content-type: application/json' -d '{"name":"victor","role":"admin"}' http://127.0.0.1:<port>/api/admin/learners`
  - MCP tool: `create_learner("victor", "admin")`
  State that the machine credential is Basic-only and is used to create the first admin.
- `aws-assist-ui/deploy/up.sh`: set `secure_cookie=1` only inside the same branch that applies `deploy/public.yaml` for dev + token + cert ARN. In every other branch, including production, missing token, or missing cert ARN, set `secure_cookie=0`. Render that value into `ASSIST_UI_SECURE_COOKIE`.
- `tests/test_aws_assist_frontend_2.py`: add the phase-4 tests below. Reuse the fake-`kubectl` `_deploy`/`_manifest` pattern from `tests/test_aws_assist_frontend_1.py` for the `up.sh` cases.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_mcp_create_learner_defaults_to_learner_role`: load `aws-assist-mcp/server.py` with `importlib.util.spec_from_file_location`, monkeypatch `server._api` to capture calls, call `server.create_learner("alice")`; assert the captured body is `{"name": "alice", "role": "learner"}` and the return value is passed through unchanged.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_mcp_create_learner_accepts_admin_role`: call `server.create_learner("victor", "admin")`; assert the captured body is `{"name": "victor", "role": "admin"}`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_readme_documents_first_admin_with_machine_credential`: read `aws-assist-ui/README.md` and assert it contains `AWS_ASSIST_UI_TOKEN`, `port-forward`, `curl`, `/api/admin/learners`, `"role": "admin"`, and `create_learner`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_up_secure_cookie_is_1_only_when_public_service_applies`: using the existing fake-`kubectl` harness, render with `profile="dev"`, token, and cert ARN; assert the Deployment contains `ASSIST_UI_SECURE_COOKIE` with value `"1"`.
- [ ] `tests/test_aws_assist_frontend_2.py`, `test_up_secure_cookie_is_0_without_full_public_service_condition`: parametrize `profile="production"` with token+cert, `profile="dev"` with no token and cert, and `profile="dev"` with token and no cert; each rendered Deployment contains `ASSIST_UI_SECURE_COOKIE` with value `"0"`.
- [ ] `tests/test_aws_assist_frontend_1_docs.py` still passes, proving the README keeps the existing HTTPS/ACM/CNAME/port-forward documentation.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_2.py tests/test_aws_assist_frontend_1.py tests/test_aws_assist_frontend_1_docs.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- **Schema default/backfill:** existing `learners` rows must receive `role = 'learner'`; phase 1’s schema test and memory/Postgres role tests catch a missing `DEFAULT` or missed `role` selection.
- **Old master-key sessions:** if `session()` still accepts `learner_id IS NULL`, phase 2’s `create_session(None, True)` test and the updated accounts tests fail.
- **Login regression:** if the machine token still creates a page session, phase 2’s `test_login_machine_token_returns_401_no_cookie_and_no_session` fails; if Basic `/api/me` stops working, phase 2’s machine-Basic test fails.
- **Role demotion/reset/disable:** if `session()` caches the role or ignores `disabled`, phase 2’s session-ending tests fail.
- **Admin API row shape:** if `GET /api/admin/learners` drops existing keys or omits `role`, phase 3’s list tests and `test_aws_assist_ui_learners.py` fail.
- **Self-account guard:** if the guard compares the wrong field or runs after the store call, phase 3’s 409 tests fail because the account changes.
- **Secure-cookie drift:** if `up.sh` keeps computing `secure_cookie` from the cert ARN alone, phase 4’s production/no-token/no-cert cases fail.
- **README docs:** if the first-admin steps omit the machine credential, port-forward, curl, or MCP path, phase 4’s README test fails.

## Open questions
- The exact existing disable-account and reset-token route paths are not shown in Facts. Assumption: those routes keep their current paths and only gain the self-account `409` response; phase 3 tests use the same URL literals already used by `tests/test_aws_assist_ui_learners.py::test_admin_can_create_list_disable_learner`.
- How an existing account’s role changes after creation is not named. Assumption: no new public role-update endpoint is added; `Store.session` compares the stored role with the session’s admin flag each call, and phase 2 tests prove the mismatch case without adding a role-change method.
- The MCP `create_learner` return type is not shown in Facts. Assumption: its existing return value is unchanged; only the optional `role` parameter and request body key are added.
- “README” is not tied to one file in Facts. Assumption: `aws-assist-ui/README.md` is the required README for the first-admin instructions.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/059-aws-assist-frontend-piece-2-admins/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/059-aws-assist-frontend-piece-2-admins`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

