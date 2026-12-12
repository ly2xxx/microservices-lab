# AWS assist tutor: errors and redeploys

After the first real Deploy, adding a learner in the admin panel showed only `Failed to fetch`: the request got no
HTTP response. In `aws-assist-ui/app.py` an exception the route doesn't catch (here, from the history store,
`aws-assist-ui/store.py`) escapes `_handle`, `socketserver` prints a traceback and closes the socket, and the
browser can only say `Failed to fetch`. The real cause is in the pod log, not on the page. Separately, a redeploy
of the same commit leaves the pod with a stale database password. This feature fixes both, in at most three
phases.

## Fix

**1. Every request gets a JSON answer** (`aws-assist-ui/app.py`, `aws-assist-ui/store.py`).
- `Handler.__getattr__` returns `lambda: self._dispatch(name[3:])`; a new `_dispatch(method)` calls
  `self._handle(method)` inside `try`:
  - `except psycopg.Error as exc` → `traceback.print_exc()` (to stderr, the pod log), then
    `self._send(503, {"error": f"history store error: {type(exc).__name__}"})`.
  - `except Exception as exc` → `traceback.print_exc()`, then
    `self._send(500, {"error": f"internal error: {type(exc).__name__}"})`.
  - If the response was already started (`self._started`, set to `True` by `_send` before `send_response`),
    it only logs and re-raises nothing.
  - The response never contains the exception's message (it can name internal hosts); only the class name.
- `app.py` imports `psycopg` and `traceback` at the top; no other route changes.
- `PostgresStore`: both `psycopg.connect(...)` calls pass `connect_timeout=CONNECT_TIMEOUT` (a module constant,
  `10` seconds), so an unreachable database fails in 10 s instead of hanging the request.
- The page already shows `body.error` for a non-OK JSON response (`api()` in `aws-assist-ui/index.html`); no page
  change.

**2. A redeploy restarts the pod when its Secret changes** (`aws-assist-ui/deploy/up.sh`,
`aws-assist-ui/deploy/aws-assist-ui.yaml`).
- `db.sh create` sets a new password every deploy. Env from a Secret is read only at pod start, and re-running
  Deploy on the same commit applies an identical Deployment, so the pod keeps the old password.
- The Deployment's pod template gets `metadata.annotations` with
  `aws-assist-ui/secret-sha256: "__SECRET_SHA256__"` (directly under `template:` → `metadata:`, beside `labels:`).
- `up.sh` computes `secret_sha256="$(printf '%s\n%s' "$token_b64" "$database_url_b64" | sha256sum | cut -c1-64)"`
  after the two base64 values and adds `-e "s|__SECRET_SHA256__|${secret_sha256}|g"` to the existing `sed`. The
  hash is printed nowhere else.

**3. Docs.** `aws-assist-ui/README.md` gets a `## Troubleshooting` section: a 503 `history store error: <Class>`
or 500 `internal error: <Class>` means the full traceback is in `kubectl logs -n aws-assist deploy/aws-assist-ui`;
a redeploy restarts the pod when the Secret changes.

## Facts the plan must not guess

- `_send(status, payload, content_type=..., extra_headers=None)` in `app.py` writes the whole response; status 503
  `{"error": "history store unavailable"}` (no `DATABASE_URL`) already exists and is unchanged.
- Route tests start the real handler: `tests/test_aws_assist_ui_learners.py` fixture `server(settings, store=None,
  collect=None, page=...)` returning the base URL; `app.Settings(port=0, token="admin-secret", regions=["eu-west-1"])`
  is a valid admin setup (any user + `admin-secret`). A store whose `create_learner` raises
  `psycopg.OperationalError("boom")` (a `MemoryStore` subclass) proves the 503; one raising `RuntimeError("secret
  detail")` proves the 500 and that `secret detail` is not in the body.
- Deploy tests: `tests/test_aws_assist_ui_deploy.py` runs `up.sh` with a fake kubectl (`_up(tmp_path, env)` →
  `(proc, record)`, `_stdin_docs(record)` = the applied documents). Its existing tests pin `image: __IMAGE__` and
  the replaced image and regions; keep them passing. New tests: the applied Deployment has an
  `aws-assist-ui/secret-sha256` annotation of 64 hex characters and no `__SECRET_SHA256__`; two runs with different
  `AWS_ASSIST_UI_TOKEN` give different hashes, two identical runs the same hash; the raw token never appears in
  the annotation.
- New tests go in a new file `tests/test_aws_assist_ui_errors.py` (it may import helpers from
  `tests/test_aws_assist_ui_deploy.py` and `tests/test_aws_assist_ui_learners.py` or copy them); existing test
  files change only where a pinned expectation must.
- No new dependency, setting, secret or variable. Tests never read git history.
