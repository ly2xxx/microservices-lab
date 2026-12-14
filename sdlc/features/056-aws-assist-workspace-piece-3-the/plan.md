<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-3@bf86501 -->
## Approach
The smallest change is a single-page refactor of `aws-assist-ui/index.html`: remove the tab shell, move `#tutor-main` into a hidden `#chat` section under `#diagram-view`, turn `#tutor-side` into a fixed right-hand drawer, add `chatVisible` plus drawer visibility/wiring, and make `anchorNode` reveal and focus the docked chat without calling `showView`. The existing pinning test is updated only for the removed tab ids, and a new `tests/test_aws_assist_workspace_3.py` proves the pure visibility logic, final markup, drawer source wiring, and `anchorNode` behaviour.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The workspace is one view: the diagram with its detail panel and the chat docked below. `#tab-diagram`, `#tab-tutor`, their `.tabs` wrapper, `#tutor-view` and `showView` are gone; `#tutor-main` (ids inside unchanged) is moved into `#diagram-view`, after its `<main>`, inside `<section id="chat" hidden>`. | 1, 2 | 1 |
| Pure `chatVisible(me, viewAs)` returns true for a learner (non-empty `name`, `admin` false), true for the admin only while `viewAs` is a learner name, and false for nobody; `loadMe()` sets `#chat`'s `hidden` from it, and `applyViewAs(doc, name)` also sets `#chat` when that element exists. | 3, 4, 5, 6, 7, 8, 9 | 1 |
| `#tutor-side` is `<aside id="history-drawer" hidden>` with the same children (`#learners`, `#progress`, `#conversations`), a right-hand fixed overlay `width: min(340px, 100vw)`, and its own `#history-close`; a header `#history-toggle` (hidden until `/api/me` names a learner or the admin) opens and closes it with `aria-expanded`, and Escape also closes it. | 10, 11, 12, 13, 14, 15, 16 | 1 |
| The detail panel's `anchorNode` starts the `learn` conversation, shows `#chat`, scrolls it into view and focuses `#question`, while the diagram and selected box stay on screen; `newConversation` no longer switches views. | 17, 18, 19 | 1 |
| The layout and tests are updated: the chat follows the diagram rather than the taller detail column, `#tutor-main` inside `#chat` drops its own panel border, `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls` checks `#chat`, `#history-drawer` and `#history-toggle` instead of the removed tab ids (keeping its other ids), and `tests/test_aws_assist_workspace_3.py` covers `chatVisible`, the markup (no tab ids, `#tutor-main` inside `#chat` inside `#diagram-view`, the drawer's children and buttons) and that `anchorNode` no longer calls `showView`; page logic is node-tested and DOM wiring is checked in the page source and by the builder in Chromium; the piece runs `python -m pytest -q` and logs the result. | 20, 21, 22, 23 | 1 |
| The existing tests still pass. | 23 | 1 |

## Phase 1: One-view chat under the diagram
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_workspace_3.py, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py, tests/test_aws_assist_ui_errors.py -->

**Goal:** The page is a single workspace with the diagram, detail panel and docked chat, a working history drawer, and chat visibility driven by `chatVisible`; no tab ids or `showView` remain.

**Changes:**
- `aws-assist-ui/index.html` markup:
  - Remove the `.tabs` wrapper and both buttons `#tab-diagram` and `#tab-tutor`.
  - Remove `<section id="tutor-view">` entirely.
  - In the page header, add `<button id="history-toggle" type="button" aria-expanded="false" hidden>History</button>`. Keep all existing header children; the exact button label may be `History`.
  - Inside `#diagram-view`, immediately after its closing `</main>` and before `</section>`, insert:
    ```html
    <section id="chat" hidden>
      <div id="tutor-main">
        <!-- move the existing #tutor-main element here with all of its children unchanged -->
      </div>
    </section>
    ```
    Keep the existing `#tutor-main` tag/attributes and every internal id unchanged: `#messages`, `#ask`, `#question`, `#send`, `#ask-status`. Do not duplicate `#tutor-main`.
  - Replace `<aside id="tutor-side">` with `<aside id="history-drawer" hidden>` as a direct child of `<body>` immediately after `#diagram-view`. Move the same children `#learners` (with `#view-as`), `#progress`, and `#conversations` (with `#practice`, `#mode`, `#new-conversation`, `#conversation-list`) into it unchanged. Add `<button id="history-close" type="button">Close</button>` as the first child of `#history-drawer`.
  - Preserve all pinned ids: `#learners`, `#progress`, `#conversations`, `#tutor-main`, `#messages`, `#ask`, `#question`, `#send`, `#ask-status`, `#practice`, `#mode`, `#new-conversation`, `#conversation-list`, `#view-as`, `#view-as-banner`. No `#tutor-side`, `#tab-diagram`, `#tab-tutor`, or `#tutor-view` remains.
- `aws-assist-ui/index.html` CSS:
  - Add/replace the diagram layout with a two-column grid whose detail column spans both rows, so the chat starts under the diagram rather than under the taller detail panel:
    ```css
    #diagram-view {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      align-items: start;
    }
    #diagram-view > main {
      grid-column: 1;
      grid-row: 1;
    }
    #diagram-view > #chat {
      grid-column: 1;
      grid-row: 2;
    }
    /* the existing detail-panel element, the other direct child of #diagram-view */
    #diagram-view > *:not(main):not(#chat) {
      grid-column: 2;
      grid-row: 1 / span 2;
    }
    #chat {
      margin-top: 1rem;
    }
    #chat #tutor-main {
      border: 0;
    }
    ```
    If the detail panel already has its own selector, add `grid-column: 2; grid-row: 1 / span 2;` to that rule instead of the `*:not(...)` rule; do not rename any existing detail-panel id/class.
  - Add the drawer overlay styles:
    ```css
    #history-drawer {
      position: fixed;
      top: 0;
      right: 0;
      width: min(340px, 100vw);
      height: 100vh;
      overflow-y: auto;
      z-index: 30;
    }
    ```
    Reuse existing chat/drawer colours and spacing; do not redesign the learner/progress/conversation controls.
- `aws-assist-ui/index.html` JavaScript:
  - Remove the `showView(name)` function entirely. Search for `showView(` and remove every call site.
  - Add this pure function near the other top-of-script pure functions:
    ```js
    function chatVisible(me, viewAs) {
      if (!me) return false;
      if (me.admin === true) {
        return typeof viewAs === "string" && viewAs.length > 0;
      }
      return typeof me.name === "string" && me.name.length > 0 && !me.admin;
    }
    ```
  - Change `loadMe()` without changing its existing parameters or return type. After it assigns the `/api/me` response to the existing `me` state and knows the current view-as name (the same existing value used by `applyViewAs`; do not add a second source of truth):
    ```js
    const chat = document.getElementById("chat");
    if (chat) chat.hidden = !chatVisible(me, viewAs);
    const toggle = document.getElementById("history-toggle");
    if (toggle) {
      const namedLearner = me && typeof me.name === "string" && me.name.length > 0;
      const admin = me && me.admin === true;
      toggle.hidden = !(namedLearner || admin);
      toggle.setAttribute("aria-expanded", "false");
    }
    const drawer = document.getElementById("history-drawer");
    if (drawer) drawer.hidden = true;
    ```
    Keep all existing `loadMe` behaviour that populates the view-as controls and banner.
  - Change `applyViewAs(doc, name)` without changing its existing signature or return type. After the existing updates, add only the guarded chat update:
    ```js
    const chat = doc && typeof doc.getElementById === "function"
      ? doc.getElementById("chat")
      : null;
    if (chat) chat.hidden = !chatVisible(me, name);
    ```
    If `doc` is null, has no `getElementById`, or has no `#chat`, skip only this new update and do not throw.
  - Change `anchorNode(node)` without changing its existing signature or return type. Remove any `showView(...)` call and do not hide `#diagram-view` or the selected box:
    ```js
    newConversation("learn", node.label, node.id);
    const chat = document.getElementById("chat");
    if (chat) {
      chat.hidden = false;
      chat.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    const question = document.getElementById("question");
    if (question) question.focus();
    ```
  - Change `newConversation` without changing its existing signature or return type. Remove any `showView(...)` call and any tab/view toggling. Keep all other conversation/message/API behaviour.
  - In the existing bottom-of-script DOM initialization block, remove tab wiring and add drawer wiring:
    ```js
    const historyToggle = document.getElementById("history-toggle");
    const historyDrawer = document.getElementById("history-drawer");
    const historyClose = document.getElementById("history-close");
    function setHistoryOpen(open) {
      if (!historyDrawer || !historyToggle) return;
      historyDrawer.hidden = !open;
      historyToggle.setAttribute("aria-expanded", open ? "true" : "false");
    }
    if (historyToggle && historyDrawer) {
      historyToggle.addEventListener("click", function () {
        setHistoryOpen(historyDrawer.hidden);
      });
    }
    if (historyClose && historyDrawer) {
      historyClose.addEventListener("click", function () {
        setHistoryOpen(false);
      });
    }
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") setHistoryOpen(false);
    });
    ```
- `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls`:
  - Keep the test name and every existing id assertion except the removed tab ids.
  - Remove assertions for `id="tab-diagram"`, `id="tab-tutor"`, and `id="tutor-view"`.
  - Add assertions for `id="chat"`, `id="history-drawer"`, and `id="history-toggle"`.
  - Keep the other pinned ids in that test unchanged.
- `tests/test_aws_assist_workspace_3.py` (new file):
  - Add `_html()` reading `Path(__file__).resolve().parents[1] / "aws-assist-ui/index.html"`.
  - Add `_script()` returning the first `<script>...</script>` inline script.
  - Add `_js(expr)` following the existing `tests/test_aws_assist_accounts_2.py::_js` pattern: prepend `_script()`, append `;console.log(JSON.stringify((<expr>)));`, run `node -e`, assert return code 0, and return `json.loads(stdout)`.
  - Add `test_chat_visible_truth_table` with these exact `_js` assertions:
    - `chatVisible({name:"alice", admin:false}, "")` is `true`
    - `chatVisible({name:"alice", admin:false}, "bob")` is `true`
    - `chatVisible({name:"admin", admin:true}, "alice")` is `true`
    - `chatVisible({name:"admin", admin:true}, "")` is `false`
    - `chatVisible({name:"admin", admin:true}, null)` is `false`
    - `chatVisible(null, "alice")` is `false`
    - `chatVisible(void 0, "alice")` is `false`
    - `chatVisible({name:"", admin:false}, "alice")` is `false`
  - Add `test_workspace_markup_has_no_tabs_and_places_chat` with source assertions:
    - `id="tab-diagram"`, `id="tab-tutor"`, `id="tutor-view"`, `class="tabs"`, and `id="tutor-side"` are absent.
    - `showView` does not appear in `_script()`.
    - `id="chat"` appears after `id="diagram-view"` and before `id="tutor-main"`.
    - `id="tutor-main"` appears inside the `#chat` slice and `id="diagram-view"` is before `id="chat"`.
    - `id="history-toggle"` exists with `aria-expanded="false"` and `hidden`.
    - `id="history-drawer"` exists as `<aside ... hidden>`.
    - The `#history-drawer` slice contains `id="learners"`, `id="progress"`, `id="conversations"`, and `id="history-close"`.
  - Add `test_history_drawer_is_fixed_right_overlay` asserting the page source contains a `#history-drawer` rule with `position: fixed`, `right: 0`, and `width: min(340px, 100vw)`.
  - Add `test_history_controls_wiring_in_source` asserting `_script()` contains `history-toggle.addEventListener("click"`, `history-close.addEventListener("click"`, `event.key === "Escape"`, and `aria-expanded`.
  - Add `test_anchor_node_does_not_call_show_view` using `_js` with a fake document:
    - Stub `newConversation` with a recorder that stores its arguments.
    - Define `globalThis.showView = function () { showViewCalled = true; };`.
    - Define `globalThis.document` with `getElementById` returning a `chat` object `{hidden:true, scrolled:false, scrollIntoView(){ this.scrolled = true; }}`, a `question` object `{focused:false, focus(){ this.focused = true; }}`, and a `diagram-view` object `{hidden:false}`; return `null` for other ids.
    - Call `anchorNode({label:"VPC", id:"vpc"})`.
    - Assert recorded arguments equal `[["learn","VPC","vpc"]]`; `showViewCalled` is `false`; `chat.hidden` is `false`; `chat.scrolled` is `true`; `question.focused` is `true`; `diagramView.hidden` is `false`.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_3.py::test_chat_visible_truth_table`: proves spec behaviours 3–6 with the exact learner, admin-with-view-as, admin-without-view-as, null, undefined, and empty-name cases listed above.
- [ ] `tests/test_aws_assist_workspace_3.py::test_workspace_markup_has_no_tabs_and_places_chat`: proves spec behaviours 1, 2, 10, and 11 by source assertions on the absent tab ids/`showView`, `#chat` placement after `<main>`, `#tutor-main` inside `#chat`, and drawer/toggle attributes.
- [ ] `tests/test_aws_assist_workspace_3.py::test_history_drawer_is_fixed_right_overlay`: proves the fixed right-hand overlay and `width: min(340px, 100vw)` from spec behaviour 10.
- [ ] `tests/test_aws_assist_workspace_3.py::test_history_controls_wiring_in_source`: proves the toggle, close-button, Escape, and `aria-expanded` wiring required by spec behaviours 14–16.
- [ ] `tests/test_aws_assist_workspace_3.py::test_anchor_node_does_not_call_show_view`: proves spec behaviours 17–19 with the recorded `newConversation("learn", node.label, node.id)` call, visible/unhidden `#chat`, `scrollIntoView`, focused `#question`, unchanged `#diagram-view`, and no `showView` call.
- [ ] `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls`: proves spec behaviour 21 by checking `id="chat"`, `id="history-drawer"`, and `id="history-toggle"` while keeping its other id checks and no longer requiring the removed tab ids.
- [ ] `python -m pytest -q` exits 0, all existing tests pass, and the result is logged.
- [ ] Builder Chromium check: load `aws-assist-ui/index.html` in Chromium with a `/api/me` response for a learner; confirm `#chat` appears under the diagram’s `<main>` rather than under the taller detail column, `#tutor-main` has no extra panel border, `#history-toggle` opens the right-hand drawer, `#history-close` and Escape close it, `aria-expanded` changes `false`/`true`, and selecting “Ask about this” shows/focuses the docked chat while the diagram and selected box remain visible.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_3.py tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Removing `showView` may leave a stale reference in an unlisted page branch; `test_workspace_markup_has_no_tabs_and_places_chat` checks the inline script for `showView`, and the whole-suite `python -m pytest -q` catches runtime regressions.
- Moving `#tutor-main` can break the existing pinned ids or the accounts tests; `test_index_html_has_tutor_tab_and_learner_controls`, the new markup test, and the frozen accounts tests would catch it.
- The CSS grid rule assumes the detail panel is the other direct child of `#diagram-view`; the Chromium check catches a layout where the chat still starts below the detail column, and the builder should add the same grid placement to the existing detail-panel selector if needed.
- `applyViewAs` may throw when `#chat` is absent; the existing accounts tests use a stand-in document without `chat`, and the new source test plus whole-suite run catch a missing guard.
- The drawer fixed overlay can overlap the diagram; the Chromium check proves the drawer opens on the right and closes with the toggle, close button, and Escape.

## Open questions
- The piece text calls the detail-panel control “Explain this” while the existing page uses “Ask about this”; assumption: keep the existing control and label, and change only what `anchorNode` does.
- Exact spacing and colours for the docked chat and drawer are unspecified; assumption: reuse existing chat styles and add only the layout, fixed-overlay, and `border: 0` rules listed above.
- `#history-close` is named but only `#history-toggle` and Escape are explicitly described as closing the drawer; assumption: `#history-close` also closes the drawer and sets `aria-expanded="false"`.
- The detail panel’s existing selector is not named in the supplied facts; assumption: the builder uses the actual direct child of `#diagram-view` that holds the detail panel and gives it `grid-column: 2; grid-row: 1 / span 2;` (or uses the `*:not(main):not(#chat)` rule when that child is the only other direct child).

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/056-aws-assist-workspace-piece-3-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/056-aws-assist-workspace-piece-3-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

