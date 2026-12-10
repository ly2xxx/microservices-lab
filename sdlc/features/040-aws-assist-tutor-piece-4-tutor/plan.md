<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-4@f51a715 -->
## Approach
Implement the smallest vertical slices: first the store contract for one-time quiz answers, progress and domain counts; then the app routes and auth changes for learners, quiz, progress and identity; then the learner Tutor tab and answer rendering in the existing single `index.html`; finally the admin learner-management view and the learner-only `Explain this` integration. Each phase keeps the diagram untouched and proves itself with offline pytest plus the existing Node-run pure-function checks.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With `ASSIST_UI_TOKEN` set, the admin and an enabled learner can open `/` and `/api/graph`; without it those routes stay open, and the Tutor tab appears beside the unchanged diagram. | 1–7, 29 | Phase 2 (auth), Phase 3 (Tutor tab) |
| Both stores pass the store tests for `answer_quiz`, `progress` and `domain_counts`: a choice is set only once, another learner’s or a missing message returns `None`, a second choice raises `AlreadyAnswered`, and results are per learner. | 8–15 | Phase 1 |
| `POST /api/messages/<id>/quiz` is learner-only and returns 404 for another learner’s message or no check, 409 when already answered, 400 for a bad choice, and `200 {"correct", "answer_index", "explanation"}`; `GET /api/progress` returns the four domains in SAA-C03 order with weights 30, 26, 24, 20, and the admin can query a named learner (`404` unknown). | 16–28 | Phase 2 |
| The Tutor page uses `textContent` only, lets a learner create conversations, render every `TutorAnswer` section, answer the check question, view progress, and start an `explain` conversation from a node’s `Explain this` button; its pure node-run functions produce progress rows, section order and node regions. | 29–42, 46 | Phase 3 |
| The admin view lists learners and can Add (showing the token once) and Disable them. | 43–45 | Phase 4 |
| The existing tests still pass. | 47 | Phases 1–4 |

## Phase 1: Store quiz, progress and domain counts
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/store.py, tests/test_aws_assist_ui_store.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/index.html, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** Both stores expose the quiz/progress/domain-count contract and the MemoryStore tests prove one-time answering, learner scoping and empty results.

**Changes:**
- `aws-assist-ui/store.py`: add `class AlreadyAnswered(Exception): pass` beside `DuplicateLearner` and `LearnerNotFound`.
- `aws-assist-ui/store.py`: add these methods to `Store` with the exact signatures:
  - `get_message(self, learner_id: int, message_id: int) -> Message | None` — supporting lookup for the quiz route; returns only a message owned by that learner.
  - `answer_quiz(self, learner_id: int, message_id: int, choice: int) -> Message | None` — sets `quiz_choice` to `str(choice)`, only while it is `None`; returns `None` for a missing message or another learner’s message; raises `AlreadyAnswered` when the message’s `quiz_choice` is already set.
  - `progress(self, learner_id: int) -> list[dict]` — rows with keys exactly `domain`, `service`, `quiz_correct`, `quiz_total`; only that learner’s rows; `[]` when none.
  - `domain_counts(self, learner_id: int) -> dict[str, int]` — counts of that learner’s messages whose answer carries a non-null `exam_domain`; `{}` when none.
- `aws-assist-ui/store.py`: implement `MemoryStore.get_message`, `MemoryStore.answer_quiz`, `MemoryStore.progress`, `MemoryStore.domain_counts` using the existing in-memory message and quiz stores. For `answer_quiz`, replace the stored `Message` with `message.model_copy(update={"quiz_choice": str(choice)})` and return it.
- `aws-assist-ui/store.py`: implement `PostgresStore.get_message` with `SELECT ... FROM messages WHERE id = %s AND learner_id = %s`, reusing the existing row-to-`Message` mapping used by `list_messages`.
- `aws-assist-ui/store.py`: implement `PostgresStore.answer_quiz` with an `UPDATE messages SET quiz_choice = %s WHERE id = %s AND learner_id = %s AND quiz_choice IS NULL RETURNING ...`; if no row is returned, execute a scoped `SELECT quiz_choice FROM messages WHERE id = %s AND learner_id = %s`; if that row exists with non-null `quiz_choice`, raise `AlreadyAnswered`; otherwise return `None`.
- `aws-assist-ui/store.py`: implement `PostgresStore.progress` against the same quiz table written by `record_quiz`, selecting `domain`, `service`, aggregated `quiz_correct`, aggregated `quiz_total`, filtered by `learner_id`, grouped by `domain, service`, ordered by `domain, service`.
- `aws-assist-ui/store.py`: implement `PostgresStore.domain_counts` with `SELECT answer->>'exam_domain', COUNT(*) FROM messages WHERE learner_id = %s AND answer ? 'exam_domain' AND answer->>'exam_domain' IS NOT NULL GROUP BY 1`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_answer_quiz_sets_once_and_scopes_learner`: create two learners, a conversation and a message with `answer={"check": {...}, "exam_domain": "secure", "services": ["s3"]}`; assert `MemoryStore.answer_quiz(l1.id, message.id, 2).quiz_choice == "2"`; assert a second call raises `AlreadyAnswered`; assert `answer_quiz(l2.id, message.id, 0) is None`; assert `answer_quiz(l1.id, 9999, 0) is None`.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_progress_and_domain_counts_are_per_learner`: call `record_quiz` for two learners; add messages with `exam_domain` values; assert `progress(l1.id)` contains only learner 1’s rows with keys `domain`, `service`, `quiz_correct`, `quiz_total`, and assert `domain_counts(l1.id)` counts only learner 1’s messages.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_progress_and_domain_counts_are_empty_for_new_learner`: assert `progress(new_learner.id) == []` and `domain_counts(new_learner.id) == {}`.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_get_message_is_learner_scoped`: assert the owner receives the message and another learner receives `None` from both stores’ contract where MemoryStore is runnable offline.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_postgres_answer_quiz_sql_is_scoped_and_distinguishes_already_answered`: read `aws-assist-ui/store.py` as text, isolate the `PostgresStore` region, and assert it contains `UPDATE`, `quiz_choice = %s`, `learner_id = %s`, `quiz_choice IS NULL`, `RETURNING`, and `AlreadyAnswered`.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_postgres_progress_and_domain_counts_sql_text`: assert the `PostgresStore` region contains `SUM(quiz_correct)`, `SUM(quiz_total)`, `GROUP BY`, `exam_domain`, and `COUNT`.
- [ ] Any other observable check: no schema change is needed because `quiz_choice` and the quiz totals table already exist from Piece 3; the SQL text tests above are the offline proof for `PostgresStore`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_store.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Learner auth, quiz and progress routes
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_tutor_routes.py -->
<!-- frozen: aws-assist-ui/index.html, aws-assist-ui/store.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_deploy.py -->

**Goal:** With a token set, `/` and `/api/graph` accept an enabled learner, `/api/me` distinguishes learner from admin, and the quiz/progress/admin-add routes return the pinned status codes and JSON.

**Changes:**
- `aws-assist-ui/app.py`: keep `authenticate(settings, store, authorization) -> Auth` and `make_handler(settings, page, collect=None, store=None)` signatures unchanged.
- `aws-assist-ui/app.py`: for `GET /` and `GET /api/graph`, when `settings.token` is set require only `auth.valid`; when `settings.token` is empty keep the routes open exactly as today. Invalid or disabled logins keep the existing unauthorised response.
- `aws-assist-ui/app.py`: add `GET /api/me`:
  - if `settings.token` is set and `not auth.valid`, return the existing unauthorised response;
  - if `auth.learner` is present, return `200 {"role": "learner", "name": auth.learner.name, "learner": {"name": auth.learner.name}}`;
  - otherwise return `200 {"role": "admin", "name": None, "learner": None}`.
- `aws-assist-ui/app.py`: add `POST /api/messages/<id>/quiz` with body `{"choice": 0-3}`:
  - call the existing learner-only guard; admin gets `403`; no valid login gets the existing learner-only unauthorised response;
  - reject missing, non-integer, `bool`, or out-of-range choices with `400`;
  - call `store.get_message(auth.learner.id, message_id)`; return `404` if missing or not owned;
  - read `check = message.answer.get("check")`; return `404` if `check` is null;
  - return `409` if `message.quiz_choice` is already set;
  - call `store.answer_quiz(...)`, catch `AlreadyAnswered` as `409`, and return `404` if it returns `None`;
  - compute `correct = choice == check["answer_index"]`;
  - call `store.record_quiz(auth.learner.id, message.answer["exam_domain"], message.answer["services"][0], 1 if correct else 0, 1)`;
  - return `200 {"correct": bool, "answer_index": int, "explanation": str}` from `check`.
- `aws-assist-ui/app.py`: add `GET /api/progress`:
  - use the learner-only guard when `auth.learner` is present;
  - when `auth.learner` is absent and `auth.admin` is true, require `?learner=<name>`; missing name returns `400`; unknown name returns `404`; a known but disabled learner still returns progress;
  - build exactly `{"domains": [{"domain": str, "weight": int, "quiz_correct": int, "quiz_total": int, "topics_seen": int}, ...]}` in the order `secure`, `resilient`, `performant`, `cost` with weights `30`, `26`, `24`, `20`;
  - aggregate `quiz_correct`/`quiz_total` from `store.progress(learner.id)` rows matching the domain, and `topics_seen` from `store.domain_counts(learner.id).get(domain, 0)`.
- `aws-assist-ui/app.py`: add `POST /api/admin/learners` for the admin with body `{"name": str}`:
  - require admin (`_require_admin()`), `400` for missing/blank/non-string name, `409` on `DuplicateLearner`;
  - call `store.create_learner(name)` and return `200 {"learner": {"name": learner.name, "disabled": learner.disabled}, "token": token}`.
- `aws-assist-ui/app.py`: keep unknown non-GET paths at the existing `405` behaviour and keep the existing `_read_json_body()` 64 KiB limit.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_root_and_api_graph_accept_enabled_learner_when_token_set`: use the file’s `server(settings, store)` fixture, create an enabled learner, request `/` and `/api/graph` with that learner’s Basic auth, assert `200`, the page body for `/`, and the graph payload for `/api/graph`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_root_and_api_graph_reject_disabled_learner`: disable the learner and assert the existing unauthorised response for both routes.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_api_me_returns_admin_or_learner_role`: admin auth returns `{"role": "admin", ...}`; learner auth returns `{"role": "learner", "name": <name>, "learner": {"name": <name>}}`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_admin_can_add_learner_and_token_is_returned`: admin `POST /api/admin/learners` with `{"name": "new-learner"}` returns `200`, `learner.name == "new-learner"`, `learner.disabled is false`, a non-empty `token`, and the learner appears in `GET /api/admin/learners`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_quiz_route_success_returns_check_and_records_progress`: create a learner conversation and a message whose `answer` has `check={"answer_index": 1, "explanation": "because", "choices": ["a", "b", "c", "d"}`, `exam_domain="secure"`, `services=["s3"]`; POST `{"choice": 1}`; assert `200 {"correct": True, "answer_index": 1, "explanation": "because"}` and assert `store.progress(learner.id)` has `quiz_correct == 1`, `quiz_total == 1`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_quiz_route_wrong_choice_records_total_only`: POST `{"choice": 0}` and assert `correct is False` with `quiz_correct == 0`, `quiz_total == 1`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_quiz_route_404_other_learner_and_no_check`: another learner’s message returns `404` and does not change `quiz_choice`; a message with `check=None` returns `404` and does not change `quiz_choice`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_quiz_route_409_when_already_answered`: first success then second POST returns `409`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_quiz_route_400_bad_choice`: missing, `"1"`, `-1`, `4`, and `true` all return `400`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_quiz_route_403_admin_and_401_no_login`: admin Basic auth returns `403`; no auth returns the existing learner-only unauthorised status.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_progress_route_returns_four_domains_in_order`: seed quiz rows and messages, request `/api/progress` as a learner, assert the four domains in `secure`, `resilient`, `performant`, `cost` order with weights `30`, `26`, `24`, `20`, and the exact counts/topics.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_progress_route_empty_learner_zeros`: a learner with no quizzes and no messages gets four domains with `quiz_correct`, `quiz_total`, `topics_seen` all `0`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, test `test_progress_route_admin_named_learner_and_404_unknown`: admin `GET /api/progress?learner=<known>` returns the same shape; `?learner=<unknown>` returns `404`; admin without `learner` returns `400`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_learners.py tests/test_aws_assist_ui_tutor_routes.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Learner Tutor tab and answer rendering
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** The unchanged diagram gets a Tutor tab, and a learner can create conversations, submit questions, render all eight answer sections, answer a check, view progress and start an `explain` conversation from a node.

**Changes:**
- `aws-assist-ui/index.html`: keep the existing diagram DOM and `selectNode(id)` behaviour. Add tab controls `#tab-diagram` and `#tab-tutor`, sibling containers `#diagram-view` and `#tutor-view`; selecting the Diagram tab shows `#diagram-view` and hides `#tutor-view`; selecting the Tutor tab does the reverse.
- `aws-assist-ui/index.html`: inside `#tutor-view` add `#conversations` with a New button `#new-conversation` and `<select id="mode">` containing options `learn`, `quiz`, `compare`, `explain`, with `learn` selected by default; add `#messages`, `#ask` with `<textarea id="question">` and a send button, and `#progress`.
- `aws-assist-ui/index.html`: add these pure functions to the existing Node-runnable pure-function block, with exact behaviour:
  - `progressRows(progress)` returns `(progress.domains || []).map(d => ({domain: d.domain, weight: d.weight, quiz_correct: d.quiz_correct, quiz_total: d.quiz_total, topics_seen: d.topics_seen}))`.
  - `answerSections(answer)` returns exactly `["summary", "key concepts", "in this cluster", "architect lens", "exam-domain badge", "common traps", "check question", "sources"]`.
  - `regionOfNode(data, id)` returns the `region` of the first graph in `data.graphs` whose `nodes` contains `id`, otherwise `null`.
  - `canExplain(me)` returns `!!me && me.role === "learner"`.
- `aws-assist-ui/index.html`: on load call `GET /api/me`; for a learner show `#conversations`, `#messages`, `#ask`, `#progress` and keep the admin section hidden. Store the response as `currentMe`.
- `aws-assist-ui/index.html`: New conversation uses `POST /api/conversations` with JSON body `{"mode": $("mode").value, "title": ""}` and appends the returned conversation to `#conversations` using `textContent` only.
- `aws-assist-ui/index.html`: opening a conversation uses `GET /api/conversations/<id>` and renders `body.messages`; submitting `#question` uses `POST /api/conversations/<id>/messages` with `{"question": value}` and appends `body.message`.
- `aws-assist-ui/index.html`: render each `TutorAnswer` by reading the real `models.TutorAnswer` field names from the stored answer JSON. Use `answerSections(answer)` for order and create section nodes whose text is set only with `textContent`. Render summary, key concepts, in-this-cluster evidence, architect lens, exam-domain badge, common traps, check question, and sources. For evidence list items, read the evidence node id (the model’s evidence object field named in `models.py`) and on click switch to the diagram, call `regionOfNode(graphData, id)`, set the region’s graph as `current`, then call `selectNode(id)`.
- `aws-assist-ui/index.html`: when `answer.check` is non-null, render exactly four radio inputs with values `0`–`3`, labels from `check.choices` via `textContent`, and a submit button. On submit POST `/api/messages/<message.id>/quiz` with `{"choice": Number(selectedValue)}` and set a result element’s `textContent` to text containing the returned `correct`, `answer_index`, and `explanation`. When `answer.check` is null, render no radios and no result.
- `aws-assist-ui/index.html`: render progress by calling `GET /api/progress`, passing the response through `progressRows`, and building rows in `#progress` with `textContent`.
- `aws-assist-ui/index.html`: after `selectNode(id)` fills the detail panel, if `canExplain(currentMe)` is true append a `button` whose `textContent` is `Explain this`. On click, find the node’s `label` and `kind` in the current graph, create an `explain` conversation with `POST /api/conversations` body `{"mode": "explain", "title": "Explain <label> (<kind>) in this cluster and why it matters for SAA-C03.", "node_id": id}`, add it to `#conversations`, and ask exactly `Explain <label> (<kind>) in this cluster and why it matters for SAA-C03.` through the existing message route.
- `aws-assist-ui/index.html`: do not use `innerHTML`; all model, learner and node text is assigned with `textContent`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_index_html_has_tutor_tab_and_learner_controls`: read working-tree `aws-assist-ui/index.html`; assert it contains `id="tab-diagram"`, `id="tab-tutor"`, `id="diagram-view"`, `id="tutor-view"`, `id="conversations"`, `id="messages"`, `id="ask"`, `id="question"`, `id="progress"`, `id="new-conversation"`, and `id="mode"`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_mode_select_has_existing_modes_and_learn_default`: assert the `#mode` select contains option values `learn`, `quiz`, `compare`, `explain` and that `learn` is selected by default.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_answer_sections_order`: using the existing `_node(extra)` helper, run `console.log(JSON.stringify(answerSections({})))` and assert the output is exactly the eight section titles in the pinned order.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_progress_rows_preserve_domain_order`: run `progressRows` under Node with four domains in order and assert the returned row domains preserve `secure`, `resilient`, `performant`, `cost`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_region_of_node_returns_region_or_null`: run `regionOfNode` under Node with `{"graphs":[{"region":"eu-west-1","nodes":[{"id":"i-1"}]}]}` and assert `"eu-west-1"` for `i-1` and `null` for a missing id.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_can_explain_is_learner_only`: run `canExplain` under Node and assert `true` for `{role:"learner"}` and `false` for `{role:"admin"}`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_tutor_page_wires_required_routes_and_check_ui`: assert the working-tree HTML contains the route strings `/api/me`, `/api/conversations`, `/api/messages/`, `/api/progress`, the text `Explain this`, and radio input setup for the check question.
- [ ] `tests/test_aws_assist_ui_app.py`: the existing `test_index_html_has_no_cdn_no_innerhtml_and_uses_textcontent` must still pass unchanged, proving no CDN and no `innerHTML`.
- [ ] Any other observable check: `test_root_serves_the_real_page` still returns the real page, and the existing diagram pure-function tests still pass.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Admin learner view
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** When `/api/me` identifies the admin, the Tutor tab shows the learner list with Add (one-time token display) and Disable, and the diagram’s `Explain this` button is learner-only.

**Changes:**
- `aws-assist-ui/index.html`: add admin markup inside `#tutor-view`: `#learners` container, `#learner-name` input, `#add-learner` button, and `#learner-token` output element. Keep `#learners` hidden for learners.
- `aws-assist-ui/index.html`: in `loadMe`, when `body.role === "admin"` show `#learners`, call `loadLearners()`, and hide the learner ask/progress/new-conversation controls. When `body.role === "learner"` keep `#learners` hidden.
- `aws-assist-ui/index.html`: `loadLearners()` calls `GET /api/admin/learners` and renders one row per learner in `#learners` with the learner name and disabled status set via `textContent`.
- `aws-assist-ui/index.html`: Add calls the existing admin add route. Use `POST /api/admin/learners` with body `{"name": $("learner-name").value}`; on success clear `#learner-token` and then set its `textContent` to the returned one-time `token`; append the returned learner to `#learners`; on `409` set `#learner-token.textContent = "duplicate learner"` without printing any token.
- `aws-assist-ui/index.html`: Disable calls the existing disable route used by `app.py` and pinned by `tests/test_aws_assist_ui_learners.py` — `POST /api/admin/learners/<name>/disable`. On success update that learner’s row text to contain `disabled: true` using `textContent`.
- `aws-assist-ui/index.html`: keep `selectNode(id)` gated with `canExplain(currentMe)` so the `Explain this` button is appended only for a learner and never for the admin.
- `aws-assist-ui/index.html`: continue to use `textContent` only for learner names, tokens, disabled status and all model text.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_index_html_has_admin_learner_controls`: assert the working-tree HTML contains `id="learners"`, `id="learner-name"`, `id="add-learner"`, and `id="learner-token"`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_admin_view_wires_learner_routes`: assert the HTML contains `/api/admin/learners` for the list/add route and the disable path `/api/admin/learners/` plus `/disable`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_admin_add_writes_token_with_textcontent`: assert the HTML assigns the returned token through `textContent` and does not use `innerHTML`.
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_can_explain_is_learner_only_still_holds`: run `canExplain` under Node again and assert `false` for `{role:"admin"}`.
- [ ] `tests/test_aws_assist_ui_app.py`: the existing page safety test still passes, and the existing diagram pure-function tests still pass.
- [ ] Any other observable check: `test_root_serves_the_real_page` still returns the updated real page.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Store SQL table or column names may differ from the snippets in this plan. Phase 1’s Postgres checks are text-level only, so a wrong table name could survive until a real database is used; the safest implementation is to reuse the exact table names already used by `add_message` and `record_quiz`.
- Learner auth could accidentally accept disabled learners or leave `/` and `/api/graph` open when a token is set. Phase 2’s learner-auth tests cover both routes and disabled learners.
- Quiz route ownership and one-time behavior can race or leak another learner’s message. Phase 2’s 404/409/400 tests and Phase 1’s store tests catch the scoped lookup and `AlreadyAnswered`.
- Progress domain order, weights or `topics_seen` can drift. Phase 2’s four-domain and empty-learner tests pin the response shape.
- Page changes can break the existing diagram or introduce `innerHTML`. Phase 3 and Phase 4 keep the existing safety and diagram tests in the Verify block.
- Admin add/disable route shape is the least pinned area; if the existing Piece 2 route differs, the page normalization and Phase 4 route-wiring tests are the first place it shows.

## Open questions
- `GET /api/me` is not given a shape in the facts. Assumed `{"role": "learner"|"admin", "name": str|null, "learner": {"name": str}|null}` and implemented against that shape.
- The admin Add route is not quoted in the facts. Assumed `POST /api/admin/learners` with body `{"name": str}` returning `{"learner": {"name", "disabled"}, "token": str}`. If the existing Piece 2 route differs, keep its path and adapt the page’s response reading, but the Phase 2 tests pin this assumed contract.
- The admin disable path is not quoted in the facts beyond the response `{"name", "disabled": true}`. Assumed `POST /api/admin/learners/<name>/disable`.
- The mode options are assumed to be `learn`, `quiz`, `compare`, `explain` with `learn` as the default, matching the open question in the intent.
- A known but disabled learner still returns progress, as assumed in the intent open questions.
- `Message.quiz_choice` is `str | None`; the plan stores `str(choice)`.
- The facts do not quote the exact `TutorAnswer` field names. The page must read the real names from `aws-assist-ui/models.py`; where the model exposes evidence under a cluster-evidence field or sources under a citation field, the page reads the actual model field and does not rename it.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/040-aws-assist-tutor-piece-4-tutor/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/040-aws-assist-tutor-piece-4-tutor`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

