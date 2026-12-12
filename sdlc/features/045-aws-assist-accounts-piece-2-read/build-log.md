# Build log: 045-aws-assist-accounts-piece-2-read

## Phase 1: Backend read-as learner selection

- Status: built. Files: `aws-assist-ui/app.py`, `tests/test_aws_assist_accounts_2.py`, `tests/test_aws_assist_ui_tutor_routes.py`.
- `Handler._reader()` returns a learner's own login, or for the admin the learner `?learner=` names (400 without, 404 unknown); `_progress()` and the two conversation GETs use it, while the POSTs keep `_learner_only()` (admin 403). The pinned tutor-routes test now expects the admin's GETs to be 400 without `learner`; its POSTs stay 403.
- Verify: `python -m pytest tests/test_aws_assist_accounts_2.py tests/test_aws_assist_ui_tutor_routes.py -v -k "not view_as"`: 37 passed. Whole suite: 1127 passed.
- Deviations: `_reader()` checks the store first (503) and then the login (401 with the Basic challenge, as `_learner_only()`); the plan's text returns `auth.learner` without a validity check, which would send an anonymous request on to the admin branch. The local `ui_server` fixture is a function returning `(base, store)` so a test can pass `store=None`.

## Phase 2: Page pure view-as functions and controls

- Status: built. Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_accounts_2.py`.
- The `#view-as` select and `#view-as-banner` sit in the admin's `#learners` block; `viewAsQuery`, `viewAsOptions`, `viewAsVisibility` and `viewAsBannerText` are at the top of the script, exactly as planned.
- Verify: the phase's `-k` selection: 5 passed.
- Deviations: none.

## Phase 3: Page DOM wiring and API query appending

- Status: built. Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_accounts_2.py`.
- `applyViewAs`, `populateViewAs`, `selectedLearnerName`, `learnerQuery` as planned; the progress, conversation list and detail reads append `learnerQuery(currentMe, document)`; `loadLearners()` fills the select; the change listener applies the choice, clears the open conversation and loads the learner's progress and conversations; a learner's page hides the select and banner.
- Verify: `python -m pytest tests/test_aws_assist_accounts_2.py -v -k "test_view_as_page"`: 4 passed (21 in the file). Whole suite: 1136 passed.
- Real check: the app on Postgres 17 in Chromium as the admin, with a learner `yang` who has a conversation: picking yang shows the banner "Viewing as yang (read-only)", the progress and the conversation; opening it shows no Ask form and no New button; the empty choice hides them again; no page errors.
- Deviations: the check-answer button is created dynamically (`renderCheck`), so it gets `setAttribute("data-check-answer", "")` and starts hidden in view-as; the Mode label gets `for="mode"` so `label[for="mode"]` finds it; `openConversation` keeps `#ask` hidden in view-as; after adding a learner the page calls `loadLearners()` (the list and the select) instead of appending one row.
