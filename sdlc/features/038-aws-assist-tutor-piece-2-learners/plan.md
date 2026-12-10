<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-2@4082026 -->
## Approach
Add an idempotent Postgres schema, Pydantic models and a `Store`/`MemoryStore`/`PostgresStore` layer; wire `http.server` to a store for `/api/me` and the admin learner routes while leaving the existing diagram routes untouched; then add deployment provisioning and documentation. Offline tests use `MemoryStore`, text checks for SQL/shell/manifests, and run the affected existing tests at each phase.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/schema.sql` is idempotent and creates `learners`, `conversations`, `messages` and `progress` with the agreed columns, keys and `learner_rows` row-level security on the last three tables. | 1, 2, 3, 4, 5 | Phase 1 |
| `aws-assist-ui/models.py` defines Pydantic `Learner`, `Conversation` and `Message`; `aws-assist-ui/store.py` provides `Store`, `MemoryStore`, and `PostgresStore(url)` that applies the schema at start and scopes every transaction with `app.learner_id` / `app.admin`. | 6, 7, 8, 9, 10 | Phase 1 |
| A learner authenticates with their name as the Basic user and their token as the password (disabled learners get `401`), the admin authenticates with any user name plus `ASSIST_UI_TOKEN`, learner routes reject the admin with `403`, admin routes reject learners with `403`, and `get_conversation(learner_id, id)` returns `None` for another learner’s conversation. | 10, 12, 13, 16, 18, 22, 23 | Phase 1, Phase 2; learner-route rejection is **NOT COVERED** by an HTTP route because this piece defines no learner-only route (see Open questions) |
| `GET /api/me` returns `{"name": <learner or null>, "admin": bool}`; the admin learner routes list, create (`201 {"name", "token"}`, `409` duplicate, `400` bad name) and disable learners; JSON bodies over 64 KiB get `413`, invalid JSON gets `400`, and an empty `DATABASE_URL` makes the history routes `503 {"error": "history store unavailable"}` while `/` and `/api/graph` still work. | 11, 14, 15, 17, 19, 20, 21, 22, 25, 26 | Phase 2 |
| `aws-assist-ui/deploy/db.sh create|drop` manages role and database `aws_assist`; `up.sh` provisions the URL into Secret key `database_url` when `litellm-db` exists and supplies `DATABASE_URL`; the NetworkPolicy admits namespace `aws-assist`; the Dockerfile copies `schema.sql`; and `aws-assist-ui/README.md` documents the image, dependencies, settings and routes. | 24, 27, 28, 29, 30, 31, 32, 33, 34, 35 | Phase 3, Phase 4 |
| The existing tests still pass. | 36 | Phase 1–4 affected frozen regression tests; whole suite at final verification |

## Phase 1: Persistence foundation
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/schema.sql, aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-ui/requirements.txt, tests/test_aws_assist_ui_store.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_release.py, tests/test_aws_assist_ui_up_image.py, tests/test_settings_doc.py -->

**Goal:** Schema, models and both store implementations exist, with offline tests proving table/RLS text, model fields, memory-store scoping, hashed tokens and Postgres transaction scoping.

**Changes:**
- `aws-assist-ui/schema.sql`: add idempotent DDL:
  - `CREATE TABLE IF NOT EXISTS learners (id serial PRIMARY KEY, name text NOT NULL UNIQUE CHECK (name ~ '^[a-z][a-z0-9-]{1,31}$'), token_sha256 text NOT NULL, disabled boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now());`
  - `CREATE TABLE IF NOT EXISTS conversations (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE, mode text NOT NULL CHECK (mode IN ('learn','quiz','compare','explain')), title text NOT NULL, node_id text, created_at timestamptz NOT NULL DEFAULT now());`
  - `CREATE TABLE IF NOT EXISTS messages (id bigserial PRIMARY KEY, conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE, question text NOT NULL, answer jsonb NOT NULL, schema_version integer NOT NULL, model text NOT NULL, prompt_tokens integer NOT NULL DEFAULT 0, completion_tokens integer NOT NULL DEFAULT 0, latency_ms integer NOT NULL DEFAULT 0, quiz_choice text, created_at timestamptz NOT NULL DEFAULT now());`
  - `CREATE TABLE IF NOT EXISTS progress (learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE, domain text NOT NULL, service text NOT NULL, quiz_correct integer NOT NULL DEFAULT 0, quiz_total integer NOT NULL DEFAULT 0, last_seen timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (learner_id, domain, service));`
  - For each of `conversations`, `messages`, `progress`: `ALTER TABLE <table> ENABLE ROW LEVEL SECURITY;`, `ALTER TABLE <table> FORCE ROW LEVEL SECURITY;`, `DROP POLICY IF EXISTS learner_rows ON <table>;`, then `CREATE POLICY learner_rows ON <table> USING (...) WITH CHECK (...)` where both expressions are exactly `learner_id = current_setting('app.learner_id', true)::int OR current_setting('app.admin', true) = 'on'`.
- `aws-assist-ui/models.py`: define Pydantic v2 models using `from pydantic import BaseModel, ConfigDict`, `from datetime import datetime`, `from uuid import UUID`:
  - `class Learner(BaseModel): model_config = ConfigDict(extra="ignore"); id: int; name: str; disabled: bool; created_at: datetime`
  - `class Conversation(BaseModel): model_config = ConfigDict(extra="ignore"); id: UUID; learner_id: int; mode: str; title: str; node_id: str | None = None; created_at: datetime`
  - `class Message(BaseModel): model_config = ConfigDict(extra="ignore"); id: int; conversation_id: UUID; learner_id: int; question: str; answer: dict; schema_version: int; model: str; prompt_tokens: int; completion_tokens: int; latency_ms: int; quiz_choice: str | None = None; created_at: datetime`
- `aws-assist-ui/store.py`: add:
  - `class DuplicateLearner(Exception): ...`; `class LearnerNotFound(Exception): ...`; `LEARNER_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")`
  - `class Store:` with methods `create_learner(self, name: str) -> tuple[Learner, str]`, `list_learners(self) -> list[Learner]`, `learner_by_name(self, name: str) -> Learner | None`, `verify_token(self, name: str, token: str) -> Learner | None`, `disable_learner(self, name: str) -> Learner | None`, `create_conversation(self, learner_id: int, mode: str, title: str, node_id: str | None = None) -> Conversation`, `list_conversations(self, learner_id: int) -> list[Conversation]`, `get_conversation(self, learner_id: int, id: UUID) -> Conversation | None`, `add_message(self, learner_id: int, conversation_id: UUID, question: str, answer: dict, schema_version: int, model: str, prompt_tokens: int, completion_tokens: int, latency_ms: int, quiz_choice: str | None = None) -> Message`, `questions_today(self, learner_id: int) -> int`, `record_quiz(self, learner_id: int, domain: str, service: str, quiz_correct: int, quiz_total: int) -> None`; every base method raises `NotImplementedError`.
  - `class MemoryStore(Store):` stores learners, token hashes, conversations, messages and progress in dicts. `create_learner` validates `name`, raises `DuplicateLearner` on duplicate, generates `token = secrets.token_urlsafe(24)`, stores only `hashlib.sha256(token.encode()).hexdigest()`, and returns `(Learner, token)`. `verify_token` recomputes SHA-256 hex and compares with `hmac.compare_digest`; disabled learners return `None`. `get_conversation` filters by both `id` and `learner_id`, returning `None` for another learner. `questions_today` counts today’s messages by UTC date. `record_quiz` upserts `(learner_id, domain, service)` and sets `last_seen` to `datetime.now(timezone.utc)`.
  - `class PostgresStore(Store):` `def __init__(self, url: str) -> None` stores `self.url`, computes `SCHEMA_PATH = Path(__file__).with_name("schema.sql")`, and calls `self._apply_schema()` before returning. `_apply_schema()` uses `psycopg.connect(self.url, autocommit=True)` and `cur.execute(SCHEMA_PATH.read_text())`. Add `_tx(self, learner_id: int | None, admin: bool)` as a `@contextmanager` that opens `psycopg.connect(self.url, row_factory=dict_row)`, executes exactly `SELECT set_config('app.learner_id', %s, true)` with `"" if learner_id is None else str(learner_id)`, then `SELECT set_config('app.admin', %s, true)` with `"on" if admin else "off"`, and yields the cursor. Every method uses `_tx`; learner-facing calls pass `learner_id` and `admin=False`; admin learner calls pass `None` and `admin=True`. Catch `psycopg.errors.UniqueViolation` in `create_learner` and raise `DuplicateLearner`.
- `aws-assist-ui/requirements.txt`: keep exactly `pydantic==2.14.4` and `psycopg[binary]==3.3.9`, one per line, no other runtime dependencies.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_store.py::test_schema_has_idempotent_ddl_and_rls`: read `aws-assist-ui/schema.sql`; assert all four `CREATE TABLE IF NOT EXISTS`, all required columns, `name` regex/unique, `mode` values, `progress` primary key, and for `conversations`, `messages`, `progress` assert `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, `CREATE POLICY learner_rows`, and the exact `current_setting('app.learner_id', true)::int OR current_setting('app.admin', true) = 'on'` expression.
- [ ] `tests/test_aws_assist_ui_store.py::test_models_expose_required_fields`: import `models`; assert `Learner.model_fields.keys() == {"id","name","disabled","created_at"}`; assert `Conversation.model_fields.keys() == {"id","learner_id","mode","title","node_id","created_at"}`; assert `Message.model_fields.keys()` equals the `messages` columns listed above.
- [ ] `tests/test_aws_assist_ui_store.py::test_memory_store_hashes_token_and_compares_with_compare_digest`: create `alice`; assert returned token is a `str`, stored `_token_hashes[learner.id]` is 64 hex chars equal to `hashlib.sha256(token.encode()).hexdigest()`, `verify_token("alice", token)` returns the learner, `verify_token("alice", "wrong")` returns `None`, and `store.py` source contains `hmac.compare_digest`.
- [ ] `tests/test_aws_assist_ui_store.py::test_memory_store_disable_and_conversation_scope`: create `alice` and `bob`; create a conversation for `bob`; assert `get_conversation(alice.id, conversation.id) is None`; disable `alice`; assert `learner_by_name("alice").disabled is True` and `verify_token("alice", token)` is `None`.
- [ ] `tests/test_aws_assist_ui_store.py::test_memory_store_questions_today_and_record_quiz`: create a conversation and one message; assert `questions_today(learner.id) == 1`; call `record_quiz(learner.id, "secure", "iam", 1, 1)` twice with different values and assert the second upsert is what `questions_today`/progress inspection reports.
- [ ] `tests/test_aws_assist_ui_store.py::test_postgres_store_applies_schema_and_sets_config`: monkeypatch `store.psycopg.connect` with a fake connection/cursor that records `(sql, params)`; instantiate `PostgresStore("postgresql://example")`; assert a recorded statement contains `CREATE TABLE IF NOT EXISTS learners`; clear calls; call `get_conversation(7, uuid.uuid4())`; assert calls include `("SELECT set_config('app.learner_id', %s, true)", ("7",))` and `("SELECT set_config('app.admin', %s, true)", ("off",))`.
- [ ] Teardown/cleanup: these tests create no threads, servers, files or DB connections beyond the monkeypatched fake connection.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_store.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Identity and learner admin API
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_ui_learners.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_release.py, tests/test_aws_assist_ui_up_image.py, tests/test_settings_doc.py -->

**Goal:** A configured store exposes `/api/me` and the admin learner routes with the required auth, limits and 503 behaviour, while the existing diagram routes and tests remain unchanged.

**Changes:**
- `aws-assist-ui/app.py`:
  - Add `database_url: str = ""` as the last field of `Settings` so existing constructors still work.
  - In `load_settings(env) -> Settings`, set `database_url=env.get("DATABASE_URL", "")`; leave it empty when unset. Do not strip or log it.
  - Extend only the handler factory to `def make_handler(settings: Settings, page: str, collect=None, store: Store | None = None):`; pass `store` into the `Handler` closure. Do not auto-create a store in `make_handler`.
  - In `main() -> None`, construct `store = PostgresStore(settings.database_url) if settings.database_url else None` and call `make_handler(settings, page, collect=collect, store=store)`. Keep `ROUTES = ("/healthz", "/", "/api/graph")` unchanged.
  - Add imports needed: `hashlib`, `hmac`, `json`, `re`, `urllib.parse`, `from models import Learner`, `from store import DuplicateLearner, PostgresStore, Store`.
  - Add constants `MAX_BODY = 64 * 1024` and `LEARNER_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")`.
  - Add private `Handler` helpers: `_basic_credentials(self) -> tuple[str, str] | None` parses one Basic auth header; `_is_admin(self) -> bool` returns `False` when `settings.token` is empty else `hmac.compare_digest(password, settings.token)`; `_current_learner(self) -> Learner | None` returns `self.store.verify_token(user, password)` when `self.store` is set; `_history_unavailable(self) -> bool` sends `503 {"error": "history store unavailable"}` and returns `True` when `self.store is None`.
  - `do_GET` add branches before existing route handling:
    - `/api/me`: if no store, 503. If admin Basic auth, `200 {"name": None, "admin": True}`. Else if valid learner auth, `200 {"name": learner.name, "admin": False}`. Else if an `Authorization` header was present, `401 {"error": "invalid credentials"}`. Else `200 {"name": None, "admin": False}`.
    - `/api/admin/learners`: if no store, 503. If admin, `200 [{"name": learner.name, "disabled": learner.disabled} for learner in self.store.list_learners()]`. If valid learner auth but not admin, `403 {"error": "forbidden"}`. Otherwise `401 {"error": "unauthorized"}`.
  - `do_POST` add branches and a fallback `405`:
    - `/api/admin/learners`: if no store, 503. Require admin: valid learner -> 403, no/invalid auth -> 401. Read `Content-Length`; if greater than `MAX_BODY`, `413 {"error": "request body too large"}`. Read exactly that many bytes; `json.loads`; on `json.JSONDecodeError`/`UnicodeDecodeError` or non-dict body -> `400 {"error": "invalid json"}`. Require `name` as `str` matching `LEARNER_NAME_RE` else `400 {"error": "invalid name"}`. Call `self.store.create_learner(name)`; catch `DuplicateLearner` -> `409 {"error": "learner exists"}`; catch `ValueError` -> 400. Success `201 {"name": learner.name, "token": token}`.
    - Path matching `^/api/admin/learners/([^/]+)/disable$`: if no store, 503. Require admin with the same 403/401 rules. URL-decode the name and validate `LEARNER_NAME_RE`; invalid -> 400. Call `self.store.disable_learner(name)`; `None` -> `404 {"error": "learner not found"}`; success `200 {}`.
    - Any other POST path uses the existing method-not-allowed response (`405`), preserving `test_non_get_returns_405`.
  - Leave the existing `/`, `/api/graph`, `/healthz`, auth, cache, security-header and unknown-path branches untouched.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_learners.py::test_me_anonymous_and_admin_and_learner`: start `ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(_settings(token="admin-token"), "<html>PAGE</html>", store=MemoryStore()))`; GET `/api/me` without auth -> `200 {"name": null, "admin": false}`; with Basic `("any", "admin-token")` -> `200 {"name": null, "admin": true}`; create learner via admin route then GET `/api/me` with the learner token -> `200 {"name": "alice", "admin": false}`.
- [ ] `tests/test_aws_assist_ui_learners.py::test_admin_create_list_disable_flow`: admin POST `/api/admin/learners` body `{"name": "alice"}` -> `201`, JSON keys exactly include `name == "alice"` and string `token`; admin GET `/api/admin/learners` -> `200` list containing `{"name": "alice", "disabled": false}`; admin POST `/api/admin/learners/alice/disable` -> `200`; alice Basic auth then GET `/api/me` -> `401`.
- [ ] `tests/test_aws_assist_ui_learners.py::test_admin_route_rejects_learner_with_403_and_no_auth_with_401`: create alice; alice GET `/api/admin/learners` -> `403`; no-auth GET -> `401`; wrong-password alice -> `401`.
- [ ] `tests/test_aws_assist_ui_learners.py::test_create_duplicate_and_invalid_name`: admin creates `alice` twice -> second `409`; `{"name": "Alice"}` -> `400`; `{"name": "a"}` -> `400`.
- [ ] `tests/test_aws_assist_ui_learners.py::test_create_body_limits_and_invalid_json`: admin POST a body of `65537` bytes -> `413`; admin POST `b"{"` -> `400`.
- [ ] `tests/test_aws_assist_ui_learners.py::test_token_is_stored_as_sha256_hex`: after admin create, inspect the same `MemoryStore`: `_token_hashes[learner.id]` is 64 hex chars equal to `hashlib.sha256(token.encode()).hexdigest()`; `verify_token("alice", token)` returns the learner and `verify_token("alice", "wrong")` returns `None`.
- [ ] `tests/test_aws_assist_ui_learners.py::test_empty_database_url_history_routes_503_and_diagram_works`: start with `app.load_settings({"ASSIST_UI_TOKEN": "", "DATABASE_URL": ""})`, `store=None`, `collect=lambda: {"generated": "x", "regions": [], "graphs": []}`; GET `/api/me` -> `503 {"error": "history store unavailable"}`; GET `/api/admin/learners` -> same 503; GET `/` -> `200` body `<html>PAGE</html>`; GET `/api/graph` -> `200` collect object.
- [ ] Teardown: the `server` fixture keeps `(httpd, thread)` pairs and calls `httpd.shutdown()`, `httpd.server_close()`, then `thread.join(timeout=5)` for every started server.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_learners.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Deployment provisioning and settings documentation
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/deploy/db.sh, aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/aws-assist-ui.yaml, litellm/deploy/litellm-db.yaml, aws-assist-ui/Dockerfile, docs/settings.md, tests/test_aws_assist_ui_history_deploy.py -->
<!-- frozen: tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_release.py, tests/test_litellm_db.py, tests/test_settings_doc.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_learners.py -->

**Goal:** Deployment creates/uses the `aws_assist` database and Secret key `database_url`, exposes `DATABASE_URL`, admits the `aws-assist` namespace, copies `schema.sql`, and documents the new setting.

**Changes:**
- `aws-assist-ui/deploy/db.sh`: new executable `#!/usr/bin/env bash` script with `set -euo pipefail`; accept exactly `create|drop`, otherwise print usage to stderr and exit 2.
  - Check cluster with `if ! kubectl get statefulset litellm-db -n llm >/dev/null 2>&1; then ... fi`; `drop` exits 0 when absent, `create` prints an error to stderr and exits 1.
  - `create`: generate `password="$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"`; send SQL on stdin through `kubectl exec -i -n llm statefulset/litellm-db -c postgres -- psql -U litellm -d litellm -v ON_ERROR_STOP=1 -q >/dev/null`; SQL must create role `aws_assist` if missing, alter its password if present, and create database `aws_assist` owner `aws_assist` only if missing (use `\gexec` for the database create). Print exactly one line on stdout: `postgresql://aws_assist:${password}@litellm-db.llm.svc.cluster.local:5432/aws_assist`.
  - `drop`: send `DROP DATABASE IF EXISTS aws_assist;` then `DROP ROLE IF EXISTS aws_assist;` through the same `kubectl exec ... psql` path, redirect psql stdout to `/dev/null`, and print nothing.
  - Never `echo`, `printf` or log the password except the intentional single URL line in `create`. Do not print `DATABASE_URL`.
- `aws-assist-ui/deploy/up.sh`: after existing validation and before applying the Secret, add:
  - `database_url=""`
  - `if kubectl get statefulset litellm-db -n llm >/dev/null 2>&1; then database_url="$("$(dirname "$0")/db.sh" create)"; fi`
  - Extend the existing `kubectl create secret generic aws-assist-ui ... --dry-run=client -o yaml | kubectl apply -f -` to add `--from-literal=database_url="$database_url"` alongside the existing `token` key. Never print `$database_url`.
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: add to the Deployment container env:
  - `- name: DATABASE_URL`
  - `  valueFrom:`
  - `    secretKeyRef:`
  - `      name: aws-assist-ui`
  - `      key: database_url`
- `litellm/deploy/litellm-db.yaml`: in NetworkPolicy `litellm-db`, add an ingress `from` entry with `namespaceSelector.matchLabels.kubernetes.io/metadata.name: aws-assist`, preserving the existing LiteLLM and `gco-dev` entries.
- `aws-assist-ui/Dockerfile`: add `COPY aws-assist-ui/schema.sql /app/schema.sql` after the existing runtime-file copies, preserving the pinned base image and `USER 65534`.
- `docs/settings.md`: add a `DATABASE_URL` row in the existing settings table structure with name `DATABASE_URL`, allowed value `postgresql://...` or empty, required `no`, and used by `aws-assist-ui Deployment`. Mention that empty disables history routes with `503`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_db_create_existing_cluster_prints_only_url_and_uses_psql_stdin`: use a fake `kubectl` on `PATH` that returns success for `get statefulset litellm-db -n llm`, records args, and reads stdin for `exec`; run `bash aws-assist-ui/deploy/db.sh create`; assert exit 0, stdout is exactly one line matching `^postgresql://aws_assist:[0-9a-f]+@litellm-db\.llm\.svc\.cluster\.local:5432/aws_assist$`, and recorded stdin contains `CREATE ROLE aws_assist`/`CREATE DATABASE aws_assist`.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_db_drop_without_litellm_db_exits_zero`: fake `kubectl get` returns nonzero; run `db.sh drop`; assert exit 0 and stdout/stderr contain no password or URL.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_up_runs_db_create_and_writes_secret_database_url_without_printing_url`: fake `kubectl` makes `litellm-db` exist and records applied YAML; run `up.sh` with the same image/token/profile env keys used by `tests/test_aws_assist_ui_up_image.py::run_up`; assert the recorded Secret document contains `database_url` with the base64 of the URL returned by `db.sh create`, and captured stdout/stderr do not contain the token or the URL.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_up_without_litellm_db_writes_empty_database_url`: fake `kubectl get statefulset litellm-db` returns nonzero; run `up.sh`; assert the recorded Secret document has an empty `database_url` value and the Deployment manifest still has `DATABASE_URL`.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_manifest_database_url_comes_from_secret_key`: read `aws-assist-ui/deploy/aws-assist-ui.yaml` text; assert `name: DATABASE_URL`, `secretKeyRef`, `name: aws-assist-ui`, `key: database_url` appear in order in the Deployment env block.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_litellm_db_network_policy_admits_aws_assist_namespace`: read `litellm/deploy/litellm-db.yaml`; assert the `litellm-db` NetworkPolicy block contains `kubernetes.io/metadata.name: aws-assist`.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_dockerfile_copies_schema`: read `aws-assist-ui/Dockerfile`; assert `COPY aws-assist-ui/schema.sql /app/schema.sql` is present.
- [ ] `tests/test_aws_assist_ui_history_deploy.py::test_settings_doc_documents_database_url`: read `docs/settings.md`; assert a table row whose first cell is `DATABASE_URL` and whose row mentions `aws-assist-ui` and empty/`503`.
- [ ] Teardown: every subprocess uses a fresh `tmp_path` directory and no server/process survives the test; fake `kubectl` and `db.sh` are invoked with `subprocess.run(..., timeout=20, check=False, text=True, capture_output=True)`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_history_deploy.py tests/test_aws_assist_ui_deploy.py tests/test_aws_assist_ui_up_image.py tests/test_aws_assist_ui_image.py tests/test_aws_assist_ui_release.py tests/test_litellm_db.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: README refresh
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/README.md, tests/test_aws_assist_ui_readme.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_history_deploy.py, tests/test_settings_doc.py -->

**Goal:** `aws-assist-ui/README.md` accurately describes the image, dependencies, settings and new routes without losing the existing required sections.

**Changes:**
- `aws-assist-ui/README.md`:
  - Replace the “standard library, three files” description with the current image-based service description: built from `aws-assist-ui/Dockerfile`, runs as non-root `USER 65534`, uses `http.server`, and includes `schema.sql` in the image.
  - Document runtime dependencies exactly: `pydantic==2.14.4` and `psycopg[binary]==3.3.9` from `aws-assist-ui/requirements.txt`.
  - Document settings including `DATABASE_URL`: empty means history/admin learner routes return `503 {"error": "history store unavailable"}` while `/` and `/api/graph` continue to work; non-empty makes `main()` construct `PostgresStore` and apply `schema.sql`.
  - Document routes: existing `/healthz`, `/`, `/api/graph`; new `GET /api/me`, `GET /api/admin/learners`, `POST /api/admin/learners`, `POST /api/admin/learners/<name>/disable`. State admin auth is any user name plus `ASSIST_UI_TOKEN`; learner auth is learner name plus learner token.
  - Preserve the existing sections the current tests require: purpose, run, settings, routes, IAM, and next.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_readme.py::test_readme_documents_image_dependencies_settings_and_routes`: read `aws-assist-ui/README.md`; assert it contains `aws-assist-ui/Dockerfile`, `USER 65534`, `pydantic`, `psycopg`, `DATABASE_URL`, `503`, `schema.sql`, `/api/me`, `/api/admin/learners`, and `/api/admin/learners/<name>/disable`; assert the phrase `standard library, three files` is absent.
- [ ] `tests/test_aws_assist_ui_readme.py::test_readme_keeps_existing_required_sections`: assert headings/text for purpose, run, settings, routes, IAM and next remain present, matching the existing `test_readme_documents_purpose_run_settings_routes_iam_and_next`.
- [ ] Teardown: no processes, servers or temporary files; the test only reads `aws-assist-ui/README.md`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_readme.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `PostgresStore` SQL is not executed against real Postgres in these offline tests; Phase 1 catches schema/SQL text and transaction `set_config` shape, but runtime SQL errors remain a deployment risk.
- Adding `do_POST` branches could break the existing `test_non_get_returns_405` or auth tests; Phase 2 runs `tests/test_aws_assist_ui_app.py` with the new tests.
- Extending `make_handler` with an optional `store` parameter could break existing three-argument calls; Phase 2’s existing app tests catch this.
- Extra `kubectl get statefulset` and Secret `database_url` key could break existing fake-kubectl deployment tests; Phase 3 runs `tests/test_aws_assist_ui_deploy.py`, `tests/test_aws_assist_ui_up_image.py`, and related frozen tests.
- NetworkPolicy edits could break `tests/test_litellm_db.py`; Phase 3 runs it.
- Adding `DATABASE_URL` to the manifest without documenting it would fail `tests/test_settings_doc.py`; Phase 3 updates `docs/settings.md` and runs the settings-doc tests.
- `db.sh create` stdout intentionally contains the generated password in the URL; Phase 3 tests assert `up.sh` never emits the URL/token, and the exception is documented below.
- README changes could break the existing README test; Phase 4 runs `tests/test_aws_assist_ui_app.py` with the new README test.

## Open questions
- Pydantic model fields are not fixed by the approved design. Assumption: `Learner` exposes `id`, `name`, `disabled`, `created_at` and not `token_sha256`; `Conversation` exposes `id`, `learner_id`, `mode`, `title`, `node_id`, `created_at`; `Message` exposes all `messages` columns.
- Other `Store` method parameters/returns are not fixed. Assumption: `create_learner(name) -> tuple[Learner, str]`, `list_learners() -> list[Learner]`, `learner_by_name(name) -> Learner | None`, `disable_learner(name) -> Learner | None`, `create_conversation(learner_id, mode, title, node_id=None) -> Conversation`, `list_conversations(learner_id) -> list[Conversation]`, `add_message(...) -> Message`, `record_quiz(...) -> None`; adding `verify_token(name, token) -> Learner | None` is the auth helper.
- `GET /api/admin/learners` shape is assumed to be `200 [{"name": <name>, "disabled": <bool>}]`.
- Disable success is assumed to be `200 {}`; the observable contract is the learner’s later `401`.
- `/api/me` is open anonymously when a store exists, returning `{"name": null, "admin": false}`; an empty `ASSIST_UI_TOKEN` means no request is admin; an admin password takes precedence over a learner name.
- No learner-only HTTP route exists in this piece, so the “learner routes reject admin with 403” half of intent Done item 3 cannot be exercised over HTTP. The plan implements admin-route rejection of learners and leaves a reusable auth guard shape for future learner routes; this is the **NOT COVERED** note in Coverage.
- `make_handler` gains an optional `store=None` keyword; `main()` constructs `PostgresStore` from `DATABASE_URL` and passes it in. This follows the spec assumption while keeping existing three-argument calls valid.
- `messages.schema_version` is assumed `integer`; `conversations.mode` is text with the check constraint.
- `db.sh` takes exactly `create|drop`, with role and database both named `aws_assist`.
- `docs/settings.md` `DATABASE_URL` is placed in the existing Kubernetes environment/settings table with allowed `postgresql://...` or empty, required `no`, used by `aws-assist-ui Deployment`.
- Spec behaviour 24 (“no output or log line contains … a role password”) and behaviour 28 (“`db.sh create` … prints only the connection URL”) conflict for the intentional single stdout URL line. Assumption: that one URL line is permitted for `db.sh create`; `up.sh` and all logging never print the URL, password or token.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/038-aws-assist-tutor-piece-2-learners/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/038-aws-assist-tutor-piece-2-learners`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

