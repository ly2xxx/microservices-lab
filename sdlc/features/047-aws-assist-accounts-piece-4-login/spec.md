<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-4@61b7cfe -->
## Summary
The AWS assist UI replaces the browser Basic-auth prompt with an in-page login form and a logout control. Every page `api()` request identifies itself with `X-Requested-With: aws-assist-ui`; any 401 shows the login form, a successful login reloads page state, and the logged-in header shows who is signed in and offers logout. The README documents login and logout, script Basic auth, and the plain-HTTP cookie caveat.

## Behaviour
1. Given the page’s `api(path, options)` helper, when any request is made through it, then the outgoing request headers include `X-Requested-With: aws-assist-ui`.
2. Given the served page HTML, when it is inspected, then it contains `<form id="login">` with elements `#login-name`, `#login-password` (an input of type password), `#login-submit`, and `#login-error`, plus elements `#whoami` and `#logout`.
3. Given any `api(path, options)` call returns HTTP 401, when the page handles the response, then `<form id="login">` is shown.
4. Given any `api(path, options)` call returns HTTP 401, when the page handles the response, then the tabs and views are hidden, including `#learners`, `#progress`, `#conversations`, and `#tutor-main`.
5. Given the login form is shown, when it is submitted with a name and password, then the page sends `POST /api/login` with a body containing the `LoginRequest` fields `name` and `password`.
6. Given `POST /api/login` returns success, when the page handles the response, then it calls `loadMe()` and reloads the graph.
7. Given `/api/me` returns `{"name": ..., "admin": true}`, when the page state is loaded, then `#whoami` textContent is `"admin"`.
8. Given `/api/me` returns a learner object with a name and `admin` false, when the page state is loaded, then `#whoami` textContent is that learner’s name.
9. Given a logged-in page state, when the page state is loaded for either the admin or a learner, then `#logout` is shown.
10. Given a logged-in page, when `#logout` is activated, then the page sends `POST /api/logout`.
11. Given `POST /api/logout` returns success, when the page handles the response, then the page shows `<form id="login">` and hides the tabs and views.
12. Given `loginView(me, status)`, when `status` is `401`, then it returns `"login"`.
13. Given `loginView(me, status)`, when `status` is any value other than `401`, including missing data, then it returns `"app"`.
14. Given `whoLabel(me)`, when `me.admin` is true, then it returns `"admin"`.
15. Given `whoLabel(me)`, when `me` is a learner object with a name and `me.admin` is false, then it returns that name.
16. Given `whoLabel(me)`, when `me` is `null`, empty, or has no name, then it returns `""`.
17. Given `aws-assist-ui/README.md`, when read, then it explains how to log in and how to log out.
18. Given `aws-assist-ui/README.md`, when read, then it states that Basic auth still works for scripts.
19. Given `aws-assist-ui/README.md`, when read, then it warns that plain HTTP leaves the session cookie as exposed as Basic credentials.
20. Given the offline test suite, when run, then all existing tests pass and `tests/test_aws_assist_ui_app.py`’s page source checks pass unchanged.

## Interfaces
In `aws-assist-ui/index.html`:
- `api(path, options)` — change it so every request it sends includes the header `X-Requested-With: aws-assist-ui`. Its return type is not stated in the facts; leave it unchanged.
- `loginView(me, status)` — new pure function at the top of the page’s `<script>`: parameters `me` (the `/api/me` payload or `null`) and `status` (HTTP status); returns `"login"` when `status` is `401`, otherwise `"app"`.
- `whoLabel(me)` — new pure function at the top of the page’s `<script>`: parameter `me`; returns `"admin"` when `me.admin` is true, the learner’s name when present and not admin, otherwise `""`.
- DOM elements: `<form id="login">` with `#login-name`, `#login-password` (`type="password"`), `#login-submit`, and `#login-error`; logged-in header elements `#whoami` and `#logout`.

In `aws-assist-ui/README.md`:
- Document login, logout, that Basic auth still works for scripts, and the plain-HTTP cookie caveat.

In `tests/test_aws_assist_accounts_4.py`:
- New test file for this piece, covering `loginView`, `whoLabel`, the login form’s ids, and the `X-Requested-With` request header. Exact test function names are not specified by the approved design.

## Out of scope
- TLS, a domain, or an ACM certificate; plain HTTP remains, and its cookie exposure is only documented.
- Changing the session backend, session cookie behaviour, or Basic auth for scripts.
- Adding dependencies, settings, secrets, or variables.
- Adding or changing routes, stores, schemas, models, or MCP tools beyond using the existing `POST /api/login` and `POST /api/logout`.
- Rewriting or weakening `tests/test_aws_assist_ui_app.py`’s page source checks; they must keep passing unchanged.

## Open questions
None
