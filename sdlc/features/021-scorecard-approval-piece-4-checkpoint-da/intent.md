<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-4@b1cc7f4 -->
# Intent: Checkpoint database for gco dev instances

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Developers running gco dev instances on the gateway route need the scorecard approval workflow to keep checkpoint state, but those instances currently have no per-instance database in the shared Postgres. Without it, the workflow cannot reliably pause, resume or persist submissions on EKS, so the approval flow cannot be exercised end to end there.

## Outcome
On EKS, each gco dev instance on the gateway route has its own database and role in the shared Postgres, reachable through the network policy and cleaned up with the instance. The instance receives the checkpoint database URL and league upload code it needs to enable the scorecard workflow, and the README documents the new secret.

## Done when
- The gco dev database helper creates a database and role for a valid `gco-` namespace, prints only the connection URL, and rejects invalid namespace names; dropping removes both and succeeds when the shared Postgres is absent.
- The shared Postgres network policy admits `gco-dev` namespaces on port 5432.
- The up workflow creates the checkpoint database after the gateway step, masks its URL, and starts the instance with the checkpoint database URL and league upload code written to `secrets.toml`.
- Destroying or sweeping a gco dev instance drops its database, and the README documents the new league upload code secret.
- The new checkpoint-database tests pass and the workflow tests allow `GCO_LEAGUE_UPLOAD_CODE`.
- The existing tests still pass.

## Not in scope
Player accounts or per-player PINs, editing decided submissions, notifications, changes to the existing admin Save form or Scorecard Lab, changes to scorecard workflow logic or UI, provisioning databases outside gco-dev instances on EKS, and replacing the shared Postgres or LiteLLM gateway.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/scorecard-approval.md#rules-for-every-piece`
- `docs/scorecard-approval.md#facts-the-plan-must-not-guess`
- `docs/scorecard-approval.md#done`
- `docs/scorecard-approval.md#piece-4`

