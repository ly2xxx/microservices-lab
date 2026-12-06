<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/scorecard-approval.md#rules-for-every-piece,docs/scorecard-approval.md#facts-the-plan-must-not-guess,docs/scorecard-approval.md#done,docs/scorecard-approval.md#piece-4@2f889bc -->
## Approach
Add a small `gco-dev-db.sh` lifecycle helper and extend the existing NetworkPolicy, up workflow, instance secret rendering, and teardown scripts to provision, pass, and drop one checkpoint database per `gco-` namespace. All new behavior is proven offline with fake `kubectl`/`openssl`/`envsubst`, YAML text checks, and the existing workflow tests.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The gco dev database helper creates a database and role for a valid `gco-` namespace, prints only the connection URL, and rejects invalid namespace names; dropping removes both and succeeds when the shared Postgres is absent. | 1–5 | 1 |
| The shared Postgres network policy admits `gco-dev` namespaces on port 5432. | 6 | 1 |
| The up workflow creates the checkpoint database after the gateway step, masks its URL, and starts the instance with the checkpoint database URL and league upload code written to `secrets.toml`. | 7–12 | 2 |
| Destroying or sweeping a gco dev instance drops its database, and the README documents the new league upload code secret. | 13–16 | 3 |
| The new checkpoint-database tests pass and the workflow tests allow `GCO_LEAGUE_UPLOAD_CODE`. | 17–18 | 2 (allow-list), 3 (full new test module) |
| The existing tests still pass. | 18 | 1–3 |

## Phase 1: Checkpoint database helper and network policy
<!-- phase: 1 -->
<!-- targets: scripts/gco-dev-db.sh, kubernetes/litellm-db.yaml, tests/test_gco_dev_checkpoint_db.py, tests/test_litellm_db.py -->
<!-- frozen: tests/test_gco_dev_workflow.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py -->

**Goal:** A valid `gco-` namespace can be given a role/database URL or dropped by the new helper, and the shared Postgres policy admits `gco-dev` namespaces on 5432.

**Changes:**
- `scripts/gco-dev-db.sh`: new executable Bash script with `set -euo pipefail`. CLI is exactly `scripts/gco-dev-db.sh create <namespace>` or `scripts/gco-dev-db.sh drop <namespace>`.
  - Accept exactly two arguments. If missing/extra, invalid command, or namespace not matching `^gco-[a-z0-9-]+$`, write an error to stderr and `exit 2` before any `kubectl` call.
  - Compute `role="${namespace//-/_}"`; use the same value for `db`.
  - `create`: run `password="$(openssl rand -hex 24)"`; build SQL containing a `CREATE ROLE` guarded by `WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${role}')`, an unconditional `ALTER ROLE "${role}" WITH LOGIN PASSWORD '${password}';`, and a `CREATE DATABASE "${role}" OWNER "${role}";` guarded by `WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = '${role}')`, using `\gexec` for the guarded statements. Pipe that SQL to exactly:
    `kubectl exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm >/dev/null`
    Then print exactly one stdout line:
    `printf 'postgresql://%s:%s@litellm-db.llm.svc.cluster.local:5432/%s\n' "$role" "$password" "$role"`
  - `drop`: first check presence with `namespace_present="$(kubectl get namespace llm --ignore-not-found -o name 2>/dev/null || true)"` and `statefulset_present="$(kubectl get statefulset litellm-db -n llm --ignore-not-found -o name 2>/dev/null || true)"`; if either is empty, `exit 0` without `kubectl exec`. Otherwise pipe SQL containing `DROP DATABASE IF EXISTS "${role}" WITH (FORCE);` followed by `DROP ROLE IF EXISTS "${role}";` to the same `kubectl exec ...` command with stdout redirected to `/dev/null`. Print no URL.
  - `chmod +x scripts/gco-dev-db.sh`.
- `kubernetes/litellm-db.yaml`: in NetworkPolicy `litellm-db`, keep the existing `podSelector: {matchLabels: {app: litellm}}` `from` entry and add a second `from` entry:
  ```yaml
  - namespaceSelector:
      matchLabels:
        app.kubernetes.io/part-of: gco-dev
  ```
  Keep the single TCP 5432 port entry.
- `tests/test_litellm_db.py`: update only the NetworkPolicy ingress expectation so the `from` list contains both the existing `podSelector` entry and the new `namespaceSelector` entry for `app.kubernetes.io/part-of: gco-dev` on TCP 5432. Leave StatefulSet, Service, Secret and volume assertions unchanged.
- `tests/test_gco_dev_checkpoint_db.py`: new pytest module. Add helpers using `tmp_path` and `monkeypatch`; no servers or threads, so cleanup is pytest-managed.
  - `run_db(tmp_path, monkeypatch, args, *, namespace_exists=True, statefulset_exists=True, kubectl_exit=0)` creates `bin/kubectl` and `bin/openssl`, prefixes `PATH`, and sets `FAKE_KUBECTL_LOG` and `FAKE_KUBECTL_STDIN`.
  - Fake `kubectl` records `"$*"` to `FAKE_KUBECTL_LOG`; on `exec` appends stdin to `FAKE_KUBECTL_STDIN`; on `get namespace llm` prints `namespace/llm` only when `FAKE_NAMESPACE_EXISTS=1`; on `get statefulset litellm-db -n llm` prints `statefulset.apps/litellm-db` only when `FAKE_STATEFULSET_EXISTS=1`; otherwise exits 0 with no output. Fake `openssl` prints exactly `0123456789abcdef0123456789abcdef0123456789abcdef`.

**Definition of done:**
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_create_prints_only_connection_url`: prove spec 1–2. Run `bash scripts/gco-dev-db.sh create gco-alice-1`; assert rc 0, stdout is exactly `postgresql://gco_alice_1:0123456789abcdef0123456789abcdef0123456789abcdef@litellm-db.llm.svc.cluster.local:5432/gco_alice_1\n`, stderr empty, kubectl log contains exactly the prescribed `exec -i -n llm statefulset/litellm-db -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm` command, and recorded SQL contains `CREATE ROLE`, `ALTER ROLE`, `CREATE DATABASE`, and `OWNER`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_create_and_drop_reject_missing_empty_and_invalid_namespaces`: prove spec 3. Parametrize `[]`, `["create"]`, `["create", ""]`, `["drop", "alice"]`, `["drop", "gco-Alice"]`, `["create", "gco-alice", "extra"]`; assert rc non-zero, no stdout containing `postgresql://`, and no recorded `kubectl exec`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_drop_sends_force_drop_and_role_drop_without_url`: prove spec 4. Run `drop gco-alice`; assert rc 0, stdout empty, recorded SQL contains `DROP DATABASE IF EXISTS "gco_alice" WITH (FORCE);` before `DROP ROLE IF EXISTS "gco_alice";`, and no `postgresql://`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_drop_succeeds_when_postgres_is_absent`: prove spec 5. Parametrize `namespace_exists=False` and `statefulset_exists=False`; assert rc 0, stdout empty, and no recorded `kubectl exec`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_network_policy_admits_gco_dev_namespaces_on_5432`: prove spec 6. Parse `kubernetes/litellm-db.yaml` with `yaml.safe_load_all`, find NetworkPolicy `litellm-db`, assert `spec.ingress[0].from` contains both `{"podSelector":{"matchLabels":{"app":"litellm"}}}` and `{"namespaceSelector":{"matchLabels":{"app.kubernetes.io/part-of":"gco-dev"}}}`, and assert the TCP 5432 port remains.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_db_script_passes_bash_syntax_check`: run `bash -n scripts/gco-dev-db.sh` and assert rc 0.
- [ ] Existing `tests/test_litellm_db.py` passes with the updated NetworkPolicy expectation.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_checkpoint_db.py tests/test_litellm_db.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Provision checkpoint database in the up path
<!-- phase: 2 -->
<!-- targets: .github/workflows/gco-dev.yaml, scripts/gco-dev-up.sh, tests/test_gco_dev_checkpoint_db.py, tests/test_gco_dev_workflow.py -->
<!-- frozen: scripts/gco-dev-db.sh, kubernetes/litellm-db.yaml, tests/test_litellm_db.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_sweep.py -->

**Goal:** The up workflow creates and masks the checkpoint URL after the gateway step, and the instance start step writes `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` into `secrets.toml` only when non-empty and safe.

**Changes:**
- `scripts/gco-dev-up.sh`:
  - Update the optional-env comment to include `GCO_CHECKPOINT_DB_URL, LEAGUE_UPLOAD_CODE`.
  - Add `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` to the existing quote/backslash/line-break validation loop:
    `for name in NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN OLLAMA_API_KEY OLLAMA_MODEL LITELLM_API_KEY LITELLM_BASE_URL GCO_CHECKPOINT_DB_URL LEAGUE_UPLOAD_CODE; do`
  - After the existing `LITELLM_BASE_URL` block, append:
    ```bash
    if [ -n "${GCO_CHECKPOINT_DB_URL:-}" ]; then
      secrets_toml="${secrets_toml}"$'\n'"GCO_CHECKPOINT_DB_URL = \"${GCO_CHECKPOINT_DB_URL}\""
    fi
    if [ -n "${LEAGUE_UPLOAD_CODE:-}" ]; then
      secrets_toml="${secrets_toml}"$'\n'"LEAGUE_UPLOAD_CODE = \"${LEAGUE_UPLOAD_CODE}\""
    fi
    ```
- `.github/workflows/gco-dev.yaml`:
  - Insert a step immediately after the step named `Deploy LiteLLM gateway` and before the step that runs `bash scripts/gco-dev-up.sh`:
    ```yaml
          - name: Create gco checkpoint database
            if: inputs.action == 'up'
            env:
              NAMESPACE: ${{ env.NAMESPACE }}
            run: |
              url="$(bash scripts/gco-dev-db.sh create "$NAMESPACE")"
              echo "::add-mask::${url}"
              echo "GCO_CHECKPOINT_DB_URL=${url}" >> "$GITHUB_ENV"
    ```
    Use the file’s existing six-space list indentation under `steps:`.
  - In the env block of the step that runs `bash scripts/gco-dev-up.sh`, add exactly:
    ```yaml
              GCO_CHECKPOINT_DB_URL: ${{ env.GCO_CHECKPOINT_DB_URL }}
              LEAGUE_UPLOAD_CODE: ${{ secrets.GCO_LEAGUE_UPLOAD_CODE }}
    ```
    Keep `secrets.GCO_LEAGUE_UPLOAD_CODE` out of every `run:` block.
- `tests/test_gco_dev_workflow.py`: in `test_secrets_expressions_are_only_in_env_blocks`, add `"GCO_LEAGUE_UPLOAD_CODE"` to the existing secret-name allow-list. Do not change other assertions in that test.
- `tests/test_gco_dev_checkpoint_db.py`: extend the module with an up-script helper and workflow-text helpers.
  - `run_up(tmp_path, monkeypatch, extra_env)` creates fake `envsubst` (`cat`) and fake `kubectl`. Fake `kubectl` records each invocation; for `create secret` it appends stdin to `FAKE_SECRET_STDIN`, prints `apiVersion: v1\nkind: Secret\nmetadata:\n  name: gco-secrets\n`, and exits 0; for all other invocations it drains stdin and exits 0. The helper sets `NAMESPACE=gco-alice`, `OWNER=alice`, `EXPIRES_AT=123`, `GCO_IMAGE=image`, `ADMIN_TOKEN=admin`, merges `extra_env`, and runs `bash scripts/gco-dev-up.sh` from the repository root.
  - Add helpers `workflow_text()`, `steps(text)` using the same `^      - name: (.+)$` regex as `tests/test_gco_dev_workflow.py`, and `step_env(block)` returning the text after `env:` in a step.

**Definition of done:**
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_up_script_writes_checkpoint_and_league_code_to_secrets_toml`: prove spec 10. Run with `GCO_CHECKPOINT_DB_URL=postgresql://gco_alice:pw@example:5432/gco_alice` and `LEAGUE_UPLOAD_CODE=league-code`; assert rc 0 and captured secret stdin contains `ADMIN_TOKEN = "admin"`, `GCO_CHECKPOINT_DB_URL = "postgresql://gco_alice:pw@example:5432/gco_alice"`, and `LEAGUE_UPLOAD_CODE = "league-code"`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_up_script_omits_empty_checkpoint_and_league_code`: prove spec 11. Run with both variables unset or empty; assert rc 0 and captured secret stdin does not contain `GCO_CHECKPOINT_DB_URL =` or `LEAGUE_UPLOAD_CODE =`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_up_script_rejects_unsafe_new_settings_before_secret_apply`: prove spec 12. Parametrize `(name, value)` for `GCO_CHECKPOINT_DB_URL` and `LEAGUE_UPLOAD_CODE` with values containing `"`, `\`, and a newline; assert rc non-zero, stderr contains `${name} must not contain a double quote, backslash or line break`, and the fake kubectl log contains no `create secret`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_checkpoint_step_is_between_gateway_and_up_step`: prove spec 7. Read `.github/workflows/gco-dev.yaml`; assert `text.index("name: Deploy LiteLLM gateway") < text.index("name: Create gco checkpoint database") < text.index("name: Start or update gco dev instance")`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_checkpoint_step_masks_and_exports_url`: prove spec 8. Assert the `Create gco checkpoint database` block contains `if: inputs.action == 'up'`, `bash scripts/gco-dev-db.sh create "$NAMESPACE"`, `::add-mask::`, `GCO_CHECKPOINT_DB_URL=`, `>> "$GITHUB_ENV"`, and no `secrets.`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_up_step_env_has_checkpoint_url_and_league_code`: prove spec 9. Assert the `Start or update gco dev instance` env block contains exactly `GCO_CHECKPOINT_DB_URL: ${{ env.GCO_CHECKPOINT_DB_URL }}` and `LEAGUE_UPLOAD_CODE: ${{ secrets.GCO_LEAGUE_UPLOAD_CODE }}`; assert that secret expression is not in the step’s `run:` text.
- [ ] Existing `tests/test_gco_dev_workflow.py::test_secrets_expressions_are_only_in_env_blocks` passes with `GCO_LEAGUE_UPLOAD_CODE` allowed.
- [ ] Existing `tests/test_gco_dev_llm.py` still passes with the additive up-script changes.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_checkpoint_db.py tests/test_gco_dev_workflow.py tests/test_gco_dev_llm.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Drop checkpoint database on teardown and document the secret
<!-- phase: 3 -->
<!-- targets: scripts/gco-dev-down.sh, scripts/gco-dev-sweep.sh, README.md, tests/test_gco_dev_checkpoint_db.py, tests/test_gco_dev_sweep.py -->
<!-- frozen: scripts/gco-dev-db.sh, scripts/gco-dev-up.sh, .github/workflows/gco-dev.yaml, kubernetes/litellm-db.yaml, tests/test_gco_dev_workflow.py, tests/test_litellm_db.py, tests/test_gco_dev_platform.py -->

**Goal:** Destroying or sweeping a selected `gco-` namespace drops its checkpoint database first, kept namespaces are untouched, and the README names the new repository secret.

**Changes:**
- `scripts/gco-dev-down.sh`: before the existing `kubectl delete namespace "${NAMESPACE}" --ignore-not-found --wait=true --timeout=300s` line, insert exactly:
  ```bash
  bash scripts/gco-dev-db.sh drop "${NAMESPACE}"
  ```
- `scripts/gco-dev-sweep.sh`: inside the loop, after the selected `reason` is assigned and before `kubectl delete namespace "${namespace}" ...`, insert exactly:
  ```bash
  bash scripts/gco-dev-db.sh drop "${namespace}"
  ```
  Keep the existing `continue` path for kept namespaces; do not call drop there.
- `README.md`: in the gco dev instances secret documentation, add a bullet:
  `- \`GCO_LEAGUE_UPLOAD_CODE\`: repository secret holding the league upload code written to each instance's \`secrets.toml\`.`
- `tests/test_gco_dev_sweep.py`: adjust only the test fake `kubectl` so the new read-only probes do not disturb existing delete/keep assertions. For `get namespace llm` and `get statefulset litellm-db -n llm`, return exit 1 with no output and do not append those probe invocations to the recorded delete-command list used by the existing assertions. Keep all existing sweep output assertions unchanged.
- `tests/test_gco_dev_checkpoint_db.py`: add teardown tests using the same fake-kubectl style as phase 1.
  - Fake `kubectl` for down/sweep records `"$*"` to `FAKE_KUBECTL_LOG`; on `get namespaces -l ...` it prints `FAKE_NAMESPACES`; on `get namespace llm` and `get statefulset litellm-db -n llm` it prints the present values; on `exec` it appends stdin to `FAKE_KUBECTL_STDIN`; on `delete namespace ...` it records the delete and exits 0.
  - `run_down(tmp_path, monkeypatch)` sets `NAMESPACE=gco-alice` and runs `bash scripts/gco-dev-down.sh`.
  - `run_sweep(tmp_path, monkeypatch, namespaces, *, now=None, all_flag=None)` runs `bash scripts/gco-dev-sweep.sh` with `FAKE_NAMESPACES` and optional `NOW`/`ALL`.

**Definition of done:**
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_down_drops_database_before_deleting_namespace`: prove spec 13. Run `gco-dev-down.sh` with `NAMESPACE=gco-alice`; assert rc 0, recorded SQL contains `DROP DATABASE IF EXISTS "gco_alice" WITH (FORCE);` and `DROP ROLE IF EXISTS "gco_alice";`, the `exec` log entry appears before the `delete namespace gco-alice` log entry, and no URL is printed.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_sweep_drops_database_for_each_delete_reason`: prove spec 14. Parametrize `ALL=1` with future expiry, missing expiry, non-numeric expiry, and expired expiry. For each, fake one namespace `gco-alice`; assert rc 0, recorded SQL contains `DROP DATABASE IF EXISTS "gco_alice" WITH (FORCE);`, the `exec` log entry appears before `delete namespace gco-alice`, and the delete reason line is printed.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_sweep_does_not_drop_kept_namespace`: prove spec 15. Fake `gco-alice` with a future numeric expiry and `NOW` smaller; assert rc 0, stdout contains `gco-alice kept`, no recorded `exec`, and no `delete namespace gco-alice`.
- [ ] `tests/test_gco_dev_checkpoint_db.py::test_readme_documents_league_upload_code`: prove spec 16. Read `README.md`; assert `GCO_LEAGUE_UPLOAD_CODE` is present and the surrounding text mentions league upload code and `secrets.toml`.
- [ ] Existing `tests/test_gco_dev_sweep.py` passes with the fake-kubectl probe handling above.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_checkpoint_db.py tests/test_gco_dev_sweep.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `gco-dev-db.sh` must suppress `kubectl exec` stdout on create so only the URL is printed; phase 1’s exact-stdout test catches leaks.
- `drop` presence probes add read-only `kubectl get` calls to existing sweep tests; phase 3’s updated fake-kubectl handling and `tests/test_gco_dev_sweep.py` catch accidental ordering or logging breakage.
- The workflow step order, `::add-mask::`, and env-only secret placement are text-sensitive; phase 2’s workflow tests catch misplacement or a `secrets.` expression in a `run:` block.
- The NetworkPolicy must keep the existing `app: litellm` admission while adding the `gco-dev` namespace selector; phase 1’s YAML parse test and `tests/test_litellm_db.py` catch a dropped or malformed entry.
- `scripts/gco-dev-up.sh` validation must run before the Secret apply; phase 2’s unsafe-value test checks that no `create secret` kubectl call happens.
- README wording is checked by exact secret name; phase 3’s README test catches a missing `GCO_LEAGUE_UPLOAD_CODE` mention.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/021-scorecard-approval-piece-4-checkpoint-da/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/021-scorecard-approval-piece-4-checkpoint-da`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

