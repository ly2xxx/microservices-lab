<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-3@ad37405 -->
## Summary
The AWS assist UI becomes one workspace: the diagram and detail panel remain visible, the chat is docked below, and conversation history moves to a right-side drawer. Chat and history controls follow the signed-in user and view-as state, and selecting a resource starts the learn conversation without leaving the diagram.

## Behaviour
1. Given the page source, when inspected, then `#tab-diagram`, `#tab-tutor`, their `.tabs` wrapper, `#tutor-view`, and the `showView` function are absent.
2. Given the page source, when inspected, then `#chat` is a `<section>` with the `hidden` attribute inside `#diagram-view` after its `<main>`, and `#tutor-main` is inside `#chat` with all of its existing internal ids unchanged.
3. Given `chatVisible(me, viewAs)`, when `me` has a non-empty `name` and `admin` false, then it returns `true`.
4. Given `chatVisible(me, viewAs)`, when `me` has `admin` true and `viewAs` is a non-empty learner-name string, then it returns `true`.
5. Given `chatVisible(me, viewAs)`, when `me` has `admin` true and `viewAs` is empty or null, then it returns `false`.
6. Given `chatVisible(me, viewAs)`, when `me` is null, undefined, or has an empty `name` with `admin` false, then it returns `false`.
7. Given `loadMe()` receives a `/api/me` response, when it completes, then `#chat`'s `hidden` attribute is set to the negation of `chatVisible` for that response and the current view-as name.
8. Given `applyViewAs(doc, name)` is called with a document containing `#chat`, when it runs, then it sets `#chat`'s `hidden` attribute from `chatVisible` using the new `name`.
9. Given `applyViewAs(doc, name)` is called with a document that has no `#chat` element, when it runs, then it completes without error.
10. Given the page source, when inspected, then `#history-drawer` is an `<aside>` with the `hidden` attribute, containing `#learners`, `#progress`, `#conversations`, and a `#history-close` button, and it is styled as a fixed right-hand overlay with `width: min(340px, 100vw)`.
11. Given the page source before `/api/me` resolves, when inspected, then `#history-toggle` exists in the header, has the `hidden` attribute, and has `aria-expanded` reflecting the closed drawer.
12. Given `/api/me` resolves to a learner or the admin, when `loadMe()` processes that response, then `#history-toggle` is not hidden.
13. Given `/api/me` resolves to no learner and no admin, when `loadMe()` processes that response, then `#history-toggle` remains hidden.
14. Given the history drawer is closed, when `#history-toggle` is clicked, then `#history-drawer` is shown and `#history-toggle` has `aria-expanded="true"`; when clicked again, the drawer is hidden and `aria-expanded="false"`.
15. Given the history drawer is open, when Escape is pressed, then `#history-drawer` is hidden and `#history-toggle` has `aria-expanded="false"`.
16. Given the history drawer is open, when `#history-close` is activated, then `#history-drawer` is hidden and `#history-toggle` has `aria-expanded="false"`.
17. Given a selected resource, when `anchorNode(node)` runs, then it calls `newConversation("learn", node.label, node.id)`, sets `#chat` hidden to false, brings `#chat` into view, and focuses `#question`.
18. Given `anchorNode(node)` runs, when it completes, then `#diagram-view` and the selected resource box remain visible, no view switch occurs, and `showView` is not called.
19. Given `newConversation` is called, when it runs, then it does not switch views and does not call `showView`.
20. Given the detail panel is taller than the diagram, when the workspace is rendered in Chromium, then `#chat` begins below the diagram's `<main>` rather than below the detail panel, and `#tutor-main` inside `#chat` has no panel border.
21. Given `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls`, when run, then it checks `id="chat"`, `id="history-drawer"`, and `id="history-toggle"` and no longer requires `id="tab-diagram"`, `id="tab-tutor"`, or `id="tutor-view"`, while keeping its other id checks.
22. Given `tests/test_aws_assist_workspace_3.py`, when run, then it covers `chatVisible`, the required markup, and that `anchorNode` no longer calls `showView`, with page logic node-tested and DOM wiring checked in the page source and by the builder in Chromium.
23. Given the repository's offline test suite, when `python -m pytest -q` is run, then it exits 0 with all existing tests passing and the result is logged.

## Interfaces
### `aws-assist-ui/index.html`
- Add `chatVisible(me, viewAs) -> boolean`: pure function. `me` is the `/api/me` response object (`name`, `admin`); `viewAs` is the current view-as learner name string. Returns `true` for a learner with non-empty `name` and `admin` false; returns `true` for an admin with `admin` true only when `viewAs` is a non-empty string; returns `false` otherwise.
- Change `loadMe()`: existing parameters and return type unchanged. After loading `/api/me`, it sets `#chat`'s `hidden` from `chatVisible(me, viewAs)` and sets `#history-toggle`'s `hidden` so the toggle is shown only when `/api/me` names a learner or the admin.
- Change `applyViewAs(doc, name)`: existing return type unchanged; parameters `doc`, `name`. When `doc` contains `#chat`, it sets `#chat`'s `hidden` from `chatVisible(me, name)`; when `#chat` is missing, it leaves the document unchanged.
- Change `anchorNode(node)`: existing return type unchanged; parameter `node`. It calls `newConversation("learn", node.label, node.id)`, shows `#chat`, scrolls `#chat` into view, focuses `#question`, and does not call `showView`.
- Change `newConversation`: existing signature and return type unchanged. It must no longer switch views or call `showView`.
- Remove `showView(name)` entirely.

### `aws-assist-ui/index.html` DOM
- Remove ids `tab-diagram`, `tab-tutor`, `tutor-view`, and the `.tabs` wrapper.
- Add `#chat` as `<section id="chat" hidden>` inside `#diagram-view` after its `<main>`, containing `#tutor-main`; `#tutor-main`'s internal ids stay unchanged.
- Replace `#tutor-side` with `<aside id="history-drawer" hidden>` containing the same children `#learners`, `#progress`, and `#conversations`, plus `#history-close`.
- Add `#history-toggle` in the header with `aria-expanded` and the `hidden` attribute until `/api/me` names a learner or the admin.
- Preserve the existing pinned ids `#learners`, `#progress`, `#conversations`, `#tutor-main`, `#messages`, `#ask`, `#question`, `#send`, `#ask-status`, `#practice`, `#mode`, `#new-conversation`, `#conversation-list`, `#view-as`, and `#view-as-banner`.

### Tests
- Update `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls` as described in behaviour criterion 21.
- Add `tests/test_aws_assist_workspace_3.py` covering `chatVisible`, the markup, and `anchorNode` not calling `showView`.

## Out of scope
Backend routes and server behaviour; tutor answer quality; account authentication or who may use view-as; history storage; new dependencies, settings, secrets, or log files; and redesign of the learner, progress, or conversation controls. Existing pinned ids for those controls stay as they are; only the tab layout, chat placement, visibility, and drawer behaviour described above change.

## Open questions
- The piece text calls the detail panel control “Explain this”, while the existing page uses “Ask about this” for the control that calls `anchorNode`. Assumption: keep the existing control and its label; this piece changes only what `anchorNode` does.
- Exact spacing, colours, and other visual styling of the docked chat and drawer are not specified. Assumption: existing chat styles are reused and only the layout, visibility, and drawer rules stated here change.
- The design names `#history-close` but only explicitly says `#history-toggle` and Escape close the drawer. Assumption: `#history-close` also closes the drawer and updates `#history-toggle`'s `aria-expanded`.
- Existing JavaScript return types for `loadMe`, `applyViewAs`, `anchorNode`, and `newConversation` are not shown. Assumption: their signatures and return types do not change; only `chatVisible` adds a boolean return.
