# Build log: 059-aws-assist-frontend-piece-2-admins

## Phase 1: Role storage and role-aware learner creation

**Status:** done. **Files:** `aws-assist-ui/schema.sql`, `aws-assist-ui/models.py`, `aws-assist-ui/store.py`,
`tests/test_aws_assist_frontend_2.py` (new), `tests/test_aws_assist_ui_store.py`.

Accounts now carry a `role` (`learner` by default, or `admin`): the schema adds the column with its check and drops
sessions that have no account, `Learner.role` defaults to `learner`, and both stores' `create_learner(name, role)`
validate the role through `_check_role` and store it, with every Postgres learner query selecting `role`.

- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --feature 059-aws-assist-frontend-piece-2-admins --phase 1`:
  PASSED (28 passed; scope inside targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1350 passed, 11 skipped.

**Deviations:**
- The plan says Postgres builds `Learner` "with `role=row[4]`" and the test's fake cursor returns tuples. The store's
  real cursor uses psycopg's `dict_row` factory (`_tx`), so rows are dicts and the existing `Learner(**row)` already
  takes `role` once it is selected; indexing `row[4]` would break against a real database. The test's fake cursor
  returns the same row as a dict (and also checks every query it saw names `role`).
- The `DELETE FROM sessions WHERE learner_id IS NULL` line has a one-line comment above it saying why.
