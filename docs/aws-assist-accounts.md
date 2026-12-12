# AWS assist accounts: token reset, view-as and a login page

Using the tutor after its first deploy showed three gaps: a learner's lost token means SQL by hand, the admin has to
log out and back in to see what a learner sees, and the only login is the browser's Basic-auth prompt, which has no
logout. This epic fixes them in four pieces, in order: token reset, read-only view-as, sessions (API), the login page.

## Rules for every piece

- Code: `aws-assist-ui/` (`app.py`, `store.py`, `models.py`, `schema.sql`, `index.html`, `README.md`) and, piece 1
  only, `aws-assist-mcp/` (`server.py`, `README.md`). No new dependency, setting, secret or variable.
- No LangGraph: the tutor's flow (`tutor.ask`) is linear with one retry. New request bodies are Pydantic models in
  `models.py` (`extra="forbid"`).
- Every route answers JSON; errors are `{"error": "..."}`. The admin is any user name + `ASSIST_UI_TOKEN`; a learner
  is their name + their token. Tokens are `secrets.token_urlsafe(24)`, shown once, stored only as SHA-256.
- A store change goes into `Store`, `MemoryStore` and `PostgresStore` (`store.py`). Tests use `MemoryStore`; the
  pipeline has no Postgres.
- Route tests start the real handler with the helpers of `tests/test_aws_assist_ui_learners.py` (see Facts). Page
  logic lives in pure functions at the top of the page's `<script>`, tested with node like
  `tests/test_aws_assist_ui_app.py::_node`. Each piece adds one test file `tests/test_aws_assist_accounts_<n>.py`;
  an existing test changes only where it pins behaviour the piece changes, and the piece names it.
- `aws-assist-ui/README.md`'s `## Routes` table gets every new route.

## Facts the plan must not guess

- `app.py`: `authenticate(settings, store, authorization) -> Auth(learner, admin, valid)`; `Handler._auth()`,
  `_require_admin()` (401 with `WWW-Authenticate: Basic realm="aws-assist-ui"`, 403 `{"error": "forbidden"}`),
  `_learner_only()` (503/401, 403 `{"error": "admin cannot use learner routes"}`), `_history_unavailable()` (503
  `{"error": "history store unavailable"}`), `_read_json_body()` (400/413), `_send(status, payload,
  content_type=..., extra_headers=None)`. `_progress()` already takes the admin's `?learner=<name>` (400
  `{"error": "learner is required"}`, 404 `{"error": "learner not found"}`). Routing is in `_handle(method)`;
  `_DISABLE_RE = re.compile(r"/api/admin/learners/([a-z][a-z0-9-]{1,31})/disable")`.
- Shapes: `GET /api/admin/learners` → `[{"name", "disabled"}]`; `POST /api/admin/learners` → 201 `{"name",
  "token"}`; disable → `{"name", "disabled": true}`; `GET /api/me` → `{"name", "admin"}`; `GET /api/conversations`
  → `[Conversation]`; `GET /api/conversations/<uuid>` → `{"conversation", "messages"}`.
- `store.py`: `Store.disable_learner(name) -> Learner | None`; `MemoryStore` keeps `_learners: dict[int, Learner]`
  and `_token_hashes: dict[int, str]`; `PostgresStore._tx(learner_id, admin)` yields a dict-row cursor (admin
  transactions: `_tx(None, True)`). `learners` has no row-level security.
- Test helpers (`tests/test_aws_assist_ui_learners.py`): fixture `server` → `start(settings, store=None,
  collect=None, page=...)` returning the base URL; `_call(url, method="GET", auth=None, body=None, raw=None)` →
  `(status, text)`; `_json(result)` → `(status, body)`; `ADMIN = ("any", "admin-secret")`; `_settings(token=
  "admin-secret")`; `_create(base, name)` asserts 201 and returns the token.
- `aws-assist-mcp/server.py`: tools are `@server.tool()` functions calling `_api(method, path, body=None)`;
  `tests/test_aws_assist_mcp.py::test_server_lists_exactly_five_tools` and
  `test_mcp_readme_documents_env_tools_and_claude_command` pin the tool list.
- `index.html`: `api(path, options)` is the page's only fetch helper; `loadMe()` sets `currentMe` and the admin
  sees `#learners` (`#learner-name`, `#add-learner`, `#learner-token`, `#learner-list`, rows from `learnerRow()`)
  while `#progress`, `#conversations` and `#tutor-main` are hidden; `#ask` is the question form.
- `tests/test_aws_assist_ui_app.py::test_root_and_api_graph_require_basic_auth_when_token_set` pins `/` and
  `/api/graph` to 401 with `WWW-Authenticate` without a login.

## Done

- **Piece 1** (PR #361): `Store.reset_token(name) -> tuple[Learner, str] | None` (re-enables);
  `_TOKEN_RE`, `POST /api/admin/learners/<name>/token` → 200 `{"name", "token", "disabled": false}` (routed into
  `_learner_post`: no store → 503 before the login checks, as every history route); page: pure `tokenMessage`,
  `tokenConfirm`, `tokenPath`, `newTokenButtonLabel`, `applyTokenReset`, `requestNewToken(name, confirmFn, apiFn)`
  (call it with `confirm, api`: `api` lives inside the page's `if (typeof document ...)` block); a "New token"
  button on every learner row. MCP `reset_learner_token(name)`; the MCP tests pin six tools. Tests:
  `tests/test_aws_assist_accounts_1.py` (imports `test_aws_assist_ui_learners`, `test_aws_assist_ui_app._node`,
  `test_aws_assist_mcp._call` by bare module name). Whole suite: 1115.

- **Piece 2** (PR #369): `Handler._reader() -> Learner | None` (503 store, 401 login with the Basic challenge, then a
  learner's own row, or the admin's `?learner=`: 400/404); `_progress()` and the conversation GETs use it, the
  conversation POSTs keep `_learner_only()`. Page: pure `viewAsQuery`, `viewAsOptions`, `viewAsVisibility`,
  `viewAsBannerText`, `applyViewAs(doc, name)`, `populateViewAs(doc, learners)`, `selectedLearnerName(doc)`,
  `learnerQuery(me, doc)`; `#view-as`, `#view-as-banner` in `#learners`; reads append `learnerQuery(currentMe,
  document)`; the check button carries `data-check-answer`; the Mode label has `for="mode"`; adding a learner calls
  `loadLearners()`. Tests: `tests/test_aws_assist_accounts_2.py` (a `FAKE_DOC` stand-in document for node).
  Whole suite: 1136.

- **Piece 3** (PR #379): table `sessions`; `store.SESSION_SECONDS = 43200`, `Store.create_session`, `session`,
  `delete_session` (disable and reset end sessions, in one statement on Postgres); `models.LoginRequest`; `app.py`:
  `SESSION_COOKIE = "aws_assist_session"`, `_session_token_from_cookie(header)`, `_check_credentials(settings, store,
  name, password)`, `authenticate(..., cookie=None)` (a live session first); `POST /api/login` (400 `{"error":
  "invalid request body"}`, 401 `{"error": "invalid credentials"}`), `POST /api/logout`; `Handler._session_auth()`,
  `_challenge_headers()` (no challenge with `X-Requested-With: aws-assist-ui`); a cookie non-GET without that header
  → 403 `{"error": "missing X-Requested-With"}`; `/api/me` is anonymous only with neither Basic nor a session cookie
  (a stale cookie → 401); `GET /` is served before the login gate. Whole suite: 1169.

- **Piece 4** (PR #385): the page has `<form id="login">` and `<header id="session-bar">` (`#whoami`, `#logout`),
  pure `loginView(me, status)` and `whoLabel(me)`, `showLogin()`; `api()` sends `X-Requested-With: aws-assist-ui` and
  shows the form on any 401 (so does the graph request); login reloads the page, logout returns to the form (a failed
  logout says so). README `## Login and logout`. The browser's Basic prompt never appears; Basic stays for scripts and
  the MCP server. Whole suite: 1181.

## Piece 1: Token reset

The admin can give a learner a new token from the page or the MCP server; the old token stops working.

- `Store.reset_token(name) -> tuple[Learner, str] | None`: new token, new hash, `disabled` false; `None` for an
  unknown name. `MemoryStore` and `PostgresStore` (`UPDATE learners SET token_sha256 = %s, disabled = false WHERE
  name = %s RETURNING id, name, disabled, created_at`).
- `POST /api/admin/learners/<name>/token` (`_TOKEN_RE`, same name pattern as `_DISABLE_RE`), routed with the other
  admin POSTs: admin → 200 `{"name", "token", "disabled": false}`; unknown → 404 `{"error": "learner not found"}`;
  learner 403; no login 401; no store 503.
- Page: every learner row gets a "New token" button (also on disabled rows). It asks `confirm("Give <name> a new
  token? The old one stops working.")`, then shows `New token for <name> (shown once, give it to them now):
  <token>` in `#learner-token` and redraws the row enabled. Pure `tokenMessage(name, token)` returns that text.
- MCP: `reset_learner_token(name) -> dict` (`POST /api/admin/learners/<name>/token`), in the README's tool table;
  update the two pinned MCP tests to six tools.
- Tests: reset on `MemoryStore` (new token verifies, old fails, disabled learner re-enabled, unknown → None); the
  route's 200/404/403/401; `tokenMessage`; the MCP tool against the real handler.

## Piece 2: Read-only view-as

The admin picks a learner on the Tutor tab and sees their conversations, answers and progress, read-only.

- `GET /api/conversations?learner=<name>` and `GET /api/conversations/<uuid>?learner=<name>`: the admin reads that
  learner's rows (same shapes); without `learner` → 400 `{"error": "learner is required"}`; unknown → 404
  `{"error": "learner not found"}`. A learner's `?learner=` is ignored (always their own rows). POST routes stay
  learner-only (the admin gets 403), so view-as never spends a learner's daily limit or writes their history.
- One helper `_reader()` returns the learner (a learner's login) or the named learner (the admin), sending the
  errors above; `_progress()` and the two GETs use it.
- Page: the admin's Tutor tab gets `<select id="view-as">` ("— pick a learner —" plus every learner, refreshed when
  learners change). Picking one shows `#progress`, `#conversations`, `#tutor-main` and a banner `#view-as-banner`
  "Viewing as <name> (read-only)", and hides `#new-conversation`, `#mode`'s label, `#ask` and the check answer
  buttons. The empty choice hides them again. Pure `viewAsQuery(me, name)` → `""` for a learner or no name, else
  `"?learner=" + encodeURIComponent(name)`; `api()` paths for progress and conversations append it.
- Tests: the admin's GETs (200 with that learner's rows, 400, 404), a learner's `?learner=` ignored, admin POST still
  403; `viewAsQuery`.
- This changes a pinned test, which the piece updates (and must not freeze):
  `tests/test_aws_assist_ui_tutor_routes.py::test_other_learners_conversation_returns_404_and_admin_403` expects the
  admin's `GET /api/conversations` and `GET /api/conversations/<uuid>` to be 403; they are now 400 `{"error":
  "learner is required"}` (no `learner`), while its two admin POSTs stay 403. `GET /api/progress` answers
  `{"domains": [...]}` (a dict, not a list).

## Piece 3: Sessions (API)

A login can become a session cookie, and logout ends it; Basic auth keeps working for scripts and the MCP server.

- `schema.sql`: `sessions (token_sha256 text PRIMARY KEY, learner_id integer REFERENCES learners(id) ON DELETE
  CASCADE, admin boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now(), expires_at
  timestamptz NOT NULL, CHECK (admin OR learner_id IS NOT NULL))`, no row-level security (admin transactions only).
- `Store`: `create_session(learner_id: int | None, admin: bool) -> str` (token; expires in `SESSION_SECONDS =
  43200`; deletes expired rows), `session(token) -> tuple[Learner | None, bool] | None` ((learner, admin); None when
  missing, expired, or the learner is disabled), `delete_session(token)`. `reset_token` and `disable_learner` delete
  that learner's sessions.
- `models.LoginRequest`: `name: str` (1-64 chars), `password: str` (1-256 chars), `extra="forbid"`.
- `POST /api/login` (body `LoginRequest`, else 400): the same check as Basic auth; valid → 200 `{"name", "admin"}` +
  `Set-Cookie: aws_assist_session=<token>; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`; invalid → 401
  `{"error": "invalid credentials"}`; no store → 503. `POST /api/logout` → deletes the session, 200 `{"ok": true}`
  + the cookie with `Max-Age=0`.
- `authenticate(settings, store, authorization, cookie=None)`: a valid session cookie first, then Basic.
- A cookie-authenticated non-GET request needs `X-Requested-With: aws-assist-ui`, else 403 `{"error": "missing
  X-Requested-With"}` (cross-site forms can't set it).
- A 401 carries `WWW-Authenticate` only when the request has no `X-Requested-With: aws-assist-ui` (so the page never
  triggers the browser's prompt). `GET /` serves the page to anyone, whatever the credentials; `/api/graph` still
  needs a login. Update (don't freeze) `tests/test_aws_assist_ui_app.py::
  test_root_and_api_graph_require_basic_auth_when_token_set`: `/` without a login and with a wrong password is now
  200 with the page; `/api/graph` stays 401 with `WWW-Authenticate`. Also update (don't freeze)
  `tests/test_aws_assist_ui_learners.py::test_root_and_api_graph_reject_disabled_learner`: for `/` its three
  requests (disabled learner, wrong password, none) are now 200; for `/api/graph` they stay 401. Those two are the
  only existing tests this piece changes. `PostgresStore.reset_token` must stay one `execute`
  (`tests/test_aws_assist_accounts_1.py` pins it): end sessions in the same statement. New routes go before
  `_handle`'s non-GET 405.
- Tests: the store's sessions (expiry, disable and reset end them), login/logout and the cookie's attributes, cookie
  auth on `/api/me`, the header rule, the challenge rule, Basic still works.

## Piece 4: The login page

The page has its own login form and a logout button instead of the browser's prompt.

- `api()` always sends `X-Requested-With: aws-assist-ui`. When a request returns 401 the page shows `<form
  id="login">` (`#login-name`, `#login-password` type password, `#login-submit`, `#login-error`) and hides the tabs
  and views; `POST /api/login` then reloads the state (`loadMe()`, the graph). A logged-in header shows `#whoami`
  ("admin" or the learner's name) and `#logout` (`POST /api/logout`, then the login form).
- Pure `loginView(me, status)` → `"login"` after a 401, else `"app"`; `whoLabel(me)` → `"admin"`, the name, or `""`.
- README: how to log in and out; Basic auth still works for scripts; plain HTTP means the cookie is as exposed as
  Basic credentials (TLS needs a domain and an ACM certificate, out of scope).
- Tests: `loginView`, `whoLabel`, the page has the form's ids and sends the header.
- Keep `tests/test_aws_assist_ui_app.py`'s page source checks passing unchanged (e.g. `api("/api/admin/learners")`,
  `<div id="learners" hidden>`, no `innerHTML`, at least five `textContent`): add to the page, don't rewrite those
  lines. The page's 401 handling covers `/api/graph`, `/api/me` and every other `api()` call.
