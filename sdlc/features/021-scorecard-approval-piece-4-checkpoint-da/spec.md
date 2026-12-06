<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-4@c2fc0bb -->
## Summary
Adds a per-instance checkpoint Postgres database and role for gco dev instances on EKS. The up workflow provisions and masks the database URL, writes it and the league upload code into the instance's `secrets.toml`, and the destroy and sweep paths drop the database. The shared Postgres network policy and README/tests are updated accordingly.

## Behaviour
1. Given a namespace matching `^gco-[a-z0-9-]+$`, when `scripts/gco-dev-db.sh create <namespace>` runs with a fake `kubectl`, then stdout is exactly one line `postgresql://<role>:<48-lowercase-hex-password>@litellm-db.llm.svc.cluster.local:5432/<db>` where `<role>` and `<db>` are the namespace with every `-` replaced by `_`.
2. Given the same create invocation, when the fake `kubectl` records stdin, then SQL is sent through `kubectl exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm` and creates or resets the role and creates the database if missing with the role as owner.
3. Given a missing, empty, or non-matching namespace, when `scripts/gco-dev-db.sh create` or `drop` runs, then it exits non-zero, writes no connection URL, and starts no `kubectl exec`.
4. Given a valid namespace, when `scripts/gco-dev-db.sh drop <namespace>` runs, then it sends SQL containing `DROP DATABASE IF EXISTS … WITH (FORCE)` and `DROP ROLE IF EXISTS …` and writes no connection URL.
5. Given the `llm` namespace or the `litellm-db` StatefulSet is absent, when `scripts/gco-dev-db.sh drop <namespace>` runs, then it exits 0.
6. Given `kubernetes/litellm-db.yaml`, when NetworkPolicy `litellm-db` is parsed, then it admits TCP 5432 from namespaces labelled `app.kubernetes.io/part-of: gco-dev` while retaining the existing admission for pods labelled `app: litellm`.
7. Given `.github/workflows/gco-dev.yaml`, when its steps are read in order, then the step named `Create gco checkpoint database` appears after `Deploy LiteLLM gateway` and before the step that runs `bash scripts/gco-dev-up.sh`.
8. Given the `Create gco checkpoint database` step, when its run block is read, then it is guarded by `if: inputs.action == 'up'`, calls `bash scripts/gco-dev-db.sh create "$NAMESPACE"`, masks the returned URL with `::add-mask::`, and writes `GCO_CHECKPOINT_DB_URL` to `$GITHUB_ENV` without a `secrets.` expression in the run block.
9. Given the step that runs `bash scripts/gco-dev-up.sh`, when its env block is parsed, then it contains `GCO_CHECKPOINT_DB_URL: ${{ env.GCO_CHECKPOINT_DB_URL }}` and `LEAGUE_UPLOAD_CODE: ${{ secrets.GCO_LEAGUE_UPLOAD_CODE }}`, and that secret expression appears only in an env block.
10. Given `scripts/gco-dev-up.sh` is run with `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` both non-empty, when the generated `secrets.toml` is inspected, then it contains `GCO_CHECKPOINT_DB_URL = "<value>"` and `LEAGUE_UPLOAD_CODE = "<value>"` in addition to the existing keys.
11. Given `scripts/gco-dev-up.sh` is run with either new setting empty, when the generated `secrets.toml` is inspected, then that empty key is omitted.
12. Given `scripts/gco-dev-up.sh` is run with a `"`, `\`, or line break in either new setting, when it starts, then it exits non-zero before applying the Secret.
13. Given `scripts/gco-dev-down.sh` is run with `NAMESPACE`, when the fake `kubectl` records commands, then `bash scripts/gco-dev-db.sh drop "$NAMESPACE"` runs before `kubectl delete namespace "$NAMESPACE"`.
14. Given `scripts/gco-dev-sweep.sh` selects a namespace to delete for any reason (`ALL=1`, missing expiry, non-numeric expiry, or expired), when it runs, then it calls `bash scripts/gco-dev-db.sh drop "<namespace>"` before `kubectl delete namespace "<namespace>"`.
15. Given `scripts/gco-dev-sweep.sh` selects a namespace to keep, when it runs, then it does not call `scripts/gco-dev-db.sh drop` for that namespace.
16. Given `README.md`, when read, then it documents the repository secret `GCO_LEAGUE_UPLOAD_CODE`.
17. Given `tests/test_gco_dev_workflow.py`, when its secret-name allow-list is read, then it includes `GCO_LEAGUE_UPLOAD_CODE`.
18. Given the repository test command, when run without network access, secrets, or manual steps, then `tests/test_gco_dev_checkpoint_db.py` and the existing tests pass.

## Interfaces
- `scripts/gco-dev-db.sh` — new executable Bash script. CLI: `scripts/gco-dev-db.sh create <namespace>` and `scripts/gco-dev-db.sh drop <namespace>`. Both accept exactly one namespace matching `^gco-[a-z0-9-]+$`; missing or invalid input exits non-zero. `create` on success exits 0 and writes exactly one stdout line `postgresql://<role>:<password>@litellm-db.llm.svc.cluster.local:5432/<db>`, with `<role>` and `<db>` equal to `${namespace//-/_}`, `<password>` from `openssl rand -hex 24`, and SQL sent via `kubectl exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm`. `drop` on success exits 0 and writes no connection URL; it sends `DROP DATABASE IF EXISTS … WITH (FORCE)` then `DROP ROLE IF EXISTS …`, and exits 0 without running SQL when namespace `llm` or StatefulSet `litellm-db` is absent.
- `scripts/gco-dev-up.sh` — change the optional env list to include `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE`; both are checked by the existing quote/backslash/line-break validation and are written to `secrets.toml` as `GCO_CHECKPOINT_DB_URL = "..."` and `LEAGUE_UPLOAD_CODE = "..."` only when non-empty. Required env unchanged.
- `scripts/gco-dev-down.sh` — change to call `bash scripts/gco-dev-db.sh drop "${NAMESPACE}"` before `kubectl delete namespace "${NAMESPACE}" --ignore-not-found --wait=true --timeout=300s`. Env `NAMESPACE` unchanged.
- `scripts/gco-dev-sweep.sh` — change to call `bash scripts/gco-dev-db.sh drop "${namespace}"` before each `kubectl delete namespace "${namespace}" ...`; env `NOW` and `ALL` unchanged.
- `.github/workflows/gco-dev.yaml` — add step `Create gco checkpoint database` after `Deploy LiteLLM gateway` and before the step with `run: bash scripts/gco-dev-up.sh`; guard it with `if: inputs.action == 'up'`. The step runs `bash scripts/gco-dev-db.sh create "$NAMESPACE"`, masks the URL with `::add-mask::`, and writes `GCO_CHECKPOINT_DB_URL` to `$GITHUB_ENV`. The step with `run: bash scripts/gco-dev-up.sh` gets env `GCO_CHECKPOINT_DB_URL: ${{ env.GCO_CHECKPOINT_DB_URL }}` and `LEAGUE_UPLOAD_CODE: ${{ secrets.GCO_LEAGUE_UPLOAD_CODE }}`.
- `kubernetes/litellm-db.yaml` — change NetworkPolicy `litellm-db` ingress to include a `from` entry `namespaceSelector.matchLabels: {app.kubernetes.io/part-of: gco-dev}` for TCP port 5432, keeping the existing `podSelector.matchLabels: {app: litellm}` entry.
- `README.md` — document `GCO_LEAGUE_UPLOAD_CODE` as the repository secret for the league upload code.
- `tests/test_gco_dev_checkpoint_db.py` — new offline pytest module using fake `kubectl`/`openssl`; covers the new script, workflow, NetworkPolicy, destroy/sweep, and README assertions.
- `tests/test_gco_dev_workflow.py` — add `GCO_LEAGUE_UPLOAD_CODE` to the secret-name allow-list in `test_secrets_expressions_are_only_in_env_blocks`.

## Out of scope
- Player accounts or per-player PINs.
- Editing decided submissions.
- E-mail or chat notifications.
- Changes to the existing admin Save form or Scorecard Lab.
- Changes to scorecard workflow logic or UI.
- Provisioning checkpoint databases outside gco dev instances on EKS.
- Replacing the shared Postgres or LiteLLM gateway.
- Renaming or changing the existing gco dev start step other than adding the new env values.

## Open questions
None.
