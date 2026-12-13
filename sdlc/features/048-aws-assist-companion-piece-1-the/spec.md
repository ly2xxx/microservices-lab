<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#piece-1@a2f8e4c -->
## Summary
Learners who open a tutor conversation from a diagram node now get answers grounded in that node and its direct links. The server builds a read-only focus record, adds its label and kind to retrieval, and uses an `aws-assist-tutor-v2` system prompt that includes the focus and the grounding rule; conversations without a node id keep today’s behavior.

## Behaviour
1. Given `node_id` is `None` or `""`, when `tutor.focus_node(graph, node_id)` is called, then it returns `None`.
2. Given `node_id` is not present in any `graph["graphs"][*]["nodes"]`, including an empty `{"graphs": []}` graph, when `tutor.focus_node(graph, node_id)` is called, then it returns `None`.
3. Given a graph whose selected node has at least one incoming and one outgoing edge, when `tutor.focus_node(graph, node_id)` is called, then it returns a dict with the selected node’s `id`, `kind`, `label`, `detail`, `flags`, and a `links` list containing one entry for every edge that touches the node in graph order; each link is `{"label": <edge label>, "direction": "out" | "in", "node": {"id": <other endpoint id>, "kind": <other endpoint kind>, "label": <other endpoint label>}}`, with `direction` `"out"` for an edge whose `from` is the selected node and `"in"` for an edge whose `to` is the selected node, ordered as the edges appear across `graph["graphs"]` and within each region’s `edges` list.
4. Given `tutor.ask(..., focus=<focus dict>)`, when it builds the chat-completions body, then the system message contains the line `Focus node: <json.dumps(focus)>` and the rule `the learner is looking at this box; ground the answer in it and its links, and claim nothing about it beyond this record`.
5. Given any `tutor.ask` call, when it builds the system message, then the system prompt contains `aws-assist-tutor-v2`.
6. Given `tutor.ask(..., focus=None)`, when it builds the system message, then the system message contains no `Focus node:` line.
7. Given a conversation whose stored `node_id` matches a node in `get_graph()`, when `app._ask(learner, conversation)` retrieves chunks, then `corpus.search` is called with query `f"{conversation.title} {focus['node']['label']} {focus['node']['kind']} {question}"`.
8. Given a conversation whose stored `node_id` matches a node in `get_graph()`, when `app._ask(learner, conversation)` calls `tutor.ask`, then the `focus` argument equals `tutor.focus_node(get_graph(), conversation.node_id)`.
9. Given a conversation whose stored `node_id` is `None` or does not match any node in `get_graph()`, when `app._ask(learner, conversation)` handles a question, then the retrieval query is the existing `f"{conversation.title} {question}"` query and `tutor.ask` receives `focus=None`.
10. Given a conversation created with a matching `node_id`, when the question route calls LiteLLM, then the request body’s system message contains `Focus node:`, the selected node id, and `aws-assist-tutor-v2`.
11. Given the new test module `tests/test_aws_assist_companion_1.py` and the updated `tests/test_aws_assist_ui_tutor.py`, when `pytest` runs offline, then the tests prove focus links, unknown and missing ids, the focused system prompt, the routed prompt, the `aws-assist-tutor-v2` pin, and the `ask` call pins, and all existing tests pass.

## Interfaces
- `aws-assist-ui/tutor.py`: add `def focus_node(graph: dict, node_id: str | None) -> dict | None`.
- `aws-assist-ui/tutor.py`: change `def ask(question: str, mode: str, history: list, chunks: list, graph: dict, llm: Callable[[dict], dict], focus: dict | None = None) -> tuple[TutorAnswer, dict]`.
- `aws-assist-ui/tutor.py`: change `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v2"`.
- `aws-assist-ui/app.py`: existing internal `_ask(learner, conversation)` keeps its signature and now calls `tutor.focus_node(get_graph(), conversation.node_id)`, uses the focused retrieval query when the result is not `None`, and passes `focus=focus` to `tutor.ask`.
- `tests/test_aws_assist_companion_1.py`: new pytest module for the behaviour above.
- `tests/test_aws_assist_ui_tutor.py`: update the `SYSTEM_PROMPT_VERSION` pin and `ask` call pins for the `focus` keyword where focused behavior is asserted.

## Out of scope
Later AWS assist companion pieces, their tools server, and any deployment, workflow or settings changes. No new GitHub secret or variable and no new Python package. No page-behaviour change beyond the node id already stored by the diagram. No change to `Store`, `MemoryStore`, `PostgresStore`, conversation creation, `TutorAnswer`, or existing response shapes. No embeddings or pgvector, TLS, per-learner LiteLLM keys, AWS documentation ingestion, or tools that change the cluster.

## Open questions
None.
