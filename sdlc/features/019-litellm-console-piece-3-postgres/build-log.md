# Build log: 019-litellm-console-piece-3-postgres

## Phase 1: Durable storage resources

- Files: `kubernetes/storage-class.yaml`, `kubernetes/litellm-db.yaml`, `tests/test_litellm_db.py` (PR #136).
- Verify: `python -m pytest tests/test_litellm_db.py -v` — passed (4).
- Deviations: none. The Service also sets `targetPort: 5432`; the NetworkPolicy test also checks there is
  no namespace or ipBlock source.

## Phase 2: Provision the database from the deploy script

- Files: `scripts/litellm-up.sh`, `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`,
  `tests/test_litellm_db.py`, `tests/test_litellm_gateway.py` (PR #137).
- Verify: `python -m pytest tests/test_litellm_db.py tests/test_litellm_gateway.py -v` — passed.
- Deviations:
  - The plan asked to update `_run_step` in `tests/test_litellm_gateway.py`; there is no such helper. The
    workflow-step tests there run a fake `scripts/litellm-up.sh`, so they need no `EKS_CLUSTER_NAME`.
  - The `create secret generic litellm-db` output is discarded (`>/dev/null`), like the other quiet calls.
  - Both fake `kubectl`s read stdin only for `-f -` and number calls under `flock` (pipelines run two
    `kubectl` processes at once; without the lock they overwrote each other's records). The gateway fake
    fails `get secret litellm-db` unless `DB_SECRET_EXISTS=1`.

## Phase 3: Connect LiteLLM and require database readiness

- Files: `kubernetes/litellm.yaml`, `scripts/litellm-up.sh`, `tests/test_litellm_db.py`,
  `tests/test_litellm_gateway.py` (PR #138).
- Verify: `python -m pytest tests/test_litellm_db.py tests/test_litellm_gateway.py -v` — passed (42).
- Deviations: no `kubectl delete pod` before the smoke test; the pod name was just made unique, so the
  delete could never find anything (piece 1 removed the fixed-name delete for the same reason).
- Not testable here: Postgres on a real EBS volume, LiteLLM's migrations against it on EKS, and the
  readiness body through `kubectl run -i` (the spike showed `{"status":"healthy","db":"connected"}`).
