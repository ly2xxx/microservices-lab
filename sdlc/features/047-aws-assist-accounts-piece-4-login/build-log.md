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
