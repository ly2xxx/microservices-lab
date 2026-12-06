<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-3@80de98c -->
# Intent: LiteLLM Console Piece 3: Postgres

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators using the LiteLLM admin console need token usage records and model edits to remain available after the gateway restarts. Without durable storage, a restart can lose that operational history and force model changes to be repeated, which makes spend review and model administration unreliable.

## Outcome
LiteLLM keeps its data in a Postgres database in the `llm` namespace, so token usage and models edited in the UI survive LiteLLM restarts. The database is backed by `gp3` storage, isolated to LiteLLM traffic, and safely reused across re-runs of the deploy path. The changes most likely belong in `kubernetes/storage-class.yaml`, `kubernetes/litellm-db.yaml`, `kubernetes/litellm.yaml`, `scripts/litellm-up.sh`, both workflows, and `tests/test_litellm_db.py`.

## Done when
- The `gp3` StorageClass exists with `ebs.csi.aws.com`, encryption, the cluster tag from `EKS_CLUSTER_NAME`, `Delete`, `WaitForFirstConsumer`, and expansion enabled.
- `litellm-db` StatefulSet, ClusterIP Service and NetworkPolicy exist: one pinned Postgres replica with uid/gid/fsGroup 70, `POSTGRES_USER=litellm`, `POSTGRES_DB=litellm`, `PGDATA` under the volume, `POSTGRES_PASSWORD` from Secret `litellm-db`, a 1Gi `gp3` claim, `pg_isready -U litellm -d litellm` readiness, safe-to-evict false, 50m/128Mi requests, a 512Mi limit, and 5432 open only from `app: litellm`.
- The LiteLLM Deployment gets `DATABASE_URL` from Secret `litellm-db` and sets `STORE_MODEL_IN_DB: "True"`; its config sets `general_settings.database_url` from the environment.
- `scripts/litellm-up.sh` requires `EKS_CLUSTER_NAME`, applies the StorageClass, creates Secret `litellm-db` only when missing with a generated password and matching `DATABASE_URL`, applies `litellm-db.yaml`, waits for the StatefulSet rollout before LiteLLM, and its smoke test requires `"db":"connected"` from `/health/readiness`.
- Both `.github/workflows/deploy.yaml` and `.github/workflows/gco-dev.yaml` pass `EKS_CLUSTER_NAME`; `tests/test_litellm_db.py` covers the new behavior and the order tests in `tests/test_litellm_gateway.py` are updated.
- The existing tests still pass.

## Not in scope
- TLS or a domain name for the UI, SSO, and LiteLLM virtual keys created by code.
- RDS, changes in `ly2xxx/gco`, Karpenter, and a second LiteLLM replica.
- Postgres high availability, backups, or replica databases.

## Open questions
- Should existing ephemeral usage/model data be migrated? Assumption: no; persistence starts with the new Postgres database and old ephemeral data is not imported.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/litellm-console.md#rules-for-every-piece`
- `docs/litellm-console.md#facts-the-plan-must-not-guess`
- `docs/litellm-console.md#done`
- `docs/litellm-console.md#piece-3`

