<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-4@f2606ca -->
## Approach
Move the existing `#learners` block unchanged into a new hidden `#admin-drawer` placed immediately before `#history-drawer`, share the history drawer's fixed right-hand overlay CSS, and add an admin-only `#admin-toggle` right after `#history-toggle`. Wire both drawers through small helpers so opening either closes the other, reveal the admin toggle in `loadMe()` only when the loaded user is an admin, close the admin drawer from `applyViewAs`, and make `loadLearners()` clear the list and render one retryable `li.error` on failure while leaving success/empty rendering clean. Update the one pinning assertion in `tests/test_aws_assist_workspace_3.py` and add `tests/test_aws_assist_workspace_4.py` for the markup, styles, header button, wiring, and `learnerListError`; the phase verifies both with the whole offline Python suite.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The learner controls (`#learners` with `#add-learner-form`, `#learner-token`, `#learner-list`, `#view-as`, `#view-as-banner`; all ids unchanged) are in a new `<aside id="admin-drawer" hidden>` placed right before `#history-drawer`, with `#admin-close` first and the same fixed right-hand overlay styling as the history drawer. | 1, 2, 3, 4 | Phase 1 |
| A `<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>Learners</button>` follows `#history-toggle`, is shown only for the admin by `loadMe()`, and opens and closes the admin drawer; `#admin-close` and Escape close it; opening one drawer closes the other. | 5, 6, 7, 8, 9, 10, 11, 12, 13 | Phase 1 |
| Viewing as a learner still shows that learner's chat under the diagram read-only and closes the admin drawer so the chat is in sight. | 14 | Phase 1 |
| A failed `loadLearners()` shows one `<li class="error">` in `#learner-list` with `errorText(error)` and a `Retry` button `#learners-retry` that calls `loadLearners()` again; pure `learnerListError(error)` returns `"Could not load learners: " + errorText(error)`. | 15, 16, 17, 18 | Phase 1 |
| `tests/test_aws_assist_workspace_3.py::test_workspace_markup_has_no_tabs_and_places_chat` is updated, not frozen, to expect `#learners` inside `#admin-drawer`; `tests/test_aws_assist_workspace_4.py` covers the drawer markup and order, the header button, `#learners` and its ids inside `#admin-drawer`, the toggle/close/Escape wiring, and `learnerListError`. | 19 | Phase 1 |
| The existing tests still pass. | 19 | Phase 1 |

## Phase 1: Admin drawer, header toggle, and retryable learner-list failure
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_workspace_4.py, tests/test_aws_assist_workspace_3.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_accounts_4.py, tests/test_aws_assist_ui_errors.py -->

**Goal:** The page source has a dedicated admin drawer holding the unchanged learner controls, an admin-only header Learners button that mutually excludes the history drawer, and a failed learner list that renders one retryable error row, with the updated and new tests pinning those facts.

**Changes:**
- `aws-assist-ui/index.html`: locate the existing element carrying `id="learners"` inside `<aside id="history-drawer" hidden>` and cut that whole element out unchanged in tag, id, children, and child ids (`add-learner-form`, `learner-token`, `learner-list`, `view-as`, `view-as-banner`). Insert this wrapper immediately before `<aside id="history-drawer" hidden>`, and paste the moved `#learners` element as the second child (after `#admin-close`, before the closing `</aside>`):
  ```html
  <aside id="admin-drawer" hidden>
    <button id="admin-close" type="button">Close</button>
  </aside>
  ```
  After the move, `#admin-close` is the first control inside `#admin-drawer`; `#learners` and all listed child ids are inside `#admin-drawer` and absent from `#history-drawer`; `#progress` and `#conversations` stay inside `#history-drawer`.
- `aws-assist-ui/index.html`: insert this exact button as the next sibling immediately after the existing `#history-toggle` element:
  ```html
  <button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>Learners</button>
  ```
- `aws-assist-ui/index.html`: find the existing CSS rule whose selector is `#history-drawer` (or a selector list that includes it) and add `#admin-drawer` to the selector list while leaving the declarations unchanged, producing e.g. `#history-drawer, #admin-drawer { position: fixed; right: 0; width: min(340px, 100vw); ... }`. The resulting `#admin-drawer` rule must include `position: fixed`, `right: 0`, and `width: min(340px, 100vw)`.
- `aws-assist-ui/index.html`: in the page script, near the existing `errorText(error)`, add this pure function exactly:
  ```javascript
  function learnerListError(error) {
    return "Could not load learners: " + errorText(error);
  }
  ```
- `aws-assist-ui/index.html`: add this failure renderer exactly:
  ```javascript
  function renderLearnerListError(error) {
    const list = document.getElementById("learner-list");
    list.replaceChildren();
    const item = document.createElement("li");
    item.className = "error";
    item.textContent = errorText(error);
    const retry = document.createElement("button");
    retry.id = "learners-retry";
    retry.type = "button";
    retry.textContent = "Retry";
    retry.addEventListener("click", () => {
      loadLearners();
    });
    item.appendChild(retry);
    list.appendChild(item);
  }
  ```
- `aws-assist-ui/index.html`: in the existing `async function loadLearners()` (signature unchanged), ensure it obtains `const list = document.getElementById("learner-list");` (reuse the existing variable if one is already declared) and calls `list.replaceChildren();` before appending the successful `<li>` rows, so stale content is removed. Replace the failure path body (the existing `catch (error)` or `.catch(...)`) with `renderLearnerListError(error);` so a failure renders exactly one `<li class="error">` with `errorText(error)` and `#learners-retry`. Successful loads, including an empty list, render no `li.error` and no `#learners-retry`.
- `aws-assist-ui/index.html`: replace the existing history-drawer wiring block (the `#history-toggle` / `#history-close` click listeners and the Escape `keydown` listener) with these helpers and listeners exactly:
  ```javascript
  function setDrawerOpen(drawer, toggle, open) {
    drawer.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function closeAdminDrawer() {
    setDrawerOpen(document.getElementById("admin-drawer"), document.getElementById("admin-toggle"), false);
  }

  function closeHistoryDrawer() {
    setDrawerOpen(document.getElementById("history-drawer"), document.getElementById("history-toggle"), false);
  }

  function openAdminDrawer() {
    closeHistoryDrawer();
    setDrawerOpen(document.getElementById("admin-drawer"), document.getElementById("admin-toggle"), true);
  }

  function openHistoryDrawer() {
    closeAdminDrawer();
    setDrawerOpen(document.getElementById("history-drawer"), document.getElementById("history-toggle"), true);
  }

  const adminDrawer = document.getElementById("admin-drawer");
  document.getElementById("admin-toggle").addEventListener("click", () => {
    if (adminDrawer.hidden) openAdminDrawer(); else closeAdminDrawer();
  });
  document.getElementById("admin-close").addEventListener("click", closeAdminDrawer);

  const historyDrawer = document.getElementById("history-drawer");
  document.getElementById("history-toggle").addEventListener("click", () => {
    if (historyDrawer.hidden) openHistoryDrawer(); else closeHistoryDrawer();
  });
  document.getElementById("history-close").addEventListener("click", closeHistoryDrawer);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeAdminDrawer();
      closeHistoryDrawer();
    }
  });
  ```
- `aws-assist-ui/index.html`: inside the existing `loadMe()`, immediately after the loaded user object is assigned to its existing local (the same local the view-as code compares as an admin), add exactly:
  ```javascript
  document.getElementById("admin-toggle").hidden = !me.admin;
  ```
  using the function's real local name in place of `me` if the file names it differently. Admin users make the toggle visible; non-admins leave it hidden.
- `aws-assist-ui/index.html`: inside the existing `applyViewAs`, after the existing `showChat(document)` call, add `closeAdminDrawer();` so applying a learner closes the admin drawer and leaves the read-only learner chat visible under the diagram.
- `tests/test_aws_assist_workspace_4.py` (new pytest file): use `pathlib.Path(__file__).resolve().parents[1] / "aws-assist-ui" / "index.html"` as `PAGE`. Define `_html() -> str` (read UTF-8), `_script() -> str` (slice between `<script>` and the first following `</script>`), `_function_source(name: str) -> str` (match `(?:async\s+)?function\s+<name>\s*\(`, then walk balanced braces from the first `{` after the signature and return the whole declaration), and `_run_js(source: str) -> str` (skip with `pytest.skip("node not installed")` when `shutil.which("node")` is `None`, otherwise `subprocess.run([node, "-e", source], capture_output=True, text=True, check=True)` and return `result.stdout.strip()`). No server, fixture, or teardown is required.
- `tests/test_aws_assist_workspace_3.py`: update only `test_workspace_markup_has_no_tabs_and_places_chat`. Change its assertion that `id="learners"` is inside `#history-drawer` so it asserts `id="learners"` is inside `#admin-drawer`; keep the `#progress` and `#conversations` assertions for `#history-drawer` and every other assertion in the file unchanged.

**Definition of done:**
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_admin_drawer_markup_and_order`: `admin_start = html.index('<aside id="admin-drawer" hidden>')`; `history_start = html.index('<aside id="history-drawer" hidden>')`; assert `admin_start < history_start`; `admin_block = html[admin_start:history_start]`; assert `admin_block.count("<aside") == 1` and `admin_block.rstrip().endswith("</aside>")`; `history_end = html.index("</aside>", history_start) + len("</aside>")`; `history_block = html[history_start:history_end]`; for each of `learners`, `add-learner-form`, `learner-token`, `learner-list`, `view-as`, `view-as-banner`, assert `f'id="{el_id}"'` is in `admin_block` and not in `history_block`; for each of `progress`, `conversations`, assert `f'id="{el_id}"'` is in `history_block`; `m = re.search(r"<(?:button|input|select|textarea|a)\b[^>]*>", admin_block)`; assert `m` and `'id="admin-close"'` is in `m.group(0)`. Proves behaviours 1, 2, 3.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_admin_drawer_fixed_right_overlay_style`: `m = re.search(r"#admin-drawer[^{]*\{(?P<body>[^}]*)\}", html, re.S)`; assert `m`; assert `"position: fixed" in m.group("body")`; assert `re.search(r"right:\s*0(?:px)?\b", m.group("body"))`; assert `re.search(r"width:\s*min\(340px,\s*100vw\)", m.group("body"))`. Proves behaviour 4.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_header_has_admin_toggle_after_history_toggle`: assert the exact string `<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>Learners</button>` is in `html`; assert `re.search(r'<button[^>]*id="history-toggle"[^>]*>.*?</button>\s*<button id="admin-toggle"', html, re.S)`. Proves behaviour 5.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_set_drawer_open_updates_hidden_and_aria_expanded`: extract `_function_source("setDrawerOpen")`; assert `"drawer.hidden = !open"` in it, `'setAttribute("aria-expanded"'` in it, and `'"true" : "false"'` in it.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_drawer_wiring_in_source`: `script = _script()`; assert `"closeHistoryDrawer()"` in `_function_source("openAdminDrawer")`; assert `"closeAdminDrawer()"` in `_function_source("openHistoryDrawer")`; assert `'getElementById("admin-toggle").addEventListener("click"'` in `script`; assert `"if (adminDrawer.hidden) openAdminDrawer(); else closeAdminDrawer();"` in `script`; assert `"if (historyDrawer.hidden) openHistoryDrawer(); else closeHistoryDrawer();"` in `script`; assert `'getElementById("admin-close").addEventListener("click", closeAdminDrawer)'` in `script`; `m = re.search(r'event\.key === "Escape"\)\s*\{(?P<body>.*?)\}', script, re.S)`; assert `m` and `"closeAdminDrawer()"` in `m.group("body")` and `"closeHistoryDrawer()"` in `m.group("body")`. Proves behaviours 8–13 structurally.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_load_me_reveals_admin_toggle_only_for_admin`: `fn = _function_source("loadMe")`; assert `re.search(r'getElementById\("admin-toggle"\)\.hidden\s*=\s*!\s*\w+\.admin', fn)`. Proves behaviours 6 and 7 structurally.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_apply_view_as_closes_admin_drawer`: assert `"closeAdminDrawer()"` in `_function_source("applyViewAs")`. Proves behaviour 14 structurally.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_learner_list_error_pure_function`: `fn = _function_source("learnerListError")`; `prelude = 'function errorText(error) { return error && error.message ? error.message : String(error); }\n'`; `out = _run_js(prelude + fn + '\nconsole.log(learnerListError(new Error("boom")));')`; assert `out == "Could not load learners: boom"`; also assert `'+ errorText(error)'` is in `fn`. Proves behaviour 18.
- [ ] `tests/test_aws_assist_workspace_4.py`, `test_learner_list_failure_renders_one_error_and_retry`: `fn = _function_source("renderLearnerListError")`; assert `'item.className = "error"'` in `fn`, `'item.textContent = errorText(error)'` in `fn`, `'retry.id = "learners-retry"'` in `fn`, `'retry.type = "button"'` in `fn`, `'retry.textContent = "Retry"'` in `fn`, `'retry.addEventListener("click"'` in `fn`, and `"loadLearners();"` in `fn`; `loader = _function_source("loadLearners")`; assert `"renderLearnerListError(error)"` in `loader` and `"replaceChildren"` in `loader`. Proves behaviours 15, 16 and 17 structurally.
- [ ] `tests/test_aws_assist_workspace_3.py`, `test_workspace_markup_has_no_tabs_and_places_chat`: updated so `id="learners"` is expected inside `#admin-drawer` and not inside `#history-drawer`, with `#progress` and `#conversations` still expected inside `#history-drawer`. Proves behaviour 19.
- [ ] Observable check: `python -m pytest tests/test_aws_assist_workspace_4.py tests/test_aws_assist_workspace_3.py -v` exits zero and collects every test above.
- [ ] Observable check: `python -m pytest -q` exits zero over the whole offline suite, including the frozen `tests/test_aws_assist_ui_app.py`, `tests/test_aws_assist_accounts_2.py`, `tests/test_aws_assist_accounts_4.py`, and `tests/test_aws_assist_ui_errors.py`. Proves "The existing tests still pass."

**Verify:**
```bash
python -m pytest tests/test_aws_assist_workspace_4.py tests/test_aws_assist_workspace_3.py -v
python -m pytest -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Moving `#learners` can leave a duplicate id, a stale reference, or a history-drawer test expectation broken. Phase 1's `test_admin_drawer_markup_and_order`, the updated `test_workspace_markup_has_no_tabs_and_places_chat`, and the whole-suite `python -m pytest -q` catch those.
- Replacing the history wiring could leave two click or `keydown` listeners, making toggles double-fire or leaving `aria-expanded` wrong. `test_drawer_wiring_in_source` plus `test_set_drawer_open_updates_hidden_and_aria_expanded` pin a single helper path; the builder confirms runtime behaviour in Chromium.
- A shared CSS selector could fail to hide the admin drawer if the existing history rule sets a conflicting `display`. `test_admin_drawer_fixed_right_overlay_style` pins the required declarations, and the existing history-drawer behaviour plus the whole suite catch display regressions.
- `loadLearners()` could leave the stale retry row after a later success or empty result. `test_learner_list_failure_renders_one_error_and_retry` pins the `replaceChildren` call and the `renderLearnerListError(error)` failure call, and the whole suite re-runs the page-source tests.
- `loadMe()` could reveal the admin toggle for non-admins if the condition is inverted. `test_load_me_reveals_admin_toggle_only_for_admin` pins `!me.admin`, and the existing accounts page tests exercise the user shape.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/057-aws-assist-workspace-piece-4-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/057-aws-assist-workspace-piece-4-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

