# Build log: 044-aws-assist-accounts-piece-1-token

## Phase 1: Store token reset

- Status: built. Files: `aws-assist-ui/store.py`, `tests/test_aws_assist_accounts_1.py`.
- `Store.reset_token(name)`: `MemoryStore` replaces the hash and re-enables the learner; `PostgresStore` runs the approved `UPDATE ... RETURNING` in an admin transaction. Unknown (or empty) names give `None`.
- Verify: `python -m pytest tests/test_aws_assist_accounts_1.py -v -k "memory_store_reset_token or postgres_store_reset_token"`: 5 passed.
- Deviations: none.
