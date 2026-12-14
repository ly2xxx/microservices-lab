<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-workspace.md#rules-for-every-piece,docs/aws-assist-workspace.md#facts-the-plan-must-not-guess,docs/aws-assist-workspace.md#done,docs/aws-assist-workspace.md#piece-4@7c758da -->
## Summary
Admins in the AWS assist workspace get a dedicated Learners drawer, opened by a header Learners button that only admins see, while the existing learner controls move unchanged out of the history drawer. The two drawers are mutually exclusive; the admin drawer closes with its close control or Escape, and viewing as a learner still shows the read-only chat under the diagram and closes the admin drawer. A failed learner list now shows an observable error and a Retry control instead of staying empty.

## Behaviour
1. Given the workspace page source, when the markup is inspected, then `<aside id="admin-drawer" hidden>` appears immediately before `<aside id="history-drawer" hidden>`.
2. Given `#admin-drawer` is present, when its content is inspected, then `#admin-close` is its first control and `#learners`, `#add-learner-form`, `#learner-token`, `#learner-list`, `#view-as`, and `#view-as-banner` are inside `#admin-drawer` with their ids unchanged.
3. Given the learner controls have moved, when `#history-drawer` is inspected, then `#learners`, `#add-learner-form`, `#learner-token`, `#learner-list`, `#view-as`, and `#view-as-banner` are not inside it, and `#progress` and `#conversations` remain inside it.
4. Given the page stylesheet is applied, when the `#admin-drawer` rule is inspected, then it includes `position: fixed`, `right: 0`, and `width: min(340px, 100vw)`, the same fixed right-hand overlay styling as `#history-drawer`.
5. Given the page header is inspected, when the controls are read in order, then `<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>Learners</button>` immediately follows `#history-toggle`.
6. Given `loadMe()` completes for an admin, when it updates the page, then `#admin-toggle` is not hidden.
7. Given `loadMe()` completes for a non-admin, when it updates the page, then `#admin-toggle` remains hidden.
8. Given `#admin-drawer` is hidden, when `#admin-toggle` is clicked, then `#admin-drawer` is shown and `#admin-toggle` has `aria-expanded="true"`.
9. Given `#admin-drawer` is shown, when `#admin-toggle` is clicked, then `#admin-drawer` is hidden and `#admin-toggle` has `aria-expanded="false"`.
10. Given `#admin-drawer` is shown, when `#admin-close` is clicked, then `#admin-drawer` is hidden and `#admin-toggle` has `aria-expanded="false"`.
11. Given `#admin-drawer` is shown, when Escape is pressed, then `#admin-drawer` is hidden and `#admin-toggle` has `aria-expanded="false"`.
12. Given `#history-drawer` is shown, when `#admin-toggle` is clicked to open `#admin-drawer`, then `#history-drawer` is hidden, `#history-toggle` has `aria-expanded="false"`, and `#admin-drawer` is shown with `#admin-toggle` at `aria-expanded="true"`.
13. Given `#admin-drawer` is shown, when `#history-toggle` is clicked to open `#history-drawer`, then `#admin-drawer` is hidden, `#admin-toggle` has `aria-expanded="false"`, and `#history-drawer` is shown with `#history-toggle` at `aria-expanded="true"`.
14. Given an admin selects a learner in `#view-as`, when `applyViewAs` applies that learner, then the existing read-only learner chat is shown under the diagram and `#admin-drawer` is hidden.
15. Given `loadLearners()` succeeds, including with an empty learner list, when `#learner-list` renders, then it contains no `li.error` and no `#learners-retry`.
16. Given `loadLearners()` fails with `error`, when the failure path renders, then `#learner-list` contains one `<li class="error">` whose text is `errorText(error)` and a `Retry` button with id `#learners-retry`.
17. Given the failed learner list has rendered `#learners-retry`, when `#learners-retry` is clicked, then `loadLearners()` is called again.
18. Given no DOM is present, when `learnerListError(error)` is called, then it returns `"Could not load learners: " + errorText(error)`.
19. Given the offline test suite runs, when `python -m pytest -q` completes, then `tests/test_aws_assist_workspace_3.py::test_workspace_markup_has_no_tabs_and_places_chat` has been updated to expect `#learners` inside `#admin-drawer`, `tests/test_aws_assist_workspace_4.py` covers the drawer markup and order, the header button, `#learners` and its ids inside `#admin-drawer`, the toggle/close/Escape wiring, and `learnerListError`, and all existing tests still pass.

## Interfaces
All changes are in `aws-assist-ui/index.html`.

- `#admin-drawer`: new `<aside id="admin-drawer" hidden>` placed immediately before `#history-drawer`.
- `#admin-toggle`: new `<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>Learners</button>` placed immediately after `#history-toggle`.
- `#admin-close`: close control, first control inside `#admin-drawer`.
- `#learners-retry`: `<button id="learners-retry" type="button">Retry</button>` rendered inside the failed `li.error` in `#learner-list`.
- Existing ids `#learners`, `#add-learner-form`, `#learner-token`, `#learner-list`, `#view-as`, and `#view-as-banner`: unchanged names, moved into `#admin-drawer` and out of `#history-drawer`.
- CSS selector `#admin-drawer`: includes `position: fixed`, `right: 0`, and `width: min(340px, 100vw)`.
- `learnerListError(error) -> string`: new pure function in the page script; returns exactly `"Could not load learners: " + errorText(error)`.
- Existing `loadLearners()` in the page script: signature unchanged; its failure path renders the `li.error` with `errorText(error)` and `#learners-retry`.
- Existing `loadMe()` in the page script: signature unchanged; it shows `#admin-toggle` only when the loaded user is an admin and leaves it hidden otherwise.
- Existing `applyViewAs` in the page script: signature unchanged; when applying a learner it closes `#admin-drawer`.
- Existing drawer wiring in the page script: `#admin-toggle` toggles `#admin-drawer` and its `aria-expanded`; `#admin-close` and Escape close `#admin-drawer`; opening either drawer closes the other and updates both toggles’ `aria-expanded` state.

No Python module, route, JSON response shape, or `errorText(error)` signature changes.

## Out of scope
- Changes to learner APIs, authentication, or the learner data model.
- Changes to tutor/chat behavior beyond the existing read-only view-as chat and closing the admin drawer.
- Changes to the remaining history drawer controls beyond opening one drawer closing the other and moving the learner controls out.
- New dependencies, settings, secrets, or logging behavior.
- New HTTP routes, status codes, or response shapes, and changes to Python server/logging behavior.
- Changes to `pod-inspector`, `aws-assist-tools`, or `pod-inspector/jsonlog.py`.

## Open questions
None.
