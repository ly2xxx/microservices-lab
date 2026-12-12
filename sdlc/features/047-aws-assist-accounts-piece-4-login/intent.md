<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-4@acb1cc7 -->
# Intent: AWS Assist Accounts Piece 4: In-page Login and Logout

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People using the AWS assist UI currently meet the browser’s Basic-auth prompt and have no in-page identity or logout control. That makes logging in as a learner or admin feel opaque, leaves a 401 as a dead end, and gives no clear way to end a session. The cost is confusion and extra support for a flow that should be part of the page.

## Outcome
The AWS assist UI page has its own login form and logout button instead of relying on the browser prompt. Every `api()` request identifies itself to the app, a 401 brings up the login form and hides the tabs and views, and a successful login restores the page state. A logged-in header shows who is signed in and offers logout; the README explains login, logout, script Basic auth, and the plain-HTTP cookie caveat. The change belongs in `aws-assist-ui/` (`index.html`, `README.md`, and tests).

## Done when
- `api()` always sends `X-Requested-With: aws-assist-ui`; a 401 from any `api()` call shows `<form id="login">` with `#login-name`, `#login-password` (type password), `#login-submit`, and `#login-error`, and hides the tabs and views.
- Submitting the login form sends `POST /api/login` and, on success, reloads the page state (`loadMe()` and the graph).
- The logged-in header shows `#whoami` (`"admin"` or the learner’s name) and `#logout`; logout sends `POST /api/logout` and returns the page to the login form.
- Pure `loginView(me, status)` returns `"login"` after a 401 and `"app"` otherwise; pure `whoLabel(me)` returns `"admin"`, the learner’s name, or `""`.
- The README documents login and logout, that Basic auth still works for scripts, and that plain HTTP leaves the cookie as exposed as Basic credentials; new tests cover `loginView`, `whoLabel`, the login form’s ids, and the request header while `tests/test_aws_assist_ui_app.py`’s page source checks keep passing unchanged.
- The existing tests still pass.

## Not in scope
- TLS, a domain, or an ACM certificate; plain HTTP leaves the session cookie as exposed as Basic credentials.
- Changing the session backend or Basic auth for scripts; Basic auth still works.
- Rewriting the existing page source checks or adding new dependencies, settings, secrets, or variables.
- Any route, store, schema, or MCP tool change beyond what the approved piece 4 design names.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-accounts.md#rules-for-every-piece`
- `docs/aws-assist-accounts.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-accounts.md#done`
- `docs/aws-assist-accounts.md#piece-4`

