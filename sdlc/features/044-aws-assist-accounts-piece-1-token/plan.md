<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#piece-1@290071b -->
## Approach
Add `reset_token` to the three store classes, expose it through one admin-only `POST /api/admin/learners/<name>/token` route, wire a `New token` button and one-time `tokenMessage` into the existing learner row, and add the MCP `reset_learner_token` tool plus README/test updates. No new dependency, setting, secret or environment variable is introduced.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `Store.reset_token(name)` is implemented for `Store`, `MemoryStore`, and `PostgresStore`: resetting issues a new token stored only as SHA-256, makes the old token fail, re-enables a disabled learner, and returns `None` for an unknown name. | 1–6 | 1 |
| `POST /api/admin/learners/<name>/token` returns `200 {"name", "token", "disabled": false}` for an admin, `404` for an unknown learner, `403` for a learner, `401` without a login, and `503` without a store; the new route appears in `aws-assist-ui/README.md`’s `## Routes` table. | 7–12 | 2 |
| Every learner row, including disabled rows, has a “New token” button that confirms, shows the one-time token in `#learner-token` via `tokenMessage(name, token)`, and redraws the row as enabled. | 13–20 | 3 |
| `aws-assist-mcp` exposes `reset_learner_token(name) -> dict` calling the new route, documents it in the README tool table, and its pinned tests expect six tools. | 21–23 | 4 |
| A new `tests/test_aws_assist_accounts_1.py` covers the `MemoryStore` reset behavior, the route’s `200/404/403/401`, `tokenMessage`, and the MCP tool against the real handler. | 24 | 1, 2, 3, 4 |
| The existing tests still pass. | 25 | 1–4 (MCP pinned tests in 4) |

## Phase 1: Store token reset
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/store.py, tests/test_aws_assist_accounts_1.py -->
<!-- frozen: tests/test_aws_assist_ui_*.py, tests/test_aws_assist_mcp.py -->

**Goal:** Resetting a known learner’s token returns a new one-time token, stores only its SHA-256, invalidates the old token, re-enables the learner, and returns `None` for unknown or empty names.

**Changes:**
- `aws-assist-ui/store.py`: add `Store.reset_token(self, name: str) -> tuple[Learner, str] | None` that raises `NotImplementedError`.
- `aws-assist-ui/store.py`: add `MemoryStore.reset_token(self, name: str) -> tuple[Learner, str] | None`. Iterate `self._learners.items()` for a learner whose `name == name`; if none, return `None` without calling `_check_name`, so the empty name also returns `None`. On a match: `token = secrets.token_urlsafe(24)`, set `self._token_hashes[learner_id] = _hash(token)`, replace `self._learners[learner_id]` with `learner.model_copy(update={"disabled": False})`, and return `(updated_learner, token)`.
- `aws-assist-ui/store.py`: add `PostgresStore.reset_token(self, name: str) -> tuple[Learner, str] | None`. Generate `token = secrets.token_urlsafe(24)`, open `with self._tx(None, True) as cur:`, execute exactly `UPDATE learners SET token_sha256 = %s, disabled = false WHERE name = %s RETURNING id, name, disabled, created_at` with `(_hash(token), name)`, call `row = cur.fetchone()`, return `None` when `row is None`, otherwise return `(Learner(**row), token)`.
- `tests/test_aws_assist_accounts_1.py`: create the file with top-level imports `hashlib`, `sys`, `datetime.datetime`, `datetime.timezone`, `pathlib.Path`, insert `sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aws-assist-ui"))`, then import `MemoryStore` and `PostgresStore` from `store`. No servers, threads or fixtures are started in this phase.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_memory_store_reset_token_issues_new_token_and_old_token_fails`: create `MemoryStore`, `learner, old = store.create_learner("alice")`, call `result = store.reset_token("alice")`; assert `result` is a tuple, `result[0].name == "alice"`, `result[0].disabled is False`, `result[1] != old`, `store.verify_token("alice", result[1]) == result[0]`, and `store.verify_token("alice", old) is None`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_memory_store_reset_token_re_enables_disabled_learner`: create and disable `"alice"`, assert `store.list_learners()[0].disabled is True`, reset, then assert `store.list_learners()[0].disabled is False`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_memory_store_reset_token_unknown_and_empty_names_return_none`: assert `store.reset_token("nobody") is None` and `store.reset_token("") is None`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_memory_store_reset_token_stores_only_sha256`: after reset, assert `store._token_hashes[learner.id] == hashlib.sha256(token.encode()).hexdigest()` and `store._token_hashes[learner.id] != token`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_postgres_store_reset_token_uses_approved_statement_and_returns_new_token`: create `PostgresStore` with `object.__new__(PostgresStore)`, assign `store._tx = lambda learner_id, admin: fake_tx` where `fake_tx` is a context manager yielding a fake cursor. The fake cursor records `execute(sql, params)` and returns `{"id": 1, "name": "alice", "disabled": False, "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc)}` from `fetchone()`. Assert the normalized SQL contains `UPDATE learners SET token_sha256 = %s, disabled = false WHERE name = %s` and `RETURNING id, name, disabled, created_at`, assert `params[1] == "alice"`, assert `params[0] == hashlib.sha256(returned_token.encode()).hexdigest()`, and assert the returned learner has `disabled is False`.
- [ ] No teardown needed: these tests use only local in-memory state and a fake cursor.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_1.py -v -k "memory_store_reset_token or postgres_store_reset_token"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Admin token-reset route
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, aws-assist-ui/README.md, tests/test_aws_assist_accounts_1.py -->
<!-- frozen: tests/test_aws_assist_ui_*.py, tests/test_aws_assist_mcp.py -->

**Goal:** `POST /api/admin/learners/<name>/token` returns the specified 200/404/403/401/503 answers and is documented in the routes table.

**Changes:**
- `aws-assist-ui/app.py`: add after `_DISABLE_RE`:
  ```python
  _TOKEN_RE = re.compile(r"/api/admin/learners/([a-z][a-z0-9-]{1,31})/token")
  ```
- `aws-assist-ui/app.py`: in `Handler._handle(self, method: str)`, add the token route with the other admin POST routes, using the same admin check and store-availability pattern as the existing `/disable` route. On a `POST` full match of `_TOKEN_RE`: run the existing `_require_admin()` check and return immediately on rejection; when the handler’s configured store is absent, call `self._history_unavailable()` and return; otherwise call `result = store.reset_token(match.group(1))`. If `result is None`, call `self._send(404, {"error": "learner not found"})`. Otherwise unpack `learner, token = result` and call `self._send(200, {"name": learner.name, "token": token, "disabled": False})`. Do not read a JSON body.
- `aws-assist-ui/README.md`: add a `## Routes` table row for `POST /api/admin/learners/<name>/token` documenting admin `200` with `{"name", "token", "disabled": false}`, unknown learner `404`, learner `403`, no login `401`, and no store `503`.
- `tests/test_aws_assist_accounts_1.py`: extend the imports with `urllib.error.HTTPError`, `urllib.request.Request`, `urllib.request.urlopen`, and from `test_aws_assist_ui_learners` import `ADMIN`, `_call`, `_create`, `_json`, `_settings`, and `server as ui_server`. Use `ui_server(_settings(token="admin-secret"), store=store)` to start the real handler.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_token_route_returns_200_and_re_enables_learner`: start `ui_server` with a `MemoryStore`, create `"alice"` via `_create(base, "alice")`, disable via `POST /api/admin/learners/alice/disable` with `auth=ADMIN`, then call `POST /api/admin/learners/alice/token` with `auth=ADMIN`; assert status `200`, body keys exactly `{"name", "token", "disabled"}`, `body["name"] == "alice"`, `isinstance(body["token"], str)`, `body["token"] != old_token`, and `body["disabled"] is False`. Also call `GET /api/me` with `auth=("alice", body["token"])` and assert `200` with `{"name": "alice", "admin": False}`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_token_route_unknown_learner_returns_404`: call the route with `ADMIN` for valid name `"nobody"`; assert `404` and `{"error": "learner not found"}`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_token_route_learner_returns_403`: create `"alice"`, call the route with `auth=("alice", token)`; assert `403` and `{"error": "forbidden"}`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_token_route_without_login_returns_401_with_basic_realm`: build a `urllib.request.Request(base + "/api/admin/learners/alice/token", method="POST")` with no `Authorization`, call `urlopen`, catch `HTTPError`; assert `e.code == 401` and `e.headers["WWW-Authenticate"] == 'Basic realm="aws-assist-ui"'`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_token_route_without_store_returns_503`: start `ui_server(_settings(token="admin-secret"), store=None)` and call the route with `ADMIN`; assert `503` and `{"error": "history store unavailable"}`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_token_route_is_documented_in_readme`: read `aws-assist-ui/README.md`, assert it contains `POST /api/admin/learners/<name>/token`, `404`, `403`, `401`, and `503`.
- [ ] All started servers are stopped by the existing `ui_server` fixture teardown; no new background threads or processes are created.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_1.py -v -k "reset_token_route"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Learner-row New token button
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_accounts_1.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py -->

**Goal:** Every learner row, enabled or disabled, has a `New token` button that confirms, posts to the new route, shows the one-time message, and redraws the learner as enabled.

**Changes:**
- `aws-assist-ui/index.html`: add these pure functions near the top of the page’s `<script>`:
  ```javascript
  function tokenMessage(name, token) {
    return `New token for ${name} (shown once, give it to them now): ${token}`;
  }
  function tokenConfirm(name) {
    return `Give ${name} a new token? The old one stops working.`;
  }
  function tokenPath(name) {
    return `/api/admin/learners/${encodeURIComponent(name)}/token`;
  }
  function newTokenButtonLabel(learner) {
    return "New token";
  }
  function applyTokenReset(learner, token) {
    return {
      message: tokenMessage(learner.name, token),
      learner: { name: learner.name, disabled: false }
    };
  }
  async function requestNewToken(name, confirmFn = confirm, apiFn = api) {
    if (!confirmFn(tokenConfirm(name))) return null;
    return apiFn(tokenPath(name), { method: "POST" });
  }
  ```
- `aws-assist-ui/index.html`: in the existing `learnerRow(learner)` row builder, create a `button` with `button.type = "button"`, `button.textContent = newTokenButtonLabel(learner)`, and a click listener for that learner. The listener must call `requestNewToken(learner.name)`; when it returns `null`, do nothing; when it returns a body, call `const applied = applyTokenReset(learner, body.token)`, set `document.querySelector("#learner-token").textContent = applied.message`, then use the page’s existing learner-list redraw path with `applied.learner` so that learner’s row is redrawn with `disabled: false`. Do not add `innerHTML`.
- `tests/test_aws_assist_accounts_1.py`: import `json` and `_node` from `test_aws_assist_ui_app`. Use `_node(extra)` to evaluate the page script plus the supplied extra JavaScript and parse returned JSON from stdout.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_token_message_exact_text`: use `_node` to evaluate `JSON.stringify(tokenMessage("alice", "tok"))`; assert the result equals `"New token for alice (shown once, give it to them now): tok"`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_new_token_button_label_is_same_for_enabled_and_disabled`: use `_node` to evaluate `newTokenButtonLabel({name: "alice", disabled: false})` and `newTokenButtonLabel({name: "alice", disabled: true})`; assert both are exactly `"New token"`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_new_token_request_cancel_makes_no_api_call`: use `_node` with an async IIFE that passes `confirmFn` returning `false` and an `apiFn` that records calls; call `await requestNewToken("alice", confirmFn, apiFn)`; assert the confirm function received exactly `"Give alice a new token? The old one stops working."`, `apiFn` was not called, and the result is `null`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_new_token_request_accept_posts_to_admin_token_route`: pass `confirmFn` returning `true` and `apiFn` recording `(path, options)` and resolving to `{"name": "alice", "token": "newtok", "disabled": false}`; assert `apiFn` received path `/api/admin/learners/alice/token` and options exactly `{"method": "POST"}`, and the returned body is the API body.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_new_token_success_applies_message_and_disabled_false`: call `applyTokenReset({name: "alice", disabled: true}, "newtok")`; assert `message` equals `tokenMessage("alice", "newtok")` and `learner` equals `{"name": "alice", "disabled": false}`.
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_index_html_wires_new_token_button_without_innerhtml`: read `aws-assist-ui/index.html`, assert the `learnerRow` body contains `newTokenButtonLabel(learner)`, the handler contains `applyTokenReset`, the handler assigns `document.querySelector("#learner-token").textContent`, and the file does not contain `innerHTML`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_1.py -v -k "token_message or new_token"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: MCP reset tool
<!-- phase: 4 -->
<!-- targets: aws-assist-mcp/server.py, aws-assist-mcp/README.md, tests/test_aws_assist_mcp.py, tests/test_aws_assist_accounts_1.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/index.html, aws-assist-ui/README.md, tests/test_aws_assist_ui_*.py -->

**Goal:** The MCP server exposes `reset_learner_token(name) -> dict`, documents it, and the pinned tests expect exactly six tools.

**Changes:**
- `aws-assist-mcp/server.py`: add after the existing tool functions:
  ```python
  @server.tool()
  def reset_learner_token(name: str) -> dict:
      """Reset a learner's token. The old token stops working immediately."""
      return _api("POST", f"/api/admin/learners/{name}/token")
  ```
  It must call the existing `_api(method: str, path: str, body: dict | None = None)` helper with no body.
- `aws-assist-mcp/README.md`: add a `Tools` table row:
  `| reset_learner_token(name) | POST /api/admin/learners/<name>/token | {"name", "token", "disabled": false}: the token is shown only this once; the old token stops working |`
- `tests/test_aws_assist_mcp.py`: rename `test_server_lists_exactly_five_tools` to `test_server_lists_exactly_six_tools` and update it to assert exactly six tool names including `reset_learner_token` alongside `cluster_graph`, `search_notes`, `list_learners`, `create_learner`, and `learner_progress`.
- `tests/test_aws_assist_mcp.py`: update `test_mcp_readme_documents_env_tools_and_claude_command` to assert `aws-assist-mcp/README.md` contains `reset_learner_token(name)` and `POST /api/admin/learners/<name>/token`.
- `tests/test_aws_assist_accounts_1.py`: import `_call` from `test_aws_assist_mcp` and reuse `ui_server` and `_settings`. Add the MCP-against-real-handler test below.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_1.py`, test `test_reset_learner_token_tool_against_real_handler(ui_server, monkeypatch)`: create `store = MemoryStore()`, `learner, old = store.create_learner("alice")`, disable `"alice"`, start `base = ui_server(_settings(token="admin-secret"), store=store)`, set `monkeypatch.setenv("AWS_ASSIST_URL", base)` and `monkeypatch.setenv("AWS_ASSIST_TOKEN", "admin-secret")`, call `body = _call("reset_learner_token", {"name": "alice"})`; assert `body["name"] == "alice"`, `body["disabled"] is False`, `body["token"] != old`, `store.verify_token("alice", old) is None`, and `store.verify_token("alice", body["token"]).name == "alice"`.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_server_lists_exactly_six_tools`: assert the tool list has length six and the set equals `{"cluster_graph", "search_notes", "list_learners", "create_learner", "learner_progress", "reset_learner_token"}`.
- [ ] `tests/test_aws_assist_mcp.py`, test `test_mcp_readme_documents_env_tools_and_claude_command`: assert the README contains the `reset_learner_token` row and the new route path.
- [ ] The existing `ui_server` fixture handles server shutdown; no new background thread or process is left running.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_1.py::test_reset_learner_token_tool_against_real_handler tests/test_aws_assist_mcp.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `MemoryStore.reset_token` must return `None` for empty names; calling `_check_name` first would raise instead. Phase 1’s unknown/empty test catches this.
- `PostgresStore.reset_token` must use the approved `UPDATE ... RETURNING` statement and an admin transaction. Phase 1’s fake-cursor test catches a wrong statement, parameters, or disabled flag.
- The route must check authentication before store availability, or no-login with no store can become 503 instead of 401. Phase 2’s 401 and 503 tests catch this.
- The route must be matched before the generic POST 405 path and must not consume a body. Phase 2’s 200/404 tests catch routing mistakes.
- Disabled learners must still get the `New token` button. Phase 3’s `newTokenButtonLabel` test and source check catch a disabled-only branch that omits it.
- Reusing the existing learner-list redraw path without `innerHTML` is constrained by existing page tests. Phase 3’s source check and the final whole suite catch regressions.
- Updating the MCP tool list changes the pinned tool-count test and README test. Phase 4 runs the full `tests/test_aws_assist_mcp.py` so both pinned tests and the other MCP tools are checked together.

## Open questions
- The exact name of the existing `index.html` learner-list redraw helper is not in the provided facts. Assumption: reuse that existing redraw path; the new tests prove the pure `applyTokenReset`/`requestNewToken` behavior and assert the wiring via `index.html` source checks, without depending on the helper’s name.
- The new test imports sibling helpers as `from test_aws_assist_ui_learners import ...`, `from test_aws_assist_ui_app import _node`, and `from test_aws_assist_mcp import _call`. Assumption: pytest already exposes the `tests/` directory on `sys.path`, matching the existing suite’s helper style.
- `PostgresStore.reset_token` is checked with a fake `_tx` cursor, not a real Postgres instance, because “no Postgres-backed test setup” is in scope.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/044-aws-assist-accounts-piece-1-token/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/044-aws-assist-accounts-piece-1-token`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

