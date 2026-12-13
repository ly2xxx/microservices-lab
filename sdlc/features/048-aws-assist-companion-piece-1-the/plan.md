<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#piece-1@38f54ed -->
## Approach
Add a read-only `tutor.focus_node()` that returns the selected node plus ordered touching links, extend `tutor.ask()` with an optional `focus` that adds the focus line and grounding rule under `aws-assist-tutor-v2`, then wire `app._ask()` to compute that focus, shape the retrieval query with the node label and kind, and pass the same focus to the tutor. Cover the pure tutor behaviour first, then the route-level wiring, with no new dependencies.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A node with both incoming and outgoing edges produces a focus record with the node's `id`, `kind`, `label`, `detail`, `flags` and every touching edge as a link in graph order; an empty or unknown node id produces no focus. | 1, 2, 3 | Phase 1 |
| Asking with a focus includes a `Focus node:` line with the focus record and the rule to ground the answer in it and claim nothing beyond it; the system prompt version is `aws-assist-tutor-v2`. | 4, 5, 6 | Phase 1 |
| A routed question for a conversation created with a node id retrieves with that node's label and kind added to the query and passes the focus to the tutor; a conversation without a node id behaves as before. | 7, 8, 9, 10 | Phase 2 |
| Tests cover focus links, unknown and missing ids, the focused system prompt, and the routed prompt; the existing tutor version and `ask` call pins are updated. | 11 | Phase 1, Phase 2 |
| The existing tests still pass. | 11 | Phase 1, Phase 2 |

## Phase 1: Focus record and focused tutor prompt
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/tutor.py, tests/test_aws_assist_companion_1.py, tests/test_aws_assist_ui_tutor.py -->
<!-- frozen: aws-assist-ui/app.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** `tutor.focus_node()` returns the specified ordered focus record, and `tutor.ask(..., focus=...)` adds the exact focus prompt under version `aws-assist-tutor-v2`.

**Changes:**
- `aws-assist-ui/tutor.py`:
  - Replace `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v1"` with `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v2"`.
  - Add after `_nodes`:
    ```python
    def focus_node(graph: dict, node_id: str | None) -> dict | None:
    ```
    Behaviour:
    - Return `None` when `node_id` is falsy (`None` or `""`).
    - Build `nodes = _nodes(graph)` and `by_id = {node.get("id"): node for node in nodes if node.get("id")}`.
    - Find the selected node with `next((node for node in nodes if node.get("id") == node_id), None)`; return `None` when not found.
    - Return exactly:
      ```python
      {
          "id": selected.get("id"),
          "kind": selected.get("kind"),
          "label": selected.get("label"),
          "detail": selected.get("detail"),
          "flags": selected.get("flags", []),
          "links": links,
      }
      ```
    - Build `links` by iterating `graph.get("graphs", [])` in list order, then each region’s `region.get("edges", [])` in list order. For each edge:
      - If `edge.get("from") == node_id`, set `direction = "out"` and `other_id = edge.get("to")`.
      - Else if `edge.get("to") == node_id`, set `direction = "in"` and `other_id = edge.get("from")`.
      - Else continue.
      - If `by_id.get(other_id)` is `None`, continue.
      - Append:
        ```python
        {
            "label": edge.get("label"),
            "direction": direction,
            "node": {
                "id": other.get("id"),
                "kind": other.get("kind"),
                "label": other.get("label"),
            },
        }
        ```
  - Change `ask` to:
    ```python
    def ask(question: str, mode: str, history: list, chunks: list, graph: dict,
            llm: Callable[[dict], dict], focus: dict | None = None) -> tuple[TutorAnswer, dict]:
    ```
  - Keep the existing system prompt construction and existing validation/retry/return behaviour. When `focus is not None`, append exactly these two lines to the system message content:
    ```text
    Focus node: <json.dumps(focus)>
    The learner is looking at this box; ground the answer in it and its links, and claim nothing about it beyond this record.
    ```
    Use the module’s existing `json` import for `json.dumps(focus)`. When `focus is None`, append neither line.
  - Ensure the system message still contains `SYSTEM_PROMPT_VERSION` exactly as before, now `aws-assist-tutor-v2`.
- `tests/test_aws_assist_ui_tutor.py`:
  - Import `SYSTEM_PROMPT_VERSION` from `tutor` if it is not already imported.
  - Update every exact pin of `"aws-assist-tutor-v1"` to `"aws-assist-tutor-v2"`.
  - Update any exact expected chat-completions body/system-message assertion to the v2 system content.
  - Existing `ask(...)` calls remain valid because `focus` defaults to `None`; do not add focus to unfocused existing tests.
- `tests/test_aws_assist_companion_1.py` (new file):
  - Add `ROOT = Path(__file__).resolve().parents[1]` and `sys.path.insert(0, str(ROOT / "aws-assist-ui"))`.
  - Import `json`, `pytest`, `Chunk` from `corpus`, `SYSTEM_PROMPT_VERSION`, `ask`, `focus_node` from `tutor`.
  - Define a `FakeLLM` that records `self.bodies` and returns one queued chat-completions response:
    ```python
    class FakeLLM:
        def __init__(self, *responses): self.responses = list(responses); self.bodies = []
        def __call__(self, body): self.bodies.append(body); return self.responses.pop(0)
    ```
  - Define `_chat_response(answer)` returning `{"choices": [{"message": {"content": json.dumps(answer)}}], "usage": {"prompt_tokens": 1, "completion_tokens": 2}}`.
  - Define a valid tutor answer helper with `services`, `summary`, `key_concepts`, `in_this_cluster` pointing at `i-a`, all six `architect_lens` keys, `exam_domain`, `common_traps`, one citation to `c1`/`aws-assist-ui/notes/vpc-networking.md`, and `confidence`.
  - Define the focus graph with `i-a` selected, `lb-b` and `svc-c` in region `eu-west-1`, `vol-d` and `eip-e` in region `us-east-1`, and edges in this order: `i-a -> lb-b` (`routes to`), `svc-c -> i-a` (`calls`), `i-a -> vol-d` (`attached`), `eip-e -> i-a` (`maps`).

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_1.py`, test `test_focus_node_returns_node_and_links_in_graph_order`: builds the focus graph, calls `focus_node(graph, "i-a")`, asserts the returned dict equals the selected node’s `id="i-a"`, `kind="instance"`, `label="A"`, `detail="A detail"`, `flags=["warning"]`, and `links` exactly in order: `out` to `lb-b`, `in` from `svc-c`, `out` to `vol-d`, `in` from `eip-e`. This proves spec behaviours 3 and graph-order link construction.
- [ ] `tests/test_aws_assist_companion_1.py`, test `test_focus_node_returns_none_for_missing_empty_or_unknown_id`: parameterizes `node_id` as `None`, `""`, and `"missing"` against the focus graph, plus `{"graphs": []}` with `"i-a"`, and asserts each call returns `None`. This proves spec behaviours 1 and 2.
- [ ] `tests/test_aws_assist_companion_1.py`, test `test_ask_focus_adds_focus_line_rule_and_v2`: calls `focus = focus_node(graph, "i-a")`, then `ask("What is this?", "learn", [], [Chunk("c1", "aws-assist-ui/notes/vpc-networking.md", "text")], graph, llm, focus=focus)` with `FakeLLM(_chat_response(valid_answer))`; asserts `SYSTEM_PROMPT_VERSION == "aws-assist-tutor-v2"`, the first system message contains `f"Focus node: {json.dumps(focus)}"`, contains the exact rule text, and contains `aws-assist-tutor-v2`. This proves spec behaviours 4 and 5.
- [ ] `tests/test_aws_assist_companion_1.py`, test `test_ask_without_focus_omits_focus_line_but_uses_v2`: calls `ask(..., focus=None)` with the same chunk/graph/fake response; asserts `"Focus node:" not in system` and `"aws-assist-tutor-v2" in system`. This proves spec behaviour 6.
- [ ] `tests/test_aws_assist_ui_tutor.py` still passes after replacing the v1 version pin with v2 and updating any exact system-message body pin.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_1.py tests/test_aws_assist_ui_tutor.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Route focus into retrieval and the tutor
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, tests/test_aws_assist_companion_1.py -->
<!-- frozen: aws-assist-ui/tutor.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** `_ask` adds the matching node’s label and kind to the retrieval query, passes the same focus record to `tutor.ask`, and leaves conversations without a matching node on the old query and `focus=None`.

**Changes:**
- `aws-assist-ui/app.py`:
  - Inside the existing internal `_ask(learner, conversation)`, keep the method name, signature, route behaviour, daily-limit checks, validation, and fallback retrieval string unchanged.
  - Reuse a single graph value for focus and tutor, introducing it if the existing code does not already have one:
    ```python
    graph = get_graph()
    focus = tutor.focus_node(graph, conversation.node_id)
    ```
  - Replace the retrieval query argument to `corpus.search` with:
    ```python
    query = (
        f"{conversation.title} {focus['label']} {focus['kind']} {question}"
        if focus is not None
        else f"{conversation.title} {question}"
    )
    ```
    and call `corpus.search(chunks, query, k=SEARCH_K)`, keeping the existing fallback query `"SAA-C03 exam domains Well-Architected"` unchanged.
  - Pass `focus=focus` as the final keyword argument to `tutor.ask(...)`, keeping every other existing argument and the existing `_litellm_post` call unchanged.
- `tests/test_aws_assist_companion_1.py`:
  - Add imports needed for the route test: `app`, `MemoryStore`, `tutor`, `Chunk`, and the frozen helper fixtures/values from `test_aws_assist_ui_tutor_routes`:
    ```python
    from test_aws_assist_ui_tutor_routes import GRAPH, _answer, _call, corpus_dir, server
    ```
    Also add `ROOT / "aws-assist-ui"` to `sys.path` for `app` and `store` imports.
  - Define a local `_recording_search(monkeypatch)` pattern using a list `queries`, replacing `app.corpus.search` with a function `(chunks, query, k=6)` that appends `query` and returns one `Chunk` built from `_answer()["citations"][0]`.
  - Define a local `_recording_post(monkeypatch)` pattern using a list `bodies`, replacing `app._litellm_post` with `(settings, learner_name, body)` that appends `body` and returns a chat-completions response whose content is `json.dumps(_answer())`.
  - Define a wrapper around `app.tutor.ask` that records the `focus` keyword and then calls the real `app.tutor.ask` with the same arguments.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_1.py`, test `test_route_question_with_node_id_uses_focus_for_query_and_tutor`: creates `MemoryStore`, creates learner `"alice"` with `store.create_learner("alice")`, takes `node = GRAPH["graphs"][0]["nodes"][0]`, creates a conversation with `store.create_conversation(learner.id, "learn", "Focus title", node_id=node["id"])`, starts the frozen `server` fixture with that store, patches `app.corpus.search`, `app._litellm_post`, and `app.tutor.ask` as above, and POSTs the same question route/body used by `test_create_list_get_conversation_and_messages_oldest_first` with `auth=("alice", token)`. Asserts the status is 200, `queries == [f"{conversation.title} {node['label']} {node['kind']} What is this?"]`, `focuses == [tutor.focus_node(GRAPH, node["id"])]`, and the recorded LiteLLM body’s first system message contains `Focus node:`, `node["id"]`, and `aws-assist-tutor-v2`. This proves spec behaviours 7, 8, and 10.
- [ ] `tests/test_aws_assist_companion_1.py`, test `test_route_question_without_matching_node_id_keeps_old_query_and_no_focus`: parameterizes `node_id` as `None` and `"missing"`, creates separate conversations with those ids, POSTs the same question route/body, and asserts `queries == [f"{conversation.title} What is this?"]`, `focuses == [None]`, the LiteLLM body’s system message does not contain `"Focus node:"`, and it still contains `aws-assist-tutor-v2`. This proves spec behaviour 9.
- [ ] The frozen existing `tests/test_aws_assist_ui_tutor_routes.py` suite still passes with the new `focus=focus` keyword.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_1.py tests/test_aws_assist_ui_tutor_routes.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The exact system-prompt text is pinned by tests; Phase 1’s focused and unfocused prompt tests catch missing `Focus node:`, missing rule text, wrong version, or a focus line on unfocused calls.
- Existing tutor tests may pin the v1 string or an exact body; Phase 1’s `tests/test_aws_assist_ui_tutor.py` run catches those pins.
- `app._ask` changes can break existing route tests even when the tutor is correct; Phase 2 runs the frozen route suite.
- Graph ordering and endpoint lookup can be wrong if regions or edge lists are not iterated in order; Phase 1’s exact ordered-link test catches this.
- The approved design’s retrieval expression names `focus['node']['label']` while `focus_node` returns top-level `label`/`kind`; the plan uses top-level fields, noted under Open questions, and Phase 2 asserts the resulting query string.

## Open questions
- The approved design’s retrieval expression uses `focus['node']['label']` and `focus['node']['kind']`, but the approved `focus_node` shape puts `label` and `kind` at the top level. Assumption: `_ask` reads `focus['label']` and `focus['kind']`; the query string remains `"{title} {label} {kind} {question}"`, and no nested `node` key is added to the focus record.
- If an edge touching the selected node names an endpoint absent from every `graph["graphs"][*]["nodes"]`, assumption: skip that link because the required endpoint `node` object cannot be built. If the same node id appears in multiple regions, assumption: the first node in `_nodes(graph)` is the selected node, and the last same-id node in `by_id` supplies endpoint records. Self-loop assumption: one link with `direction="out"`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/048-aws-assist-companion-piece-1-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/048-aws-assist-companion-piece-1-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

