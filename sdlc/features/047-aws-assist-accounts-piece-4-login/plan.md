<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-4@5598a5d -->
## Approach
Add a hidden login form and session header directly under `<body>`, pure `loginView`/`whoLabel` at the top of the existing script, and the smallest DOM helpers needed for `api()` to add `X-Requested-With: aws-assist-ui`, show the login form on 401, submit `POST /api/login`, refresh through `loadMe()` plus a page reload, and post `POST /api/logout`. Document the browser flow in the README and prove it with one new pytest file while leaving `tests/test_aws_assist_ui_app.py` frozen.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `api()` always sends `X-Requested-With: aws-assist-ui`; a 401 from any `api()` call shows `<form id="login">` with `#login-name`, `#login-password` (type password), `#login-submit`, and `#login-error`, and hides the tabs and views. | 1, 2, 3, 4 | Phase 1, Phase 2 |
| Submitting the login form sends `POST /api/login` and, on success, reloads the page state (`loadMe()` and the graph). | 5, 6 | Phase 2 |
| The logged-in header shows `#whoami` (`"admin"` or the learner’s name) and `#logout`; logout sends `POST /api/logout` and returns the page to the login form. | 7, 8, 9, 10, 11 | Phase 2 |
| Pure `loginView(me, status)` returns `"login"` after a 401 and `"app"` otherwise; pure `whoLabel(me)` returns `"admin"`, the learner’s name, or `""`. | 12, 13, 14, 15, 16 | Phase 1 |
| The README documents login and logout, that Basic auth still works for scripts, and that plain HTTP leaves the cookie as exposed as Basic credentials; new tests cover `loginView`, `whoLabel`, the login form’s ids, and the request header while `tests/test_aws_assist_ui_app.py`’s page source checks keep passing unchanged. | 17, 18, 19, 20 | Phase 2 |
| The existing tests still pass. | 20 | Phase 1, Phase 2 |

## Phase 1: Login form shell and pure page state functions
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_accounts_4.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, aws-assist-ui/README.md -->

**Goal:** The page source contains the login form, session header, and pure `loginView`/`whoLabel` functions, with the new tests proving their exact behaviour and ids.

**Changes:**
- `aws-assist-ui/index.html`: in `<head>`, before `</head>`, add exactly:
  ```html
  <style>
  body.login-only > :not(#login):not(#session-bar) { display: none !important; }
  </style>
  ```
- `aws-assist-ui/index.html`: immediately after the opening `<body>` tag, before all existing markup, add exactly:
  ```html
  <form id="login" hidden>
    <label for="login-name">Name</label>
    <input id="login-name" name="name" autocomplete="username" required>
    <label for="login-password">Password</label>
    <input id="login-password" name="password" type="password" autocomplete="current-password" required>
    <button id="login-submit" type="submit">Log in</button>
    <p id="login-error" role="alert"></p>
  </form>
  <header id="session-bar" hidden>
    <span id="whoami"></span>
    <button id="logout" type="button">Log out</button>
  </header>
  ```
- `aws-assist-ui/index.html`: at the top of the first `<script>`, immediately after the opening script tag and before existing pure functions, add exactly:
  ```js
  function loginView(me, status) {
    return status === 401 ? "login" : "app";
  }

  function whoLabel(me) {
    if (!me) return "";
    if (me.admin === true) return "admin";
    return typeof me.name === "string" && me.name.length > 0 ? me.name : "";
  }
  ```
  `me` is the `/api/me` payload object or `null`; `status` is an HTTP status number. Do not change any existing function or page markup.
- `tests/test_aws_assist_accounts_4.py`: new test file. Add module-level:
  ```python
  ROOT = Path(__file__).resolve().parents[1]
  INDEX = ROOT / "aws-assist-ui" / "index.html"
  ```
  Add helper `_node(expression: str) -> object` that reads `INDEX.read_text()`, extracts every `<script>` body with `re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)`, joins the bodies with `"\n"`, appends `"\nconsole.log(JSON.stringify(" + expression + "));\n"`, runs `subprocess.run(["node", "-e", source], capture_output=True, text=True, check=True)`, and returns `json.loads(result.stdout)`. No fixture teardown is needed; node runs synchronously and writes only to stdout/stderr.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_login_view_returns_login_only_for_401`: proves spec behaviours 12 and 13. Assert `_node('loginView(null, 401)') == "login"`, `_node('loginView({name: "alice", admin: false}, 401)') == "login"`, `_node('loginView(null, 200)') == "app"`, and `_node('loginView(null, undefined)') == "app"`.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_who_label_admin_learner_missing`: proves spec behaviours 14, 15 and 16. Assert `_node('whoLabel({name: "any", admin: true})') == "admin"`, `_node('whoLabel({name: "alice", admin: false})') == "alice"`, `_node('whoLabel(null)') == ""`, `_node('whoLabel({})') == ""`, and `_node('whoLabel({name: "", admin: false})') == ""`.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_index_html_has_login_form_and_session_controls`: proves spec behaviour 2. Read `INDEX.read_text()`, assert `'<form id="login" hidden>'` is present, assert each of `id="login-name"`, `id="login-password"`, `id="login-submit"`, `id="login-error"`, `id="whoami"`, and `id="logout"` is present, extract the `<input ... id="login-password" ...>` tag with `re.search(r'<input[^>]*id="login-password"[^>]*>', html).group(0)`, and assert `'type="password"'` is in that tag.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_index_html_login_state_css_hides_app_shell`: proves the hiding mechanism for spec behaviour 4 before wiring. Assert `'body.login-only > :not(#login):not(#session-bar) { display: none !important; }'` is present in `INDEX.read_text()`, and assert `id="login"` and `id="session-bar"` are direct children in the source by checking the exact inserted HTML block from this phase.
- [ ] Observable check: `python -m pytest tests/test_aws_assist_ui_app.py -v` still passes unchanged, proving the existing page source checks are not weakened.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_4.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request identity, 401 login, session header, logout, and README
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/index.html, aws-assist-ui/README.md, tests/test_aws_assist_accounts_4.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py -->

**Goal:** Every page API request identifies itself, a 401 switches to the login form, login and logout work through the existing routes, the header shows `whoami`, and the README documents the browser flow and security caveat.

**Changes:**
- `aws-assist-ui/index.html`: inside the existing `if (typeof document !== "undefined") { ... }` block, before the existing `api` function, add exactly:
  ```js
  function showLogin() {
    const form = document.getElementById("login");
    if (form) form.hidden = false;
    const bar = document.getElementById("session-bar");
    if (bar) bar.hidden = true;
    document.body.classList.add("login-only");
    for (const id of ["learners", "progress", "conversations", "tutor-main"]) {
      const view = document.getElementById(id);
      if (view) view.hidden = true;
    }
  }
  ```
- `aws-assist-ui/index.html`: change the existing `api(path, options)` helper to add the header and 401 handling while preserving its existing return and body handling. Use exactly this shape:
  ```js
  async function api(path, options = {}) {
    const headers = new Headers((options && options.headers) || {});
    headers.set("X-Requested-With", "aws-assist-ui");
    const response = await fetch(path, { ...(options || {}), headers });
    if (loginView(null, response.status) === "login") {
      showLogin();
    }
    return response;
  }
  ```
  Keep any existing response parsing or caller-visible return behaviour that already follows the `fetch` call, if present, unchanged below this block. The required new facts are the `Headers` object, `headers.set("X-Requested-With", "aws-assist-ui")`, `loginView(null, response.status) === "login"`, and `showLogin();`.
- `aws-assist-ui/index.html`: at the end of the existing `loadMe()` function, after `currentMe` has been assigned and the existing admin/learner visibility toggles have run, add exactly:
  ```js
  const label = whoLabel(currentMe);
  const who = document.getElementById("whoami");
  if (who) who.textContent = label;
  const bar = document.getElementById("session-bar");
  if (bar) bar.hidden = label === "";
  ```
  This makes `#whoami` `"admin"` for the admin, the learner’s name for a learner, and `""` when anonymous, and shows `#session-bar` only when there is a label.
- `aws-assist-ui/index.html`: inside the same `if (typeof document !== "undefined")` block, after the existing page startup calls, add exactly:
  ```js
  const loginForm = document.getElementById("login");
  if (loginForm) {
    loginForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const error = document.getElementById("login-error");
      if (error) error.textContent = "";
      const response = await api("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: document.getElementById("login-name").value,
          password: document.getElementById("login-password").value,
        }),
      });
      if (!response.ok) {
        if (error) error.textContent = "invalid credentials";
        showLogin();
        return;
      }
      await loadMe();
      window.location.reload();
    });
  }

  const logoutButton = document.getElementById("logout");
  if (logoutButton) {
    logoutButton.addEventListener("click", async (event) => {
      event.preventDefault();
      const response = await api("/api/logout", { method: "POST" });
      if (response.ok) {
        showLogin();
      }
    });
  }
  ```
  The login body must contain the `LoginRequest` fields `name` and `password`. The full page reload is the graph reload after `loadMe()` succeeds; it avoids guessing an unnamed existing graph-loader function.
- `aws-assist-ui/README.md`: add a new section immediately after the existing `## Routes` table, with exactly:
  ```markdown
  ## Login and logout

  Open `/` in a browser and sign in with the same name and password Basic auth uses: the admin name and
  `ASSIST_UI_TOKEN`, or a learner's name and that learner's token. The form posts to `POST /api/login` and the
  server sets the `aws_assist_session` cookie. The page then reloads.

  Click **Log out** to send `POST /api/logout`, end the browser session and return to the login form.

  Basic auth still works for scripts: send `Authorization: Basic ...` with the same name and password. The page's
  login form is only a convenience for people.

  **Plain HTTP:** without TLS the session cookie is as exposed as Basic credentials. TLS needs a domain and an ACM
  certificate, which is out of scope for this piece.
  ```
- `tests/test_aws_assist_accounts_4.py`: extend the file from Phase 1 with the tests below. Reuse the `_node` helper and `INDEX` constant.

**Definition of done:**
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_api_sets_requested_with_header`: proves spec behaviour 1. Read `INDEX.read_text()` and assert `'new Headers((options && options.headers) || {})'` is present and `'headers.set("X-Requested-With", "aws-assist-ui");'` is present.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_api_401_shows_login_and_hides_views`: proves spec behaviours 3 and 4 source wiring. Assert `'loginView(null, response.status) === "login"'` is present, `'showLogin();'` is present, `'document.body.classList.add("login-only");'` is present, and each of `"learners"`, `"progress"`, `"conversations"`, and `"tutor-main"` appears in the `showLogin()` source block.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_login_submit_posts_login_and_reloads_state`: proves spec behaviours 5 and 6 source wiring. Assert `'api("/api/login", {'` is present, `'method: "POST"'` is present, `'body: JSON.stringify({'` is present, `'name: document.getElementById("login-name").value'` is present, `'password: document.getElementById("login-password").value'` is present, `'await loadMe();'` is present, and `'window.location.reload();'` is present.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_load_me_labels_whoami_and_shows_session_bar`: proves spec behaviours 7, 8 and 9 source wiring. Assert `'const label = whoLabel(currentMe);'` is present, `'const who = document.getElementById("whoami");'` is present, `'who.textContent = label'` is present, `'const bar = document.getElementById("session-bar");'` is present, and `'bar.hidden = label === ""'` is present.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_logout_posts_and_returns_to_login`: proves spec behaviours 10 and 11 source wiring. Assert `'api("/api/logout", { method: "POST" })'` is present and `'showLogin();'` is present.
- [ ] `tests/test_aws_assist_accounts_4.py`, test `test_readme_documents_login_logout_basic_auth_and_plain_http_caveat`: proves spec behaviours 17, 18 and 19. Read `README.read_text()` and assert each of `'## Login and logout'`, `'POST /api/login'`, `'POST /api/logout'`, `'Basic auth still works for scripts'`, and `'as exposed as Basic credentials'` is present.
- [ ] Observable check: `python -m pytest tests/test_aws_assist_ui_app.py -v` still passes unchanged, proving spec behaviour 20’s page-source checks keep passing.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_accounts_4.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The body-level `login-only` CSS hides all direct body children except `#login` and `#session-bar`. If the login form is moved out of a direct body child in a later change, the form could hide itself; Phase 1’s exact HTML test and Phase 2’s `showLogin()` source test catch that drift.
- `api()` wrapping `options.headers` in `new Headers(...)` could drop a caller’s existing custom header if the builder replaces instead of copies it. The exact Phase 2 source assertion catches the required `headers.set(...)` line.
- Login success uses `await loadMe()` then `window.location.reload()` rather than an unnamed graph-loader function. The reload always reloads the graph; Phase 2 asserts both calls are present.
- Changing `index.html` can break the frozen page-source checks, especially `no innerHTML`, route strings, and textContent counts. Both phase Verify blocks run `tests/test_aws_assist_ui_app.py` so that regression is caught immediately.
- README wording is pinned by the Phase 2 test; changing the exact caveat text without updating the test will fail the phase.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/047-aws-assist-accounts-piece-4-login/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/047-aws-assist-accounts-piece-4-login`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

