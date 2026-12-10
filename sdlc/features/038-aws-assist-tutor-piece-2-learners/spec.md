<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-2@badd28a -->
## Summary

The `aws-assist-ui` service gains a Postgres-backed learner registry and a private per-learner history store. An admin can create, list and disable learners, a learner authenticates with their own name and token, and deployment provisions the `aws_assist` database and `DATABASE_URL`. With no database, the new history and management routes report unavailable while the existing diagram keeps working.

## Behaviour

1. Given `aws-assist-ui/schema.sql`, when its text is inspected, then it creates `learners` with `CREATE TABLE IF NOT EXISTS`, `id serial`, a unique `name` constrained to `^[a-z][a-z0-9-]{1,31}$`, `token_sha256`, `disabled bool` and `created_at`.
2. Given `aws-assist-ui/schema.sql`, when its text is inspected, then it creates `conversations` with `CREATE TABLE IF NOT EXISTS`, `id uuid default gen_random_uuid()`, `learner_id`, `mode` constrained to `learn`, `quiz`, `compare` and `explain`, `title`, nullable `node_id` and `created_at`.
3. Given `aws-assist-ui/schema.sql`, when its text is inspected, then it creates `messages` with `CREATE TABLE IF NOT EXISTS`, `id bigserial`, `conversation_id`, `learner_id`, `question`, `answer jsonb`, `schema_version`, `model`, `prompt_tokens`, `completion_tokens`, `latency_ms`, nullable `quiz_choice` and `created_at`.
4. Given `aws-assist-ui/schema.sql`, when its text is inspected, then it creates `progress` with `CREATE TABLE IF NOT EXISTS`, `learner_id`, `domain`, `service`, `quiz_correct`, `quiz_total` and `last_seen`, keyed on `learner_id`, `domain` and `service`.
5. Given `aws-assist-ui/schema.sql`, when its text is inspected, then `conversations`, `messages` and `progress` each enable and force row-level security with a policy named `learner_rows` whose expression is `learner_id = current_setting('app.learner_id', true)::int OR current_setting('app.admin', true) = 'on'`.
6. Given `aws-assist-ui/models.py`, when imported, then it defines the Pydantic models `Learner`, `Conversation` and `Message`.
7. Given `aws-assist-ui/store.py`, when imported, then it defines `Store`, `MemoryStore` and `PostgresStore`, and `Store` exposes `create_learner`, `list_learners`, `learner_by_name`, `disable_learner`, `create_conversation`, `list_conversations`, `get_conversation`, `add_message`, `questions_today` and `record_quiz`.
8. Given `PostgresStore(url)`, when it is constructed, then it applies `schema.sql` before serving any operation.
9. Given `PostgresStore`, when it starts a transaction, then the transaction runs `set_config('app.learner_id', ..., true)` and `set_config('app.admin', ..., true)`.
10. Given a store, when `get_conversation(learner_id, id)` is called for a conversation belonging to a different learner, then it returns `None`.
11. Given an admin and an empty store, when the admin posts `{"name": "alice"}` to `POST /api/admin/learners`, then the response is `201` and its JSON contains `"name": "alice"` and a string `"token"`.
12. Given a learner created with a token, when the learner sends Basic auth with their name as the user and that token as the password, then `GET /api/me` returns `200` with `{"name": <that name>, "admin": false}`.
13. Given an enabled learner, when they send Basic auth with their name and a wrong token, then the response is `401`.
14. Given an existing learner, when an admin posts `{"name": <same name>}` again, then the response is `409`.
15. Given an admin, when `POST /api/admin/learners` is sent with a name that does not match `^[a-z][a-z0-9-]{1,31}$`, then the response is `400`.
16. Given a learner credential, when it requests `GET /api/admin/learners`, then the response is `403`.
17. Given an admin, when `GET /api/admin/learners` is requested, then the response is `200` and its JSON includes the name of a learner created earlier.
18. Given an admin and an existing enabled learner, when the admin sends `POST /api/admin/learners/<name>/disable`, then that learner's subsequent Basic authentication returns `401`.
19. Given an admin, when `POST /api/admin/learners` is sent with a body larger than 64 KiB, then the response is `413`.
20. Given an admin, when `POST /api/admin/learners` is sent with a body that is not valid JSON, then the response is `400`.
21. Given a configured store and no `Authorization` header, when `GET /api/me` is requested, then the response is `200` with `{"name": null, "admin": false}`.
22. Given `ASSIST_UI_TOKEN` configured, when a request sends Basic auth with any user name and that token as the password, then `GET /api/me` returns `200` with `{"name": null, "admin": true}`.
23. Given a learner created through the admin route, when authentication is performed, then the token is stored only as its SHA-256 hex and compared with `hmac.compare_digest`.
24. Given `aws-assist-ui/deploy/up.sh` and `aws-assist-ui/deploy/db.sh`, when they run, then no output or log line contains a learner token, a role password or `DATABASE_URL`.
25. Given `DATABASE_URL` is empty, when `GET /api/me` or any `/api/admin/learners...` route is requested, then the response is `503` with JSON `{"error": "history store unavailable"}`.
26. Given `DATABASE_URL` is empty, when `GET /` or `GET /api/graph` is requested, then the existing page and graph responses are unchanged.
27. Given `docs/settings.md`, when its text is inspected, then it documents `DATABASE_URL`.
28. Given `aws-assist-ui/deploy/db.sh`, when run with `create`, then it creates role and database `aws_assist` in `litellm-db` and prints only the connection URL.
29. Given `aws-assist-ui/deploy/db.sh`, when run with `drop` and `litellm-db` is absent, then it exits successfully.
30. Given `litellm-db` exists, when `aws-assist-ui/deploy/up.sh` runs, then it runs `db.sh create` and stores the printed URL in Secret `aws-assist-ui` key `database_url`.
31. Given `litellm-db` exists, when the Deployment is applied, then its `DATABASE_URL` environment variable comes from Secret `aws-assist-ui` key `database_url`.
32. Given `litellm-db` does not exist, when `aws-assist-ui/deploy/up.sh` runs, then Secret key `database_url` is empty and the Deployment's `DATABASE_URL` is empty.
33. Given `litellm/deploy/litellm-db.yaml`, when its text is inspected, then NetworkPolicy `litellm-db` admits namespace `aws-assist` selected by `kubernetes.io/metadata.name`.
34. Given `aws-assist-ui/Dockerfile`, when its text is inspected, then it copies `aws-assist-ui/schema.sql` into the image.
35. Given `aws-assist-ui/README.md`, when its text is inspected, then it describes the image, the `pydantic` and `psycopg` dependencies, the new settings including `DATABASE_URL`, and the new routes.
36. Given the full test suite, when run offline, then all existing tests still pass.

## Interfaces

### `aws-assist-ui/schema.sql` (new)

Idempotent DDL for `learners`, `conversations`, `messages` and `progress` exactly as described by criteria 1–5, including the `learner_rows` row-level security policy on `conversations`, `messages` and `progress`.

### `aws-assist-ui/models.py` (new)

```python
class Learner(BaseModel): ...
class Conversation(BaseModel): ...
class Message(BaseModel): ...
```

The approved design names the models but does not list their fields; see Open questions.

### `aws-assist-ui/store.py` (new)

```python
class Store:
    def create_learner(...): ...
    def list_learners(...): ...
    def learner_by_name(...): ...
    def disable_learner(...): ...
    def create_conversation(...): ...
    def list_conversations(...): ...
    def get_conversation(self, learner_id, id) -> Conversation | None: ...
    def add_message(...): ...
    def questions_today(self, learner_id): ...
    def record_quiz(...): ...

class MemoryStore(Store): ...

class PostgresStore(Store):
    def __init__(self, url: str) -> None: ...
```

Only `get_conversation(learner_id, id)` and `questions_today(learner_id)` have their parameters named by the approved design; the other parameters and return types are not fixed by it (Open questions).

### `aws-assist-ui/app.py` (change)

```python
class Settings:
    ...
    database_url: str

def load_settings(env) -> Settings: ...
```

`load_settings` reads `DATABASE_URL` from the environment and leaves `database_url` empty when it is unset. The approved design does not name a change to `make_handler(settings, page, collect=None)`; the handler wiring for the store is an Open question.

HTTP routes to add:

| Method | Path | Authentication | Success response |
| :-- | :-- | :-- | :-- |
| `GET` | `/api/me` | none, learner Basic, or admin Basic | `200 {"name": <learner name or null>, "admin": <bool>}` |
| `GET` | `/api/admin/learners` | admin | `200` with the learner list (shape in Open questions) |
| `POST` | `/api/admin/learners` | admin | `201 {"name": <name>, "token": <token>}` |
| `POST` | `/api/admin/learners/<name>/disable` | admin | success for that learner (status/body in Open questions) |

Errors: `400` for an invalid name or invalid JSON, `401` for a disabled learner or bad credentials, `403` when a learner calls an admin route, `409` for a duplicate name, `413` for a body over 64 KiB, and `503 {"error": "history store unavailable"}` when `DATABASE_URL` is empty.

### `aws-assist-ui/deploy/db.sh` (new)

`create|drop` managing role and database `aws_assist` in `litellm-db`, following the `gco-dev/deploy/db.sh` pattern: SQL on stdin through `kubectl exec`, a new password on `create`, printing only the URL.

### `aws-assist-ui/deploy/up.sh` (change)

When `litellm-db` exists, run `db.sh create` and store the printed URL in Secret `aws-assist-ui` key `database_url`; otherwise store an empty value. The Deployment receives `DATABASE_URL` from that Secret key.

### `aws-assist-ui/deploy/aws-assist-ui.yaml` (change)

Add a `DATABASE_URL` environment variable sourced from Secret `aws-assist-ui` key `database_url`.

### `litellm/deploy/litellm-db.yaml` (change)

Extend NetworkPolicy `litellm-db` to admit the `aws-assist` namespace selected by `kubernetes.io/metadata.name`.

### `aws-assist-ui/Dockerfile` (change)

Add `COPY aws-assist-ui/schema.sql /app/` so `PostgresStore` can apply it at start.

### `aws-assist-ui/README.md` (change)

Describe the image, the `pydantic` and `psycopg` dependencies, the new `DATABASE_URL` setting and the new routes; replace the "standard library, three files" description.

### `docs/settings.md` (change)

Document `DATABASE_URL` with the existing settings-document table structure.

## Out of scope

- Generating tutor answers, quiz content or any tutor call to LiteLLM.
- Learner or admin UI screens beyond the existing page and the documented API routes.
- HTTP routes for conversations, messages or progress; this piece adds their schema and store methods only.
- MCP tools, embeddings or pgvector, AWS documentation ingestion, per-learner LiteLLM keys, TLS, or tools that change the cluster.
- New GitHub secrets or variables; only the existing Secret key `database_url` and environment variable `DATABASE_URL` are added.
- A web framework; `http.server` stays.
- Changes to the existing diagram behaviour.
- New workflow step names, ECR repositories or piece-1 image plumbing.

## Open questions

- The approved design names Pydantic `Learner`, `Conversation` and `Message` but not their fields. Assumption: `Learner` exposes `id`, `name`, `disabled` and `created_at` (not `token_sha256`); `Conversation` exposes `id`, `learner_id`, `mode`, `title`, `node_id` and `created_at`; `Message` exposes the `messages` columns.
- Parameters and return types are named only for `get_conversation(learner_id, id)` and `questions_today(learner_id)`. Assumption: the other methods take the natural key or model data and return the matching model, with `list_learners() -> list[Learner]`, `learner_by_name(name) -> Learner | None`, `disable_learner(name)`, and `list_conversations(learner_id) -> list[Conversation]`.
- `GET /api/admin/learners` response shape is not shown. Assumption: `200 [{"name": <name>, "disabled": <bool>}]`.
- `POST /api/admin/learners/<name>/disable` status and body are not shown. Assumption: `200` with no required body, and the observable effect is the learner's later `401`.
- `GET /api/me` authentication is not stated. Assumption: it is open, returning `{"name": null, "admin": false}` anonymously, and it participates in the `503` rule when `DATABASE_URL` is empty.
- Admin authentication when `ASSIST_UI_TOKEN` is empty is not stated. Assumption: no request is the admin, so admin routes return `401`.
- Admin-versus-learner precedence is not stated. Assumption: a password equal to `ASSIST_UI_TOKEN` authenticates as admin even when the user name is a learner's name.
- This piece defines no learner-only HTTP route, so the "learner routes reject the admin with 403" rule cannot be exercised through the routes listed here. Assumption: the guard is implemented for future routes; the testable case now is an admin route rejecting a learner with `403`.
- `make_handler(settings, page, collect=None)` is named by the facts but the approved design does not say how the store reaches it. Assumption: `main()` constructs the store from `Settings.database_url` and passes it to the handler without changing the public name.
- `messages.schema_version` SQL type and `Conversation.mode` representation are not shown. Assumption: `schema_version integer` and `mode text` with the check constraint.
- `aws-assist-ui/deploy/db.sh` argument shape is not spelled out beyond `create|drop`. Assumption: exactly `create|drop` with no namespace argument, and both the role and database are named `aws_assist`.
- `docs/settings.md` placement of `DATABASE_URL` is not shown. Assumption: it is documented as a deploy setting alongside the other AWS assist UI names.
