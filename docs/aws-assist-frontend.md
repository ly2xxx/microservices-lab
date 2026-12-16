# AWS assist front-end: safe logins, named admins, a TypeScript page that says who you are

A quality run on `main` (991aaf3) scored the repository 47/100. The AWS assist UI is open over plain HTTP with the
LiteLLM master key as its admin password, admin sessions outlive a key rotation, seven bugs sit in the tutor and its
store, and the page is 970 lines of untyped script that can only say "admin", never who. This epic fixes the exposure
and the admin model first, then the bugs, then moves the page to TypeScript and gives it one bar that always shows who
is logged in, in a new look. Seven pieces, in order.

## Rules for every piece

- **Who may do what**: an *account* is a row in `learners` with a `role`, `learner` or `admin` (piece 2). A learner
  uses the tutor; an admin manages accounts and views a learner's history read-only, never the tutor. `ASSIST_UI_TOKEN`
  stays a machine credential only (Basic `admin:<token>` from aws-assist-tools and aws-assist-mcp); from piece 2 it
  never starts a page session. `/api/me` stays `{"name", "admin"}`: a named admin is `{"name": "victor", "admin":
  true}`, the machine credential `{"name": null, "admin": true}`. No `role` field on `/api/me`.
- **Exposure**: a public load balancer only with TLS (piece 1). No certificate, no public load balancer, in any profile.
- **The page** (pieces 4-7): TypeScript sources in `aws-assist-ui/web/src/*.ts` are global scripts (no `import`/
  `export`); `aws-assist-ui/web/build.mjs` inlines the compiled JS into the template `aws-assist-ui/web/index.html` and
  writes `aws-assist-ui/index.html`, which stays committed and served as today (one self-contained page, no
  `<script src>`, no `<link href>`, no CDN, no web font). Never edit `aws-assist-ui/index.html` by hand. Element ids
  stay unless a piece renames them.
- **Tests**: pytest under `tests/`, offline, no database or network; each piece adds
  `tests/test_aws_assist_frontend_<n>.py`. From piece 5, page tests in TypeScript under `aws-assist-ui/web/test/`.
  An existing test changes only where it pins behaviour the piece changes, and the piece names it. Before handing
  back, a piece runs `python -m pytest -q` (and from piece 4 `npm --prefix aws-assist-ui/web ci` and
  `npm --prefix aws-assist-ui/web test`) and logs the results: the pipeline's whole-suite command runs only npm tests.
- **Look and feel** ("survey sheet", piece 7; earlier pieces keep today's styles): the diagram sits on dot-grid paper
  (1px dots every 16px in `--rule`), the one bold element; everything else is quiet, split by 1px rules, not cards.
  Tokens, light / dark: `--paper` #f3f5f4 / #121a1e, `--panel` #ffffff / #18232a, `--ink` #18242b / #e4ece9,
  `--graphite` #5e6b72 / #93a3a8, `--rule` #d5dcd9 / #2a3940, `--signal` #1f6f8b / #5fb4cf, `--alert` #b4232c /
  #ff7a80. Type: `Seravek, "Gill Sans Nova", Ubuntu, Calibri, "DejaVu Sans", sans-serif`, 15px base, scale 12/13/15/
  19/24, sentence case (no uppercase labels), monospace only for a shown token. Spacing on 4px; radius 4px controls,
  10px the login card, drawers flush; one shadow, drawers and the login card only; focus 2px `--signal` outline offset
  2px; motion only the drawer's 160ms slide, none under `prefers-reduced-motion`. The per-kind diagram colours
  (`--internet` ... `--eks_cluster`) and the SVG geometry never change.
- **Never in scope**: the pod inspector's and LiteLLM console's exposure, multi-replica deploys, a bundler or
  framework, web fonts, new Python dependencies.

## Facts the plan must not guess

Read from the code on 2026-12-16.

- `aws-assist-ui/app.py`: `_check_credentials(settings, store, name, password) -> Auth(learner, admin, valid)` treats
  any name + `settings.token` as admin; `_login()` answers `{"name": <submitted>, "admin": true}` for it and calls
  `store.create_session(None, True)`; cookie `aws_assist_session=<t>; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`
  (same flags on the logout clear). `/api/me` without credentials: `{"name": null, "admin": false}`.
- `aws-assist-ui/store.py`: `Store.session(token)` returns `(None, True)` for any unexpired admin row;
  `create_learner(name) -> (Learner, token)`, `reset_token`, `disable_learner`, `list_learners`, `questions_today`,
  `record_quiz(learner_id, domain, service, quiz_correct, quiz_total)` (absolute values). `models.Learner`: `id, name,
  disabled, created_at`. `schema.sql`: `sessions.learner_id` nullable, `CHECK (admin OR learner_id IS NOT NULL)`.
- Tests pinning the admin's master-key session (piece 2 updates them): `tests/test_aws_assist_accounts_3.py::`
  `test_memory_store_create_session_for_admin_returns_admin`, `test_login_admin_returns_submitted_name_admin_true_and_cookie`,
  `test_api_me_admin_session_returns_null_name`.
- `aws-assist-ui/deploy/up.sh`: dev + token applies `deploy/public.yaml` (internet-facing NLB, port 80, plain HTTP) and
  prints `http://<host>/`; production or no token deletes Service `aws-assist-ui-public`. `aws-assist-ui.yaml`:
  `replicas: 1`, memory 48Mi request / 128Mi limit. `deploy.yaml` passes `AWS_ASSIST_UI_TOKEN` = `LITELLM_MASTER_KEY`.
- NLB TLS (aws-load-balancer-controller v3.7.1, chart 3.7.1 in `platform/aws-load-balancer-controller-up.sh`; its
  `docs/guide/service/annotations.md`): `service.beta.kubernetes.io/aws-load-balancer-ssl-cert: <ACM ARN>`,
  `aws-load-balancer-ssl-ports: "443"`, `aws-load-balancer-ssl-negotiation-policy: ELBSecurityPolicy-TLS13-1-2-2021-06`.
- The page today: one `<script>` in `aws-assist-ui/index.html`; tests run it with `node -e` through `_node` helpers
  that take `re.search(r"<script>(.*?)</script>", ...)` (`tests/test_aws_assist_ui_app.py`, `_companion_2`,
  `_accounts_4`, `_workspace_1/3/4`). `canExplain(me)` reads `me.role`, which the server never sends.
- TypeScript (prototype, installed `node_modules/typescript`): `typescript` 7.0.2 and `@types/node` 22.20.8 pinned
  exactly; `"type": "module"`; `tsc -p .` with `target ES2022`, `lib ["ES2022","DOM"]`, `rootDir src`, `outDir dist`
  compiles global scripts and re-prints them (4-space indent, `"use strict"` first). With `strict: false` today's script
  has 76 errors (36 TS2339 element types, 36 TS2554 optional arguments). The compiled page passes every test except 5
  that match source text: `test_aws_assist_accounts_2.py::test_view_as_page_wires_api_paths_and_change_listener`,
  `test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status`,
  `test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error`,
  `test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views`,
  `test_aws_assist_workspace_4.py::test_drawer_wiring_in_source`. Page tests (piece 5 prototype): a
  `tsconfig.test.json` (`module`/`moduleResolution` `nodenext`, `types ["node"]`) compiling `test/` to `dist/test/`, a
  loader running compiled `dist/<name>.js` files in one `node:vm` context (top-level functions become the context's
  properties; its arrays fail `assert.deepStrictEqual` against ours unless copied), run with
  `node --test dist/test/*.test.js` (node 22 rejects a directory argument).

## Done

- **Piece 1** (PR #474, feature 058): `up.sh` reads `AWS_ASSIST_UI_CERT_ARN` (validated before any kubectl call, exit 2,
  never echoed); dev + token + ARN applies `public.yaml` through `sed __CERT_ARN__ | kubectl apply -f -` (port `https`
  443 → 8080, the three TLS annotations) and prints `AWS assist UI: https://<host>/`; otherwise it deletes the Service,
  prints the port-forward line and, for dev + token, `::warning title=AWS assist UI is not public::`. The Deployment
  env `ASSIST_UI_SECURE_COOKIE` is `__SECURE_COOKIE__` (from `secure_cookie` in `up.sh`); `Settings.secure_cookie` adds
  `; Secure` to the login cookie and the logout clear. `deploy.yaml` passes the variable; `docs/settings.md` row;
  READMEs describe HTTPS. Tests: `tests/test_aws_assist_frontend_1.py` (its `test_cookie_` tests log in with the master
  key), `tests/test_aws_assist_frontend_1_docs.py`; `.gitleaksignore` lists that file's made-up invalid ARN.
  Whole suite: 1343.
- **Piece 2** (PR #481, feature 059): `learners.role` (`learner` default, or `admin`; schema `ALTER ... CHECK`) and
  `Learner.role`; `create_learner(name, role="learner")` in both stores (`_check_role`, `ValueError`). An account's name
  + token authenticates it with `admin = role == "admin"`; `POST /api/login` answers 401 to the machine credential, which
  stays Basic-only (`/api/me` `{"name": null, "admin": true}`). `session()` re-reads the account every call and ends the
  session when it is gone, disabled or its role differs from the session's flag; `schema.sql` deletes account-less
  sessions. `POST /api/admin/learners` takes optional `role` (400 `invalid role`), list rows carry `role`, and a named
  admin gets 409 `cannot change your own account` on their own disable/token. MCP `create_learner(name, role)`; the
  README's "The first admin" section; `up.sh` sets `ASSIST_UI_SECURE_COOKIE=1` only when it applies the public Service.
  Tests: `tests/test_aws_assist_frontend_2.py`. Whole suite: 1373.
- **Piece 3** (PR #488, feature 060): `_parse_tool_plan` returns an empty plan for empty or non-JSON content or `calls`
  not a list; `mcptools.call_tool` raises `ToolUnavailable` only around the transport (`_call_tool` now returns the MCP
  result as a dict; a tool error, no content or non-JSON text is `{"error": <200 chars>}`). A per-learner lock in
  `make_handler` (`_learner_lock`, `Handler._learner_lock`) holds from the daily-limit check to the stored message
  (`_ask` → `_ask_locked`). `Store.add_quiz_result` increments atomically (Postgres upsert); `app.py` no longer calls
  `record_quiz`. The tutor's `get_graph` (`Handler.get_graph`) never waits for a collect, keeps the last good graph
  after a failure for `GRAPH_RETRY_SECONDS` 30. `_fetch_network_interfaces` retries one id at a time on
  `InvalidNetworkInterfaceID.NotFound`. Memory 96Mi request / 256Mi limit. Tests: `tests/test_aws_assist_frontend_3.py`
  (also the Postgres role paths). Whole suite: 1409.
- **Piece 4** (PR #495, feature 061): `aws-assist-ui/web/` holds `package.json` (`typescript` 7.0.2, `@types/node`
  22.20.8; `build` = `tsc -p . && node build.mjs`, `test` = `tsc -p . && node build.mjs --check`), its lockfile,
  `tsconfig.json` (`strict` false), `.gitignore`, the template `index.html` with `/*@app*/`, `build.mjs` (`ORDER`
  errors, layout, tutor, accounts, drawers, main) and `src/<name>.ts` for each; `aws-assist-ui/index.html` is the build's
  output. `const $` and `api` live inside `main.ts`'s `if (typeof document !== "undefined")` block; `accounts.ts` has
  `declare function api(path: string, options?: any): Promise<any>;`. Five source-text tests read the sources through
  a `_web_source()` helper; `test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error` strips the
  `: any` annotations before running `api` in node. Tests: `tests/test_aws_assist_frontend_4.py` (its
  `test_committed_page_is_fresh` runs `npm --prefix aws-assist-ui/web test`; two tests diff against piece 4's approved
  tag). Whole suite: 1423.

## Piece 1: HTTPS or nothing

The page is public only over HTTPS; without a certificate it is reached with port-forward.

- `up.sh`: new env `AWS_ASSIST_UI_CERT_ARN`, validated `^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[A-Za-z0-9-]+$`
  (else exit 2, without echoing it). dev + token + ARN: `sed` `__CERT_ARN__` into `public.yaml` and
  `kubectl apply -f -`; port `https` 443 → 8080 with the three TLS annotations; print `AWS assist UI: https://<host>/`.
  Otherwise delete `aws-assist-ui-public` and print the port-forward line; dev + token without ARN also prints
  `::warning title=AWS assist UI is not public::` saying there is no public URL without HTTPS. The old plain-HTTP
  warning goes.
- The session cookie gets `; Secure` (set and clear) when `ASSIST_UI_SECURE_COOKIE=1`: `Settings.secure_cookie: bool =
  False`; the manifest env `ASSIST_UI_SECURE_COOKIE` is `__SECURE_COOKIE__`, which `up.sh` sets to `1` with an ARN, else `0`.
- `deploy.yaml`'s Deploy AWS assist UI step passes `AWS_ASSIST_UI_CERT_ARN: ${{ vars.AWS_ASSIST_UI_CERT_ARN }}`;
  `docs/settings.md` gets its row (`tests/test_settings_doc.py` requires one). README.md's AWS assist paragraph and
  `aws-assist-ui/README.md`'s "Plain HTTP" note describe HTTPS (ACM certificate, a DNS CNAME to the NLB) and the
  port-forward fallback.
- A prototype of exactly this breaks these tests, which the piece updates (no others): in
  `tests/test_aws_assist_ui_deploy.py`, `test_aws_assist_ui_public_service` (annotations were equal to the pod
  inspector's: now theirs plus the three TLS ones; `port: 443`), `test_aws_assist_ui_up_public_prints_url`,
  `test_aws_assist_ui_up_public_timeout` and `test_aws_assist_ui_up_public_poll_reads_sixty_times_without_a_last_sleep`
  (set an ARN; expect `apply -f -` and `https://`); `tests/test_aws_assist_ui_up_image.py::`
  `test_dev_profile_with_token_applies_public_and_prints_url` (the same); and
  `tests/test_aws_assist_accounts_4.py::test_readme_documents_login_logout_basic_auth_and_plain_http_caveat` (pins
  "as exposed as Basic credentials": check the HTTPS note instead).
- Tests (`tests/test_aws_assist_frontend_1.py`): fake kubectl runs of `up.sh` (ARN, no ARN, bad ARN, production),
  the rendered Service and manifest values, the cookie flags with and without the setting.

## Piece 2: Admins are accounts

Each admin logs in with their own name and token, and the page knows who they are.

- `schema.sql` (idempotent): `ALTER TABLE learners ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'learner'
  CHECK (role IN ('learner','admin'))`; `DELETE FROM sessions WHERE learner_id IS NULL` (old master-key sessions).
  `Learner.role: str = "learner"`; `create_learner(name, role="learner")` in `Store`, both stores (else `ValueError`);
  Postgres selects and returns `role` wherever it returns a learner.
- `_check_credentials`: an account's name + token, `admin` = `role == "admin"`, `Auth(account, admin, True)`; the
  machine token stays first and valid for Basic. `POST /api/login` refuses it (`auth.learner is None`: 401
  `{"error": "invalid credentials"}`) and always calls `create_session(account.id, admin)`. `session()` re-reads the
  account each time and ends the session when it is gone, disabled, or its role no longer matches; it returns
  `(account, admin)`.
- `POST /api/admin/learners` takes optional `"role"` (default `learner`; else 400 `{"error": "invalid role"}`);
  `GET /api/admin/learners` rows add `"role"`. Disable or new token on the caller's own account: 409
  `{"error": "cannot change your own account"}`. MCP `create_learner(name, role="learner")`. README: create the first
  admin with the machine credential (port-forward + curl, or the MCP tool).
- Review follow-up from piece 1: `up.sh` sets `secure_cookie=1` only when it applies the public Service (dev + token +
  ARN), not for any ARN.
- `canExplain` stays as it is (a test pins its `me.role` branch; piece 6 redoes identity).
- A prototype of exactly this breaks these tests, which the piece updates (no others): in
  `tests/test_aws_assist_accounts_3.py`, `test_memory_store_create_session_for_admin_returns_admin`,
  `test_login_admin_returns_submitted_name_admin_true_and_cookie`, `test_api_me_admin_session_returns_null_name`;
  `tests/test_aws_assist_frontend_1.py::test_cookie_login_secure_only_when_setting_is_1` (its `_login` helper, also used
  by the logout test, which still passes, logs in as an account created in the store); `tests/test_aws_assist_ui_learners.py::test_admin_can_create_list_disable_learner` and
  `test_admin_can_add_learner_and_token_is_returned` (rows have `role`); `tests/test_aws_assist_ui_store.py::`
  `test_models_expose_expected_fields`; and the stub stores in `tests/test_aws_assist_ui_errors.py` take `role`.
- Tests (`tests/test_aws_assist_frontend_2.py`): login and `/api/me` per role, sessions ending on disable/reset/
  demotion, 409 on self, the machine token refused at login, the schema lines, the `up.sh` cookie rule.

## Piece 3: The tutor and its store hold up

Seven failures found by the quality run stop happening. A prototype of exactly this breaks no existing test.

- `tutor._parse_tool_plan`: content that is not JSON, or `calls` that is not a list → empty `ToolPlan()` (today a
  `json.JSONDecodeError` or `TypeError` escapes).
- `mcptools.call_tool` raises `ToolUnavailable` only when the server can't be reached or times out. A result with
  `isError`, no content or non-JSON text returns `{"error": <first 200 characters>}` (`ERROR_CHARS = 200`, a helper
  `_result_dict(result)`), so `_execute_tool_plan` keeps the other calls' evidence. Update the module docstring.
- `app._ask`: one `threading.Lock` per learner id (a dict of locks inside `make_handler`, guarded by its own lock)
  held from the `questions_today` check to the stored message (one replica), so parallel asks can't pass the limit;
  the body after the lock moves into `_ask_locked(learner, conversation, question)`.
- `Store.add_quiz_result(learner_id, domain, service, correct: bool)`: Postgres `INSERT ... VALUES (..., <1 or 0>, 1,
  now()) ON CONFLICT (learner_id, domain, service) DO UPDATE SET quiz_correct = progress.quiz_correct +
  EXCLUDED.quiz_correct, quiz_total = progress.quiz_total + 1, last_seen = now()`; `MemoryStore` the same under a
  `threading.Lock`. `_quiz` calls it instead of reading progress and calling `record_quiz`. `record_quiz` stays (tests
  and the MCP tests seed progress with it).
- `get_graph` (the tutor's graph, not the `/api/graph` route, which is unchanged): a fresh cached graph is returned
  at once; after a failed collect it keeps returning the last good graph (`{"graphs": []}` if none) for
  `GRAPH_RETRY_SECONDS = 30.0` before trying again (`cache["failed_at"]`); it takes the existing collect `lock` with
  `acquire(blocking=False)`, so while any collect runs it answers with the last good graph instead of waiting.
- `graph._fetch_network_interfaces`: when the batch `DescribeNetworkInterfaces` fails with `AwsError` code
  `InvalidNetworkInterfaceID.NotFound`, ask one id at a time and skip the ids that fail with that code; any other error
  still goes to `_guarded`.
- `deploy/aws-assist-ui.yaml`: memory request 96Mi, limit 256Mi (cpu unchanged).
- Review follow-up from piece 2: tests that `PostgresStore.verify_token`, `disable_learner`, `reset_token` and
  `session` return the row's `role` (a fake `_tx` cursor returning dict rows, as `dict_row` does).
- Tests: one or more per failure in `tests/test_aws_assist_frontend_3.py`.

## Piece 4: The page builds from TypeScript

The same page, now compiled from type-checked TypeScript. A prototype of exactly this passes every test except the 5
source-text tests below.

- `aws-assist-ui/web/package.json`: `"name": "aws-assist-ui-web"`, `"private": true`, `"type": "module"`,
  devDependencies exactly `"typescript": "7.0.2"` and `"@types/node": "22.20.8"`, scripts `build` = `tsc -p . && node
  build.mjs`, `test` = `tsc -p . && node build.mjs --check`; `package-lock.json` from `npm install`.
- `aws-assist-ui/web/tsconfig.json`: `target` ES2022, `lib` `["ES2022", "DOM"]`, `rootDir` `src`, `outDir` `dist`,
  `strict` false, `skipLibCheck` true, `types` `[]`, `include` `["src"]`. `.gitignore`: `node_modules/` and `dist/`.
- `aws-assist-ui/web/index.html`: today's `aws-assist-ui/index.html` with everything between `<script>\n` and
  `</script>` replaced by `/*@app*/`.
- `aws-assist-ui/web/build.mjs`: `ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"]`; reads each
  `dist/<name>.js`, drops its leading `"use strict";` line, joins them with newlines, and puts `"use strict";\n` + that
  + `\n` in place of `/*@app*/` (a replacer function, so `$` in the code is literal). It writes `../index.html`; with
  `--check` it writes nothing and exits 1 (saying to run the build) when `../index.html` differs.
- `src/` holds today's script (without its `"use strict";` line), every top-level declaration moved whole with the
  comments above it, in today's order within each file:
  - `errors.ts`: `learnerListError`, `errorText`.
  - `layout.ts`: the constants `COLUMN_ORDER` to `SVG_NS`, `layout`, `neighbours`, `graphForRegion`, `subtitle`,
    `shorten`, `nodeAnchorText`, `regionOfNode`.
  - `tutor.ts`: `chatVisible`, `showChat`, `ANSWER_SECTIONS`, `progressRows`, `ANSWER_SECTION_KEYS`, `toolCitations`,
    `hasContent`, `answerSections`, `practiceVisibility`, `conversationMode`, `canExplain`, `checkResultText`,
    `explainQuestion`.
  - `accounts.ts`: `loginView`, `whoLabel`, `viewAsQuery` to `applyTokenReset`, `requestNewToken`.
  - `drawers.ts`: `setDrawerOpen`, `closeAdminDrawer`, `closeHistoryDrawer`, `openAdminDrawer`, `openHistoryDrawer`.
  - `main.ts`: the `if (typeof document !== "undefined") { ... }` block.
- The 76 errors go with type-only changes (nothing new is emitted): `const $ = (id: string): any => ...`;
  `api(path, options: any = {})`; `const error: any = new Error(...)` (both places); `const body: any = { mode: ... }`
  in `newConversation`; optional `text?`, `className?` on `element`, `attributes?` on `svgElement`, `className?` on
  `selectNode`'s `add`, `message?` on `renderErrors`, `nodeId?` on `newConversation`; `(event.target as
  HTMLSelectElement).value` (4 places); `(document.getElementById("login-name" / "login-password") as
  HTMLInputElement).value` (3 places); in `accounts.ts` above `requestNewToken`, `declare function api(path: string,
  options?: any): Promise<any>;` (the page always passes its `api`).
- `aws-assist-ui/index.html` is then `npm --prefix aws-assist-ui/web run build`'s output (committed). `tsc` re-prints
  the code, so these 5 tests, which match source text, read the sources instead (the six `src/*.ts` files joined in
  `ORDER`, through one helper per test file) with their assertions unchanged:
  `test_aws_assist_accounts_2.py::test_view_as_page_wires_api_paths_and_change_listener`,
  `test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status`,
  `test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error`,
  `test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views`,
  `test_aws_assist_workspace_4.py::test_drawer_wiring_in_source`. Every test that runs the page's script with node keeps
  reading `aws-assist-ui/index.html`. Dockerfile and `.dockerignore` unchanged (the image copies `index.html` only).
- Tests (`tests/test_aws_assist_frontend_4.py`): the package pins and scripts; the tsconfig; the template has
  `/*@app*/` and no other script; the built page has one inline `<script>`, no `<script src` or `<link`; `build.mjs`
  lists the six names in `ORDER`; and the committed page equals a fresh build: run `npm --prefix aws-assist-ui/web ci`
  when `node_modules` is missing, then `npm --prefix aws-assist-ui/web test`, and assert exit 0. Skip that one only when
  `npm` is not on `PATH` and `CI` is unset (the pipeline's runner has npm, and sets `CI`).

## Piece 5: Strict types and page tests

The page's data has types, `strict` is on, and the pure functions have tests in TypeScript. Type-only: the built page
differs from piece 4's by one moved comment. A prototype of exactly this passes the whole suite (1423) after the 6
test changes named below, and `npm --prefix aws-assist-ui/web test` (13 page tests).

- `aws-assist-ui/web/tsconfig.json`: `strict` true; nothing else changes (strict mode finds 160 errors in piece 4's
  sources).
- `src/types.ts` (new; types only, not in `build.mjs`'s `ORDER`, compiles to an empty `dist/types.js` the build never
  reads), the routes' JSON as `aws-assist-ui/app.py` sends it:
  - `Me { name: string | null; admin: boolean }`.
  - `GraphNode { id; kind; label: string; flags?: string[]; detail?: Record<string, any> }`, `Edge { from; to: string;
    label?: string }`, `GraphError { step; error: string }`, `Graph { region?: string; nodes?: GraphNode[]; edges?:
    Edge[]; errors?: GraphError[] }`, `GraphData { generated?: string; regions?: string[]; graphs: Graph[] |
    Record<string, Graph> }`.
  - `Citation { chunk_id; source: string; tool?: string | null }`, `ClusterEvidence { node_id; why: string }`,
    `CheckQuestion { question: string; options: string[]; answer_index: number; explanation: string }`, `Answer` (every
    `models.TutorAnswer` field optional, plus `[key: string]: unknown`), `Conversation { id; mode; title: string;
    node_id: string | null; created_at: string }`, `Message { id: number; conversation_id; question: string; answer:
    Answer; quiz_choice: string | null; created_at: string }` (`quiz_choice` is text in `models.Message`; the page
    compares it with `String(index)`), `QuizOutcome { correct: boolean; answer_index: number; explanation?: string }`,
    `DomainProgress { domain: string; weight; quiz_correct; quiz_total; topics_seen: number }`, `Progress { domains?:
    DomainProgress[] }`, `LearnerRow { name: string; disabled: boolean; role?: string }`, `ApiError extends Error {
    status?: number; request_id?: string }`.
  - `interface Document { getElementById(elementId: string): HTMLElement; }`, with a comment: every id the page asks
    for is in its own markup, so this overload (merged into the DOM's `Document`, chosen first) gives an element; code
    that may run without that markup (the drawers, `applyViewAs` on a stand-in document) still checks for null.
- The other errors go with type-only changes, so `tsc` emits what it emits today:
  - every function parameter typed, using `types.ts`; `layout.ts` gains the interfaces `PlacedNode`, `PlacedEdge`,
    `ColumnTitle`, `Layout` (what `layout()` returns) and `COLUMN_TITLES: Record<string, string>`.
  - in `main.ts`: `async function api<T = any>(path: string, options: any = {}): Promise<T>`; the `let` state typed
    (`current: Graph | null`, `data: GraphData | null`, `selectedRegion: string | null`, `currentMe: Me | null`, ...);
    `catch (error: any)`; `!` where the code has already set the value (`current!`, `data!`, `currentMe!`,
    `citation.tool!`, `document.querySelector("#learner-token")!`); `data = await response.json() as GraphData;`.
  - casts written as `as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLElement | null`,
    `as NodeListOf<HTMLElement>`, never the generic `querySelector<...>()` forms, because tests match the call text
    (`querySelectorAll("[data-check-answer]")`, `label[for="mode"]` in `accounts.ts`).
  - `accounts.ts` keeps `declare function api(path: string, options?: any): Promise<any>;` exactly (piece 4's test
    pins it); `regionOfNode` iterates `(data && data.graphs as Graph[]) || []`.
  - the comment `// An error as the page shows it: the message, then the request id ...` moves from above `chatVisible`
    in `tutor.ts` to above `errorText` in `errors.ts` (piece 4 left it above the wrong function).
- Page tests in `aws-assist-ui/web/test/`:
  - `tsconfig.test.json`: `target` ES2022, `module` and `moduleResolution` `nodenext`, `lib` `["ES2022"]`, `rootDir`
    `test`, `outDir` `dist/test`, `strict` true, `skipLibCheck` true, `types` `["node"]`, `include` `["test"]`.
  - `test/load.ts` exports `load(...names: string[]): any`, which runs each `dist/<name>.js` (read with
    `new URL(`../${name}.js`, import.meta.url)`) in one `vm.createContext({})` in the order given and returns the
    context, and `plain<T>(value: T): T` (a JSON copy, so `assert.deepStrictEqual` can compare the context's arrays).
  - `node:test` + `node:assert/strict` files, each `load`ing only its own script: `errors.test.ts` (`errorText` with
    and without a request id, a thrown string, null; `learnerListError`), `layout.test.ts` (columns in `COLUMN_ORDER`
    sorted by label, curves only between placed nodes, an empty graph is 0 by 0, `neighbours` both ways once each),
    `tutor.test.ts` (`chatVisible` for a learner, an admin with and without a view-as name, nobody), `accounts.test.ts`
    (`whoLabel` for a learner, an admin, logged out, an empty name; `tokenMessage`).
  - `package.json` `test` = `tsc -p . && tsc -p tsconfig.test.json && node --test dist/test/*.test.js && node build.mjs
    --check` (`build` unchanged).
- `.github/workflows/deploy.yaml`: after "Test s3-storage", "Install test dependencies (aws-assist-ui web)" (`npm ci`)
  and "Test aws-assist-ui web" (`npm test`), both `working-directory: aws-assist-ui/web`.
- Existing tests this changes (named; nothing else):
  - `test_aws_assist_frontend_4.py::test_package_json_pins_and_scripts` (the new `test` script) and
    `::test_tsconfig_options` (`strict` is True); `::test_only_named_existing_tests_changed` and its `NAMED` set are
    removed: they pinned piece 4's own test changes against piece 4's approved tag, and every later piece adds a test
    file (the pipeline's scope check guards each piece).
  - `test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status` and
    `test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views` find
    `"async function anchorNode(node: GraphNode)"`.
  - `test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error` reads `api` from the built page
    (`INDEX`, which node can run): from `"    async function api(path, options = {}) {"` to the next `"\n    }\n"`,
    with no annotation stripping.
- Tests (`tests/test_aws_assist_frontend_5.py`): the tsconfig's `strict`; `tsconfig.test.json`'s options; `types.ts`
  declares the interfaces above, has no `import`/`export`, and is not in `ORDER`; the four test files exist and `load.ts`
  uses `node:vm`; the `test` script; the comment sits above `errorText` and not in `tutor.ts`; `accounts.ts` has no
  `querySelector<`; the two `deploy.yaml` steps. (`test_committed_page_is_fresh` already runs the new `npm test`.)

## Piece 6: Who is logged in

One bar always says who you are, and login and logout behave predictably.

- Merge `#session-bar` into the one header. `#whoami` becomes `#identity`, a chip: learner `alice` + `Learner`;
  admin `victor` + `Admin`; while viewing as, `Viewing as bob (read-only)` with a `#view-as-stop` button. Pure
  `identityChip(me, viewAs) -> {name, role, readOnly}`.
- Login: a centred `#login` card, heading `Log in to AWS Assist`, fields Name and Token; any 401 after login returns
  to it with `Your session ended. Log in again.`; logout clears every view.
- Admin drawer: `Add` takes a role (`#learner-role`); each row shows the role; own row has no Disable/New token.
- Tests: `identityChip`, the markup, the 401 flow.

## Piece 7: Survey-sheet look

The whole page in the look and feel above, light and dark.

- Replace the `<style>` tokens and rules with the rule's tokens; dot-grid `#diagram-wrap`; rules between panels;
  login card, drawers, chat answers (left `--signal` bar), `.answer h3` in sentence case.
- Tests: tokens present in both schemes, no uppercase transform, reduced-motion rule, per-kind colours unchanged.
