# Build log: 059-aws-assist-frontend-piece-2-admins

## Phase 1: Role storage and role-aware learner creation

**Status:** done. **Files:** `aws-assist-ui/schema.sql`, `aws-assist-ui/models.py`, `aws-assist-ui/store.py`,
`tests/test_aws_assist_frontend_2.py` (new), `tests/test_aws_assist_ui_store.py`.

Accounts now carry a `role` (`learner` by default, or `admin`): the schema adds the column with its check and drops
sessions that have no account, `Learner.role` defaults to `learner`, and both stores' `create_learner(name, role)`
validate the role through `_check_role` and store it, with every Postgres learner query selecting `role`.

- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --feature 059-aws-assist-frontend-piece-2-admins --phase 1`:
  PASSED (28 passed; scope inside targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1350 passed, 11 skipped.

**Deviations:**
- The plan says Postgres builds `Learner` "with `role=row[4]`" and the test's fake cursor returns tuples. The store's
  real cursor uses psycopg's `dict_row` factory (`_tx`), so rows are dicts and the existing `Learner(**row)` already
  takes `role` once it is selected; indexing `row[4]` would break against a real database. The test's fake cursor
  returns the same row as a dict (and also checks every query it saw names `role`).
- The `DELETE FROM sessions WHERE learner_id IS NULL` line has a one-line comment above it saying why.

## Phase 2: Named-account login and session revalidation

**Status:** done. **Files:** `aws-assist-ui/app.py`, `aws-assist-ui/store.py`, `tests/test_aws_assist_frontend_2.py`,
`tests/test_aws_assist_accounts_3.py`, `tests/test_aws_assist_frontend_1.py`.

An account's name and token now authenticate it as a learner or an admin by its role, and `POST /api/login` refuses
the machine credential (401, no cookie, no session) while Basic with it still works for the tools. Both stores'
`session()` re-read the account on every call and end the session when it is missing, disabled, or its role no longer
matches the session's admin flag, which also ends old sessions that had no account.

- `sdlc_stage.py verify --feature 059-aws-assist-frontend-piece-2-admins --phase 2`: PASSED (65 passed; scope inside
  targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1358 passed, 11 skipped.

**Deviations:**
- `tests/test_aws_assist_accounts_3.py::test_api_me_admin_session_returns_null_name` keeps its name (the plan updates
  only its assertion, to the named admin); the name is now historical.
- `test_login_machine_token_returns_401_no_cookie_and_no_session` proves no session was created by checking the
  `MemoryStore`'s session table is empty, the plan's wording ("cannot be created because no session was created")
  read as that.
- `/api/me` already returned `{"name", "admin"}` without `role`; no change was needed there.

## Phase 3: Admin role API and self-account protection

**Status:** done. **Files:** `aws-assist-ui/app.py`, `tests/test_aws_assist_frontend_2.py`,
`tests/test_aws_assist_ui_learners.py`, `tests/test_aws_assist_ui_errors.py`.

`POST /api/admin/learners` takes an optional `role` (absent means `learner`; anything but `learner` or `admin`, `null`
included, is 400 `{"error": "invalid role"}` before the store is called), and the list rows carry `role`. A named
admin who tries to disable their own account or give it a new token gets 409 `{"error": "cannot change your own
account"}` before the store is called; the machine credential has no account, so it is never refused this way.

- `sdlc_stage.py verify --feature 059-aws-assist-frontend-piece-2-admins --phase 3`: PASSED (62 passed; scope inside
  targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1366 passed, 11 skipped.

**Deviations:**
- The stub stores in `tests/test_aws_assist_ui_errors.py` raise from `create_learner` (that is what those tests
  exercise), so they gain the `role: str = "learner"` parameter but still raise rather than return a `Learner`.
- `test_admin_can_create_list_disable_learner` and `test_admin_can_add_learner_and_token_is_returned` already
  matched on whole rows; their expected rows gain `"role": "learner"` (both create learners).

## Phase 4: MCP role, first-admin docs, and secure-cookie rule

**Status:** done. **Files:** `aws-assist-mcp/server.py`, `aws-assist-ui/README.md`, `aws-assist-ui/deploy/up.sh`,
`tests/test_aws_assist_frontend_2.py`.

The MCP `create_learner(name, role="learner")` sends the role, and the README explains creating the first admin with the
machine credential (port-forward + curl, or the MCP tool) and no longer tells people to log in to the page with it.
`up.sh` sets `ASSIST_UI_SECURE_COOKIE=1` only under the same condition that applies the public HTTPS Service (not
production, a token, a certificate ARN), so a port-forwarded production UI keeps a cookie the browser will send.

- `sdlc_stage.py verify --feature 059-aws-assist-frontend-piece-2-admins --phase 4 --full`: PASSED (whole suite and
  the Verify blocks of phases 1 to 4; scope inside targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1373 passed, 11 skipped.

**Deviations:**
- The curl example's JSON body is written `{"name": "victor", "role": "admin"}` (with spaces), not the plan's
  `{"name":"victor","role":"admin"}`, because the plan's own README test looks for `"role": "admin"` with a space.
  It uses port 8080, the port-forward the README already documents, for the plan's `<port>`.
- The README also had to stop saying the machine credential logs in to the page (the "Learners and their history"
  and "Login and logout" paragraphs), and its routes table now gives the `role` field, the `invalid role` 400 and the
  own-account 409. These are corrections to the target file so it matches phases 2 and 3; no test pins those words.
- The MCP tool's docstring now says it creates an account with a role.
