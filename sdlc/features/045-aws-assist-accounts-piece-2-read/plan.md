<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-2@4baa17e -->
## Approach
Add one `Handler._reader()` helper in `app.py` that resolves the current learner — the logged-in learner for learner auth, or the admin's `?learner=` name (400/404 on missing/unknown) — and switch `_progress()` plus the two existing conversation GET handlers to it, leaving routes, store methods and response shapes untouched. Then add the admin Tutor-tab view-as selector and read-only state to `index.html` with pure `viewAsQuery`, `viewAsOptions` and `viewAsBannerText` helpers, a `currentViewAs` module value, an `applyViewAs` DOM toggle, and query-appending progress/conversation loaders.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Admin requests to `GET /api/conversations?learner=<name>` and `GET /api/conversations/<uuid>?learner=<name>` return 200 with that learner's rows in the existing conversation/message shapes; missing `learner` returns 400 `{"error": "learner is required"}` and an unknown learner returns 404 `{"error": "learner not found"}`. | 1, 2, 3, 4, 8 | Phase 1 |
| A learner's `?learner=<other name>` is ignored: `GET /api/conversations` and the conversation detail still return only that learner's own rows. | 5, 6 | Phase 1 |
| An admin POST to the learner-only tutor/conversation routes still returns 403, so view-as cannot write history or spend a learner's daily limit. | 7 | Phase 1 |
| The admin's Tutor tab has a `#view-as` select with "— pick a learner —" plus every learner, refreshed when learners change; picking one shows `#progress`, `#conversations`, `#tutor-main` and banner `#view-as-banner` "Viewing as <name> (read-only)", and hides `#new-conversation`, `#mode`'s label, `#ask` and the check-answer buttons; the empty choice hides them again. | 9, 10, 11, 12, 13, 14, 15, 16, 21 | Phase 2 |
| `viewAsQuery(me, name)` returns `""` for a learner or no name, otherwise `"?learner=" + encodeURIComponent(name)`, and the page's progress and conversations API paths append it. | 17, 18, 19, 20 | Phase 2 |
| The existing tests still pass. | 22 | Phase 1, Phase 2 |

## Phase 1: Conversation GETs read a selected learner
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_accounts_2.py -->
<!-- frozen: aws-assist-ui/store.py, aws-assist-ui/models.py, aws-assist-mcp/server.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_history.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_store_messages.py, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_mcp.py -->

**Goal:** An admin's `GET /api/conversations` and `GET /api/conversations/<uuid>` accept `?learner=<name>` and return that learner's rows, while learner logins ignore the parameter and admin POSTs still 403.

**Changes:**
- `aws-assist-ui/app.py`: add `Handler._reader(self) -> Learner | None` with exactly this behaviour (reuse the store reference and the 401 call the file already uses in `_learner_only()`; reuse the `urllib.parse` imports already at the top of the file for `_progress()`):
  - `if self._history_unavailable(): return None` (this must run first, so a missing store is 503 before any login or `learner` checks).
  - `auth = self._auth()`; if `not auth.valid`, send the same 401 that `_learner_only()` sends today (`WWW-Authenticate: Basic realm="aws-assist-ui"`, e.g. `self._send(401, {"error": "unauthorized"}, extra_headers={"WWW-Authenticate": 'Basic realm="aws-assist-ui"'})`) and `return None`.
  - If `not auth.admin`, `return auth.learner` (a learner login ignores the `learner` query parameter).
  - Otherwise parse `name = (parse_qs(urlparse(self.path).query).get("learner") or [""])[0]` (an empty `?learner=` yields `""`, same as missing); if `not name`, `self._send(400, {"error": "learner is required"})` and `return None`.
  - `learner = <store>.learner_by_name(name)`; if `None`, `self._send(404, {"error": "learner not found"})` and `return None`; else `return learner`.
- `aws-assist-ui/app.py`: in the existing `Handler._progress(self)`, delete the store/login/`learner`-parameter prologue and use `learner = self._reader(); if learner is None: return`; keep the existing success `_send` and response shape unchanged.
- `aws-assist-ui/app.py`: in the existing handler for `GET /api/conversations` (the one reached from `_handle(method)` that today resolves a learner before `self.store.list_conversations(learner.id)`), replace that resolution with `learner = self._reader(); if learner is None: return`; keep the existing list construction and `_send` call.
- `aws-assist-ui/app.py`: in the existing handler for `GET /api/conversations/<uuid>`, do the same replacement before the existing `get_conversation(learner.id, id)` / `list_messages(learner.id, id)` calls and the existing `{"conversation", "messages"}` `_send`; keep the existing not-found error.
- No route names, `Store`/`MemoryStore`/`PostgresStore`, settings, dependencies or README route rows change.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_2.py` (new file; imports `test_aws_assist_ui_app`, and `from test_aws_assist_ui_learners import ADMIN, _call, _create, _json, _settings, server`, plus `from store import MemoryStore` after putting `aws-assist-ui/` on `sys.path`), test `test_admin_conversations_with_learner_returns_only_that_learners_rows`: `store = MemoryStore(); base = server(_settings(), store=store)`; `_create(base, "alice")`, `_create(base, "bob")`; seed `store.create_conversation(alice.id, "learn", "Alice chat")` and the same for bob; `GET /api/conversations?learner=alice` as `ADMIN`; assert 200, titles `["Alice chat"]`, each row's keys exactly `{"id","learner_id","mode","title","node_id","created_at"}`, and `learner_id == alice.id`. Proves spec 1.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_admin_conversation_detail_with_learner_returns_conversation_and_messages`: same fixture with one alice conversation and no messages; `GET /api/conversations/<conv.id>?learner=alice` as `ADMIN`; assert 200, `set(body) == {"conversation","messages"}`, `body["conversation"]["title"] == "Alice chat"`, `body["messages"] == []`. Proves spec 2.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_conversation_gets_without_or_empty_learner_return_400`: as `ADMIN`, request `/api/conversations`, `/api/conversations?learner=`, and `/api/conversations/<uuid4()>` with no query; each is 400 `{"error": "learner is required"}`. Proves spec 3 and the empty-value assumption.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_conversation_gets_with_unknown_learner_return_404`: as `ADMIN`, `/api/conversations?learner=nobody` and `/api/conversations/<uuid4()>?learner=nobody`; each is 404 `{"error": "learner not found"}`. Proves spec 4.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_learner_learner_query_is_ignored_for_conversation_list`: `_create` alice (returns token) and bob, seed one conversation each; `GET /api/conversations?learner=bob` with `auth=("alice", alice_token)`; assert 200 and titles `["Alice chat"]`. Proves spec 5.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_learner_learner_query_is_ignored_for_conversation_detail`: `GET /api/conversations/<alice_conv.id>?learner=bob` as alice is 200 with `body["conversation"]["title"] == "Alice chat"`; `GET /api/conversations/<bob_conv.id>` with and without `?learner=bob` as alice produce equal `(status, body)` tuples. Proves spec 6.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_admin_post_to_learner_only_routes_returns_403_and_writes_nothing`: parametrised over a module constant `LEARNER_POSTS` filled with every POST path in `Handler._handle(method)` whose handler begins with `learner = self._learner_only()`, at minimum `("/api/conversations", {"mode": "learn", "title": "Admin write"})`; send each as `ADMIN` with `body=<body>`; assert 403 `{"error": "admin cannot use learner routes"}`, `store.list_conversations(alice.id) == []`, and `store.questions_today(alice.id) == 0`. Proves spec 7.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_conversation_gets_without_store_return_503`: `base = server(_settings(), store=None)`; as `ADMIN`, request `/api/conversations`, `/api/conversations?learner=alice`, `/api/conversations/<uuid4()>` and `/api/conversations/<uuid4()>?learner=alice`; each is 503 `{"error": "history store unavailable"}`. Proves spec 8.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_progress_still_uses_the_selected_learner_and_errors`: as `ADMIN`, `/api/progress?learner=alice` is 200 with a list, `/api/progress` is 400 `{"error": "learner is required"}`, `/api/progress?learner=nobody` is 404 `{"error": "learner not found"}`, and as alice `?learner=bob` returns the same `(status, body)` as without it. Proves the `_progress()` refactor preserves the existing behaviour.
- [ ] No existing test is modified. Each test uses a fresh `MemoryStore` and the existing `server` fixture, which stops its handler after the test.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_2.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Tutor tab view-as selector and read-only state
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_accounts_2.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/models.py, aws-assist-mcp/server.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_history.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, tests/test_aws_assist_accounts_1.py, tests/test_aws_assist_mcp.py -->

**Goal:** The admin's Tutor tab lists every learner in `#view-as`, shows a read-only banner and learner data when one is picked, hides write/answer controls, and appends the learner query to progress/conversation requests; learners never see it.

**Changes:**
- `aws-assist-ui/index.html`, top of the page's `<script>` (the pure-function section above the `if (typeof document ...)` block), add:
  - `viewAsQuery(me, name)`: `if (!me || !me.admin || !name) return ""; return "?learner=" + encodeURIComponent(name);`
  - `viewAsOptions(learners)`: returns `[{label: "— pick a learner —", value: ""}]` followed by `{label: entry.name, value: entry.name}` for every entry in `learners` (do not filter on `disabled`).
  - `viewAsBannerText(name)`: `return name ? "Viewing as " + name + " (read-only)" : "";`
- `aws-assist-ui/index.html`, inside the existing `#learners` admin block (next to `#learner-list`), add `<label for="view-as">View as</label>`, `<select id="view-as"><option value="">— pick a learner —</option></select>` and `<div id="view-as-banner" hidden></div>`. Because `loadMe()` already hides `#learners` for non-admins, a learner never sees them; also set `document.getElementById('view-as').hidden = !currentMe.admin` inside `loadMe()`.
- `aws-assist-ui/index.html`, inside the DOM block, add `let currentViewAs = "";` and exactly this function (single quotes on ids so the phase tests can assert the lines):
```js
function applyViewAs(name) {
  currentViewAs = name || "";
  const on = !!currentViewAs;
  document.getElementById('view-as-banner').textContent = viewAsBannerText(currentViewAs);
  document.getElementById('view-as-banner').hidden = !on;
  document.getElementById('progress').hidden = !on;
  document.getElementById('conversations').hidden = !on;
  document.getElementById('tutor-main').hidden = !on;
  document.getElementById('new-conversation').hidden = on;
  document.getElementById('ask').hidden = on;
  const mode = document.getElementById('mode');
  const modeLabel = document.querySelector('label[for="mode"]') || (mode ? mode.closest('label') : null);
  if (modeLabel) modeLabel.hidden = on;
  document.querySelectorAll('[data-view-as-hide]').forEach(function (button) {
    button.hidden = on;
  });
}
```
- `aws-assist-ui/index.html`: in the existing function that renders the admin learner list from `GET /api/admin/learners`, after rendering the `learnerRow()` rows, rebuild `#view-as` without `innerHTML`: `select.replaceChildren()`, then for each result of `viewAsOptions(learners)` create an `<option>` with `document.createElement('option')`, set `.value = choice.value` and `.textContent = choice.label`, and append it; then call `applyViewAs(currentViewAs)`.
- `aws-assist-ui/index.html`: wire the selector once with `document.getElementById('view-as').addEventListener('change', function (event) { applyViewAs(event.target.value); if (currentViewAs) { loadProgress(); loadConversations(); } });` — use the page's existing progress and conversation loader names if they differ from `loadProgress`/`loadConversations`.
- `aws-assist-ui/index.html`: in the existing loaders, append the query to the fetch paths: `api('/api/progress' + viewAsQuery(currentMe, currentViewAs), ...)`, `api('/api/conversations' + viewAsQuery(currentMe, currentViewAs), ...)`, and in the conversation-detail loader `api('/api/conversations/' + id + viewAsQuery(currentMe, currentViewAs), ...)`. Do not add a second fetch helper.
- `aws-assist-ui/index.html`: where the page creates the check-answer buttons for a saved answer (`answer.check`), call `button.setAttribute('data-view-as-hide', '')` and `button.hidden = !!currentViewAs` on every such button, so `applyViewAs` can hide and restore them and newly rendered answers inherit the current state.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_view_as_query_admin_appends_encoded_learner`: `out = test_aws_assist_ui_app._node("process.stdout.write(JSON.stringify(viewAsQuery({name: 'any', admin: true}, 'a b/c')));")`; `json.loads(out) == "?learner=a%20b%2Fc"`. Proves spec 17.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_view_as_query_empty_for_learner_or_blank_name`: node-evaluate `[viewAsQuery({name: 'alice', admin: false}, 'bob'), viewAsQuery({name: 'any', admin: true}, ''), viewAsQuery({name: 'any', admin: true}, null)]`; equals `["", "", ""]`. Proves spec 18 and the no-name half of spec 20.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_view_as_options_placeholder_plus_every_learner_including_disabled`: node-evaluate `viewAsOptions([{name: 'alice', disabled: false}, {name: 'bob', disabled: true}])`; equals `[{"label": "— pick a learner —", "value": ""}, {"label": "alice", "value": "alice"}, {"label": "bob", "value": "bob"}]`. Proves spec 9.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_view_as_options_empty_list_is_placeholder_only`: node-evaluate `viewAsOptions([])`; equals `[{"label": "— pick a learner —", "value": ""}]`. Proves spec 10.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_view_as_banner_text_is_exact`: node-evaluate `[viewAsBannerText('alice'), viewAsBannerText('')]`; equals `["Viewing as alice (read-only)", ""]`. Proves spec 12.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_index_html_has_view_as_select_banner_and_placeholder`: read `aws-assist-ui/index.html`; assert `id="view-as"`, `id="view-as-banner"` and `— pick a learner —` are present, and that the select and banner sit inside the `#learners` markup (assert the substring between `id="learners"` and the next `id="progress"` contains both ids). Proves the visible-placement half of spec 21.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_index_html_apply_view_as_toggles_every_required_id`: assert the page contains `function applyViewAs(name)`, `viewAsBannerText(`, `document.getElementById('view-as-banner').hidden = !on`, `document.getElementById('progress').hidden = !on`, `document.getElementById('conversations').hidden = !on`, `document.getElementById('tutor-main').hidden = !on`, `document.getElementById('new-conversation').hidden = on`, `document.getElementById('ask').hidden = on`, `document.querySelector('label[for="mode"]')`, and `document.querySelectorAll('[data-view-as-hide]')`. Together with `viewAsBannerText`, proves specs 11, 13, 14, 15 and the hidden-at-start half of 16.
- [ ] `tests/test_aws_assist_accounts_2.py`, test `test_index_html_view_as_wiring_hides_select_from_learners_and_appends_query`: assert the page contains `document.getElementById('view-as').hidden = !currentMe.admin`, `"view-as').addEventListener('change'"`, `viewAsOptions(`, `createElement('option')`, `data-view-as-hide`, and at least three occurrences of `viewAsQuery(currentMe, currentViewAs)` (the progress loader, the conversations loader and the conversation-detail loader). Proves specs 19, 20 and the learner-invisibility half of 21.
- [ ] Re-run the Phase 1 tests in the same file: the admin/learner conversation GET cases, the 400/404/503 cases and the admin-POST 403 case still pass.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_2.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `_reader()` changes what an admin gets from the two conversation GETs (previously `_learner_only()` 403, now 200/400/404). If an existing history or tutor-route test pins the old admin 403, Phase 1's new file still passes but the final whole-suite run fails; stop and revise this plan rather than silently editing the frozen test.
- `_progress()` is refactored onto `_reader()`; a wrong store/401 branch would regress progress for learners. The Phase 1 progress test and the frozen history/tutor tests catch it.
- The page's `hidden` toggles assume the existing hide mechanism works for `#progress`/`#conversations`/`#tutor-main` (it already does for the admin's initial load); if a stylesheet overrides `[hidden]`, the static page tests pass but the state is visually wrong, so the reviewer must check `applyViewAs` against the page's existing hiding style.
- The check-answer buttons are created by page code whose function name is not in the facts; if the builder cannot find the renderer, `data-view-as-hide` is never set and the Phase 2 static test fails, forcing a plan revision.
- The Phase 2 static tests assert exact strings in `applyViewAs`; reformatting those statements fails the tests even if behaviour is right, so write them exactly as specified.

## Open questions
- The exact POST paths guarded by `_learner_only()` beyond `POST /api/conversations` are not in the facts; the Phase 1 test enumerates them from `Handler._handle(method)` at build time and uses each handler's own body shape. Assumption: `_learner_only()` runs before body parsing, so a minimal valid body is enough to observe the 403.
- The spec types `_reader(self) -> Learner`; the plan implements `Learner | None` because the helper sends error responses and returns, matching the existing `_learner_only()` convention.
- The 401 body text of the existing `_learner_only()` branch is not in the facts; `_reader()` must reuse that exact call rather than invent a body (no new test asserts the 401 body).
- The names of the existing learner-list renderer, progress/conversation loaders and check-answer renderer are not in the facts; the plan identifies them by the API path or element they handle, and the new page tests assert the documented behaviour plus the new names (`viewAsQuery`, `viewAsOptions`, `viewAsBannerText`, `applyViewAs`, `currentViewAs`), not the old internal names.
- An empty `?learner=` is treated as missing (400) for the admin, per the spec's open-question assumption; `parse_qs` without `keep_blank_values` gives this.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/045-aws-assist-accounts-piece-2-read/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/045-aws-assist-accounts-piece-2-read`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

