<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-2@2493a9d -->
# Intent: AWS assist tutor piece 2: learners and history store

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The AWS assist UI is currently a read-only diagram with no learner identity and no history. An admin cannot create learners, learners cannot log in as themselves, and there is nowhere to keep conversations, messages or quiz progress. That blocks a tutoring experience with private, per-learner history and makes progress tracking by exam domain and service impossible.

## Outcome
An admin can create, list and disable learners; a learner can authenticate with their own name and token. The `aws-assist-ui` service records learners, conversations, messages and quiz progress in Postgres when configured, isolates every stored row by `learner_id`, and serves the learner/admin identity and management API. Deployment provisions the `aws_assist` database and supplies `DATABASE_URL`; without a database the history routes report unavailable while the existing diagram still works.

## Done when
- `aws-assist-ui/schema.sql` is idempotent and creates `learners`, `conversations`, `messages` and `progress` with the agreed columns, keys and `learner_rows` row-level security on the last three tables.
- `aws-assist-ui/models.py` defines Pydantic `Learner`, `Conversation` and `Message`; `aws-assist-ui/store.py` provides `Store`, `MemoryStore`, and `PostgresStore(url)` that applies the schema at start and scopes every transaction with `app.learner_id` / `app.admin`.
- A learner authenticates with their name as the Basic user and their token as the password (disabled learners get `401`), the admin authenticates with any user name plus `ASSIST_UI_TOKEN`, learner routes reject the admin with `403`, admin routes reject learners with `403`, and `get_conversation(learner_id, id)` returns `None` for another learner’s conversation.
- `GET /api/me` returns `{"name": <learner or null>, "admin": bool}`; the admin learner routes list, create (`201 {"name", "token"}`, `409` duplicate, `400` bad name) and disable learners; JSON bodies over 64 KiB get `413`, invalid JSON gets `400`, and an empty `DATABASE_URL` makes the history routes `503 {"error": "history store unavailable"}` while `/` and `/api/graph` still work.
- `aws-assist-ui/deploy/db.sh create|drop` manages role and database `aws_assist`; `up.sh` provisions the URL into Secret key `database_url` when `litellm-db` exists and supplies `DATABASE_URL`; the NetworkPolicy admits namespace `aws-assist`; the Dockerfile copies `schema.sql`; and `aws-assist-ui/README.md` documents the image, dependencies, settings and routes.
- The existing tests still pass.

## Not in scope
- Generating tutor answers, quiz content or any LiteLLM call from the tutor.
- Learner/admin UI screens beyond the existing page and the documented API routes.
- MCP tools, embeddings or pgvector, AWS documentation ingestion, per-learner LiteLLM keys, TLS, or tools that change the cluster.
- New GitHub secrets or variables, a web framework, or changes to the existing diagram behavior.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor.md#rules-for-every-piece`
- `docs/aws-assist-tutor.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-tutor.md#done`
- `docs/aws-assist-tutor.md#piece-2`

