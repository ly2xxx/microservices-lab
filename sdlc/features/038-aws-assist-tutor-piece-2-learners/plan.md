<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-2@f1a4612 -->
## Approach
Add the learner/history data layer first (`schema.sql`, Pydantic models, `MemoryStore`/`PostgresStore`), then wire the existing `http.server` app to that store with Basic auth and the admin learner API, then add the Postgres deploy plumbing and NetworkPolicy admission, and finally update the service README. Every phase proves itself with offline pytest tests, keeps the existing diagram routes untouched, and updates only the tests that pin changed files.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/schema.sql` is idempotent and creates `learners`, `conversations`, `messages` and `progress` with the agreed columns, keys and `learner_rows` row-level security on the last three tables. | 1, 2, 3, 4, 5 | Phase 1 |
| `aws-assist-ui/models.py` defines Pydantic `Learner`, `Conversation` and `Message`; `aws-assist-ui/store.py` provides `Store`, `MemoryStore`, and `PostgresStore(url)` that applies the schema at start and scopes every transaction with `app.learner_id` / `app.admin`. | 6, 7, 8, 9 | Phase 1 |
| A learner authenticates with their name as the Basic user and their token as the password (disabled learners get `401`), the admin authenticates with any user name plus `ASSIST_UI_TOKEN`, learner routes reject the admin with `403`, admin routes reject learners with `403`, and `get_conversation(learner_id, id)` returns `None` for another learner’s conversation. | 7, 10, 12, 13, 16, 17, 18, 22, 23 | Phase 1, Phase 2 |
| `GET /api/me` returns `{"name": <learner or null>, "admin": bool}`; the admin learner routes list, create (`201 {"name", "token"}`, `409` duplicate, `400` bad name) and disable learners; JSON bodies over 64 KiB get `413`, invalid JSON gets `400`, and an empty `DATABASE_URL` makes the history routes `503 {"error": "history store unavailable"}` while `/` and `/api/graph` still work. | 11, 14, 15, 19, 20, 21, 25, 26 | Phase 2 |
| `aws-assist-ui/deploy/db.sh create|drop` manages role and database `aws_assist`; `up.sh` provisions the URL into Secret key `database_url` when `litellm-db` exists and supplies `DATABASE_URL`; the NetworkPolicy admits namespace `aws-assist`; the Dockerfile copies `schema.sql`; and `aws-assist-ui/README.md` documents the image, dependencies, settings and routes. | 24, 27, 28, 29, 30, 31, 32, 33, 34, 35 | Phase 3, Phase 4 |
| The existing tests still pass. | 36 | Phase 1, Phase 2, Phase 3, Phase 4 |

## Phase 1: Schema, models and stores
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/schema.sql, aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-ui/requirements.txt, tests/test_aws_assist_ui_store.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_graph.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_release.py, tests/test_aws_assist_ui_up_image.py, tests/test_litellm_db.py, tests/test_gco_dev_checkpoint_db.py, tests/test_settings_doc.py, tests/test_aws_assist_ui_learners.py -->

**Goal:** A reviewer can read `schema.sql`, import `models.py` and `store.py`, and see offline tests proving the schema text, token hashing, learner-scoped conversations, schema application and `set_config` transaction scoping.

**Changes:**
- `aws-assist-ui/schema.sql`: replace with idempotent DDL exactly:
  ```sql
  CREATE TABLE IF NOT EXISTS learners (
    id serial PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (name ~ '^[a-z][a-z0-9-]{1,31}$'),
    token_sha256 text NOT NULL,
    disabled boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
  );

  CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    mode text NOT NULL CHECK (mode IN ('learn', 'quiz', 'compare', 'explain')),
    title text NOT NULL,
    node_id text,
    created_at timestamptz NOT NULL DEFAULT now()
  );

  CREATE TABLE IF NOT EXISTS messages (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    question text NOT NULL,
    answer jsonb NOT NULL,
    schema_version integer NOT NULL,
    model text NOT NULL,
    prompt_tokens integer NOT NULL DEFAULT 0,
    completion_tokens integer NOT NULL DEFAULT 0,
    latency_ms integer NOT NULL DEFAULT 0,
    quiz_choice text,
    created_at timestamptz NOT NULL DEFAULT now()
  );

  CREATE TABLE IF NOT EXISTS progress (
    learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    domain text NOT NULL,
    service text NOT NULL,
    quiz_correct integer NOT NULL DEFAULT 0,
    quiz_total integer NOT NULL DEFAULT 0,
    last_seen timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (learner_id, domain, service)
  );

  ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
  ALTER TABLE conversations FORCE ROW LEVEL SECURITY;
  DROP POLICY IF EXISTS learner_rows ON conversations;
  CREATE POLICY learner_rows ON conversations
    USING (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on')
    WITH CHECK (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on');

  ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
  ALTER TABLE messages FORCE ROW LEVEL SECURITY;
  DROP POLICY IF EXISTS learner_rows ON messages;
  CREATE POLICY learner_rows ON messages
    USING (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on')
    WITH CHECK (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on');

  ALTER TABLE progress ENABLE ROW LEVEL SECURITY;
  ALTER TABLE progress FORCE ROW LEVEL SECURITY;
  DROP POLICY IF EXISTS learner_rows ON progress;
  CREATE POLICY learner_rows ON progress
    USING (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on')
    WITH CHECK (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on');
  ```
- `aws-assist-ui/models.py`: add exactly these Pydantic v2 models from `pydantic.BaseModel`:
  ```python
  class Learner(BaseModel):
      id: int
      name: str
      disabled: bool
      created_at: datetime

  class Conversation(BaseModel):
      id: UUID
      learner_id: int
      mode: str
      title: str
      node_id: str | None
      created_at: datetime

  class Message(BaseModel):
      id: int
      conversation_id: UUID
      learner_id: int
      question: str
      answer: dict
      schema_version: int
      model: str
      prompt_tokens: int
      completion_tokens: int
      latency_ms: int
      quiz_choice: str | None
      created_at: datetime
  ```
- `aws-assist-ui/store.py`: add `DuplicateLearner(Exception)`, `LearnerNotFound(Exception)`, `_hash(token: str) -> str` using `hashlib.sha256(token.encode("utf-8")).hexdigest()`, `_check_name(name: str) -> None` using `re.fullmatch(r"[a-z][a-z0-9-]{1,31}", name)` and raising `ValueError`, and `_check_mode(mode: str) -> None` allowing `learn`, `quiz`, `compare`, `explain`.
- `aws-assist-ui/store.py`: `class Store` with exactly these methods:
  ```python
  def create_learner(self, name: str) -> tuple[Learner, str]
  def list_learners(self) -> list[Learner]
  def learner_by_name(self, name: str) -> Learner | None
  def verify_token(self, name: str, token: str) -> Learner | None
  def disable_learner(self, name: str) -> Learner | None
  def create_conversation(self, learner_id: int, mode: str, title: str, node_id: str | None = None) -> Conversation
  def list_conversations(self, learner_id: int) -> list[Conversation]
  def get_conversation(self, learner_id: int, id: UUID) -> Conversation | None
  def add_message(self, learner_id: int, conversation_id: UUID, question: str, answer: dict, schema_version: int,
                  model: str, prompt_tokens: int, completion_tokens: int, latency_ms: int,
                  quiz_choice: str | None = None) -> Message
  def questions_today(self, learner_id: int) -> int
  def record_quiz(self, learner_id: int, domain: str, service: str, quiz_correct: int, quiz_total: int) -> None
  ```
- `aws-assist-ui/store.py`: `MemoryStore(Store)` stores learners by name, conversations by UUID, messages in a list and progress by `(learner_id, domain, service)`. `create_learner` validates name, raises `DuplicateLearner` on duplicate, generates `secrets.token_urlsafe(24)`, stores only `_hash(token)`, and returns `(Learner(..., disabled=False, created_at=now), token)`. `verify_token` returns `None` for missing, disabled or hash mismatch, using `hmac.compare_digest`. `get_conversation(learner_id, id)` returns the conversation only when `conversation.learner_id == learner_id`, otherwise `None`. `add_message` raises `LearnerNotFound` unless the conversation exists and belongs to `learner_id`. `record_quiz` upserts and accumulates `quiz_correct`/`quiz_total`, setting `last_seen` to now.
- `aws-assist-ui/store.py`: `PostgresStore(Store)` with `__init__(self, url: str) -> None` storing `self.url = url` and calling `self._apply_schema()`. `_apply_schema` reads `Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")` and executes it through `psycopg.connect(self.url, autocommit=True)`. Add `_tx(self, learner_id: int | None, admin: bool)` as a context manager that opens `psycopg.connect(self.url)`, executes `SELECT set_config('app.learner_id', %s, true)` with `("" if learner_id is None else str(learner_id))` and `SELECT set_config('app.admin', %s, true)` with `("on" if admin else "off")` before yielding the connection. Admin operations use `_tx(None, True)`; learner operations use `_tx(learner_id, False)`.
- `aws-assist-ui/store.py`: `PostgresStore` uses `%s` placeholders and these exact behaviours: `create_learner` catches `psycopg.errors.UniqueViolation` and raises `DuplicateLearner`; `learner_by_name`, `list_learners`, `disable_learner` are admin transactions; `create_conversation`, `list_conversations`, `get_conversation`, `add_message`, `questions_today`, `record_quiz` are learner transactions. `get_conversation` queries `WHERE id = %s AND learner_id = %s` and returns `None` when no row. `add_message` inserts with `SELECT ... WHERE EXISTS (SELECT 1 FROM conversations WHERE id = %s AND learner_id = %s)` and raises `LearnerNotFound` when no row is returned. `questions_today` returns `count(*)` for `created_at::date = current_date`. `record_quiz` upserts on `(learner_id, domain, service)` and adds `EXCLUDED.quiz_correct`/`EXCLUDED.quiz_total`.
- `aws-assist-ui/requirements.txt`: keep exactly:
  ```text
  pydantic==2.14.4
  psycopg[binary]==3.3.9
  ```

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_schema_sql_has_tables_constraints_and_learner_rows_policies`: reads `aws-assist-ui/schema.sql` as text and asserts each `CREATE TABLE IF NOT EXISTS <name>`, the `name`/`mode` checks, `DROP POLICY IF EXISTS learner_rows ON <table>` and `CREATE POLICY learner_rows ON <table>` appear for `conversations`, `messages` and `progress`, and that each policy contains `NULLIF(current_setting('app.learner_id', true), '')::int`.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_models_expose_expected_fields`: imports `Learner`, `Conversation`, `Message` and asserts their `model_fields` contain the exact keys listed above.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_store_hashes_token_and_verifies`: creates `MemoryStore`, calls `create_learner("alice")`, asserts returned token is a `str`, asserts no stored raw token appears in `repr(store._learners)`, and `verify_token("alice", token)` returns the learner.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_store_duplicate_and_disable`: duplicate create raises `DuplicateLearner`; `disable_learner("alice")` returns a disabled learner; later `verify_token("alice", token)` returns `None`.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_store_get_conversation_is_learner_scoped`: creates two learners, a conversation for `alice`, and asserts `get_conversation(bob.id, conversation.id) is None` and `get_conversation(alice.id, conversation.id)` is the conversation.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_memory_store_add_message_requires_owned_conversation`: `add_message` for the owner succeeds; for another learner raises `LearnerNotFound`; `questions_today` counts the inserted message; `record_quiz` updates progress.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_postgres_store_applies_schema_on_construction`: monkeypatches `store.psycopg.connect` with a fake connection recording `execute` calls, constructs `PostgresStore("postgresql://example")`, and asserts the recorded SQL contains `CREATE TABLE IF NOT EXISTS learners`.
- [ ] `tests/test_aws_assist_ui_store.py`, test `test_postgres_store_tx_sets_learner_and_admin_config`: uses the same fake connection, clears its records, enters `store._tx(7, False)` and then `store._tx(None, True)`, and asserts recorded SQL contains `set_config('app.learner_id'` with `"7"` and `set_config('app.admin'` with `"on"`, and that the admin learner id parameter is `""`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_store.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: HTTP auth and learner administration
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, docs/settings.md, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_app.py, tests/test_settings_doc.py -->
<!-- frozen: aws-assist-ui/schema.sql, aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-ui/requirements.txt, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_graph.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_release.py, tests/test_aws_assist_ui_up_image.py, tests/test_litellm_db.py, tests/test_gco_dev_checkpoint_db.py -->

**Goal:** A reviewer can call the new `/api/me` and admin learner routes against `MemoryStore` and see `200/201/400/401/403/409/413/503` exactly as specified, while the existing diagram routes still work without a database.

**Changes:**
- `aws-assist-ui/app.py`: add `database_url: str = ""` to `Settings`. In `load_settings(env)`, read `database_url = env.get("DATABASE_URL", "")` and pass it into `Settings`; unset or empty `DATABASE_URL` leaves the field empty.
- `aws-assist-ui/app.py`: add `from dataclasses import dataclass`, `import base64`, `import hmac`, `import re`, `from models import Learner`, and `from store import DuplicateLearner, Store`. Add:
  ```python
  @dataclass(frozen=True)
  class Auth:
      learner: Learner | None
      admin: bool
      valid: bool

  def _parse_basic(header: str | None) -> tuple[str, str] | None
  def authenticate(settings: Settings, store: Store | None, authorization: str | None) -> Auth
  ```
  `_parse_basic` accepts only `Basic <base64>`, decodes UTF-8, splits on the first `:`, and returns `None` for malformed input. `authenticate` first accepts any user name whose password matches `settings.token` when `settings.token` is non-empty using `hmac.compare_digest`, returning `Auth(None, True, True)`. Otherwise it calls `store.verify_token(user, password)` and returns `Auth(learner, False, True)` on success, or `Auth(None, False, False)` on failure.
- `aws-assist-ui/app.py`: keep `make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)` and store `store` on the handler. In `main()`, construct `store = PostgresStore(settings.database_url) if settings.database_url else None` and pass it to `make_handler`.
- `aws-assist-ui/app.py`: add module constants `NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")` and `MAX_BODY = 64 * 1024`.
- `aws-assist-ui/app.py`: add `do_GET` handling for exactly `"/api/me"` and `"/api/admin/learners"` before the existing diagram routes. Add `do_POST` handling for exactly `"/api/admin/learners"` and `re.fullmatch(r"/api/admin/learners/([a-z][a-z0-9-]{1,31})/disable", self.path)`. Any other POST still returns `405` through the existing `_send` path.
- `aws-assist-ui/app.py`: add `_store_or_503(self) -> bool` that sends `503 {"error": "history store unavailable"}` and returns `False` when `self.store is None`. Call it first for `/api/me` and every admin learner route, before auth.
- `aws-assist-ui/app.py`: `/api/me` with a store: if no `Authorization` header, send `200 {"name": null, "admin": false}`; otherwise call `authenticate`. Invalid credentials send `401`. Admin sends `200 {"name": null, "admin": true}`. Learner sends `200 {"name": learner.name, "admin": false}`.
- `aws-assist-ui/app.py`: admin learner routes with a store: call `authenticate`; if `auth.valid` is false send `401`; if `auth.admin` is false send `403`. `GET /api/admin/learners` sends `200` with `[{"name": learner.name, "disabled": learner.disabled} for learner in store.list_learners()]`.
- `aws-assist-ui/app.py`: `POST /api/admin/learners` reads the body through `_read_json_body`, validates `payload.get("name")` with `NAME_RE.fullmatch`, sends `400` on missing/non-string/invalid name, calls `store.create_learner(name)`, catches `DuplicateLearner` and sends `409`, and sends `201 {"name": name, "token": token}`. Never log the token.
- `aws-assist-ui/app.py`: `POST /api/admin/learners/<name>/disable` validates the path name, calls `store.disable_learner(name)`, sends `404 {"error": "learner not found"}` when `None`, otherwise sends `200 {"name": name, "disabled": true}`.
- `aws-assist-ui/app.py`: `_read_json_body` rejects missing/invalid `Content-Length` with `400`, rejects `Content-Length > MAX_BODY` with `413`, rejects invalid JSON with `400`, rejects non-object JSON with `400`, and returns the parsed `dict`.
- `docs/settings.md`: add `DATABASE_URL` to the AWS assist UI settings table using the existing columns, with the value supplied from Secret `aws-assist-ui` key `database_url`, empty by default, and note that an empty value makes learner/history routes return `503` while the diagram routes keep working.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_me_anonymous_returns_null_and_false`: starts the existing local HTTP test server with `MemoryStore` and empty token, sends `GET /api/me` with no auth, asserts `200` and body `{"name": None, "admin": False}`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_me_learner_auth_returns_name`: admin creates `alice`, then `GET /api/me` with Basic `alice:<token>` asserts `200 {"name": "alice", "admin": false}`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_me_admin_auth_returns_admin_true`: with `ASSIST_UI_TOKEN=admin-secret`, `GET /api/me` with Basic `any-user:admin-secret` asserts `200 {"name": None, "admin": true}`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_me_wrong_password_401` and `test_malformed_basic_auth_401`: wrong learner password and malformed `Authorization` both return `401`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_disabled_learner_401`: admin creates `alice`, disables `alice`, then `GET /api/me` with `alice:<token>` returns `401`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_admin_can_create_list_disable_learner`: `POST /api/admin/learners {"name": "alice"}` with admin auth returns `201`, JSON contains `"name": "alice"` and a string `"token"`; `GET /api/admin/learners` returns `200` and includes `{"name": "alice", "disabled": false}`; `POST /api/admin/learners/alice/disable` returns `200`; later learner auth returns `401`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_duplicate_learner_returns_409` and `test_bad_name_returns_400`: duplicate create returns `409`; names `A`, `a`, `alice_`, and a 33-character name return `400`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_learner_on_admin_route_returns_403` and `test_missing_admin_auth_returns_401`: learner Basic on `GET /api/admin/learners` returns `403`; no auth returns `401`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_large_json_body_returns_413` and `test_invalid_json_returns_400`: `Content-Length` over `65536` returns `413`; body `b"{"` returns `400`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_history_routes_503_without_database`: handler with `store=None` returns `503 {"error": "history store unavailable"}` for `GET /api/me`, `GET /api/admin/learners`, and `POST /api/admin/learners`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_diagram_routes_work_without_database`: handler with `store=None` still returns the page for `/` and the collected graph object for `/api/graph`.
- [ ] `tests/test_aws_assist_ui_learners.py`, test `test_admin_precedence_over_learner_name`: create `alice`, then `GET /api/me` with Basic `alice:admin-secret` returns `{"name": None, "admin": true}`.
- [ ] `tests/test_aws_assist_ui_app.py`: update `test_non_get_returns_405` to cover only the existing read-only paths (`/`, `/api/graph`, `/healthz`, `/missing`) and add `test_post_unknown_path_returns_405` for `POST /missing`.
- [ ] `tests/test_settings_doc.py`: update the expected AWS assist UI settings rows to include `DATABASE_URL`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_learners.py tests/test_aws_assist_ui_app.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Database deployment, secret wiring and NetworkPolicy
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/deploy/db.sh, aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/aws-assist-ui.yaml, litellm/deploy/litellm-db.yaml, aws-assist-ui/Dockerfile, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py, tests/test_aws_assist_ui_image.py, tests/test_litellm_db.py, tests/test_gco_dev_checkpoint_db.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-ui/schema.sql, aws-assist-ui/requirements.txt, docs/settings.md, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_graph.py, tests/test_aws_assist_ui_release.py, tests/test_settings_doc.py, tests/test_litellm_gateway.py -->

**Goal:** A reviewer can run the fake-`kubectl` tests and see `db.sh create|drop`, `up.sh` secret wiring, the Deployment `DATABASE_URL`, the `aws-assist` NetworkPolicy admission and the Dockerfile `schema.sql` copy all proven without a cluster.

**Changes:**
- `aws-assist-ui/deploy/db.sh`: new executable script with exactly `create|drop`. Use `NAMESPACE=llm`, `STATEFULSET=litellm-db`, `ROLE=aws_assist`, `DB=aws_assist`, and `PSQL=(kubectl exec -i -n "$NAMESPACE" statefulset/"$STATEFULSET" -c postgres -- psql -v ON_ERROR_STOP=1 -U litellm -d litellm -At)`. For `create`: generate a 48-character hex password with `od -An -N24 -tx1 /dev/urandom | tr -d ' \n'`, send SQL on stdin to `"${PSQL[@]}"` that creates the role if missing, sets its password, and creates the database if missing with `SELECT 'CREATE DATABASE aws_assist OWNER aws_assist' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'aws_assist')\gexec`, then print exactly one line `postgresql://aws_assist:<password>@litellm-db.llm.svc.cluster.local:5432/aws_assist`. For `drop`: if `kubectl get statefulset litellm-db -n llm` fails, exit `0`; otherwise send `DROP DATABASE IF EXISTS aws_assist; DROP ROLE IF EXISTS aws_assist;` to psql and exit `0`. Unknown argument prints usage to stderr and exits `2`. Never print password or URL except the `create` stdout line, and never print logs.
- `aws-assist-ui/deploy/up.sh`: after the namespace is ensured and before applying Secret `aws-assist-ui`, set `DB_URL=""`; if `kubectl get statefulset litellm-db -n llm >/dev/null 2>&1` succeeds, set `DB_URL="$(bash "$SCRIPT_DIR/db.sh" create)"`; otherwise leave it empty. Base64-encode `TOKEN` and `DB_URL` with `base64 | tr -d '\n'`, substitute `__TOKEN__` and `__DATABASE_URL__` in `aws-assist-ui.yaml`, apply Secret `aws-assist-ui` with both keys, and do not echo `DB_URL`.
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: add Secret data key `database_url: __DATABASE_URL__`; add Deployment env `DATABASE_URL` using `valueFrom.secretKeyRef` with `name: aws-assist-ui` and `key: database_url`.
- `litellm/deploy/litellm-db.yaml`: add a third `from` entry to NetworkPolicy `litellm-db` ingress: `namespaceSelector.matchLabels.kubernetes.io/metadata.name: aws-assist`. Keep the existing gco-dev namespace selector and pod selector. Do not add `app.kubernetes.io/part-of: gco-dev` anywhere in `aws-assist`.
- `aws-assist-ui/Dockerfile`: add `COPY aws-assist-ui/schema.sql /app/` before the final `USER 65534`.
- `tests/test_aws_assist_ui_deploy.py`: update fake `kubectl` so `get statefulset litellm-db -n llm` exits `1` by default and exits `0` when `LITELLM_DB_EXISTS=1`; add tests `test_db_script_create_prints_only_connection_url`, `test_db_script_drop_without_litellm_db_exits_zero`, `test_up_writes_database_url_secret_from_db_script`, `test_up_writes_empty_database_url_when_litellm_db_absent`, and `test_up_does_not_print_database_url`. Update `test_aws_assist_ui_deployment_env_and_command` to assert the `DATABASE_URL` secret key reference. Update `test_scripts_are_executable_and_parse` to include `aws-assist-ui/deploy/db.sh`.
- `tests/test_aws_assist_ui_up_image.py`: update the secret assertions to expect `database_url` alongside `token`; keep existing tests with `litellm-db` absent so the decoded `database_url` is empty.
- `tests/test_aws_assist_ui_image.py`: update `test_dockerfile_uses_pinned_base_and_copies_runtime_files` to require `COPY aws-assist-ui/schema.sql /app/`.
- `tests/test_litellm_db.py`: update the NetworkPolicy `litellm-db` ingress assertion to expect exactly two `namespaceSelector` entries, one for `app.kubernetes.io/part-of: gco-dev` and one for `kubernetes.io/metadata.name: aws-assist`.
- `tests/test_gco_dev_checkpoint_db.py`: update the `litellm-db` `from` list expectation to include the `aws-assist` namespace selector.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_deploy.py`, test `test_db_script_create_prints_only_connection_url`: fake `kubectl` handles `get statefulset` and `exec`; runs `db.sh create`; asserts stdout is exactly one line starting `postgresql://aws_assist:` and containing `@litellm-db.llm.svc.cluster.local:5432/aws_assist`, and stderr is empty.
- [ ] `tests/test_aws_assist_ui_deploy.py`, test `test_db_script_drop_without_litellm_db_exits_zero`: fake `kubectl get statefulset litellm-db -n llm` exits `1`; `db.sh drop` exits `0` and makes no `exec` call.
- [ ] `tests/test_aws_assist_ui_deploy.py`, test `test_up_writes_database_url_secret_from_db_script`: with `LITELLM_DB_EXISTS=1`, runs `up.sh`; decodes applied Secret `data.database_url` and asserts it starts `postgresql://aws_assist:`.
- [ ] `tests/test_aws_assist_ui_deploy.py`, test `test_up_writes_empty_database_url_when_litellm_db_absent`: with `LITELLM_DB_EXISTS` unset, runs `up.sh`; decodes Secret `data.database_url` and asserts it is `""`.
- [ ] `tests/test_aws_assist_ui_deploy.py`, test `test_up_does_not_print_database_url`: captures stdout and stderr from `up.sh` with `LITELLM_DB_EXISTS=1`; asserts neither contains `postgresql://`, `database_url=`, or the generated URL.
- [ ] `tests/test_aws_assist_ui_up_image.py`: updated secret test asserts both base64 `token` and base64 `database_url` keys exist.
- [ ] `tests/test_litellm_db.py`: NetworkPolicy `litellm-db` ingress has exactly two namespace selectors, including `kubernetes.io/metadata.name: aws-assist`.
- [ ] `tests/test_gco_dev_checkpoint_db.py`: the NetworkPolicy `litellm-db` `from` list includes the `aws-assist` namespace selector and still includes the gco-dev namespace selector.
- [ ] `tests/test_aws_assist_ui_image.py`: Dockerfile test asserts `COPY aws-assist-ui/schema.sql /app/`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_deploy.py tests/test_aws_assist_ui_up_image.py tests/test_aws_assist_ui_image.py tests/test_litellm_db.py tests/test_gco_dev_checkpoint_db.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Service documentation and full regression
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/README.md, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_deploy.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/models.py, aws-assist-ui/store.py, aws-assist-ui/schema.sql, aws-assist-ui/requirements.txt, aws-assist-ui/deploy/db.sh, aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/aws-assist-ui.yaml, aws-assist-ui/Dockerfile, litellm/deploy/litellm-db.yaml, docs/settings.md, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_graph.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_release.py, tests/test_aws_assist_ui_up_image.py, tests/test_litellm_db.py, tests/test_gco_dev_checkpoint_db.py, tests/test_settings_doc.py -->

**Goal:** A reviewer can read `aws-assist-ui/README.md` and see it documents the image, `pydantic`/`psycopg`, `DATABASE_URL`, `schema.sql` and every route, with the README-pinning tests updated and all relevant AWS assist UI tests passing.

**Changes:**
- `aws-assist-ui/README.md`: replace the “standard library, three files” description. Document the image context from `aws-assist-ui/Dockerfile`, the `pydantic==2.14.4` and `psycopg[binary]==3.3.9` dependencies, the existing `ASSIST_UI_TOKEN` setting, the new `DATABASE_URL` setting supplied from Secret `aws-assist-ui` key `database_url`, and the `schema.sql` copy. Document routes exactly: `GET /healthz`, `GET /`, `GET /api/graph`, `GET /api/me`, `GET /api/admin/learners`, `POST /api/admin/learners`, `POST /api/admin/learners/<name>/disable`; state that empty `DATABASE_URL` makes the learner/history routes return `503 {"error": "history store unavailable"}` while `/` and `/api/graph` still work, and that learner tokens are shown once and stored only as SHA-256.
- `tests/test_aws_assist_ui_app.py`: update `test_readme_documents_purpose_run_settings_routes_iam_and_next` to assert the README contains `pydantic`, `psycopg`, `DATABASE_URL`, `schema.sql`, `GET /api/me`, `GET /api/admin/learners`, `POST /api/admin/learners`, and `POST /api/admin/learners/<name>/disable`.
- `tests/test_aws_assist_ui_deploy.py`: update `test_readme_has_aws_assist_ui_heading` only if the heading text changes; otherwise keep it and ensure the new README still passes it.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, test `test_readme_documents_purpose_run_settings_routes_iam_and_next`: asserts the README text contains the image description, `pydantic`, `psycopg`, `DATABASE_URL`, `schema.sql`, `http.server`, and each new route path listed above.
- [ ] `tests/test_aws_assist_ui_deploy.py`, test `test_readme_has_aws_assist_ui_heading`: still passes against the updated README.
- [ ] Full relevant regression command below passes, proving the new README and every prior phase’s tests still pass together.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py tests/test_aws_assist_ui_deploy.py tests/test_aws_assist_ui_graph.py tests/test_aws_assist_ui_image.py tests/test_aws_assist_ui_learners.py tests/test_aws_assist_ui_release.py tests/test_aws_assist_ui_store.py tests/test_aws_assist_ui_up_image.py tests/test_litellm_db.py tests/test_gco_dev_checkpoint_db.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- RLS expression errors if `app.learner_id` is set to `''` and cast directly; Phase 1 uses `NULLIF(..., '')::int` and checks the schema text, and Phase 2 passes `""` for admin transactions.
- Auth precedence or missing-store order can return the wrong status; Phase 2 tests cover anonymous `/api/me`, learner/admin auth, wrong token, disabled learner, learner-on-admin `403`, and `503` before auth.
- Large-body handling can be bypassed if the code parses before checking `Content-Length`; Phase 2 tests send bodies over `65536` bytes and invalid JSON.
- Secret leakage can happen if `up.sh` echoes captured `db.sh` output; Phase 3 tests capture stdout/stderr and assert no `postgresql://` URL appears.
- NetworkPolicy count assertions break silently; Phase 3 updates `test_litellm_db.py` and `test_gco_dev_checkpoint_db.py` in the same phase that changes `litellm-db.yaml`.
- README/settings doc tests pin old text; Phase 2 updates `DATABASE_URL` in `docs/settings.md`, and Phase 4 updates the README tests.

## Open questions
- No learner-only HTTP route exists in this piece. The learner-route guard is implemented in the shared `authenticate`/route authorization logic; the HTTP-observable case tested now is admin routes rejecting learners with `403`.
- `GET /api/admin/learners` shape is resolved as `200 [{"name": <str>, "disabled": <bool>}]`, per the spec’s open-question assumption.
- `POST /api/admin/learners/<name>/disable` is resolved as `200 {"name": <str>, "disabled": true}`; the tests primarily assert `200` and the learner’s later `401`.
- `ASSIST_UI_TOKEN` empty means no request is admin, so admin routes return `401`; this follows the spec assumption.
- `db.sh create` must print the connection URL for `up.sh` to capture, per spec 28; all other output is suppressed, and `up.sh` never prints the captured URL. This reconciles spec 24’s no-log rule with spec 28.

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

