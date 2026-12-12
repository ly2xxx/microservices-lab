# Build log: 043-aws-assist-tutor-fix-json-errors

## Phase 1: JSON error dispatch

- Status: built. Files: `aws-assist-ui/app.py`, `tests/test_aws_assist_ui_errors.py`.
- `Handler.__getattr__` now goes through `_dispatch`, which turns a `psycopg.Error` into 503 `history store error: <Class>` and any other exception into 500 `internal error: <Class>`, logging the traceback; `_send` sets `_started` before `send_response`, so a started response is only logged.
- Verify: `python -m pytest tests/test_aws_assist_ui_errors.py -v`: 5 passed. Local phase check (`sdlc_stage.py verify --phase 1`): passed. Whole suite: see below.
- Deviation (the plan contradicted the code): the learners tests' helpers have other shapes than the plan assumed. `_call` returns `(status, text)` and `_json(result)` returns `(status, body)`; `_create` asserts a 201 and returns the token, so it cannot exercise a 503/500. The tests use a local `_post_learner(base, name)` = `_json(_call(url, "POST", ADMIN, {"name": name}))` and import `ADMIN` instead of `_create`. Same assertions.
- Whole suite: 1088 passed in 58.42s

## Phase 2: Postgres connect timeout

- Status: built. Files: `aws-assist-ui/store.py`, `tests/test_aws_assist_ui_errors.py`.
- `CONNECT_TIMEOUT = 10` and both `psycopg.connect` calls in `PostgresStore` (`_apply_schema`, `_tx`) pass `connect_timeout=CONNECT_TIMEOUT`.
- Verify: `python -m pytest tests/test_aws_assist_ui_errors.py -v`: 7 passed.
- Deviations: none.

## Phase 3: Secret SHA annotation and restart trigger

- Status: built. Files: `aws-assist-ui/deploy/aws-assist-ui.yaml`, `aws-assist-ui/deploy/up.sh`, `tests/test_aws_assist_ui_errors.py`.
- The pod template carries `aws-assist-ui/secret-sha256: "__SECRET_SHA256__"`; `up.sh` hashes the two base64 Secret values and replaces it in the existing `sed`, printing it nowhere, so a new database password (or token) changes the template and Kubernetes rolls the pod.
- Verify: `python -m pytest tests/test_aws_assist_ui_errors.py -v`: 11 passed. Whole suite: 1094 passed.
- Deviations: the `sed` line is wrapped onto two lines (the `|` stays on the first); the fake `kubectl` in `_run_up_with_stub_db` also accepts `create`, and the run drops `S3_*` from the environment so `restore.sh` is not called.

## Phase 4: Troubleshooting documentation

- Status: built. Files: `aws-assist-ui/README.md`, `tests/test_aws_assist_ui_errors.py`.
- A `## Troubleshooting` section (before `## Next`): the 503/500 class-name errors, `kubectl logs -n aws-assist deploy/aws-assist-ui`, the 10 s connect timeout, and that a redeploy restarts the pod when the Secret changes.
- Verify: `python -m pytest tests/test_aws_assist_ui_errors.py -v`: 12 passed. Local `sdlc_stage.py verify --phase 4 --full`: PASSED (whole suite and phases 1-4).
- Deviations: none.

## Review follow-up (phase 1 targets)

- `_dispatch` resets `_started` at the start of every request (harmless under HTTP/1.0, one request per handler, but safe if a connection ever carries several).
- New tests: `test_send_marks_the_response_started_before_sending` (a fake whose `send_response` records `_started` sees `True`), `test_dispatch_resets_started_for_each_request`. `test_dispatch_after_response_started_logs_only` now starts the response inside `_handle`, since `_dispatch` resets the flag; same assertions. The README test compares with whitespace collapsed, so a reflow can't break it.
- Not changed: the empty-database-URL hash case is already exercised (the deploy tests' fake has no `litellm-db` unless `LITELLM_DB_EXISTS=1`, so `database_url` is empty in `test_up_stamps_secret_sha256_with_empty_inputs`).
- `python -m pytest tests/test_aws_assist_ui_errors.py -q`: 14 passed. Whole suite: 1097 passed.
