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
