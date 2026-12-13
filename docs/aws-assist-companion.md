# AWS assist companion: a learning companion anchored to the diagram

The tutor answered as an SAA-C03 exam trainer: every answer forced into `exam_domain` plus `architect_lens`, the page
opened on a progress scorecard, and a conversation's `node_id` was stored but never passed to the model, so "explain
what I am looking at" ignored the selected box. This epic makes it a learning companion: the diagram is the anchor,
the chat is the default view, the exam machinery is opt-in, and answers can cite live cluster evidence from a new
in-cluster MCP tools server. Built in 5 pieces, in order.

## Rules for every piece

- Code: `aws-assist-ui/` (`app.py`, `tutor.py`, `models.py`, `index.html`, `README.md`); pieces 3 and 4 also add
  `aws-assist-tools/`; piece 4 also touches `.github/workflows/deploy.yaml`, `terraform/` and `docs/settings.md`. No
  new Python package: the tools server reuses `mcp==1.30.0` from `aws-assist-mcp/requirements.txt`.
- No new GitHub secret or variable. The tools server authenticates with the existing Secrets `aws-assist-ui` key
  `token` and `pod-inspector` key `token`. A new env name a manifest or workflow reads gets a `docs/settings.md` row in
  the same piece.
- Every route answers JSON; errors are `{"error": "..."}`. A store change goes into `Store`, `MemoryStore` and
  `PostgresStore`. Tests use `MemoryStore`; the pipeline has no Postgres.
- Tests are pytest and offline: no Postgres, LiteLLM, AWS, Docker or Kubernetes. HTTP backends are a local fake server
  on 127.0.0.1. Page logic is pure functions at the top of the page's `<script>`, tested with node as
  `tests/test_aws_assist_ui_app.py::_node` does.
- `index.html` stays one file, no CDN, and model or learner text is only ever set with `textContent` (never
  `innerHTML`). Every container keeps `runAsNonRoot`, `readOnlyRootFilesystem` and drops all capabilities.
- Everything the tutor or a tool reads is **read-only**: no tool writes to Kubernetes, AWS or the history store.
- A phase that changes a file also updates every test that pins it, names it in the plan, and never freezes it.
- Workflow step names never change; new steps are added beside the existing ones.
- Never in scope: embeddings or pgvector, TLS, per-learner LiteLLM keys, ingesting AWS documentation, and any tool
  that changes the cluster.

## Facts the plan must not guess

Read from the code on 2026-12-13 (main at c27eb25; piece 1's build on 93f706f).

- `tutor.py`: `ask(question, mode, history, chunks, graph, llm, focus=None) -> (TutorAnswer, usage)`,
  `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v2"`, `MAX_GRAPH_NODES = 150`, `HISTORY_TURNS = 6`; `_validate`
  rejects a citation that is not a retrieved chunk and an `in_this_cluster` id not in the whole graph, retries once,
  raises `TutorInvalid`; `llm(body) -> dict` is the chat-completions call.
- `app.py`: `make_handler(settings, page, collect=None, store=None)`; `get_graph()` caches 60 s and returns
  `{"graphs": []}` without a collector; `_ask(learner, conversation)` retrieves `corpus.search(chunks,
  f"{conversation.title} {question}", k=SEARCH_K)`, fallback `"SAA-C03 exam domains Well-Architected"`;
  `SEARCH_K = 6`, `QUESTION_MAX = 2000`, `LLM_TIMEOUT = 120`; `_litellm_post(settings, learner_name, body)` adds
  `model` and `user`; `Settings(port, token, regions, database_url, litellm_url, litellm_api_key, tutor_model,
  tutor_daily_limit)`; `_quiz` 404s unless the stored answer has `check`, `exam_domain` and non-empty `services`.
- `models.TutorAnswer` today requires `services` >= 1, `summary` <= 600, `key_concepts` 2-6, `in_this_cluster`,
  `architect_lens`, `exam_domain`, `common_traps`, `citations` >= 1 and `confidence`; only `check` is optional.
  `Citation(chunk_id, source)`, `ClusterEvidence(node_id, why)`, `CheckQuestion(question, options` 4,
  `answer_index 0-3, explanation)`.
- `store.py`: `create_conversation(learner_id, mode, title, node_id=None)`; `MODES = ("learn", "quiz", "compare",
  "explain")`. A conversation's `node_id` is read by `_ask` since piece 1.
- `graph.collect` -> `{"graphs": [{"region", "nodes": [{"id", "kind", "label", "detail", "flags"}], "edges":
  [{"from", "to", "label"}], "errors"}]}`; ids `i:<instance-id>`, `lb:<name>`, `svc:<ns>/<name>`, `vol:<id>`,
  `eip:<allocation-id>`, `eks:<name>`, `nat:<id>`, `internet`.
- `index.html`: pure functions end at `if (typeof document !== "undefined")`; `selectNode(id)` adds `#explain` to
  `#detail-body`; `explainNode(node)` creates an `explain` conversation with `node.id` then asks
  `explainQuestion(node)`; `answerSections(answer)` returns the 8 fixed `ANSWER_SECTIONS`; ids `#progress`, `#mode`,
  `#ask`, `#messages`, `#conversations`, `#tutor-main`; `loadMe()` hides `#progress`, `#conversations` and
  `#tutor-main` for the admin.
- Test helpers: `tests/test_aws_assist_ui_tutor_routes.py` fixture `server(store, settings)` (collector
  `lambda: GRAPH`), `FakeLiteLLM` replacing `app._litellm_post` as `(settings, learner_name, body)`, `corpus_dir`,
  `_call(url, method="GET", auth=None, body=None)` -> `(status, json)`; `tests/test_aws_assist_ui_tutor.py` has
  `FakeLLM(*responses)`; `tests/test_aws_assist_ui_app.py::_node(extra)` runs page functions under node.
- In cluster: `aws-assist-ui.aws-assist.svc.cluster.local` (Service 80 -> 8080, namespace `aws-assist`) and
  `pod-inspector.pod-inspector.svc.cluster.local` (80 -> 8080). pod-inspector serves `GET /api/namespaces`,
  `/api/pods?namespace=`, `/api/logs?namespace=&pod=&container=&tail=` (1-5000, plain text, env `INSPECTOR_TOKEN`) and
  `/api/audit` (one-hour cache, `refresh=1` forces, 503 when not configured), all behind HTTP Basic.
- `mcp==1.30.0`: `FastMCP(name, host=, port=, streamable_http_path=, json_response=, stateless_http=)`,
  `@server.tool()`, `server.run(transport="streamable-http")`, `await server.list_tools()`,
  `await server.call_tool(name, args)` (an item's `.text` is JSON). Client: `streamablehttp_client(url)` from
  `mcp.client.streamable_http` yields `(read, write, _)`; `ClientSession(read, write)`, `initialize()`,
  `call_tool(name, args)`.
- Deploy: `deploy.yaml` `VERSION: ${{ github.sha }}`, step `Login to Amazon ECR` (id `login-ecr`, output `registry`),
  `Build and push AWS assist UI image` writes `AWS_ASSIST_UI_IMAGE`, then `Deploy AWS assist UI`; destroy order is
  pinned by `tests/test_pod_inspector_deploy.py`, `tests/test_litellm_storage.py`, `tests/test_gco_dev_sweep.py`.
  `terraform/container-registry.tf` holds `ecr_repositories` and one lifecycle policy per repository. Root
  `requirements-dev.txt` `-r`-includes each module's requirements.

## Done

- Piece 1 (PR #394): `tutor.focus_node(graph, node_id)` -> `{"id", "kind", "label", "detail", "flags", "links":
  [{"label", "direction", "node": {"id", "kind", "label"}}]}` or `None`, links in graph order over every region;
  `tutor.FOCUS_RULE`; `tutor.ask(..., focus=None)` appends `Focus node: <json>` plus the rule, under
  `aws-assist-tutor-v2`; `app.py`'s `_ask` resolves the conversation's `node_id`, seeds retrieval with
  `f"{title} {focus['label']} {focus['kind']} {question}"` (top-level `label`/`kind`, not the nested
  `focus['node'][...]` the piece section first wrote) and passes `focus`; tested in
  `tests/test_aws_assist_companion_1.py`.
- Piece 2 (PR #400): `models.TutorAnswer` defaults `exam_domain`/`architect_lens`/`common_traps` and keeps
  `schema_version "1"`; `SYSTEM_PROMPT` carries the conditional exam rule; `index.html` has the unchecked `#practice`
  switch with `practiceVisibility(on)`, `conversationMode(practiceOn, selectedMode)`, `ANSWER_SECTION_KEYS` +
  `hasContent(value)` behind `answerSections(answer)` (the full skeleton is kept only when there is no answer at all,
  which the older pinned test requires), and `anchorNode(node)`/`nodeAnchorText(node)` replacing `explainNode`. Known
  cosmetic gap for piece 5: hiding `#mode` leaves its "Mode" label text visible.
- Piece 3 (PR #406): `aws-assist-tools/server.py` — `FastMCP("aws-assist-tools", host="0.0.0.0", port=8080,
  streamable_http_path="/mcp", stateless_http=True, json_response=True)`, run with
  `server.run(transport="streamable-http")`; stdlib helpers `_required`, `_base_url`, `_basic_auth`, `_redact`,
  `_http_error_message`, `_request` (timeout 60), `_assist_json`, `_inspector_json`, `_inspector_text`, `_node_ref`;
  the five tools `cluster_graph` (client-side `region` filter), `search_notes` (`/api/search?q=&k=`), `node_details`
  (node + links in graph order, else `{"error": "unknown node"}`), `pod_logs` (1-5000 validated before the call,
  plain text) and `cost_report` (`refresh=True` -> `refresh=1`); `aws-assist-tools/requirements.txt`
  (`mcp==1.30.0`), the root `requirements-dev.txt` `-r` line, and `aws-assist-tools/README.md`; tested in
  `tests/test_aws_assist_companion_3.py`, including a real `streamablehttp_client` handshake against the server as a
  subprocess on 8080.
- Piece 4 (PR #413): `aws-assist-tools/Dockerfile` (`python:3.13.18-slim`, the pinned requirements, `USER 65534`);
  `aws-assist-tools/deploy/build-image.sh`, `up.sh`, `down.sh` (0755) and `deploy/aws-assist-tools.yaml` (Deployment plus
  LoadBalancer Service `aws-assist-tools` in `aws-assist`, 80 -> 8080, `__IMAGE__`, Secrets `aws-assist-ui` and
  `pod-inspector` key `token`, non-root read-only container); `.dockerignore` `!aws-assist-tools/`;
  `terraform/variables.tf` (`ecr_repositories` + `"aws-assist-tools"`) and a dedicated
  `aws_ecr_lifecycle_policy.aws_assist_tools` keeping 10; `deploy.yaml` steps `Build and push AWS assist tools image`,
  `Deploy AWS assist tools` and `Delete AWS assist tools` beside the UI ones (no new secret, `AWS_ASSIST_TOOLS_IMAGE`
  through `$GITHUB_ENV`); `docs/settings.md` rows `AWS_ASSIST_URL`, `POD_INSPECTOR_URL`, `AWS_ASSIST_TOOLS_IMAGE`; README
  `## Running in the cluster` (in-cluster URL, port-forward, NLB hostname, `claude mcp add --transport http`); tests
  `tests/test_aws_assist_companion_4_deploy.py`, `_terraform.py`, `_workflow.py` and `_docs.py`.
- Piece 5 (PR #420, awaiting the owner's merge): `aws-assist-ui/mcptools.py` — `TOOLS = {"describe_node", "pod_logs",
  "cost_report"}`, `ToolUnavailable`, the async `_call_tool` (`streamablehttp_client` -> `ClientSession` ->
  `call_tool`, the first result item's JSON text) and `call_tool(url, name, args, timeout=60)` under
  `asyncio.wait_for`, every failure becoming `ToolUnavailable`; `Citation.tool`; `tutor`'s `TOOL_EVIDENCE_LIMIT`
  (4000), `TOOL_PLAN_PROMPT`, `ToolPlanCall`/`ToolPlan`, `_parse_tool_plan` (first three, known tools, dict args),
  `_evidence_text`, `_tool_plan_body`, `_execute_tool_plan` and `_with_tool_evidence`, `_validate(...,
  allowed_tools=...)` and `ask(..., toolbox=None)` (plan call, evidence, the one answer plus one retry);
  `Settings.assist_tools_url` from `ASSIST_TOOLS_URL`, and `_ask`'s toolbox lambda for every mode but `quiz`;
  `index.html`'s `toolCitations(answer)`, `answerSections` + `"Tool evidence"`, `renderToolEvidence` (text only) and
  its call in `renderAnswer`; `docs/settings.md` row `ASSIST_TOOLS_URL`; tests
  `tests/test_aws_assist_companion_5_mcptools.py`, `_5_tutor.py`, `_5_routes.py` plus updates to
  `tests/test_aws_assist_companion_1.py` and `tests/test_aws_assist_ui_app.py`.

## Piece 1: The selected node reaches the answer

A learner who opens a conversation from a diagram box gets an answer that knows that box and its links.

- `tutor.focus_node(graph: dict, node_id: str | None) -> dict | None`: the node's record (`id`, `kind`, `label`,
  `detail`, `flags`) plus `links`, each `{"label", "direction": "out" | "in", "node": {"id", "kind", "label"}}`, from
  every edge that touches it, in graph order; `None` when `node_id` is empty or not in any region's nodes.
- `tutor.ask(question, mode, history, chunks, graph, llm, focus=None)`: when `focus` is not None the system prompt
  gains a `Focus node:` line holding `json.dumps(focus)` and the rule "the learner is looking at this box; ground the
  answer in it and its links, and claim nothing about it beyond this record". `SYSTEM_PROMPT_VERSION` becomes
  `"aws-assist-tutor-v2"`.
- `app.py` `_ask`: `focus = tutor.focus_node(get_graph(), conversation.node_id)`; the retrieval query becomes
  `f"{conversation.title} {focus['node']['label']} {focus['node']['kind']} {question}"` when there is a focus, else as
  today; `focus` goes to `tutor.ask`.
- Tests (`tests/test_aws_assist_companion_1.py`): `focus_node` for a node with an incoming and an outgoing edge, an
  unknown id, and no id; `ask` puts `Focus node:` and the node id in the system prompt; the route's prompt carries the
  node for a conversation created with `node_id`. `tests/test_aws_assist_ui_tutor.py` updates its version string pin
  (`aws-assist-tutor-v1` -> v2) and its `ask` calls' keyword.

## Piece 2: The chat comes first

The Tutor tab opens as a chat about the diagram; the exam scorecard and the quiz are a switch the learner turns on.

- `models.TutorAnswer`: `exam_domain: ExamDomain | None = None`, `architect_lens` defaults to `{}`, `common_traps` to
  `[]`; `services`, `summary`, `key_concepts`, `in_this_cluster`, `citations` and `confidence` stay required.
  `schema_version` stays `"1"`: a stored answer from before still validates.
- `tutor.SYSTEM_PROMPT`: "in quiz mode include `check` and `exam_domain`; in learn, explain and compare mode leave
  both out and use `architect_lens` only for a pillar the question really raises". `_quiz` still answers 404 without
  them, so a practice answer from before keeps working.
- `index.html`: a `Practice` checkbox `#practice` (unchecked) that shows `#progress` and `#mode` and points
  `newConversation` at the chosen mode; unchecked starts `learn`. `answerSections(answer)` returns only the titles the
  answer has content for, in the existing order, so a chat answer shows summary, concepts, cluster evidence, sources.
  `explainNode` becomes `anchorNode`: it creates a `learn` conversation titled after the box, does not ask, focuses
  `#question` and shows `nodeAnchorText(node)` in `#ask-status`. Pure `practiceVisibility(on)` and
  `nodeAnchorText(node)`.
- Tests (`tests/test_aws_assist_companion_2.py`): a teacher answer without exam fields validates; the prompt says it;
  `answerSections` drops absent titles and keeps order; `practiceVisibility`; `nodeAnchorText`; the page contains
  `#practice` and no longer auto-asks from the detail panel.

## Piece 3: The tools server

A new module, `aws-assist-tools/`, serves this cluster's read-only answers over MCP, so a tutor or an IDE can ask it.

- `aws-assist-tools/server.py`: `FastMCP("aws-assist-tools", host="0.0.0.0", port=8080,
  streamable_http_path="/mcp", stateless_http=True, json_response=True)`, run under `__main__` with
  `server.run(transport="streamable-http")`. Standard-library HTTP only (`urllib.request`, timeout 60).
- Backends: `AWS_ASSIST_URL` (default `http://aws-assist-ui.aws-assist.svc.cluster.local`) with HTTP Basic
  `admin:<ASSIST_UI_TOKEN>`; `POD_INSPECTOR_URL` (default `http://pod-inspector.pod-inspector.svc.cluster.local`)
  with `admin:<INSPECTOR_TOKEN>`. A missing variable raises `RuntimeError` naming it; a backend error becomes
  `RuntimeError("<status>: <error>")` and never carries a token.
- Tools (each `@server.tool()` with a docstring): `cluster_graph(region=None)` over `GET /api/graph`; `search_notes(
  query, k=5)` over `GET /api/search`; `node_details(node_id)` over `GET /api/graph`, answering the node, its links and
  `{"error": "unknown node"}` when absent; `pod_logs(namespace, pod, container, tail=200)` over
  `GET /api/logs` (text, `tail` 1-5000); `cost_report(refresh=False)` over `GET /api/audit`.
- `aws-assist-tools/requirements.txt` (`mcp==1.30.0`) and the root `requirements-dev.txt` gains
  `-r aws-assist-tools/requirements.txt`; `aws-assist-tools/README.md` lists the tools, the env and the settings rows.
- Tests (`tests/test_aws_assist_companion_3.py`, loading `server.py` by path as `tests/test_aws_assist_mcp.py` does):
  the tool list is exactly these five; each tool against a fake backend on 127.0.0.1 that records path, query and
  `Authorization`; `node_details` for a known and an unknown id; `pod_logs` tail bounds; `cost_report`'s `refresh`
  mapping; a backend 401 and a missing env variable.

## Piece 4: The tools server deploys

The tools server runs in the cluster, reachable from the tutor and from an admin's IDE.

- `aws-assist-tools/Dockerfile` (built from the repository root, the `aws-assist-ui/Dockerfile` pattern):
  `python:3.13.18-slim` pinned as that file pins it, `pip install --no-cache-dir -r aws-assist-tools/requirements.txt`,
  `COPY aws-assist-tools/server.py /app/server.py`, `USER 65534`, `CMD ["python", "-B", "/app/server.py"]`; the root
  `.dockerignore` gains `!aws-assist-tools/`.
- `aws-assist-tools/deploy/`: `build-image.sh` (env `ECR_REGISTRY`, `VERSION`), `aws-assist-tools.yaml` (Deployment and
  Service `aws-assist-tools` port 80 -> 8080 in namespace `aws-assist`, env from the two existing Secrets,
  `__IMAGE__`), `up.sh` (applies the Secret-free manifest, prints the address), `down.sh`.
- Terraform: `aws-assist-tools` joins `ecr_repositories` with a lifecycle policy keeping the newest 10 images
  (`terraform/container-registry.tf`).
- `deploy.yaml`: `Build and push AWS assist tools image` after `Build and push AWS assist UI image` writes
  `AWS_ASSIST_TOOLS_IMAGE`; `Deploy AWS assist tools` beside `Deploy AWS assist UI`; the destroy job deletes it
  directly after `Delete AWS assist UI (releases its load balancer)`.
- `docs/settings.md`: rows for `AWS_ASSIST_URL`, `POD_INSPECTOR_URL` and `AWS_ASSIST_TOOLS_IMAGE`.
- `aws-assist-tools/README.md`: the address, the two ways to reach it from an IDE (port-forward
  `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`, or the NLB), and
  `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`.
- Tests: the Dockerfile, `build-image.sh` with a fake `docker`, the manifest and `up.sh` with a fake `kubectl`, the
  ECR list and lifecycle, the new steps and their order, the settings rows.

## Piece 5: The tutor asks the tools server

An answer may be grounded in live cluster evidence, with the tool call it used named as a citation.

- `aws-assist-ui/mcptools.py`: `call_tool(url, name, args, timeout=60) -> dict` speaking MCP over
  `streamablehttp_client` (`initialize`, `call_tool`), run with `asyncio.run`; the result is the first item's JSON
  `text`. `TOOLS = {"describe_node", "pod_logs", "cost_report"}` and `ToolUnavailable`.
- `tutor.ask(..., toolbox=None)`: when `toolbox` is not None the first model call asks for `ToolPlan` (`calls`, at
  most 3, each `{"tool", "args"}` from `TOOLS`); each call runs through `toolbox(tool, args)` and its JSON is trimmed
  to 4000 characters; a failed call becomes `{"error": ...}` evidence. The answer call receives the evidence and
  `Citation` gains `tool: str | None = None`, validated against the calls actually made. No `toolbox` means today's
  single call, so the page keeps working when the tools server is down (`mcptools.ToolUnavailable` -> no tool plan).
- `app.py`: `Settings` gains `assist_tools_url` (`ASSIST_TOOLS_URL`); `_ask` passes a toolbox only when it is set and
  the question is not in `quiz` mode; `docs/settings.md` row.
- `index.html`: `renderAnswer` shows a `Tool evidence` section listing `answer.citations` entries that have a `tool`,
  and `answerSections` gains that title only when present.
- Tests: `mcptools.call_tool` against a real FastMCP server on 127.0.0.1 with one fake tool; `ToolPlan` parsing and
  its three-call cap; a tool-grounded answer validates, an invented tool name or an uncalled citation is rejected;
  the route passes a toolbox only when `ASSIST_TOOLS_URL` is set; `answerSections` includes the new title.
