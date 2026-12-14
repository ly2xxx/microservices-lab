<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-3@e977065 -->
# Intent: AWS assist workspace: chat under the diagram

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People using the AWS assist workspace must switch between the diagram and a separate Tutor tab, so explaining a selected resource loses the visual context and makes answers harder to connect to the cluster. Admins and learners also lack one place where the diagram, detail panel, chat and history stay together.

## Outcome
The AWS assist UI (`aws-assist-ui/index.html`) is one workspace: the diagram and detail panel stay visible while the chat is docked below, and the separate Tutor tab is gone. Chat availability follows the signed-in user and any view-as state, and conversation history is available in a right-hand drawer without leaving the workspace. Selecting a resource to explain starts the learn conversation and brings the chat into view without hiding the diagram or the selected box.

## Done when
- The workspace is one view: the diagram with its detail panel and the chat docked below. `#tab-diagram`, `#tab-tutor`, their `.tabs` wrapper, `#tutor-view` and `showView` are gone; `#tutor-main` (ids inside unchanged) is moved into `#diagram-view`, after its `<main>`, inside `<section id="chat" hidden>`.
- Pure `chatVisible(me, viewAs)` returns true for a learner (non-empty `name`, `admin` false), true for the admin only while `viewAs` is a learner name, and false for nobody; `loadMe()` sets `#chat`'s `hidden` from it, and `applyViewAs(doc, name)` also sets `#chat` when that element exists.
- `#tutor-side` is `<aside id="history-drawer" hidden>` with the same children (`#learners`, `#progress`, `#conversations`), a right-hand fixed overlay `width: min(340px, 100vw)`, and its own `#history-close`; a header `#history-toggle` (hidden until `/api/me` names a learner or the admin) opens and closes it with `aria-expanded`, and Escape also closes it.
- The detail panel's `anchorNode` starts the `learn` conversation, shows `#chat`, scrolls it into view and focuses `#question`, while the diagram and selected box stay on screen; `newConversation` no longer switches views.
- The layout and tests are updated: the chat follows the diagram rather than the taller detail column, `#tutor-main` inside `#chat` drops its own panel border, `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls` checks `#chat`, `#history-drawer` and `#history-toggle` instead of the removed tab ids (keeping its other ids), and `tests/test_aws_assist_workspace_3.py` covers `chatVisible`, the markup (no tab ids, `#tutor-main` inside `#chat` inside `#diagram-view`, the drawer's children and buttons) and that `anchorNode` no longer calls `showView`; page logic is node-tested and DOM wiring is checked in the page source and by the builder in Chromium; the piece runs `python -m pytest -q` and logs the result.
- The existing tests still pass.

## Not in scope
Backend routes and server behavior, tutor answer quality, account authentication or who may use view-as, history storage, new dependencies, settings, secrets or log files, and redesign of the learner, progress or conversation controls. The existing pinned IDs for those controls stay as they are; only the tab layout, chat placement, visibility and drawer behavior described above change.

## Open questions
- The piece 3 text calls the detail panel’s control “Explain this”, while the existing page uses “Ask about this” for the control that calls `anchorNode`. Assumption: the existing control and its label are kept; this piece changes only what `anchorNode` does.
- Exact spacing, colors and other visual styling of the docked chat and drawer are not specified. Assumption: existing chat styles are reused and only the layout, visibility and drawer rules above change.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-workspace.md#rules-for-every-piece`
- `docs/aws-assist-workspace.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-workspace.md#done`
- `docs/aws-assist-workspace.md#piece-3`

