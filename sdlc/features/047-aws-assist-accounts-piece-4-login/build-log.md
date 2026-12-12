# Build log: 047-aws-assist-accounts-piece-4-login

## Phase 1: Login form shell and pure page state functions

- Status: built. Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_accounts_4.py`.
- The login form and session bar right after `<body>`, the `login-only` style, and pure `loginView`/`whoLabel` at the top of the script, exactly as planned.
- Verify: `python -m pytest tests/test_aws_assist_accounts_4.py tests/test_aws_assist_ui_app.py -v`: 68 passed.
- Deviations: none.

## Phase 2: Request identity, 401 login, session header, logout, and README

- Status: built. Files: `aws-assist-ui/index.html`, `aws-assist-ui/README.md`, `tests/test_aws_assist_accounts_4.py`.
- `showLogin()`; `api()` sends `X-Requested-With: aws-assist-ui` through a `Headers` object and shows the login form on any 401; `loadMe()` fills `#whoami` and shows `#session-bar`; the form posts `POST /api/login` then reloads; Log out posts `POST /api/logout` and returns to the form. README `## Login and logout` after the routes table.
- Verify: `python -m pytest tests/test_aws_assist_accounts_4.py tests/test_aws_assist_ui_app.py -v`: 74 passed. Whole suite: 1179 passed.
- Real check: the app on Postgres 17 in Chromium with no Basic credentials: `/` shows only the login form; a wrong password says "invalid credentials"; the learner's token logs in (`#whoami` "yang", the Tutor tab shown); Log out returns to the form and a reload stays logged out; the admin logs in ("admin"); no page errors and no Basic prompt at any point.
- Deviations: `api()` keeps its existing contract (it parses the JSON and throws on an error status; every caller relies on that) instead of returning the raw response, so the login handler uses `try`/`catch` (a 401 says "invalid credentials", another error its message) and the logout handler always returns to the form; `api()` sends a body that is already a string as is (the login's `JSON.stringify`) and JSON-encodes objects as before. The diagram's graph request (`load()`, a direct `fetch`) also sends the header and shows the login form on a 401: without it a logged-out visitor would see a broken diagram and no form. The README also says a browser keeps remembered Basic credentials until it is closed.

## Review follow-up (phase 2 targets)

- `"use strict";` is the script's first statement again (phase 1 had put `loginView`/`whoLabel` above it, which turned strict mode off for the whole script); a failed logout keeps the page and shows "Log out failed: <error>" in `#whoami` instead of looking logged out. Tests: `test_page_script_starts_with_use_strict`, `test_logout_failure_keeps_the_page_and_says_so`.
- `python -m pytest tests/test_aws_assist_accounts_4.py tests/test_aws_assist_ui_app.py -v`: passed. Whole suite: 1181 passed.
- Real check again, on fresh databases in Chromium: the login flow (form, wrong password, learner, logout, reload, admin; no Basic prompt), view-as and New token, the last two now logging in through the form: the page no longer triggers the browser's Basic prompt, so a browser only sends remembered Basic credentials, never asks for them.
