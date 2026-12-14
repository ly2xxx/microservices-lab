<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-4@25189b3 -->
# Intent: Admin's drawer for the AWS assist workspace

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins in the AWS assist workspace manage learners from inside the history drawer, so learner controls are mixed with history and viewing as a learner has to compete with that drawer. When the learner list fails to load, it stays empty with no explanation, so an admin cannot tell whether there are no learners or the request failed, and has no way to retry from that view. This costs admin time and leaves learner management hard to trust.

## Outcome
Admins get a dedicated Learners drawer, opened from a header button that only admins see, holding the existing learner controls unchanged; the drawer opens and closes with its button, close control and Escape, and opening either drawer closes the other. Viewing as a learner still shows that learner's read-only chat under the diagram and closes the admin drawer so the chat is visible. When the learner list fails, the list shows the failure text and a Retry control instead of staying empty. The page change belongs in `aws-assist-ui/index.html`.

## Done when
- The learner controls (`#learners` with `#add-learner-form`, `#learner-token`, `#learner-list`, `#view-as`, `#view-as-banner`; all ids unchanged) are in a new `<aside id="admin-drawer" hidden>` placed right before `#history-drawer`, with `#admin-close` first and the same fixed right-hand overlay styling as the history drawer.
- A `<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>Learners</button>` follows `#history-toggle`, is shown only for the admin by `loadMe()`, and opens and closes the admin drawer; `#admin-close` and Escape close it; opening one drawer closes the other.
- Viewing as a learner still shows that learner's chat under the diagram read-only and closes the admin drawer so the chat is in sight.
- A failed `loadLearners()` shows one `<li class="error">` in `#learner-list` with `errorText(error)` and a `Retry` button `#learners-retry` that calls `loadLearners()` again; pure `learnerListError(error)` returns `"Could not load learners: " + errorText(error)`.
- `tests/test_aws_assist_workspace_3.py::test_workspace_markup_has_no_tabs_and_places_chat` is updated, not frozen, to expect `#learners` inside `#admin-drawer`; `tests/test_aws_assist_workspace_4.py` covers the drawer markup and order, the header button, `#learners` and its ids inside `#admin-drawer`, the toggle/close/Escape wiring, and `learnerListError`.
- The existing tests still pass.

## Not in scope
- Changes to learner APIs, authentication, or the learner data model.
- Changes to tutor/chat behavior beyond the existing read-only view-as chat and closing the admin drawer.
- Changes to the remaining history drawer controls beyond opening one drawer closing the other and moving the learner controls out.
- New dependencies, settings, secrets, or logging behavior.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-workspace.md#rules-for-every-piece`
- `docs/aws-assist-workspace.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-workspace.md#done`
- `docs/aws-assist-workspace.md#piece-4`

