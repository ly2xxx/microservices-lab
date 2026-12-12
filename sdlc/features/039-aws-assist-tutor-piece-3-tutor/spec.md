<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-3@2a6cb91 -->
## Summary
This change adds the AWS Assist Tutor API: eight curated SAA-C03 notes, corpus loading and BM25 search, the `TutorAnswer` model family, and validated tutor answers with citations and cluster evidence. Learners can create and read their own conversations and post questions, while the admin can use search but is refused on learner-only routes. Deployment gains the tutor environment settings, LiteLLM network admission, and image context for the corpus.

## Behaviour
1. Given the working tree, when `aws-assist-ui/notes/` is inspected, then it contains the eight named files `vpc-networking.md`, `load-balancing.md`, `eks-and-iam.md`, `storage-ebs-s3.md`, `ecr-and-images.md`, `cost.md`, `resilience.md`, `well-architected.md`, each starting with `# <title>` and containing a `Domain: <domain>` line and `##` sections.
2. Given a root containing any subset of `aws-assist-ui/notes/*.md`, `docs/*.md`, `README.md`, `aws-assist-ui/README.md`, and `pod-inspector/README.md`, when `corpus.load(root)` is called, then it reads only those paths that exist and skips missing ones without error.
3. Given a readable corpus file with `## ` headings, when `corpus.load(root)` returns its chunks, then each chunk is split at `## ` and has id `<relative path>#<heading-slug>`.
4. Given chunks and a query, when `corpus.search(chunks, q, k=6)` is called, then it returns BM25-ranked results with `k1=1.2`, `b=0.75`, tokens lower-cased and matched with `[a-z0-9]+`, best first, at most `k`, each with `chunk_id`, `source`, `text`, `score`.
5. Given a query whose tokens match no chunk, when `corpus.search` is called, then zero-score chunks are omitted and the result is an empty list.
6. Given `/app/corpus` exists, when the app loads the corpus, then it uses `/app/corpus`; given `/app/corpus` does not exist, then it uses the repository root.
7. Given a `TutorAnswer` payload, when validated, then `schema_version` is exactly `"1"`, `services` has at least one item, `summary` is at most 600 characters, `key_concepts` has 2-6 items, `citations` has at least one item, and `check` may be omitted.
8. Given a `TutorAnswer` payload, when `exam_domain` is validated, then only `secure`, `resilient`, `performant`, and `cost` are accepted.
9. Given a `TutorAnswer` payload, when `architect_lens` is validated, then its keys are limited to `operational-excellence`, `security`, `reliability`, `performance-efficiency`, `cost-optimization`, and `sustainability`.
10. Given a `TutorAnswer` payload, when `confidence` is validated, then only `high`, `medium`, and `low` are accepted.
11. Given a `CheckQuestion`, when validated, then it has `question`, exactly four `options`, `answer_index` from 0 to 3, and `explanation`; missing fields or a different option count fail.
12. Given a `Citation`, when validated, then it has `chunk_id` and `source`; missing fields fail.
13. Given a `ClusterEvidence`, when validated, then it has `node_id` and `why`; missing fields fail.
14. Given chunks, a graph, history of more than six turns, and a fake `llm` that captures its body, when `tutor.ask(...)` is called, then the body contains the versioned system prompt, retrieved chunks with ids, at most 150 graph nodes with `id/kind/label/flags`, only the last six turns as question and summary, temperature 0, and `response_format` derived from `TutorAnswer.model_json_schema()`.
15. Given a fake `llm` returning a `TutorAnswer` whose citation `chunk_id` values are retrieved chunk ids, whose citation `source` values match those chunks, and whose `in_this_cluster` `node_id` values are in the graph, when `tutor.ask(...)` is called, then it returns the validated `TutorAnswer` and usage tuple and calls `llm` once.
16. Given a fake `llm` returning an answer with a citation not in the retrieved chunks or an `in_this_cluster` `node_id` not in the graph, when `tutor.ask(...)` is called, then it calls `llm` once more with the validation errors.
17. Given a fake `llm` returning an invalid answer twice, when `tutor.ask(...)` is called, then it raises `TutorInvalid`.
18. Given an authenticated learner and a store, when `POST /api/conversations` is sent with `{"mode", "title"?, "node_id"?}`, then it returns 201 with the stored `Conversation`.
19. Given an authenticated learner and a store, when `GET /api/conversations` is called, then it returns only that learner's conversations.
20. Given an authenticated learner and their own conversation, when `GET /api/conversations/<uuid>` is called, then it returns `{"conversation", "messages"}` with messages oldest first.
21. Given an authenticated learner and another learner's conversation, when `GET /api/conversations/<uuid>` or `POST /api/conversations/<uuid>/messages` is called, then it returns 404.
22. Given an authenticated learner, their own conversation, and a question of 1-2000 characters, when `POST /api/conversations/<uuid>/messages` is called, then it returns 201 `{"message"}` whose `answer` is the validated `TutorAnswer.model_dump(mode="json")` and whose `schema_version` is 1.
23. Given an authenticated learner and a question that is empty or longer than 2000 characters, when `POST /api/conversations/<uuid>/messages` is called, then it returns 400 and stores nothing.
24. Given the admin token and a configured store, when any learner-only conversation route is called, then it returns 403.
25. Given a learner whose `questions_today(learner_id)` is at or above `TUTOR_DAILY_LIMIT`, when `POST /api/conversations/<uuid>/messages` is called, then it returns 429, does not call `llm`, and stores nothing.
26. Given the LLM is unreachable or raises a connection error, when `POST /api/conversations/<uuid>/messages` is called, then it returns 502 and stores nothing.
27. Given `tutor.ask` raises `TutorInvalid`, when `POST /api/conversations/<uuid>/messages` is called, then it returns 502 with `{"error": "the tutor's answer did not validate"}` and stores nothing.
28. Given an authenticated learner or the admin, when `GET /api/search?q=&k=` is called, then it returns 200 `{"results"}` from `corpus.search` with the requested `k` (default 6).
29. Given a search query with no matching tokens, when `GET /api/search` is called, then it returns 200 `{"results": []}`.
30. Given the store is `None`, when any conversation or message route is called, then it returns 503.
31. Given the deployment manifest, when parsed, then it sets `LITELLM_URL` to `http://litellm.llm.svc.cluster.local:4000`, `LITELLM_API_KEY` from Secret `aws-assist-ui` key `token`, `TUTOR_MODEL` to `summary`, and `TUTOR_DAILY_LIMIT` to `50`.
32. Given `docs/settings.md`, when read, then it has a row for each of `LITELLM_URL`, `LITELLM_API_KEY`, `TUTOR_MODEL`, and `TUTOR_DAILY_LIMIT`.
33. Given the LiteLLM network policy, when parsed, then it admits namespace `aws-assist`, and `tests/test_litellm_gateway.py` expects the updated namespace-selector count.
34. Given the Dockerfile, when built, then it copies the corpus files to `/app/corpus/<same path>`, and `.dockerignore` allows `docs/`, `README.md`, and `pod-inspector/README.md`.
35. Given the image and Dockerfile pinning tests, when run, then `test_dockerignore_allows_only_image_context` and the Dockerfile test in `tests/test_aws_assist_ui_image.py` have been updated to the new context.
36. Given the full test suite, when run offline, then all existing tests pass.

## Interfaces
- **`aws-assist-ui/models.py`**
  - `class Citation(BaseModel)`: `chunk_id: str`, `source: str`.
  - `class ClusterEvidence(BaseModel)`: `node_id: str`, `why: str`.
  - `class CheckQuestion(BaseModel)`: `question: str`, `options: list[str]` with exactly 4 items, `answer_index: int` with value 0-3, `explanation: str`.
  - `class TutorAnswer(BaseModel)`: `schema_version: str` constrained to `"1"`, `services: list[str]` with at least 1 item, `summary: str` at most 600 characters, `key_concepts: list[str]` with 2-6 items, `in_this_cluster: list[ClusterEvidence]`, `architect_lens: dict[str, str]` whose keys are the six approved pillars, `exam_domain: str` in `secure|resilient|performant|cost`, `common_traps: list[str]`, `check: CheckQuestion | None = None`, `citations: list[Citation]` with at least 1 item, `confidence: str` in `high|medium|low`.
- **`aws-assist-ui/corpus.py`**
  - `Chunk` with `chunk_id: str`, `source: str`, `text: str` (exact `Chunk` field names are inferred from the approved search result keys; see Open questions).
  - `def load(root: Path) -> list[Chunk]`
  - `def search(chunks: list[Chunk], q: str, k: int = 6) -> list[dict]`, where each dict has `chunk_id`, `source`, `text`, `score`.
- **`aws-assist-ui/tutor.py`**
  - `class TutorInvalid(Exception)`
  - `def ask(question: str, mode: str, history: list[Message], chunks: list[Chunk], graph: dict, llm: Callable[[dict], dict]) -> tuple[TutorAnswer, dict]`
  - The injected `llm(body: dict) -> dict` returns parsed chat-completions JSON; `usage` is the returned usage data (exact shape not shown; see Open questions).
- **`aws-assist-ui/store.py`**
  - `Store.list_messages(self, learner_id: int, conversation_id: UUID) -> list[Message]`
  - `MemoryStore.list_messages(...)` and `PostgresStore.list_messages(...)` implement the same method and return messages oldest first.
- **`aws-assist-ui/app.py`**
  - `Settings` gains settings read from `LITELLM_URL`, `LITELLM_API_KEY`, `TUTOR_MODEL`, and `TUTOR_DAILY_LIMIT`; exact attribute names are not shown in the approved text (see Open questions).
  - `make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)` keeps its signature.
  - `POST /api/conversations` body `{"mode": str, "title"?: str, "node_id"?: str}` returns `201 Conversation`; admin `403`; missing store `503`.
  - `GET /api/conversations` returns `list[Conversation]` for the authenticated learner; admin `403`; missing store `503`.
  - `GET /api/conversations/<uuid>` returns `{"conversation": Conversation, "messages": list[Message]}`; another learner `404`; admin `403`; missing store `503`.
  - `POST /api/conversations/<uuid>/messages` body `{"question": str}` returns `201 {"message": Message}`; question length 1-2000; another learner `404`; admin `403`; missing store `503`; daily limit `429`; LLM unreachable `502`; invalid tutor answer `502 {"error": "the tutor's answer did not validate"}`.
  - `GET /api/search?q=&k=` returns `200 {"results": list[dict]}` for a learner or the admin.
- **Deployment and docs**
  - `aws-assist-ui/deploy/aws-assist-ui.yaml`: add env `LITELLM_URL`, `LITELLM_API_KEY` from Secret `aws-assist-ui` key `token`, `TUTOR_MODEL`, `TUTOR_DAILY_LIMIT`.
  - `litellm/deploy/litellm.yaml`: NetworkPolicy `litellm` admits namespace `aws-assist`.
  - `docs/settings.md`: add rows for `LITELLM_URL`, `LITELLM_API_KEY`, `TUTOR_MODEL`, `TUTOR_DAILY_LIMIT`.
  - `aws-assist-ui/Dockerfile` and `.dockerignore`: copy the corpus paths into `/app/corpus` and allow `docs/`, `README.md`, `pod-inspector/README.md`.

## Out of scope
- Embeddings, pgvector, or ingesting AWS documentation.
- Per-learner LiteLLM keys, TLS, and MCP tools that change the cluster.
- A tutor UI or any front-end workflow beyond the API behaviour above.
- New GitHub secrets or variables, new runtime dependencies, and any web framework.
- Changing workflow step names.

## Open questions
- The exact fields of `corpus.Chunk` are not shown; assumed `chunk_id`, `source`, and `text` because those are the approved search result keys.
- The `<heading-slug>` algorithm is not specified; assumed lower-case heading text with runs of non-alphanumeric characters replaced by hyphens and trimmed.
- The exact types for `tutor.ask` parameters `history` and `graph`, and the `usage` return shape, are not shown; assumed `history: list[Message]`, `graph` shaped like `graph.collect` output, and `usage: dict` from LiteLLM containing prompt and completion token counts.
- The exact `Settings` attribute names for the new environment variables are not shown; assumed `litellm_url`, `litellm_api_key`, `tutor_model`, and `tutor_daily_limit`.
- The default when `POST /api/conversations` omits `title`, and the allowed `mode` values, are not shown; assumed an omitted `title` is the empty string and `mode` continues to be validated by the existing store validation.
- The bounds and invalid-value behaviour for `GET /api/search?k=` are not specified; assumed missing `k` uses 6 and an empty or tokenless `q` returns an empty result list.
