<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-2@ab912d7 -->
## Approach
Add one backend `_reader()` helper so the admin's `?learner=` selects a learner while a learner's query is ignored, then wire the existing conversation/progress GETs through it; on the page, add the admin-only `#view-as` controls, pure view-as functions, and a small DOM apply function that toggles the existing read-only controls and appends `viewAsQuery(...)` to the existing API paths.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Admin requests to `GET /api/conversations?learner=<name>` and `GET /api/conversations/<uuid>?learner=<name>` return 200 with that learner's rows in the existing conversation/message shapes; missing `learner` returns 400 `{"error": "learner is required"}` and an unknown learner returns 404 `{"error": "learner not found"}`. | 1, 2, 3, 4, 8 | Phase 1 |
| A learner's `?learner=<other name>` is ignored: `GET /api/conversations` and the conversation detail still return only that learner's own rows. | 5, 6 | Phase 1 |
| An admin POST to the learner-only tutor/conversation routes still returns 403, so view-as cannot write history or spend a learner's daily limit. | 7 | Phase 1 |
| The admin's Tutor tab has a `#view-as` select with "— pick a learner —" plus every learner, refreshed when learners change; picking one shows `#progress`, `#conversations`, `#tutor-main` and banner `#view-as-banner` "Viewing as <name> (read-only)", and hides `#new-conversation`, `#mode`'s label, `#ask` and the check-answer buttons; the empty choice hides them again. | 9, 10, 11, 12, 13, 14, 15, 16, 21 | Phase 2, Phase 3 |
| `viewAsQuery(me, name)` returns `""` for a learner or no name, otherwise `"?learner=" + encodeURIComponent(name)`, and the page's progress and conversations API paths append it. | 17, 18, 19, 20 | Phase 2, Phase 3 |
| The existing tests still pass. | 22 | Phase 1, Phase 2, Phase 3 |

## Phase 1: Backend read-as learner selection

<!-- phase: 1 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_ui_tutor_routes.py -->
<!-- frozen: tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_store.py -->

**Goal:** The two conversation GETs and `/api/progress` use one `_reader()` helper: learners always read their own rows, admins read the learner named by `?learner=`, and no POST route becomes admin-usable.

**Changes:**
- `aws-assist-ui/app.py`: add `Handler._reader(self) -> Learner | None`. It calls `self._auth()`: if `auth.learner is not None`, return that learner. Otherwise read the query parameter `learner` with the same query parser already used by `_progress()` (`urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("learner", [""])[0]` if inlining is needed). If the value is `""`, call `self._send(400, {"error": "learner is required"})` and return `None`. Look the name up with the same store expression already used by `_progress()` (do not add a new store attribute). If the lookup returns `None`, call `self._send(404, {"error": "learner not found"})` and return `None`. Otherwise return the `Learner`.
- `aws-assist-ui/app.py`: change `Handler._progress(self)` to start with `learner = self._reader(); if learner is None: return`, then keep its existing computation and response exactly as `{"domains": [...]}` using `learner.id`.
- `aws-assist-ui/app.py`: in `_handle`, for `GET /api/conversations` and `GET /api/conversations/<uuid>`, keep the existing `_history_unavailable()` check first, then call `learner = self._reader(); if learner is None: return`. Use `store.list_conversations(learner.id)` for the list route and the existing `store.get_conversation(learner.id, UUID(uuid))` plus `store.list_messages(learner.id, conversation.id)` for the detail route. Keep their existing JSON shapes and existing 404 shape for a conversation that is not the reader's.
- `aws-assist-ui/app.py`: remove `_learner_only()` from these two GET paths only. Do not change any `_learner_only()` POST route, any `Store`/`MemoryStore`/`PostgresStore` method, or any route name.
- `tests/test_aws_assist_ui_tutor_routes.py`: update only `test_other_learners_conversation_returns_404_and_admin_403`. Its admin `GET /api/conversations` and admin `GET /api/conversations/<uuid>` assertions become 400 `{"error": "learner is required"}`; its two admin POST assertions stay 403.
- `tests/test_aws_assist_accounts_2.py`: new file importing `test_aws_assist_ui_learners as learners` and using the existing `MemoryStore`, `learners._call`, `learners._json`, `learners.ADMIN`, `learners._settings`, and `learners._create` helpers. Define a local `ui_server` fixture that starts the real handler with `MemoryStore`, yields `(base_url, store)`, and stops the HTTP server in fixture teardown.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_admin_conversation_list_uses_selected_learner`: create alice and bob with `store.create_learner`, create one conversation for each with `store.create_conversation`, then `GET /api/conversations?learner=alice` with `auth=learners.ADMIN`; assert 200 and the returned list contains only alice's conversation id/title.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_admin_conversation_detail_uses_selected_learner`: seed alice's conversation and one message with `store.add_message(alice.id, conv.id, "alice question", {"summary": "answer"}, 1, "test-model", 1, 2, 3)`, then `GET /api/conversations/<conv.id>?learner=alice` with admin auth; assert 200, `body["conversation"]["id"] == str(conv.id)`, and `body["messages"][0]["question"] == "alice question"`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_admin_conversation_gets_require_non_empty_learner`: parametrize over the list path and detail path and over missing `learner` and `?learner=`; call with admin auth; assert 400 and `{"error": "learner is required"}` each time.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_admin_conversation_gets_unknown_learner_404`: parametrize over the list path and detail path with `?learner=nobody`; call with admin auth; assert 404 and `{"error": "learner not found"}`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_learner_query_is_ignored_for_list_and_detail`: create alice and bob, log in as alice using her token, `GET /api/conversations?learner=bob` returns only alice's conversation; `GET /api/conversations/<alice-conv>?learner=bob` returns alice's conversation; `GET /api/conversations/<bob-conv>?learner=bob` returns 404 with the same body already asserted by the existing pinned test.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_admin_post_learner_routes_still_403`: POST to the same two learner-only paths already exercised by `test_other_learners_conversation_returns_404_and_admin_403` with admin auth; assert 403 `{"error": "admin cannot use learner routes"}` and assert `store.list_conversations(alice.id)` and `store.questions_today(alice.id)` are unchanged before/after.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_conversation_gets_without_store_503`: start with `store=None`; call both GET paths with `auth=learners.ADMIN` and with `("alice", "x")`; assert 503 `{"error": "history store unavailable"}`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_admin_progress_uses_reader_and_keeps_domains_shape`: admin `GET /api/progress?learner=alice`; assert 200 and `isinstance(body["domains"], list)`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py::test_other_learners_conversation_returns_404_and_admin_403` is updated exactly as described above and still passes.
- [ ] The local `ui_server` fixture stops its HTTP server on teardown; no background fixture threads remain.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_2.py tests/test_aws_assist_ui_tutor_routes.py -v -k "not view_as"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Page pure view-as functions and controls

<!-- phase: 2 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_accounts_2.py -->
<!-- frozen: tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** The page has the admin-only `#view-as` controls and exact pure functions for query building, option building, visibility state, and banner text, with node tests.

**Changes:**
- `aws-assist-ui/index.html`: in the existing admin-only block that contains `#learners`, add:
  ```html
  <label for="view-as">View as</label>
  <select id="view-as"><option value="">— pick a learner —</option></select>
  <div id="view-as-banner" hidden></div>
  ```
  Keep the default option text exactly `— pick a learner —`. Do not add a new id for the check-answer buttons.
- `aws-assist-ui/index.html`: at the top of the page's `<script>`, before the `if (typeof document ...)` DOM block, add these exact pure functions:
  ```js
  function viewAsQuery(me, name) {
    if (!me || me.admin !== true || !name) return "";
    return "?learner=" + encodeURIComponent(name);
  }

  function viewAsOptions(learners) {
    const options = [{ value: "", label: "— pick a learner —" }];
    for (const learner of learners || []) {
      options.push({ value: learner.name, label: learner.name });
    }
    return options;
  }

  function viewAsVisibility(name) {
    const selected = Boolean(name);
    return {
      progress: selected,
      conversations: selected,
      tutorMain: selected,
      banner: selected,
      newConversation: !selected,
      modeLabel: !selected,
      ask: !selected,
      checkButtons: !selected,
    };
  }

  function viewAsBannerText(name) {
    return name ? `Viewing as ${name} (read-only)` : "";
  }
  ```
- `tests/test_aws_assist_accounts_2.py`: extend the file with node-driven tests using `test_aws_assist_ui_app._node`. Each test calls `_node('console.log(JSON.stringify(...));')`, parses stdout with `json.loads`, and asserts exact values.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_query_admin_encodes_and_learner_or_empty_returns_empty`: `_node` asserts `viewAsQuery({name:"any", admin:true}, "a b&c") == "?learner=a%20b%26c"`, `viewAsQuery({name:"any", admin:true}, "") == ""`, and `viewAsQuery({name:"alice", admin:false}, "bob") == ""`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_options_empty_and_all_learners_including_disabled`: `_node` asserts `viewAsOptions([])` is exactly `[{"value":"","label":"— pick a learner —"}]` and `viewAsOptions([{name:"alice",disabled:false},{name:"bob",disabled:true}])` is exactly `[{"value":"","label":"— pick a learner —"},{"value":"alice","label":"alice"},{"value":"bob","label":"bob"}]`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_visibility_selected_and_empty`: `_node` asserts selected name gives `progress/conversations/tutorMain/banner` true and `newConversation/modeLabel/ask/checkButtons` false; empty name gives the inverse.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_banner_text_selected_and_empty`: `_node` asserts `viewAsBannerText("alice") == "Viewing as alice (read-only)"` and `viewAsBannerText("") == ""`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_controls_present_in_admin_block`: read `aws-assist-ui/index.html` and assert it contains `id="view-as"`, `— pick a learner —`, `id="view-as-banner"`, and that `id="view-as"` appears after `id="learners"` in the source.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_2.py -v -k "test_view_as_query or test_view_as_options or test_view_as_visibility or test_view_as_banner or test_view_as_controls"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Page DOM wiring and API query appending

<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_accounts_2.py -->
<!-- frozen: tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** Selecting a learner shows the read-only banner/data and hides write controls; the empty choice restores them; progress and conversation API paths append `viewAsQuery(currentMe, selectedName)` for admins only.

**Changes:**
- `aws-assist-ui/index.html`: add `data-check-answer` to every existing check-answer button element in the static HTML; if any check-answer button is created dynamically, set `button.dataset.checkAnswer = ""` when it is created. Do not add a new id.
- `aws-assist-ui/index.html`: at the top of the page's `<script>`, below the Phase 2 pure functions, add:
  ```js
  function applyViewAs(doc, name) {
    const state = viewAsVisibility(name);
    doc.getElementById("progress").hidden = !state.progress;
    doc.getElementById("conversations").hidden = !state.conversations;
    doc.getElementById("tutor-main").hidden = !state.tutorMain;
    const banner = doc.getElementById("view-as-banner");
    banner.hidden = !state.banner;
    banner.textContent = viewAsBannerText(name);
    doc.getElementById("new-conversation").hidden = !state.newConversation;
    const modeLabel = doc.querySelector('label[for="mode"]');
    if (modeLabel) modeLabel.hidden = !state.modeLabel;
    doc.getElementById("ask").hidden = !state.ask;
    for (const button of doc.querySelectorAll("[data-check-answer]")) {
      button.hidden = !state.checkButtons;
    }
  }

  function populateViewAs(doc, learners) {
    const select = doc.getElementById("view-as");
    const previous = select.value;
    const options = viewAsOptions(learners);
    select.replaceChildren();
    for (const option of options) {
      const element = doc.createElement("option");
      element.value = option.value;
      element.textContent = option.label;
      select.appendChild(element);
    }
    select.value = options.some((option) => option.value === previous) ? previous : "";
    applyViewAs(doc, select.value);
  }

  function selectedLearnerName(doc) {
    const select = doc.getElementById("view-as");
    return select ? (select.value || "") : "";
  }

  function learnerQuery(me, doc) {
    return viewAsQuery(me, selectedLearnerName(doc));
  }
  ```
- `aws-assist-ui/index.html`: inside the page's DOM block, wire `#view-as` with `addEventListener("change", ...)`. On change, call `applyViewAs(document, event.target.value)`. If the value is non-empty, call the existing progress reload and conversations reload functions; if they are not already named functions, extract them as `loadProgress()` and `loadConversations()` with no arguments and call those. Do not call them for the empty admin choice.
- `aws-assist-ui/index.html`: change the existing progress fetch path to `api("/api/progress" + learnerQuery(currentMe, document))`; change the conversation list path to `api("/api/conversations" + learnerQuery(currentMe, document))`; change the conversation detail path to `api("/api/conversations/" + conversationId + learnerQuery(currentMe, document))`.
- `aws-assist-ui/index.html`: in `loadMe()`, after the admin learner list is fetched, call `populateViewAs(document, learners)` so `#view-as` is refreshed with every learner including disabled learners. For a non-admin, hide `#view-as` and `#view-as-banner` if present, and do not call `populateViewAs`; leave the learner's existing progress/conversations/tutor-main visibility unchanged.
- `tests/test_aws_assist_accounts_2.py`: add node tests using `_node` with a fake document object (plain JS object with `getElementById`, `querySelector`, `querySelectorAll`, `createElement`, and `appendChild`) and source checks of `aws-assist-ui/index.html`.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_page_apply_view_as_toggles_visibility`: `_node` builds fake elements for `progress`, `conversations`, `tutor-main`, `view-as-banner`, `new-conversation`, `ask`, a `label[for="mode"]`, and two `[data-check-answer]` buttons; calls `applyViewAs(doc, "alice")`; asserts `progress/conversations/tutor-main/banner` are visible, banner text is `Viewing as alice (read-only)`, and `new-conversation/modeLabel/ask/checkButtons` are hidden. Then calls `applyViewAs(doc, "")` and asserts the inverse.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_page_populate_options_and_keeps_selection`: `_node` with a fake select and `createElement`/`appendChild` asserts `populateViewAs(doc, [{name:"alice",disabled:false},{name:"bob",disabled:true}])` creates options `["— pick a learner —","alice","bob"]`, leaves value `""`, and hides progress; then sets `select.value="bob"`, calls again with the same learners, and asserts value stays `"bob"` and progress is visible.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_page_learner_query_uses_current_me_and_select`: `_node` with a fake select value `"a b"` asserts `learnerQuery({name:"any", admin:true}, doc) == "?learner=a%20b"`, `learnerQuery({name:"alice", admin:false}, doc) == ""`, and `learnerQuery({name:"any", admin:true}, emptyDoc) == ""`.
- [ ] `tests/test_aws_assist_accounts_2.py`, `test_view_as_page_wires_api_paths_and_change_listener`: read `aws-assist-ui/index.html` and assert it contains `"/api/progress" + learnerQuery(currentMe, document)`, `"/api/conversations" + learnerQuery(currentMe, document)`, `"/api/conversations/"` with `learnerQuery(currentMe, document)`, `addEventListener("change"`, `populateViewAs(document`, `querySelectorAll("[data-check-answer]")`, `label[for="mode"]`, and at least one `data-check-answer`.
- [ ] The page keeps `#view-as` and `#view-as-banner` inside the admin-only block/role branch so a learner never sees them; the source test also asserts the non-admin guard exists.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_2.py -v -k "test_view_as_page"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `_reader()` is called before the history-store check, so no-store requests return 401/404 instead of 503; Phase 1 `test_conversation_gets_without_store_503` catches this.
- The GET conversation handlers still call `_learner_only()` and return 403 to admins; Phase 1 `test_admin_conversation_list_uses_selected_learner` and `test_admin_conversation_detail_uses_selected_learner` catch this.
- A learner's `?learner=` is accidentally honored; Phase 1 `test_learner_query_is_ignored_for_list_and_detail` catches this.
- `_progress()` is not switched to `_reader()` and loses admin view-as; Phase 1 `test_admin_progress_uses_reader_and_keeps_domains_shape` catches this.
- The pinned tutor-routes test is not updated and still expects 403 for admin GETs; Phase 1 Verify fails immediately.
- `#view-as` is not refreshed after the admin learner list reloads; Phase 3 `test_view_as_page_populate_options_and_keeps_selection` and the source wiring check catch this.
- The empty admin choice accidentally calls `/api/progress` without `learner=` and gets 400; Phase 3 change-listener wiring only reloads for non-empty names, and the source test checks the handler.
- Check-answer buttons are not all toggled because they lack `data-check-answer`; Phase 3 fake-document test and source check catch this.

## Open questions
None.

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

