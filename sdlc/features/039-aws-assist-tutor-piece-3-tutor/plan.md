<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-3@9ffa459 -->
## Approach
Add the curated notes and BM25 corpus first, then the validated tutor models and message listing, then the tutor pipeline and learner API routes/search, and finally the deployment, image, docs, and network-policy changes. Each phase adds its own pytest coverage and leaves the existing frozen tests untouched except where a pinning test must change in the same phase as the file it pins.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/notes/` contains the eight named SAA-C03 notes, and corpus loading plus search return cited chunks from the approved notes, docs, and README paths while skipping missing files. | 1, 2, 3, 4, 5, 6 | 1, 3 |
| `TutorAnswer` and its citation, evidence, and check-question shapes enforce the approved fields, domains, pillars, and limits; an answer validates only when its citations come from retrieved chunks and its node IDs come from the graph, with one retry and then `502` with nothing stored. | 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 27 | 2, 3 |
| Learner-only conversation routes create, list, and fetch conversations and post questions, returning stored answer JSON; another learner's conversation returns `404`, the admin receives `403`, and stored messages are returned oldest first. | 18, 19, 20, 21, 22, 24, 30 | 3 |
| Search works for learners and the admin, the daily tutor limit returns `429`, an unreachable LiteLLM returns `502`, and a missing store returns `503`. | 25, 26, 28, 29, 30 | 3 |
| Deployment provides the tutor environment settings, documents them in `docs/settings.md`, admits `aws-assist` to the LiteLLM NetworkPolicy, and includes the corpus files in the image context with the pinning tests updated. | 31, 32, 33, 34, 35 | 4 |
| The existing tests still pass. | 36 | 1-4 |

## Phase 1: Curated notes and corpus search
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/notes/*.md, aws-assist-ui/corpus.py, tests/test_aws_assist_ui_corpus.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_deploy.py, tests/test_litellm_gateway.py -->

**Goal:** The eight approved notes exist and `corpus.load`/`corpus.search` return BM25-ranked chunks from existing approved paths while ignoring missing files.

**Changes:**
- `aws-assist-ui/notes/vpc-networking.md`: first lines `# VPC Networking` and `Domain: secure`; sections `## VPC and Subnets`, `## Route Tables and NAT Gateways`, `## Security Groups and Network ACLs`, `## This Cluster`.
- `aws-assist-ui/notes/load-balancing.md`: first lines `# Load Balancing` and `Domain: resilient`; sections `## Elastic Load Balancing`, `## Target Groups and Health Checks`, `## This Cluster`.
- `aws-assist-ui/notes/eks-and-iam.md`: first lines `# EKS and IAM` and `Domain: secure`; sections `## EKS Control Plane and Nodes`, `## IAM Roles for Service Accounts`, `## This Cluster`.
- `aws-assist-ui/notes/storage-ebs-s3.md`: first lines `# Storage: EBS and S3` and `Domain: resilient`; sections `## EBS Volumes`, `## S3 Buckets and Policies`, `## This Cluster`.
- `aws-assist-ui/notes/ecr-and-images.md`: first lines `# ECR and Images` and `Domain: performant`; sections `## ECR Repositories`, `## Image Lifecycle`, `## This Cluster`.
- `aws-assist-ui/notes/cost.md`: first lines `# Cost` and `Domain: cost`; sections `## Cost Drivers`, `## Savings Plans and Spot`, `## This Cluster`.
- `aws-assist-ui/notes/resilience.md`: first lines `# Resilience` and `Domain: resilient`; sections `## Multi-AZ Design`, `## Backups and Recovery`, `## This Cluster`.
- `aws-assist-ui/notes/well-architected.md`: first lines `# Well-Architected` and `Domain: resilient`; sections `## Operational Excellence`, `## Reliability and Security`, `## This Cluster`.
- Each note has at least one prose paragraph under every `##` heading and uses this cluster as the example in `## This Cluster`.
- `aws-assist-ui/corpus.py`: create `@dataclass(frozen=True) class Chunk` with `chunk_id: str`, `source: str`, `text: str`; constants `TOKEN_RE = re.compile(r"[a-z0-9]+")`, `K1 = 1.2`, `B = 0.75`.
- `aws-assist-ui/corpus.py`: `def _slug(heading: str) -> str` returns `re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")`.
- `aws-assist-ui/corpus.py`: `def load(root: Path) -> list[Chunk]` reads exactly `aws-assist-ui/notes/*.md`, `docs/*.md`, `README.md`, `aws-assist-ui/README.md`, and `pod-inspector/README.md` under `root`, sorted by POSIX relative path; missing paths are skipped with `Path.exists()`/`glob`.
- `aws-assist-ui/corpus.py`: for each existing file, split at each line matching `^## (.+)$`; the chunk text starts at the `## ` heading line and runs to the next `## ` heading or EOF; `source` is `path.relative_to(root).as_posix()`; `chunk_id` is `f"{source}#{_slug(heading)}"`.
- `aws-assist-ui/corpus.py`: `def search(chunks: list[Chunk], q: str, k: int = 6) -> list[dict]` tokenises lower-case text with `TOKEN_RE`, computes BM25 with `K1=1.2`, `B=0.75`, `idf = math.log(1 + (N - df + 0.5) / (df + 0.5))`, omits zero scores, sorts by `(-score, chunk_id)`, returns at most `k` dicts with exactly `chunk_id`, `source`, `text`, `score`.
- `tests/test_aws_assist_ui_corpus.py`: new tests described below.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_corpus.py`, `test_notes_are_the_eight_curated_files`: asserts `sorted(p.name for p in Path("aws-assist-ui/notes").glob("*.md"))` equals the eight names; each file's first line starts `# `, contains a `Domain: ` line, and has at least two `## ` headings.
- [ ] `tests/test_aws_assist_ui_corpus.py`, `test_load_reads_only_existing_corpus_paths`: uses `tmp_path`, creates only one note and one `docs/` file, calls `load(tmp_path)`, asserts the returned sources are only those files and missing README paths do not raise.
- [ ] `tests/test_aws_assist_ui_corpus.py`, `test_load_splits_chunks_on_h2_and_slugs_ids`: creates `aws-assist-ui/notes/vpc-networking.md` with `## First Heading` and `## Second: Heading?`; asserts chunk ids `aws-assist-ui/notes/vpc-networking.md#first-heading` and `aws-assist-ui/notes/vpc-networking.md#second-heading`, and each `text` starts with its `## ` heading.
- [ ] `tests/test_aws_assist_ui_corpus.py`, `test_search_returns_bm25_ranked_results`: builds `Chunk` objects, searches `"vpc subnet"` with `k=2`, asserts at most two results, descending `score`, exact result keys `{"chunk_id", "source", "text", "score"}`, and the expected best `chunk_id`.
- [ ] `tests/test_aws_assist_ui_corpus.py`, `test_search_omits_zero_score_chunks`: searches a tokenless query and a missing term, asserts `[]` in both cases.
- [ ] No additional observable check: the pytest file above proves every change in this phase.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_corpus.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Tutor models and message listing
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/models.py, aws-assist-ui/store.py, tests/test_aws_assist_ui_tutor_models.py, tests/test_aws_assist_ui_store_messages.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_deploy.py, tests/test_litellm_gateway.py, tests/test_aws_assist_ui_corpus.py -->

**Goal:** `TutorAnswer` and its nested models accept only the approved shapes, and both stores list a learner's conversation messages oldest first.

**Changes:**
- `aws-assist-ui/models.py`: add `from typing import Literal`; add `ArchitectLensKey = Literal["operational-excellence", "security", "reliability", "performance-efficiency", "cost-optimization", "sustainability"]`.
- `aws-assist-ui/models.py`: add `class Citation(BaseModel)` with `chunk_id: str`, `source: str`.
- `aws-assist-ui/models.py`: add `class ClusterEvidence(BaseModel)` with `node_id: str`, `why: str`.
- `aws-assist-ui/models.py`: add `class CheckQuestion(BaseModel)` with `question: str`, `options: list[str] = Field(min_length=4, max_length=4)`, `answer_index: int = Field(ge=0, le=3)`, `explanation: str`.
- `aws-assist-ui/models.py`: add `class TutorAnswer(BaseModel)` with `schema_version: Literal["1"]`, `services: list[str] = Field(min_length=1)`, `summary: str = Field(max_length=600)`, `key_concepts: list[str] = Field(min_length=2, max_length=6)`, `in_this_cluster: list[ClusterEvidence]`, `architect_lens: dict[ArchitectLensKey, str]`, `exam_domain: Literal["secure", "resilient", "performant", "cost"]`, `common_traps: list[str]`, `check: CheckQuestion | None = None`, `citations: list[Citation] = Field(min_length=1)`, `confidence: Literal["high", "medium", "low"]`.
- `aws-assist-ui/store.py`: add `def list_messages(self, learner_id: int, conversation_id: UUID) -> list[Message]` to `Store` and raise `NotImplementedError`.
- `aws-assist-ui/store.py`: `MemoryStore.list_messages` first checks `self.get_conversation(learner_id, conversation_id) is not None`; if not, returns `[]`; otherwise filters the existing in-memory message collection used by `add_message` to that `conversation_id` and returns it in insertion order (oldest first).
- `aws-assist-ui/store.py`: `PostgresStore.list_messages` executes `SELECT m.* FROM messages m JOIN conversations c ON c.id = m.conversation_id WHERE c.id = %s AND c.learner_id = %s ORDER BY m.created_at ASC, m.id ASC`; maps rows with the same row-to-`Message` mapping used by `add_message`'s `RETURNING` result.
- `tests/test_aws_assist_ui_tutor_models.py` and `tests/test_aws_assist_ui_store_messages.py`: new tests described below.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_tutor_models.py`, `test_tutor_answer_accepts_minimum_valid_payload`: validates a payload with `schema_version="1"`, one service, summary under 600 chars, two key concepts, one citation, `exam_domain="secure"`, `confidence="high"`, and omitted `check`; asserts it validates and `check is None`.
- [ ] `tests/test_aws_assist_ui_tutor_models.py`, `test_tutor_answer_rejects_invalid_limits_and_enums`: parametrised cases reject `schema_version="2"`, empty `services`, summary over 600 chars, `key_concepts` length 1 and 7, empty `citations`, `exam_domain="network"`, `confidence="certain"`, and an unknown `architect_lens` key; each uses `pytest.raises(ValidationError)`.
- [ ] `tests/test_aws_assist_ui_tutor_models.py`, `test_check_question_requires_four_options_and_index_range`: accepts four options with index 0 and 3; rejects three or five options, missing fields, and index -1 or 4.
- [ ] `tests/test_aws_assist_ui_tutor_models.py`, `test_citation_and_cluster_evidence_require_fields`: rejects `Citation` without `chunk_id` or `source`, and `ClusterEvidence` without `node_id` or `why`.
- [ ] `tests/test_aws_assist_ui_store_messages.py`, `test_memory_store_list_messages_oldest_first`: creates a `MemoryStore`, learner, conversation, and two messages with `add_message`; asserts `list_messages` returns the two message ids in insertion order.
- [ ] `tests/test_aws_assist_ui_store_messages.py`, `test_memory_store_list_messages_returns_empty_for_other_learner`: creates two learners and one conversation for the second; asserts the first learner's `list_messages` returns `[]`.
- [ ] `tests/test_aws_assist_ui_store_messages.py`, `test_postgres_list_messages_sql_is_oldest_first`: uses `inspect.getsource(PostgresStore.list_messages)` and asserts it contains `JOIN conversations`, `c.learner_id = %s`, and `ORDER BY m.created_at ASC, m.id ASC`; no database or network is used.
- [ ] No additional observable check: the pytest files above prove every change in this phase.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_tutor_models.py tests/test_aws_assist_ui_store_messages.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Tutor pipeline and learner API routes
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/tutor.py, aws-assist-ui/app.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py, tests/test_aws_assist_ui_tutor_models.py, tests/test_aws_assist_ui_store_messages.py, tests/test_aws_assist_ui_corpus.py, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_deploy.py, tests/test_litellm_gateway.py -->

**Goal:** A learner can create and read their own conversations, post a question through the validated tutor pipeline, list messages oldest first, and search; admin and failure paths return the specified statuses without storing anything.

**Changes:**
- `aws-assist-ui/tutor.py`: add `class TutorInvalid(Exception)`, `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v1"`, and `SYSTEM_PROMPT = "aws-assist-tutor-v1: answer as a SAA-C03 tutor. Use only the retrieved chunks and cluster graph. Return TutorAnswer JSON."`.
- `aws-assist-ui/tutor.py`: add `def ask(question: str, mode: str, history: list[Message], chunks: list[Chunk], graph: dict, llm: Callable[[dict], dict]) -> tuple[TutorAnswer, dict]`.
- `aws-assist-ui/tutor.py`: flatten `graph.get("graphs", [])` into `all_nodes`; compute `all_node_ids = {node["id"] for node in all_nodes}`; prompt nodes are the first 150 compact dicts with exactly `id`, `kind`, `label`, `flags` (default `[]`).
- `aws-assist-ui/tutor.py`: build the request body with `messages` beginning `{"role": "system", "content": SYSTEM_PROMPT + "\nMode: " + mode + "\nRetrieved chunks:\n" + json.dumps([...]) + "\nGraph nodes:\n" + json.dumps(nodes)}`; append the last six history turns as `{"role": "user", "content": turn.question}` and `{"role": "assistant", "content": turn.answer.get("summary", "") if isinstance(turn.answer, dict) else getattr(turn.answer, "summary", "")}`; append `{"role": "user", "content": question}`; set `temperature` to `0`; set `response_format` to `{"type": "json_schema", "json_schema": {"name": "TutorAnswer", "schema": TutorAnswer.model_json_schema()}}`.
- `aws-assist-ui/tutor.py`: call `llm(body)`, read `choices[0].message.content`, parse it as JSON when it is a string, validate with `TutorAnswer.model_validate`; collect validation errors for any citation `chunk_id` not in the retrieved chunk ids, any citation `source` not matching that chunk's source, and any `in_this_cluster` `node_id` not in `all_node_ids`.
- `aws-assist-ui/tutor.py`: on first invalid answer, call `llm` once more with the original messages plus an assistant message containing the raw content and a user message containing `Validation failed:\n- ...` for each error; on a second invalid answer raise `TutorInvalid`; on success return `(answer, response.get("usage", {}))`.
- `aws-assist-ui/app.py`: add `Settings` fields at the end with defaults: `litellm_url: str = ""`, `litellm_api_key: str = ""`, `tutor_model: str = "summary"`, `tutor_daily_limit: int = 50`; `load_settings(env)` reads `LITELLM_URL`, `LITELLM_API_KEY`, `TUTOR_MODEL`, and parses `TUTOR_DAILY_LIMIT` with default `50`.
- `aws-assist-ui/app.py`: add module constant `APP_CORPUS = Path("/app/corpus")` and `def _corpus_root() -> Path` returning `APP_CORPUS` when it is a directory, otherwise `Path(__file__).resolve().parent.parent`.
- `aws-assist-ui/app.py`: add `class TutorUnavailable(Exception)` and `def _litellm_post(settings: Settings, learner_name: str, body: dict) -> dict` that raises `TutorUnavailable` when `litellm_url` is empty, copies `body`, sets `model=settings.tutor_model` and `user=f"learner:{learner_name}"`, POSTs JSON to `settings.litellm_url.rstrip("/") + "/v1/chat/completions"` with `Content-Type: application/json`, `Authorization: Bearer <settings.litellm_api_key>`, timeout 120; catches `urllib.error.URLError`, `TimeoutError`, `OSError`, and `json.JSONDecodeError` and raises `TutorUnavailable`.
- `aws-assist-ui/app.py`: in `make_handler`, load `chunks = corpus.load(_corpus_root())` once and reuse the existing graph cache path used by `GET /api/graph` as a local `get_graph()`; when `collect is None`, `get_graph()` returns `{"graphs": []}`.
- `aws-assist-ui/app.py`: extend route dispatch before the default 405/404 handling with `GET /api/search`, `POST /api/conversations`, `GET /api/conversations`, `GET /api/conversations/<uuid>`, and `POST /api/conversations/<uuid>/messages`.
- `aws-assist-ui/app.py`: conversation and message route handlers return `503` with `{"error": "database is not configured"}` when `store is None`; otherwise authenticate with `authenticate(settings, store, self.headers.get("Authorization"))`, return `401` when invalid, and return `403` with `{"error": "admin cannot use learner routes"}` when `auth.admin`.
- `aws-assist-ui/app.py`: `POST /api/conversations` reads `{"mode": str, "title"?: str, "node_id"?: str}`, defaults `title` to `""`, rejects non-string values with `400`, calls `store.create_conversation(learner.id, mode, title, node_id)`, catches `ValueError` from mode validation as `400`, and returns `201` with `conversation.model_dump(mode="json")`.
- `aws-assist-ui/app.py`: `GET /api/conversations` returns `200` with `[c.model_dump(mode="json") for c in store.list_conversations(learner.id)]`.
- `aws-assist-ui/app.py`: `GET /api/conversations/<uuid>` parses `uuid.UUID`; invalid UUID or `store.get_conversation(learner.id, id) is None` returns `404`; otherwise returns `{"conversation": conversation.model_dump(mode="json"), "messages": [m.model_dump(mode="json") for m in store.list_messages(learner.id, id)]}`.
- `aws-assist-ui/app.py`: `POST /api/conversations/<uuid>/messages` checks ownership first (`404`), then validates `question` is a string of length 1-2000 (`400`), then `store.questions_today(learner.id) >= settings.tutor_daily_limit` (`429`), then calls `tutor.ask(question, conversation.mode, store.list_messages(...), chunks, get_graph(), lambda body: _litellm_post(settings, learner.name, body))`; catches `TutorInvalid` as `502 {"error": "the tutor's answer did not validate"}` and `TutorUnavailable` as `502 {"error": "the tutor is unavailable"}`.
- `aws-assist-ui/app.py`: on a successful answer, measure `latency_ms` with `time.monotonic()`, call `store.add_message(learner.id, conversation_id, question, answer.model_dump(mode="json"), int(answer.schema_version), settings.tutor_model, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), latency_ms)`, and return `201 {"message": message.model_dump(mode="json")}`.
- `aws-assist-ui/app.py`: `GET /api/search?q=&k=` authenticates learner or admin, parses `q` default `""`, parses `k` default `6` with invalid integer as `400`, calls `corpus.search(chunks, q, k=k)`, and returns `200 {"results": results}`.
- `tests/test_aws_assist_ui_tutor.py` and `tests/test_aws_assist_ui_tutor_routes.py`: new tests described below.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_tutor.py`, `test_ask_builds_body_and_returns_valid_answer`: uses `Chunk("c1", "aws-assist-ui/notes/vpc-networking.md", "VPC text")`, a graph with 151 nodes including `i-123`, eight `types.SimpleNamespace(question=..., answer={"summary": ...})` turns, and a fake `llm` that records `body` and returns a valid `TutorAnswer` with citation `c1` and node `i-123`; asserts one call, `temperature == 0`, `response_format == {"type": "json_schema", "json_schema": {"name": "TutorAnswer", "schema": TutorAnswer.model_json_schema()}}`, `"aws-assist-tutor-v1"` in the system content, `c1` in the system content, only the last six turn questions are present, `i-123` is present and the 151st node is absent, and the returned answer/usage match.
- [ ] `tests/test_aws_assist_ui_tutor.py`, `test_ask_retries_once_with_validation_errors`: fake returns an invalid citation first and a valid answer second; asserts two calls, the second body contains `"Validation failed"` and the invalid chunk id, and returns the valid answer with the second usage.
- [ ] `tests/test_aws_assist_ui_tutor.py`, `test_ask_raises_tutor_invalid_after_two_invalid_answers`: fake always returns an invalid citation; asserts `pytest.raises(TutorInvalid)` and exactly two calls.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_corpus_root_prefers_app_corpus_and_falls_back_to_repo_root`: monkeypatches `app.APP_CORPUS` to an existing `tmp_path` and asserts `app._corpus_root() == tmp_path`; monkeypatches it to a missing path and asserts the repository-root fallback.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_create_list_get_conversation_and_messages_oldest_first`: starts a `ThreadingHTTPServer` fixture with `app.Settings(token="admin-secret", litellm_url="http://litellm", litellm_api_key="key", tutor_model="summary", tutor_daily_limit=50)`, `MemoryStore`, a temporary corpus, and injected `collect`; creates a conversation, lists it, posts two questions with a fake `app._litellm_post`, asserts `201`/`201`, `answer == TutorAnswer.model_dump(mode="json")`, `schema_version == 1`, and fetched messages are oldest first. Fixture teardown calls `httpd.shutdown()`, `httpd.server_close()`, and `thread.join()`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_other_learners_conversation_returns_404_and_admin_403`: creates a learner conversation and asserts another learner gets `404` on `GET /api/conversations/<uuid>` and `POST .../messages`; admin auth gets `403` on create, list, fetch, and post-message learner routes.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_missing_store_returns_503`: starts the fixture with `store=None`; asserts conversation and message routes return `503`.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_question_length_validation_returns_400_and_stores_nothing`: posts `""` and `"x" * 2001`; asserts `400` and no messages.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_daily_limit_returns_429_without_llm`: monkeypatches `store.questions_today` to return `1` with limit `1`; asserts `429`, fake LLM call count unchanged, and no messages.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_unreachable_llm_returns_502_and_stores_nothing`: monkeypatches `app._litellm_post` to raise `app.TutorUnavailable`; asserts `502` and no messages.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_invalid_tutor_answer_returns_502_specific_error`: fake LLM returns an invalid answer twice; asserts `502` with body `{"error": "the tutor's answer did not validate"}` and no messages.
- [ ] `tests/test_aws_assist_ui_tutor_routes.py`, `test_search_works_for_learner_and_admin`: learner and admin `GET /api/search?q=vpc` return `200 {"results": [...]}`; admin is allowed; a tokenless query returns `200 {"results": []}`.
- [ ] No additional observable check: the pytest files above prove every route and failure path in this phase.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_tutor_models.py tests/test_aws_assist_ui_store_messages.py tests/test_aws_assist_ui_tutor.py tests/test_aws_assist_ui_tutor_routes.py tests/test_aws_assist_ui_app.py tests/test_aws_assist_ui_learners.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Deployment, image context, docs, and network policy
<!-- phase: 4 -->
<!-- targets: .dockerignore, aws-assist-ui/Dockerfile, aws-assist-ui/deploy/aws-assist-ui.yaml, docs/settings.md, litellm/deploy/litellm.yaml, tests/test_aws_assist_ui_tutor_deploy.py, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_image.py, tests/test_litellm_gateway.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/models.py, aws-assist-ui/corpus.py, aws-assist-ui/tutor.py, aws-assist-ui/store.py, tests/test_aws_assist_ui_corpus.py, tests/test_aws_assist_ui_tutor_models.py, tests/test_aws_assist_ui_store_messages.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_learners.py, tests/test_aws_assist_ui_store.py -->

**Goal:** The deployed UI receives the four tutor settings, the LiteLLM policy admits `aws-assist`, the image contains the corpus at `/app/corpus`, and the pinning tests assert the new deployment and image context.

**Changes:**
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: add env entries `LITELLM_URL` value `http://litellm.llm.svc.cluster.local:4000`, `LITELLM_API_KEY` `valueFrom.secretKeyRef` `name: aws-assist-ui` `key: token`, `TUTOR_MODEL` value `summary`, and `TUTOR_DAILY_LIMIT` value `"50"`.
- `docs/settings.md`: add one table row for each of `LITELLM_URL`, `LITELLM_API_KEY`, `TUTOR_MODEL`, and `TUTOR_DAILY_LIMIT`, using the existing table columns and the values/defaults above; state that `LITELLM_API_KEY` comes from Secret `aws-assist-ui` key `token`.
- `litellm/deploy/litellm.yaml`: in NetworkPolicy `litellm`, add a third ingress `from` entry with `namespaceSelector.matchLabels.kubernetes.io/metadata.name: aws-assist`; do not label the `aws-assist` namespace with `app.kubernetes.io/part-of: gco-dev`.
- `aws-assist-ui/Dockerfile`: add `COPY docs/ /app/corpus/docs/`, `COPY README.md /app/corpus/README.md`, `COPY aws-assist-ui/README.md /app/corpus/aws-assist-ui/README.md`, `COPY aws-assist-ui/notes/ /app/corpus/aws-assist-ui/notes/`, and `COPY pod-inspector/README.md /app/corpus/pod-inspector/README.md`.
- `.dockerignore`: keep the existing allow lines and add `!docs/`, `!README.md`, and `!pod-inspector/README.md`.
- `tests/test_aws_assist_ui_tutor_deploy.py`: new text-reading tests described below.
- `tests/test_aws_assist_ui_deploy.py`: update `test_aws_assist_ui_deployment_env_and_command` to assert the four new env entries and `test_settings_doc_rows_and_allowed_users` to assert the four new `docs/settings.md` rows.
- `tests/test_aws_assist_ui_image.py`: update `test_dockerfile_uses_pinned_base_and_copies_runtime_files` to assert the five new `COPY` lines and `test_dockerignore_allows_only_image_context` to assert the three new allow lines.
- `tests/test_litellm_gateway.py`: update the expected namespace-selector count for NetworkPolicy `litellm` from 2 to 3 and assert the selectors include `aws-assist`.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_tutor_deploy.py`, `test_deployment_sets_tutor_env`: reads `aws-assist-ui/deploy/aws-assist-ui.yaml` as text and asserts `LITELLM_URL`, `http://litellm.llm.svc.cluster.local:4000`, `LITELLM_API_KEY`, `name: aws-assist-ui`, `key: token`, `TUTOR_MODEL`, `summary`, `TUTOR_DAILY_LIMIT`, and `"50"` appear in the expected env block.
- [ ] `tests/test_aws_assist_ui_tutor_deploy.py`, `test_settings_doc_has_tutor_rows`: reads `docs/settings.md` and asserts each of `LITELLM_URL`, `LITELLM_API_KEY`, `TUTOR_MODEL`, and `TUTOR_DAILY_LIMIT` appears in a table row.
- [ ] `tests/test_aws_assist_ui_tutor_deploy.py`, `test_litellm_policy_admits_aws_assist`: reads `litellm/deploy/litellm.yaml` and asserts `kubernetes.io/metadata.name: aws-assist` appears inside the `litellm` NetworkPolicy.
- [ ] `tests/test_aws_assist_ui_tutor_deploy.py`, `test_image_context_includes_corpus_paths`: reads `aws-assist-ui/Dockerfile` and asserts the five `/app/corpus/...` COPY lines; reads `.dockerignore` and asserts `!docs/`, `!README.md`, and `!pod-inspector/README.md`.
- [ ] `tests/test_aws_assist_ui_deploy.py`, updated `test_aws_assist_ui_deployment_env_and_command` and `test_settings_doc_rows_and_allowed_users`: prove the manifest env block and settings-doc rows are pinned by the existing deployment tests.
- [ ] `tests/test_aws_assist_ui_image.py`, updated `test_dockerfile_uses_pinned_base_and_copies_runtime_files` and `test_dockerignore_allows_only_image_context`: prove the Dockerfile and `.dockerignore` pinning tests now expect the corpus context.
- [ ] `tests/test_litellm_gateway.py`, updated namespace-selector count test: proves NetworkPolicy `litellm` has exactly 3 namespace selectors and includes `aws-assist`.
- [ ] No additional observable check: the pytest files above prove every deployment, docs, image-context, and network-policy change in this phase.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_tutor_deploy.py tests/test_aws_assist_ui_deploy.py tests/test_aws_assist_ui_image.py tests/test_litellm_gateway.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Corpus chunk ids or heading slugs differ from the tests, which would break search citations; Phase 1’s `test_load_splits_chunks_on_h2_and_slugs_ids` catches this before routes depend on it.
- Pydantic constraints are too loose or too tight, especially `architect_lens` keys and `CheckQuestion.options`; Phase 2’s model tests catch this.
- The tutor retry body does not contain the validation errors or calls `llm` more than twice; Phase 3’s `test_ask_retries_once_with_validation_errors` and `test_ask_raises_tutor_invalid_after_two_invalid_answers` catch this.
- `tutor.ask` validates node ids against the compact 150-node prompt instead of the full graph, or vice versa; Phase 3’s body test and route tests use a graph larger than the prompt cap to catch a mistake.
- New app routes break existing 405/authentication tests; Phase 3’s Verify block runs `tests/test_aws_assist_ui_app.py` and `tests/test_aws_assist_ui_learners.py`.
- Missing-store handling is ordered after auth, so a no-store call returns 401 instead of 503; Phase 3’s `test_missing_store_returns_503` catches this.
- Daily-limit and LLM-failure paths store a message before raising; Phase 3’s `test_daily_limit_returns_429_without_llm`, `test_unreachable_llm_returns_502_and_stores_nothing`, and `test_invalid_tutor_answer_returns_502_specific_error` assert no stored messages.
- Adding env vars breaks the existing deployment env pinning test; Phase 4 updates and runs `tests/test_aws_assist_ui_deploy.py`.
- Changing `.dockerignore` or the Dockerfile breaks image pinning; Phase 4 updates and runs `tests/test_aws_assist_ui_image.py`.
- Adding the `aws-assist` namespace selector leaves `tests/test_litellm_gateway.py` expecting 2 selectors; Phase 4 updates that count and runs the test.

## Open questions
- `corpus.Chunk` fields are assumed to be `chunk_id`, `source`, and `text`, as recorded in the spec’s open questions.
- The heading slug is assumed to be lower-case heading text with runs of non-alphanumeric characters replaced by `-` and trimmed.
- `tutor.ask` history is assumed to expose `question` and `answer`; the plan reads the answer summary from `answer["summary"]` or `answer.summary`. The route supplies `list[Message]`, and the unit tests use `types.SimpleNamespace` so no unknown `Message` fields are required.
- The injected `llm` is assumed to return LiteLLM/OpenAI chat-completions JSON; usage is assumed to be a dict with optional `prompt_tokens` and `completion_tokens`, defaulting to `0`.
- `Settings` attribute names are assumed to be `litellm_url`, `litellm_api_key`, `tutor_model`, and `tutor_daily_limit`, as recorded in the spec’s open questions.
- An omitted conversation `title` is assumed to be the empty string, and `mode` continues to be validated by the existing store validation.
- `GET /api/search` with an omitted `k` uses `6`; an empty or tokenless `q` returns `{"results": []}`; a non-integer `k` is assumed to be `400`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/039-aws-assist-tutor-piece-3-tutor/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/039-aws-assist-tutor-piece-3-tutor`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

