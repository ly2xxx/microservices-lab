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
