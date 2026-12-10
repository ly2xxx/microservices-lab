# Build log: 038-aws-assist-tutor-piece-2-learners

Planned twice. The first plan (issue #293) froze `tests/test_litellm_db.py` while its phase 3 added a second
`namespaceSelector` to NetworkPolicy `litellm-db`, which that test pins to one; its phases 1-2 were built (#294,
#295). The design now lists those pins (#296) and the re-plan (issue #297, tag `d380104`) was built on that code.
Every phase was also checked against a real Postgres 17 (the cluster's `postgres:17-alpine` digest) in Docker.

## Phase 1: Schema, models and stores

- Files: `aws-assist-ui/schema.sql`, `aws-assist-ui/models.py`, `aws-assist-ui/store.py`, `tests/test_aws_assist_ui_store.py`
  (PRs #294, #298). `requirements.txt` unchanged.
- Verify: `python -m pytest tests/test_aws_assist_ui_store.py -v` — passed (15). Whole suite: 923.
- Deviations: `_tx` yields a `dict_row` cursor (the plan said the connection); `add_message` inserts through
  `SELECT … FROM conversations c WHERE c.id = %s AND c.learner_id = %s` (same effect as the plan's `WHERE EXISTS`);
  `LearnerNotFound` subclasses `LookupError`. Extra tests: invalid names, `PostgresStore.add_message` scoping. On real
  Postgres: the schema applies twice; a learner's transaction sees none of another learner's rows without a `WHERE`;
  writes as another learner are refused (`WITH CHECK`); the admin sees all rows; a message into another learner's
  conversation raises `LearnerNotFound` (the first build found the foreign key alone allowed it).

## Phase 2: HTTP auth and learner administration

- Files: `aws-assist-ui/app.py`, `docs/settings.md`, `tests/test_aws_assist_ui_learners.py`,
  `tests/test_aws_assist_ui_app.py`, `tests/test_settings_doc.py` (PRs #295, #299).
- Verify: the plan's block — passed (85). Whole suite: 950.
- Deviations: the handler routes every method through its existing `_handle` (no `do_GET`/`do_POST`); `app.py` puts
  its own folder on `sys.path` so tests that load it by path can import `models`/`store`. `test_settings_doc.py` had
  no AWS assist UI row list, so `test_aws_assist_ui_settings_are_documented` was added. The `DATABASE_URL` row does
  not name `aws-assist-ui/deploy/db.sh` (created in phase 3; the path guard would fail). Extra tests:
  `test_authenticate_returns_auth`, `test_other_post_paths_stay_405`, `test_token_never_logged`. On real Postgres the
  running app created, listed and disabled learners with the expected statuses; the access log never held a token.

## Phase 3: Database deployment, secret wiring and NetworkPolicy

- Files: `aws-assist-ui/deploy/db.sh`, `aws-assist-ui/deploy/up.sh`, `aws-assist-ui/deploy/aws-assist-ui.yaml`,
  `litellm/deploy/litellm-db.yaml`, `aws-assist-ui/Dockerfile`, `tests/test_aws_assist_ui_deploy.py`,
  `tests/test_aws_assist_ui_up_image.py`, `tests/test_aws_assist_ui_image.py`, `tests/test_litellm_db.py`,
  `tests/test_gco_dev_checkpoint_db.py` (PR #300).
- Verify: the plan's block — passed (114). Whole suite: 957.
- Deviations: the Secret stays a stdin heredoc with both keys base64 (no `__TOKEN__`/`__DATABASE_URL__` placeholders in
  the manifest); `up.sh` calls `bash aws-assist-ui/deploy/db.sh` from the repository root (no `$SCRIPT_DIR`). Extra
  test: `test_db_script_drop_and_usage`. Real checks: `db.sh` against Postgres through a `kubectl` shim (create,
  password rotation, login with the URL, drop); the built image, as user 65534 on a read-only filesystem with that
  URL, applied `schema.sql` (row-level security enabled and forced) and served the learner routes.

## Phase 4: Service documentation and full regression

- Files: `aws-assist-ui/README.md`, `tests/test_aws_assist_ui_app.py` (PR #301).
- Verify: the plan's regression block — passed (245). Whole suite: 957.
- Deviations: none (`test_readme_has_aws_assist_ui_heading` reads the root README and passes unchanged).
- Not testable here: a real Deploy (the database created in the cluster, the network policy admitting `aws-assist`,
  the pod reaching Postgres) — closing checklist.
