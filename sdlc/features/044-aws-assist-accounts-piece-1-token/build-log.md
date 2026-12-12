# Build log: 044-aws-assist-accounts-piece-1-token

## Phase 1: Store token reset

- Status: built. Files: `aws-assist-ui/store.py`, `tests/test_aws_assist_accounts_1.py`.
- `Store.reset_token(name)`: `MemoryStore` replaces the hash and re-enables the learner; `PostgresStore` runs the approved `UPDATE ... RETURNING` in an admin transaction. Unknown (or empty) names give `None`.
- Verify: `python -m pytest tests/test_aws_assist_accounts_1.py -v -k "memory_store_reset_token or postgres_store_reset_token"`: 5 passed.
- Deviations: none.

## Phase 2: Admin token-reset route

- Status: built. Files: `aws-assist-ui/app.py`, `aws-assist-ui/README.md`, `tests/test_aws_assist_accounts_1.py`.
- `POST /api/admin/learners/<name>/token` (`_TOKEN_RE`) is routed with the other admin POSTs into `_learner_post`, so it shares their checks; 200 `{"name", "token", "disabled": false}` or 404. The README's routes table has the row.
- Verify: `python -m pytest tests/test_aws_assist_accounts_1.py -v -k "reset_token_route"`: 6 passed (11 in the file). Whole suite: 1108 passed.
- Deviation: the checks run in `_learner_post`'s existing order (no store → 503 first, then the admin check) rather than admin first; every tested answer is the same.
