# Build log: 058-aws-assist-frontend-piece-1-https

## Phase 1: Secure session cookie setting

**Status:** done. **Files:** `aws-assist-ui/app.py`, `tests/test_aws_assist_frontend_1.py`.

`Settings.secure_cookie` (default `False`) is read by `load_settings` from `ASSIST_UI_SECURE_COOKIE` (only `"1"` turns
it on); the login cookie and the logout clear add `; Secure` only then, with every other flag unchanged.

- `python -m pytest tests/test_aws_assist_frontend_1.py -v -k "test_cookie_"`: 9 passed (exit 0), through
  `sdlc_stage.py verify --phase 1`.
- `python -m pytest -q tests/test_aws_assist_accounts_3.py tests/test_aws_assist_ui_app.py tests/test_aws_assist_ui_learners.py`: all passed.

Deviations: the tests build `Settings` with `app.load_settings({"ASSIST_UI_TOKEN": "tok", ...})` and reuse the shared
`server` fixture from `tests/test_aws_assist_ui_learners.py` (the fixture takes `Settings`, not an environment, and
the app reads `ASSIST_UI_TOKEN`, not `AWS_ASSIST_UI_TOKEN`). The fixture tears its server down itself.
