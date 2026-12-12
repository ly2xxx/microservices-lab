# AWS assist tutor

A tutor inside `aws-assist-ui` for junior developers preparing for the AWS Solutions Architect Associate exam
(SAA-C03). A learner asks about an AWS component; the answer is always one validated Pydantic shape, grounded in
curated notes, the repository's own docs and the live diagram of this cluster, and every conversation is kept per
learner in Postgres, backed up to S3 across a destroy. A skeleton `aws-assist-mcp` server lets an admin's MCP
client use the same API. Built in 6 pieces, in order, merged into `epic/aws-assist-tutor`.

## Rules for every piece

- **One module, no web framework**: `aws-assist-ui/app.py` keeps `http.server`. Its only dependencies are
  `aws-assist-ui/requirements.txt` (exactly `pydantic==2.14.4`, `psycopg[binary]==3.3.9`); `aws-assist-mcp` adds
  `mcp==1.30.0` in its own `requirements.txt`. The root `requirements-dev.txt` `-r`-includes both, so the pipeline
  installs them for tests. No other package.
- **A learner is the tenant.** Every stored row carries `learner_id`; a learner never sees another learner's data
  (`404`, not `403`, for another learner's conversation). The admin is any user name + `ASSIST_UI_TOKEN` (today's
  login, the LiteLLM master key). Learner routes answer the admin `403`; admin routes answer learners `403`.
- **One answer shape**: the tutor's reply is always `models.TutorAnswer`, validated before it is stored or shown,
  stored as JSONB with its `schema_version`. Exam domains are SAA-C03's: `secure` 30, `resilient` 26,
  `performant` 24, `cost` 20 (percent weights).
- **Secrets**: learner tokens are `secrets.token_urlsafe(24)`, shown once, stored only as SHA-256 hex, compared with
  `hmac.compare_digest`. No script or log prints a token, a password or `DATABASE_URL`.
- **No new GitHub secrets or variables**: reuse `LITELLM_MASTER_KEY`, `S3_BUCKET`, `S3_AWS_REGION`. A new env name
  a manifest or workflow reads goes into `docs/settings.md` in the same piece (`tests/test_settings_doc.py`).
- **A phase that changes a file also updates every test that pins it** (see Facts), and never freezes such a test.
- **Tests read the working tree only**: never `git show`, a tag or a commit (a clone may not have them).
- **Tests**: pytest, offline: no Postgres, LiteLLM, AWS or Docker. Storage goes through `store.Store`;
  `store.MemoryStore` is the test double, and `PostgresStore`'s SQL is checked as text. LiteLLM is a local fake
  HTTP server or an injected callable. Shell scripts are tested with fake `kubectl`/`aws`/`docker` on `PATH`.
- **Page safety**: `index.html` stays one file with no CDN; model or learner text is only ever set with
  `textContent`, never `innerHTML`.
- **Workflow step names never change**; new steps are added. Every container keeps
  `runAsNonRoot`, `readOnlyRootFilesystem` and drops all capabilities.
- **Never in scope**: embeddings or pgvector, ingesting AWS documentation, per-learner LiteLLM keys, TLS, MCP tools
  that change the cluster.

## Facts the plan must not guess

Read from the code on 2026-12-10 (main at 5b37f21).

- `aws-assist-ui/app.py`: `make_handler(settings, page, collect=None)`, `ROUTES = ("/healthz", "/", "/api/graph")`,
  every non-GET is `405` (pinned by `test_non_get_returns_405` in `tests/test_aws_assist_ui_app.py`), JSON via
  `_send(status, payload)`, Basic auth any user + `settings.token`. Graph cached 60 s.
- `graph.collect(client, regions)` returns `{"generated", "regions", "graphs": [{"region", "nodes": [{"id", "kind",
  "label", "detail", "flags"}], "edges": [{"from", "to", "label"}], "errors"}]}`; kinds `internet`, `eip`,
  `instance`, `volume`, `nat_gateway`, `load_balancer`, `eks_cluster`, `k8s_service`; ids like `lb:<name>`,
  `svc:<namespace>/<name>`, `i:<instance-id>`.
- `aws-assist-ui/deploy/up.sh` ships `app.py`, `graph.py`, `index.html`, `pod-inspector/aws.py` in ConfigMap
  `aws-assist-ui-app`, Secret `aws-assist-ui` key `token`, `__CHECKSUM__`/`__REGIONS__` in
  `aws-assist-ui/deploy/aws-assist-ui.yaml`; image `python:3.13-alpine@sha256:9ef1…` (pinned by
  `test_aws_assist_ui_uses_pod_inspector_image`). Deployment, Service `aws-assist-ui`, namespace `aws-assist`.
- Deploy job: `VERSION: ${{ github.sha }}`; step `Login to Amazon ECR` (id `login-ecr`, output `registry`), then
  `Build images`, `Push images to ECR`, …, `Deploy LiteLLM gateway`, `Deploy pod inspector`, `Deploy AWS assist UI`.
  Destroy job: `Delete LiteLLM (releases its volume and load balancer)` comes before `Delete AWS assist UI (releases
  its load balancer)`. Workflow env has `S3_BUCKET`, `S3_AWS_REGION`.
- Terraform `ecr_repositories` default `["video-streaming", "s3-storage", "gco"]` (`terraform/variables.tf`);
  `aws_ecr_lifecycle_policy.gco` in `terraform/container-registry.tf` is the lifecycle pattern.
- Postgres: StatefulSet `litellm-db` in `llm` (`postgres:17-alpine`, superuser `litellm`, db `litellm`), Service
  `litellm-db.llm.svc.cluster.local:5432`. `gco-dev/deploy/db.sh` is the pattern: SQL to `psql` on stdin through
  `kubectl exec -i -n llm statefulset/litellm-db -c postgres`, a new password each `create`, prints only the URL.
  NetworkPolicy `litellm-db` admits pods `app: litellm` and namespaces labelled `app.kubernetes.io/part-of: gco-dev`;
  NetworkPolicy `litellm` (port 4000) admits `gco-dev` and `llm` namespaces.
- LiteLLM: `http://litellm.llm.svc.cluster.local:4000`, OpenAI-compatible `POST /v1/chat/completions`,
  `Authorization: Bearer <LITELLM_MASTER_KEY>`, model aliases `summary` and `scorecard-vision`; the reply text is
  `choices[0].message.content`; the request's `user` field records spend per end user. LiteLLM is optional: the
  deploy skips it without `LITELLM_MASTER_KEY`.
- Base image `python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`.
- `mcp==1.30.0`: `from mcp.server.fastmcp import FastMCP`; `@server.tool()`; `await server.list_tools()` (items
  have `.name`, `.inputSchema`); `await server.call_tool(name, args)` returns a list whose items' `.text` is JSON.
- Destroy-job order pins: `tests/test_gco_dev_sweep.py` (`Update kubeconfig for EKS (tolerate a missing cluster)` is
  directly followed by `Delete gco dev instances …`, then `Delete application resources …`), `tests/test_litellm_storage.py`
  (`Delete application resources …` directly followed by `Delete LiteLLM …`), `tests/test_pod_inspector_deploy.py`
  (`Delete pod inspector …` directly after `Delete LiteLLM …`), `tests/test_eks_cleanup.py` (order only).
- Tests that pin the LiteLLM network policies: `tests/test_litellm_db.py` asserts NetworkPolicy `litellm-db`'s
  ingress has exactly one `namespaceSelector` (the gco-dev one); `tests/test_litellm_gateway.py` asserts NetworkPolicy
  `litellm` has exactly two (`gco-dev`, `llm`); `tests/test_gco_dev_checkpoint_db.py` reads `litellm-db`'s `from` list.
  Admitting `aws-assist` changes those counts, so the phase that adds it updates them. Never label `aws-assist` with
  `app.kubernetes.io/part-of: gco-dev` (the gco dev sweep deletes namespaces with that label).
- `aws-assist-ui/index.html`: one `<script>` with pure functions (`layout`, `neighbours`, `graphForRegion`,
  `subtitle`) that `tests/test_aws_assist_ui_app.py` runs under `node -e` (helper `_node(extra)`; CI has node), then
  the page code (`$ = id => document.getElementById(id)`, `selectNode(id)` fills `#detail-body`, `current` is the
  shown region's graph). `test_index_html_has_no_cdn_no_innerhtml_and_uses_textcontent` forbids `innerHTML`.
- The pipeline's test environment installs a root `requirements-dev.txt`; otherwise only pytest (`yaml` is absent;
  tests use `pytest.importorskip("yaml")`).

## Done

- **Piece 1** (PR #288): `aws-assist-ui/Dockerfile` (base above, `/app`, `USER 65534`), `aws-assist-ui/requirements.txt`,
  root `requirements-dev.txt`, root `.dockerignore` (`*`, `!aws-assist-ui/`, `!pod-inspector/aws.py`: a new file
  outside them needs a line), `aws-assist-ui/deploy/build-image.sh`; ECR repository `aws-assist-ui` (newest 10); deploy
  step `Build and push AWS assist UI image` sets `AWS_ASSIST_UI_IMAGE`, passed in `Deploy AWS assist UI`'s `env`;
  `up.sh` requires it and substitutes `__IMAGE__` (no ConfigMap). The Secret `aws-assist-ui` stays base64 `data`
  (`token`). Tests: `test_aws_assist_ui_image.py`, `test_aws_assist_ui_release.py`, `test_aws_assist_ui_up_image.py`,
  `test_aws_assist_ui_deploy.py` (its `_up(tmp_path, env)` passes a default image). Whole suite: 897.

- **Piece 2** (PR #302): `aws-assist-ui/schema.sql` (applied at start), `models.py` (`Learner`, `Conversation`,
  `Message`), `store.py` (`Store`, `MemoryStore`, `PostgresStore(url)`, `DuplicateLearner`, `LearnerNotFound`;
  `verify_token(name, token)`; `add_message(...)` raises `LearnerNotFound` for another learner's conversation).
  `app.py`: `authenticate(settings, store, authorization) -> Auth(learner, admin, valid)`, `make_handler(settings,
  page, collect=None, store=None)`, every method routed through `_handle` (POST only for the routes above, else 405),
  `_read_json_body()` (64 KiB), `_require_admin()`; `GET /api/admin/learners` → `[{"name", "disabled"}]`, disable →
  `{"name", "disabled": true}`. Deploy: `aws-assist-ui/deploy/db.sh create|drop` (a new password each deploy),
  Secret key `database_url` (base64, stdin), env `DATABASE_URL`; NetworkPolicy `litellm-db` admits `aws-assist`.
  Tests: `test_aws_assist_ui_store.py`, `test_aws_assist_ui_learners.py` (server fixture `server(settings,
  store=None, collect=None, page=...)`), new cases in `test_aws_assist_ui_deploy.py` (fake kubectl:
  `LITELLM_DB_EXISTS=1` makes `litellm-db` exist). Whole suite: 957.

- **Piece 3** (PR #310): `aws-assist-ui/notes/*.md` (8), `corpus.py` (`Chunk`, `load(root)`, `search(chunks, q, k)`),
  `models.py` (`TutorAnswer`, `Citation`, `ClusterEvidence`, `CheckQuestion`, `ArchitectLensKey`, `ExamDomain`),
  `tutor.py` (`ask(...) -> (TutorAnswer, usage)`, `TutorInvalid`), `Store.list_messages`. `app.py`: `Settings`
  gains `litellm_url`, `litellm_api_key`, `tutor_model`, `tutor_daily_limit`; `_litellm_post`, `TutorUnavailable`,
  `APP_CORPUS`/`_corpus_root()`, `get_graph()`; `_learner_only()` (503/401/403); routes `POST`/`GET
  /api/conversations`, `GET /api/conversations/<uuid>` (`{conversation, messages}`; a malformed id is 404), `POST
  …/messages` (→ `{"message"}`), `GET /api/search` (k at most 20). Retrieval: `<title> <question>`, top 6 chunks.
  Tests: `test_aws_assist_ui_tutor_routes.py` (fixtures `server(store, settings)`, `fake_llm` replacing
  `app._litellm_post`, `corpus_dir` setting `app.APP_CORPUS`). Whole suite: 1007.

- **Piece 4** (PR #319): store `get_message`, `answer_quiz` (`AlreadyAnswered`), `progress`, `domain_counts`; `/` and
  `/api/graph` take any valid login; `POST /api/messages/<id>/quiz` → `{"correct", "answer_index", "explanation"}`;
  `GET /api/progress` (admin `?learner=`) → `{"domains": [...]}`. `index.html`: tabs `#tab-diagram`/`#tab-tutor`
  (`#diagram-view`/`#tutor-view`), learner `#conversations` `#messages` `#ask` `#progress`, admin `#learners`; pure
  `progressRows`, `answerSections`, `regionOfNode`, `canExplain`, `explainQuestion`, `checkResultText`. Checked in
  Chromium against the real app and Postgres. Whole suite: 1042.

- **Piece 5** (PR #330): `aws-assist-ui/deploy/backup.sh` (needs `S3_BUCKET`/`S3_AWS_REGION`, exit 2 without; no
  `litellm-db` or no database → `nothing to back up`; a failed probe exits 1; `pg_dump --format=custom --no-owner`
  streamed to `s3://$S3_BUCKET/aws-assist-backups/aws_assist-<UTC>.dump`, copied to `latest.dump`, the newest 10
  kept, best effort; prints the two keys) and `restore.sh` (only when `public.learners` is missing and `latest.dump`
  exists; an S3 error exits 1; `pg_restore --no-owner --role=aws_assist --exit-on-error --single-transaction`).
  `up.sh` runs `restore.sh` after `db.sh create` when `S3_BUCKET` is set; the destroy job's `Back up AWS assist
  history` step follows the kubeconfig step and warns on failure. Checked on real Postgres. Whole suite: 1063.

- **Piece 6** (PR #343): `aws-assist-mcp/server.py` (`FastMCP("aws-assist")` on stdio; `_api()` as the admin,
  timeout 60, errors `"<status>: <error>"` or `cannot reach …`, never the token; tools `cluster_graph` →
  `{"regions"}`, `search_notes`, `list_learners` → `{"learners"}`, `create_learner`, `learner_progress`),
  `aws-assist-mcp/requirements.txt` (`mcp==1.30.0`, in the root `requirements-dev.txt`), `aws-assist-mcp/README.md`.
  Tests: `test_aws_assist_mcp.py` against the real handler. Checked over real stdio. Whole suite: 1083.

## Piece 1: The module ships as an image

The diagram works exactly as today, now from an ECR image that can carry Pydantic and the Postgres driver.

- `aws-assist-ui/requirements.txt` (the two pins); root `requirements-dev.txt`: `-r aws-assist-ui/requirements.txt`.
- `aws-assist-ui/Dockerfile`, built from the repository root: the base image above, `pip install --no-cache-dir -r`,
  `COPY` of `aws-assist-ui/*.py`, `aws-assist-ui/index.html`, `pod-inspector/aws.py` into `/app`, `USER 65534`,
  `CMD ["python", "-B", "/app/app.py"]`. Root `.dockerignore`: `*`, then `!aws-assist-ui/`, `!pod-inspector/aws.py`.
- `aws-assist-ui/deploy/build-image.sh` (env `ECR_REGISTRY`, `VERSION`, both required): `docker build -f
  aws-assist-ui/Dockerfile -t <registry>/aws-assist-ui:<version> .`, `docker push`, prints the image reference only.
- Terraform: `aws-assist-ui` added to `ecr_repositories`; `aws_ecr_lifecycle_policy.aws_assist_ui` keeps the newest
  10 images.
- Deploy job: new step `Build and push AWS assist UI image` after `Push images to ECR` (env `ECR_REGISTRY` from
  `login-ecr`), writing `AWS_ASSIST_UI_IMAGE=<ref>` to `$GITHUB_ENV`; `Deploy AWS assist UI` passes it.
- `up.sh`: requires `AWS_ASSIST_UI_IMAGE` (exit 2 before any kubectl); no ConfigMap (deletes `aws-assist-ui-app`
  with `--ignore-not-found`); the manifest's `__IMAGE__` replaces the pinned image; the ConfigMap volume and
  `__CHECKSUM__` go. Secret, `REGIONS`, NLB and port-forward behaviour stay.
- Tests: the Dockerfile (base, `USER 65534`, copies), `build-image.sh` with a fake `docker`, the step order, the ECR
  list and lifecycle, `up.sh` image handling; the ConfigMap and checksum tests are replaced.

## Piece 2: Learners and their history store

The admin can create learners; a learner logs in with their own name and token.

- `aws-assist-ui/schema.sql`, idempotent (`IF NOT EXISTS`): `learners` (`id serial`, `name` unique matching
  `^[a-z][a-z0-9-]{1,31}$`, `token_sha256`, `disabled bool`, `created_at`), `conversations` (`id uuid default
  gen_random_uuid()`, `learner_id`, `mode` in `learn`/`quiz`/`compare`/`explain`, `title`, `node_id` null,
  `created_at`), `messages` (`id bigserial`, `conversation_id`, `learner_id`, `question`, `answer jsonb`,
  `schema_version`, `model`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `quiz_choice` null, `created_at`),
  `progress` (`learner_id`, `domain`, `service`, `quiz_correct`, `quiz_total`, `last_seen`; key the first three).
  Row-level security ENABLE + FORCE on the last three, policy `learner_rows` (USING and WITH CHECK): `learner_id =
  NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on'` (the admin
  sets `''`, and `''::int` is an error). `add_message` inserts only into the learner's own conversation (the foreign
  key ignores row-level security).
- `aws-assist-ui/models.py`: Pydantic `Learner`, `Conversation`, `Message`. `aws-assist-ui/store.py`: `Store`
  (`create_learner`, `list_learners`, `learner_by_name`, `disable_learner`, `create_conversation`,
  `list_conversations`, `get_conversation(learner_id, id)` (None if not theirs), `add_message`,
  `questions_today(learner_id)`, `record_quiz`), `MemoryStore`, and `PostgresStore(url)` (applies `schema.sql` at
  start; sets `app.learner_id`/`app.admin` with `set_config(..., true)` in every transaction).
- Auth: Basic user = learner name, password = their token → that learner (disabled → 401); any user +
  `ASSIST_UI_TOKEN` → admin. Routes: `GET /api/me` → `{"name": <learner or null>, "admin": bool}`; admin:
  `GET /api/admin/learners`, `POST /api/admin/learners {"name"}` → `201 {"name", "token"}` (409 duplicate, 400 bad
  name), `POST /api/admin/learners/<name>/disable`. JSON bodies at most 64 KiB (413), invalid JSON 400.
  `DATABASE_URL` empty → these routes `503 {"error": "history store unavailable"}`; the diagram still works.
- Deploy: `aws-assist-ui/deploy/db.sh create|drop` (role and database `aws_assist`, the gco pattern); `up.sh` runs
  `create` when `litellm-db` exists and stores the URL in Secret key `database_url` (else empty); env `DATABASE_URL`
  from it. NetworkPolicy `litellm-db` also admits namespace `aws-assist` (`kubernetes.io/metadata.name`). The
  Dockerfile also copies `schema.sql`. `aws-assist-ui/README.md` describes the image, the dependencies, the new
  settings and routes (it still says "standard library, three files").

## Piece 3: The tutor API

A learner asks a question in a conversation and gets a validated, cited `TutorAnswer`.

- `aws-assist-ui/notes/`: 8 curated SAA-C03 notes (`vpc-networking`, `load-balancing`, `eks-and-iam`,
  `storage-ebs-s3`, `ecr-and-images`, `cost`, `resilience`, `well-architected`), each `# <title>`, a line
  `Domain: <domain>`, `##` sections that use this cluster as the example.
- `aws-assist-ui/corpus.py`: `load(root: Path) -> list[Chunk]` reads exactly `aws-assist-ui/notes/*.md`, `docs/*.md`,
  `README.md`, `aws-assist-ui/README.md`, `pod-inspector/README.md` under `root` (skipping missing ones); chunks split
  at `## `, id `<relative path>#<heading-slug>`. `search(chunks, q, k=6)` is BM25 (k1 1.2, b 0.75) over lower-case
  `[a-z0-9]+` tokens → `[{"chunk_id", "source", "text", "score"}]`, best first, zero-score chunks left out. `app.py`
  loads from `/app/corpus` when it exists, else the repository root. The Dockerfile copies those files to
  `/app/corpus/<same path>`; `.dockerignore` gains `!docs/`, `!README.md`, `!pod-inspector/README.md`; update
  `test_dockerignore_allows_only_image_context` and the Dockerfile test (`tests/test_aws_assist_ui_image.py`).
- `models.py` adds `Citation(chunk_id, source)`, `ClusterEvidence(node_id, why)`, `CheckQuestion(question, options`
  4 items`, answer_index 0-3, explanation)` and `TutorAnswer(schema_version "1", services >=1, summary <=600 chars,
  key_concepts 2-6, in_this_cluster, architect_lens dict of Well-Architected pillar → text, exam_domain,
  common_traps, check optional, citations >=1, confidence high|medium|low)`. Pillars: `operational-excellence`,
  `security`, `reliability`, `performance-efficiency`, `cost-optimization`, `sustainability`.
- `aws-assist-ui/tutor.py`: `ask(question, mode, history, chunks, graph, llm) -> (TutorAnswer, usage)`, where `llm(body:
  dict) -> dict` returns the parsed chat-completions JSON (`app.py` passes one that POSTs to `LITELLM_URL +
  "/v1/chat/completions"`, timeout 120 s, with `"user": "learner:<name>"`). A versioned system prompt, the retrieved
  chunks with ids, a compact graph (id, kind, label, flags; at most 150 nodes), the last 6 turns (question and
  summary); temperature 0; `response_format` json_schema from `TutorAnswer.model_json_schema()`. Valid only if it
  parses, every citation is a retrieved chunk and every `node_id` is in the graph; otherwise one retry with the
  errors, then `TutorInvalid` (route: `502 {"error": "the tutor's answer did not validate"}`, nothing stored).
- `Store.list_messages(learner_id, conversation_id) -> list[Message]` (oldest first; both stores; store tests).
- Learner-only routes (the admin gets 403): `POST /api/conversations {"mode", "title"?, "node_id"?}` → 201
  `Conversation`; `GET /api/conversations` → list; `GET /api/conversations/<uuid>` → `{"conversation",
  "messages"}` (404 if not theirs); `POST /api/conversations/<uuid>/messages {"question"}` (1-2000 chars) → 201
  `{"message"}` (`answer` = `TutorAnswer.model_dump(mode="json")`, `schema_version` 1). `GET /api/search?q=&k=`
  (learner or admin) → `{"results"}`. `TUTOR_DAILY_LIMIT` (50) → 429; LiteLLM unreachable → 502; no store → 503.
- Deploy: env `LITELLM_URL` (`http://litellm.llm.svc.cluster.local:4000`), `LITELLM_API_KEY` (Secret key `token`),
  `TUTOR_MODEL` (`summary`), `TUTOR_DAILY_LIMIT` (`50`), each a `docs/settings.md` row. NetworkPolicy `litellm` admits
  namespace `aws-assist` (update `tests/test_litellm_gateway.py`'s count of 2).

## Piece 4: The tutor page

The page gets a Tutor tab beside the unchanged diagram; learners can open the page with their own login.

- Auth: `/` and `/api/graph` accept any valid login (`authenticate(...).valid`: the admin or an enabled learner) when
  `ASSIST_UI_TOKEN` is set; without it they stay open, as today.
- Store (both stores, store tests): `answer_quiz(learner_id, message_id, choice) -> Message | None` sets
  `quiz_choice` only while it is null (`AlreadyAnswered` otherwise; None for another learner's or a missing message);
  `progress(learner_id) -> list[dict]` (`domain`, `service`, `quiz_correct`, `quiz_total`); `domain_counts(learner_id)
  -> dict[str, int]` (messages per `answer.exam_domain`).
- `POST /api/messages/<id>/quiz {"choice": 0-3}` (learner only): 404 not theirs or no `check`, 409 already answered,
  400 bad choice; then `record_quiz` adds 1 to `quiz_total` (and to `quiz_correct` when right) for `(exam_domain,
  services[0])`; → `200 {"correct", "answer_index", "explanation"}`. `GET /api/progress` (learner; the admin with
  `?learner=<name>`, 404 unknown) → `{"domains": [{"domain", "weight", "quiz_correct", "quiz_total", "topics_seen"}]}`
  for the four domains in SAA-C03 order with weights 30, 26, 24, 20.
- `index.html` (one file; `textContent` only): tabs `#tab-diagram`/`#tab-tutor` switching `#diagram-view`/
  `#tutor-view`; after `GET /api/me`, a learner sees `#conversations` (New with a mode `<select id="mode">`),
  `#messages`, `#ask` (textarea `#question`), `#progress`; each `TutorAnswer` renders summary, key concepts, in this
  cluster (a node id switches to the diagram and calls `selectNode`, choosing the node's region), architect lens,
  exam-domain badge, common traps, the check question (four radio buttons, then the result), sources. The admin sees
  `#learners`: the list, Add (shows the token once) and Disable. The node detail panel gets an `Explain this` button
  for a learner: a new `explain` conversation with `node_id`, then the question "Explain <label> (<kind>) in this
  cluster and why it matters for SAA-C03." Pure functions the tests run with node: `progressRows(progress)`,
  `answerSections(answer)` (section titles in order), `regionOfNode(data, id)`.

## Piece 5: History survives a destroy

The tutor's history is dumped to S3 before a destroy and restored into the next deploy's empty database.

- `aws-assist-ui/deploy/backup.sh` (env `S3_BUCKET`, `S3_AWS_REGION`, both required → exit 2): no StatefulSet
  `litellm-db` in `llm`, or no database `aws_assist`, → prints "nothing to back up", exit 0. Otherwise `kubectl exec -i
  -n llm statefulset/litellm-db -c postgres -- pg_dump -U litellm -d aws_assist --format=custom --no-owner` piped to
  `aws s3 cp - s3://<bucket>/aws-assist-backups/aws_assist-<UTC %Y%m%dT%H%M%SZ>.dump --region <region>`, then the same
  object copied to `.../latest.dump`; then keeps the newest 10 timestamped dumps (`aws s3 ls`, delete older with
  `aws s3 rm`). Prints the object names only.
- `aws-assist-ui/deploy/restore.sh` (same env): when `aws_assist` has no `learners` table
  (`SELECT to_regclass('public.learners') IS NULL` through `psql -tA` in the pod) and `latest.dump` exists (`aws s3 ls`),
  `aws s3 cp s3://…/latest.dump -` piped to `kubectl exec -i … -- pg_restore -U litellm -d aws_assist --no-owner
  --role=aws_assist --exit-on-error`; otherwise prints why it skipped, exit 0. Checked against Postgres 17: tables come
  back owned by `aws_assist` with row-level security enabled and forced (`pg_dump` emits the policies after the data).
- `up.sh`: after `db.sh create`, when `S3_BUCKET` is set, runs `bash aws-assist-ui/deploy/restore.sh` (before the
  Deployment, so the app's `schema.sql` does not create empty tables first).
- Destroy job: new step `Back up AWS assist history` directly after `Update kubeconfig for EKS (tolerate a missing
  cluster)` (env `S3_BUCKET`, `S3_AWS_REGION`; `run: bash aws-assist-ui/deploy/backup.sh || echo
  "::warning::AWS assist history was not backed up"`). Update `tests/test_gco_dev_sweep.py`'s
  `test_destroy_job_has_gco_dev_step_between_existing_steps`, which pins the step after the kubeconfig one; the chain
  `Delete application resources` → `Delete LiteLLM …` (`tests/test_litellm_storage.py`) stays. Deploy job: `Deploy AWS
  assist UI` also gets `S3_BUCKET: ${{ env.S3_BUCKET }}` and `S3_AWS_REGION: ${{ env.S3_AWS_REGION }}`.
- Tests: both scripts with fake `kubectl` and `aws` (recorded args and stdin), the step order, the README section.

## Piece 6: The aws-assist-mcp skeleton

An admin's MCP client (Claude Code, Claude Desktop) can use the aws-assist-ui API: the cluster graph, the notes,
learners and their progress. It makes no AWS or Kubernetes calls of its own.

- `aws-assist-mcp/server.py`: `server = FastMCP("aws-assist")`, run on stdio (`server.run()` under `__main__`) on the
  admin's machine. Env `AWS_ASSIST_URL` (the NLB URL, or `http://127.0.0.1:8080` through `kubectl port-forward -n
  aws-assist svc/aws-assist-ui 8080:80`) and `AWS_ASSIST_TOKEN` (the master key): HTTP Basic, user `admin`.
  Standard-library HTTP (`urllib.request`, timeout 60 s); `_api(method, path, body=None) -> dict | list` raises
  `RuntimeError(f"{status}: {error}")` with the API's `error` text on an HTTP error, `RuntimeError("cannot reach
  …")` when unreachable, and never puts the token in a message. Missing env → `RuntimeError` naming the variable.
- Tools (each a `@server.tool()` with a docstring the client shows):
  - `cluster_graph(region: str | None = None) -> dict`: `GET /api/graph` → per region `{"region", "nodes":
    {kind: count}, "flagged": [{"id", "label", "flags"}], "errors"}`, only `region` when given.
  - `search_notes(query: str, k: int = 5) -> dict`: `GET /api/search?q=&k=` → `{"results": [{"chunk_id", "source",
    "text"}]}` as the API returns it.
  - `list_learners() -> dict`: `GET /api/admin/learners` → `{"learners": [{"name", "disabled"}]}`.
  - `create_learner(name: str) -> dict`: `POST /api/admin/learners` → `{"name", "token"}` (the token shown once).
  - `learner_progress(name: str) -> dict`: `GET /api/progress?learner=<name>` → `{"domains": [...]}`.
- `aws-assist-mcp/README.md` (what it is, setup with `claude mcp add aws-assist -e AWS_ASSIST_URL=… -e
  AWS_ASSIST_TOKEN=… -- python3 aws-assist-mcp/server.py`, the tools), `aws-assist-mcp/requirements.txt`
  (`mcp==1.30.0`); root `requirements-dev.txt` adds `-r aws-assist-mcp/requirements.txt`. The root README's
  `## AWS assist UI` section points to it.
- Tests (`tests/test_aws_assist_mcp.py`, loading `server.py` by path): `await server.list_tools()` names exactly the
  five tools; each tool against the real `app.make_handler` on 127.0.0.1 with a `MemoryStore` and a fixed graph
  (`await server.call_tool(name, args)`, parse `result[0].text`: every tool returns a dict, so it is one JSON text);
  the Basic header carries `admin:<token>`. Errors are tested on `_api` directly (FastMCP wraps a tool's exception
  in `ToolError`): a wrong token gives `RuntimeError` starting `401` with no token in it; missing env; an unreachable
  URL.
