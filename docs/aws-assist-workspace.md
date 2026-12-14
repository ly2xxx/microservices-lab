# AWS assist workspace: logs you can follow, and the chat beside the diagram

Two gaps showed after the tutor's first real use. The services log bare lines (`GET /healthz 200`), so a failure the
page reports can't be found in the pod log, and there is nothing to ship to an OpenTelemetry collector later. And the
tutor lives on its own tab, so a learner flips between the diagram and the chat for every question. This epic gives
aws-assist-ui, aws-assist-tools and the pod inspector one JSON log line per event with a request id the page shows,
then puts the chat under the diagram in one workspace. Four pieces, in order.

## Rules for every piece

- Logs go to stdout, one JSON object per line, through Python's `logging` and one shared stdlib-only module,
  `pod-inspector/jsonlog.py` (the shared-code home: the AWS assist UI image already copies `pod-inspector/aws.py`).
  No log files (read-only root filesystems; every collector reads stdout), no new dependency, setting or secret.
- Never log a query string, a header value, a token, a password, a cookie or a request body. Paths only.
- Field names follow OpenTelemetry's where one exists, so a collector maps them without renaming: `ts` (UTC,
  RFC 3339 with milliseconds), `level` (`INFO`, `WARNING`, `ERROR`), `service`, `logger`, `msg`, and for requests
  `request_id`, `method`, `path`, `status`, `duration_ms`; for errors `error` (the exception class) and `traceback`.
- Page logic stays in pure functions at the top of `aws-assist-ui/index.html`'s script, tested with node like
  `tests/test_aws_assist_ui_app.py::_node`; DOM wiring is checked in the page source and, by the builder, in Chromium.
- Each piece adds `tests/test_aws_assist_workspace_<n>.py`. An existing test changes only where it pins behaviour
  the piece changes, and the piece names it. The pipeline's whole-suite command runs only the npm tests, so a piece
  also runs `python -m pytest -q` before handing back and logs the result.

## Facts the plan must not guess

- `aws-assist-ui/app.py`: `make_handler(...)` returns `Handler`; `Handler._dispatch(method)` wraps `_handle` and
  answers 503 `{"error": "history store error: <Class>"}` / 500 `{"error": "internal error: <Class>"}` after
  `traceback.print_exc()`; `_send(status, payload, content_type=..., extra_headers=None)` writes every response and
  calls `_access_log(path, status)`, which appends `"<METHOD> <path> <status>"` to `self.server.access_log` when that
  is a list (the tests' servers set `httpd.access_log = []`) and otherwise writes it to stderr; `log_message` is a no-op;
  `main()` prints `aws-assist-ui listening on port <n>`. Tests that read `access_log` lines:
  `tests/test_aws_assist_ui_app.py::test_access_log_omits_query_and_shows_method_path_status` and
  `::test_token_never_appears_in_bodies_or_logs` (keep the list behaviour for them).
- `GET /api/graph` with no collector answers 503 `{"error": "collection unavailable"}`; the history routes without a
  store answer 503 `{"error": "history store unavailable"}`.
- `aws-assist-ui/mcptools.py`: `call_tool(url, name, args)` opens `streamablehttp_client(url)` per call.
- `pod-inspector/app.py`: `Handler.log_message` writes `"<METHOD> <path> <status>"` to stderr; `main()` prints a
  startup line. `pod-inspector/deploy/up.sh` ships every `pod-inspector/*.py` in a ConfigMap.
- `aws-assist-tools/server.py`: `server = FastMCP(...)` run with `server.run(transport="streamable-http")`; tools
  call `_request(...)`. `aws-assist-tools/Dockerfile` copies only `server.py`; `.dockerignore` lists the allowed paths.
- `aws-assist-ui/index.html` today: tabs `#tab-diagram` / `#tab-tutor` switch `#diagram-view` / `#tutor-view`
  (`showView(name)`); `#tutor-view` holds `#tutor-side` (`#learners` with `#view-as`, `#progress`, `#conversations`
  with `#practice`, `#mode`, `#new-conversation`, `#conversation-list`) and `#tutor-main` (`#messages`, `#ask`,
  `#question`, `#send`, `#ask-status`). The detail panel's "Ask about this" calls `anchorNode(node)`, which calls
  `newConversation("learn", node.label, node.id)` and then `showView("tutor")`. `api(path, options)` throws an
  `Error` with `.status` and the server's `error` text.
- Tests pinning the tab layout: `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls`
  (`id="tab-tutor"`, `id="tutor-view"`). `tests/test_aws_assist_accounts_2.py` and `_4.py` use the ids `progress`,
  `conversations`, `tutor-main`, `ask`, `new-conversation`, `view-as-banner`, `learners`: keep those ids.

## Done

- **Piece 1** (PR #441): `pod-inspector/jsonlog.py` (`setup(service)`, `JsonFormatter`, `new_request_id()`,
  `REQUEST_ID_RE`; fields `_EXTRA_FIELDS`), copied into the UI image. `app.py`: `LOGGER = logging.getLogger(
  "aws-assist-ui")`; `_dispatch` sets `self.request_id` (valid incoming `X-Request-Id` or new), `_t0`, `_method`;
  one `except Exception` picks 503 (psycopg) or 500 and puts `error`/`traceback` on the access line; `_send` sends
  `X-Request-Id`; `_access_log` logs one `"request"` line (INFO/WARNING/ERROR) and still fills test `access_log`
  lists; `main()` calls `jsonlog.setup`. Page: `errorText(error)`; `api()` and the graph `load()` copy the header onto
  errors as `request_id`. README `## Logs`. `tests/test_aws_assist_ui_errors.py` reads errors through `caplog`.
  Whole Python suite: 1294.

- **Piece 2** (PR #450): `jsonlog._EXTRA_FIELDS` adds `tool`, `outcome`. `aws-assist-tools/server.py`: `server` is a
  `_LoggingFastMCP` (one `"tool"` line per call with the caller's `x-request-id`); `__main__` runs
  `uvicorn.run(..., log_config=None, access_log=False)` after `jsonlog.setup`; its image copies `jsonlog.py`.
  `mcptools.call_tool(..., request_id=None)` sends `X-Request-Id`; the tutor's toolbox passes `self.request_id`.
  `pod-inspector/app.py`: `handle_one_request`/`send_response`/`log_message` give one JSON `"request"` line
  (levels by status) and an `X-Request-Id` header; `main()` calls `jsonlog.setup("pod-inspector")`. Whole suite: 1308.

- **Piece 3** (PR #454): no tabs or `showView`; `#diagram-view` is one grid (`<main>` has `display: contents`):
  `#diagram-wrap` row 2, `#detail` rows 2-3 beside, `<section id="chat" hidden>` (holding `#tutor-main`) after
  `</main>` in row 3. `<aside id="history-drawer" hidden>` (`#history-close`, holds `#learners`, `#progress`,
  `#conversations`), opened by `#history-toggle` (`aria-expanded`), Escape closes. Pure `chatVisible(me, viewAs)`
  and `showChat(doc)`; `anchorNode` calls `showChat(document)`; `applyViewAs` sets `#chat` with
  `chatVisible({ admin: true }, name)`. Tests: `tests/test_aws_assist_workspace_3.py`. Whole suite: 1314.
- **Piece 4** (PR #460): `#learners` moved into `<aside id="admin-drawer" hidden>` (first control `#admin-close`),
  opened by `#admin-toggle` ("Learners", shown only when `/api/me` says admin). Top-level `setDrawerOpen`,
  `openAdminDrawer`/`closeAdminDrawer`, `openHistoryDrawer`/`closeHistoryDrawer`; one drawer at a time; choosing a
  learner in View as closes the admin drawer; adding a learner keeps it open. A failed learner list shows one
  `li.error` with `errorText(error)` and `#learners-retry`. Tests: `tests/test_aws_assist_workspace_4.py`. Whole suite: 1323.

## Piece 1: JSON logs and request ids in the AWS assist UI

A failure on the page names a request id, and `kubectl logs` shows that request as one JSON line, with its traceback.

- `pod-inspector/jsonlog.py`: `setup(service: str) -> None` sends the root logger at INFO to stdout through
  `JsonFormatter` (the fields above, plus any of `request_id`, `method`, `path`, `status`, `duration_ms`, `error`,
  `traceback` passed as `extra`); `new_request_id() -> str` (uuid4 hex); `REQUEST_ID_RE` =
  `^[A-Za-z0-9-]{8,64}$`. `aws-assist-ui/Dockerfile` copies it to `/app/jsonlog.py`; `.dockerignore` gets exactly
  one more line, `!pod-inspector/jsonlog.py` (not the whole folder), and the piece updates the test that pins that list,
  `tests/test_aws_assist_ui_image.py::test_dockerignore_allows_only_image_context`.
- `app.py`: each request takes a valid incoming `X-Request-Id` or a new one, returns it in an `X-Request-Id` header on
  every response, and logs one access line (`msg` `"request"`, method, path, status, duration_ms) at INFO, or
  WARNING for 4xx, ERROR for 5xx. `_dispatch`'s errors log at ERROR with `error` and `traceback` (no more
  `print_exc`). JSON bodies do not change: the id travels only in the `X-Request-Id` header (34 existing assertions
  in 12 test files compare error bodies exactly). `main()` calls `jsonlog.setup("aws-assist-ui")` and logs the startup
  line. `access_log` lists in tests keep getting `"<METHOD> <path> <status>"`. `Handler._started` already exists (a
  bool: the response has started); the request's start time needs another name, e.g. `_t0`.
- The piece updates (does not freeze) four tests in `tests/test_aws_assist_ui_errors.py` that pin today's error
  output: `test_history_store_psycopg_error_returns_503_class_only` and
  `test_unexpected_exception_returns_500_class_only` read the traceback from stderr (`print_exc`): they read the
  ERROR line through `caplog` instead, same assertions on class, message and no leak in the body;
  `test_dispatch_after_response_started_logs_only` and `test_dispatch_resets_started_for_each_request` call
  `Handler._dispatch` on a stand-in without `headers`: give it `headers = {}`. A prototype of this piece breaks
  exactly these four and nothing else.
- Page: pure `errorText(error)` returns the message plus ` (request <id>)` when the error carries one; `api()` copies
  the response's `X-Request-Id` header onto the thrown error as `request_id`; the places that show an error use
  `errorText`.
- README `## Logs`: the line format and `kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>`.

## Piece 2: The same for the tools server and the pod inspector

The tools server and the pod inspector log the same JSON lines, and one request id follows a tutor question from the
UI into the tools server.

- `pod-inspector/jsonlog.py`: `_EXTRA_FIELDS` also carries `tool` and `outcome`.
- `aws-assist-tools/server.py`: `server` becomes an instance of a `FastMCP` subclass whose `async call_tool(self,
  name, arguments)` wraps `super().call_tool` and logs one INFO line `msg` `"tool"` with `tool`, `duration_ms`,
  `outcome` (`ok`/`error`, re-raising) and `request_id` from `self.get_context().request_context.request.headers
  .get("x-request-id")` (None outside a request). `__main__` calls `jsonlog.setup("aws-assist-tools")` and runs
  `uvicorn.run(server.streamable_http_app(), host="0.0.0.0", port=8080, log_config=None, access_log=False)`
  instead of `server.run(...)`: uvicorn's default config writes plain lines, and its access line carries the client
  address and the query string. A prototype of exactly this logs only JSON lines and carries the client's id onto
  the tool line. Import `jsonlog` as `aws-assist-ui/app.py` does (fallback to `../pod-inspector`). The Dockerfile
  copies `pod-inspector/jsonlog.py` to `/app/jsonlog.py` (`.dockerignore` already allows it); the companion test
  `tests/test_aws_assist_companion_4_deploy.py::test_dockerfile_contract` still passes (it checks presence).
- `aws-assist-ui/mcptools.call_tool(url, name, args, request_id=None)` passes `headers={"X-Request-Id": request_id}`
  to `streamablehttp_client` when given; `tutor.ask`'s toolbox gets the current request's id from `app.py`
  (`self.request_id`).
- `pod-inspector/app.py`: `log_message` becomes the JSON `"request"` line (method, path without query, status,
  `duration_ms`, `request_id` from a valid incoming `X-Request-Id` or new, sent back in `X-Request-Id`);
  `main()` calls `jsonlog.setup("pod-inspector")` and logs its startup line. Update (don't freeze)
  `tests/test_pod_inspector_app.py::test_access_log_omits_query_and_shows_method_path_status`, which reads the plain
  stderr line: read the JSON `"request"` record through `caplog` (same assertions: path, status, no query). A prototype of
  the whole piece breaks only that test.
- Tests in `tests/test_aws_assist_workspace_2.py`: the tool line (a fake call through the subclass), the uvicorn
  arguments in `__main__` (source check), the header from `mcptools`, the pod inspector's JSON line and header.

## Piece 3: The chat under the diagram

The workspace is one view: the diagram with its detail panel, and the chat docked below; no Tutor tab.

- Remove `#tab-diagram`, `#tab-tutor` (and their `.tabs` wrapper), `#tutor-view` and `showView`. Move
  `#tutor-main` (ids inside unchanged) into `#diagram-view`, after its `<main>`, inside `<section id="chat" hidden>`.
  `#tutor-side` becomes `<aside id="history-drawer" hidden>` (same children: `#learners`, `#progress`,
  `#conversations`), a right-hand overlay (`position: fixed`, `width: min(340px, 100vw)`) with its own
  `#history-close` button; a `#history-toggle` button in the header (hidden until `/api/me` names a learner or the
  admin) opens and closes it, with `aria-expanded`. Escape closes it too.
- Pure `chatVisible(me, viewAs)`: a learner (non-empty `name`, `admin` false) true; the admin only while `viewAs` is
  a learner name; nobody false. `loadMe()` sets `#chat`'s `hidden` from it; `applyViewAs(doc, name)` also sets
  `#chat` when the element exists (the accounts tests' stand-in document has no `chat`).
- `anchorNode(node)` (the detail panel's "Explain this") starts the `learn` conversation, shows `#chat`, scrolls it
  into view and focuses `#question`; the diagram and the selected box stay on screen. `newConversation` no longer
  switches views.
- Layout found by a prototype: `main`'s grid row must not stretch the diagram to the detail panel's height (`align-
  items: start` already; the chat must follow the diagram, not the taller column), and `#tutor-main` inside `#chat`
  drops its own panel border (no double frame).
- Update (don't freeze) `tests/test_aws_assist_ui_app.py::test_index_html_has_tutor_tab_and_learner_controls`, which
  pins `id="tab-diagram"`, `id="tab-tutor"` and `id="tutor-view"`: it checks `id="chat"`, `id="history-drawer"`,
  `id="history-toggle"` instead (the other ids it lists stay). A prototype of this piece breaks only that test.
- Tests (`tests/test_aws_assist_workspace_3.py`): `chatVisible`; the markup (no tab ids, `#tutor-main` inside
  `#chat` inside `#diagram-view`, the drawer's children and buttons); `anchorNode` no longer calls `showView`.

## Piece 4: The admin's drawer

The admin's learner tools get their own drawer, and a failing learner list says so instead of staying empty.

- Move `#learners` (with `#add-learner-form`, `#learner-token`, `#learner-list`, `#view-as`, `#view-as-banner`;
  ids unchanged) out of `#history-drawer` into a new `<aside id="admin-drawer" hidden>` right before it, with an
  `#admin-close` button first, styled like the history drawer (the same fixed right-hand overlay rule). A header
  button `<button id="admin-toggle" type="button" aria-expanded="false" aria-controls="admin-drawer" hidden>
  Learners</button>` after `#history-toggle`, shown only for the admin (`loadMe()`); it opens and closes the drawer
  with `aria-expanded`; `#admin-close` and Escape close it. Opening one drawer closes the other.
- Viewing as a learner (`#view-as`) still shows that learner's chat under the diagram, read-only (piece 3's
  `applyViewAs`), and closes the admin drawer so the chat is in sight.
- `loadLearners()` catches a failure: `#learner-list` shows one `<li class="error">` with `errorText(error)` and a
  `Retry` button (`#learners-retry`) that calls `loadLearners()` again. Pure `learnerListError(error)` returns
  that text (`"Could not load learners: " + errorText(error)`).
- Update (don't freeze) `tests/test_aws_assist_workspace_3.py::test_workspace_markup_has_no_tabs_and_places_chat`,
  which expects `id="learners"` inside `#history-drawer`: `#learners` is in `#admin-drawer` now. A prototype of the
  move breaks only that test.
- Tests (`tests/test_aws_assist_workspace_4.py`): the drawer markup and order, the header button, `#learners` and its
  ids inside `#admin-drawer`, the toggle/close/Escape wiring, `learnerListError`.
