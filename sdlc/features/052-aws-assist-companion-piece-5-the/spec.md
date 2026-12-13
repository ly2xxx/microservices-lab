<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-5@d72bb74 -->
## Summary
Adds an optional tool-grounded path to the AWS assist tutor: when `ASSIST_TOOLS_URL` is set and the conversation is not in quiz mode, the tutor can request up to three read-only tool calls, pass trimmed JSON evidence to the answer model, and accept citations that name an executed tool. When the setting is absent, the mode is quiz, or the tools server is unavailable, the existing single-call tutor behavior and page continue to work. The page gains a `Tool evidence` section only when tool citations are present, and `ASSIST_TOOLS_URL` is documented.

## Behaviour
1. Given a real FastMCP server on `127.0.0.1` with one fake tool whose first result item’s `text` is JSON, when `mcptools.call_tool(url, name, args)` is called, then it returns the dict decoded from that first result item’s JSON `text`.
2. Given no MCP server is listening at the supplied URL, when `mcptools.call_tool(url, name, args)` is called, then it raises `mcptools.ToolUnavailable`.
3. Given `mcptools.TOOLS` is read, then it equals `{"describe_node", "pod_logs", "cost_report"}`.
4. Given `tutor.ask` is called with `toolbox=None`, when it produces the tutor answer, then it makes exactly one `llm` call and does not request a `ToolPlan`.
5. Given `tutor.ask` is called with a toolbox and the first `llm` response is a `ToolPlan` with four calls, when the plan is processed, then only the first three calls are passed to `toolbox`, in plan order.
6. Given a `ToolPlan` contains a call whose `tool` is not in `mcptools.TOOLS`, when the plan is processed, then no call with that tool name is passed to `toolbox`.
7. Given a `ToolPlan` contains two successful calls with distinct JSON results, when `tutor.ask` makes the answer `llm` call, then the request body contains both evidence texts in plan order.
8. Given a tool call returns JSON whose serialized text is longer than 4000 characters, when its evidence is passed to the answer `llm` call, then the evidence text is exactly the first 4000 characters.
9. Given a tool call raises an exception other than `mcptools.ToolUnavailable`, when `tutor.ask` makes the answer `llm` call, then that call’s evidence is a JSON object with an `error` key containing the exception message and the answer call still happens.
10. Given `mcptools.ToolUnavailable` prevents a tool plan, when `tutor.ask` runs, then it falls back to the existing single `llm` call with no tool evidence.
11. Given `tutor.ask` executed calls named `pod_logs` and `cost_report`, when the answer contains citations whose `tool` is `pod_logs` or `cost_report`, then the answer is valid.
12. Given `tutor.ask` executed no call named `describe_node`, when the answer contains a citation with `tool` `describe_node`, then validation rejects it and, after the existing retry, `TutorInvalid` is raised if it remains invalid.
13. Given the answer contains a citation with `tool` `"delete_pod"` not in `mcptools.TOOLS`, when validated, then it is rejected.
14. Given the answer contains a citation without a `tool`, when validated, then the existing chunk/source validation is unchanged.
15. Given `ASSIST_TOOLS_URL` is unset or empty, when the ask route handles a non-quiz question, then `tutor.ask` is called with `toolbox=None`.
16. Given `ASSIST_TOOLS_URL` is set and the conversation mode is `learn`, `compare`, or `explain`, when the ask route handles a question, then `tutor.ask` is called with a non-None toolbox.
17. Given `ASSIST_TOOLS_URL` is set and the conversation mode is `quiz`, when the ask route handles a question, then `tutor.ask` is called with `toolbox=None`.
18. Given an answer has at least one citation with a non-empty `tool`, when `answerSections(answer)` is called, then the returned list includes `"Tool evidence"`.
19. Given an answer has no citations or no citation with a non-empty `tool`, when `answerSections(answer)` is called, then the returned list does not include `"Tool evidence"` and the call does not throw.
20. Given an answer has citations with `tool`, when `renderAnswer` renders it, then it creates a `Tool evidence` section listing those citations and writes their text with `textContent`, not `innerHTML`.
21. Given `docs/settings.md` is read, then it contains a row for `ASSIST_TOOLS_URL`.
22. Given the existing pytest suite, when it is run offline, then all pre-existing tests pass.

## Interfaces
- **`aws-assist-ui/mcptools.py`** (new file):
  - `TOOLS = {"describe_node", "pod_logs", "cost_report"}`
  - `class ToolUnavailable(Exception)`
  - `def call_tool(url: str, name: str, args: dict, timeout: int = 60) -> dict`

- **`aws-assist-ui/models.py`**:
  - `Citation` gains an optional field: `tool: str | None = None`.

- **`aws-assist-ui/tutor.py`**:
  - Internal plan payload named `ToolPlan` with `calls`, at most 3, each a mapping `{"tool": str, "args": dict}` whose `tool` is in `mcptools.TOOLS`.
  - `ask` gains one optional parameter after `focus`: `toolbox: Callable[[str, dict], dict] | None = None`, keeping the existing return type `tuple[TutorAnswer, dict]`.

- **`aws-assist-ui/app.py`**:
  - `Settings` gains `assist_tools_url: str | None = None`.
  - `load_settings` reads `ASSIST_TOOLS_URL` into `Settings.assist_tools_url`.
  - `_ask(learner, conversation)` keeps its existing signature and passes `toolbox` to `tutor.ask` only when `assist_tools_url` is set and `conversation.mode != "quiz"`.

- **`aws-assist-ui/index.html`**:
  - `answerSections(answer)` keeps its existing signature and includes `"Tool evidence"` only when at least one entry in `answer.citations` has a non-empty `tool`.
  - `renderAnswer(answer)` keeps its existing signature and renders a `Tool evidence` section for citations with a `tool`, using `textContent`.

- **`docs/settings.md`**:
  - Add a row documenting `ASSIST_TOOLS_URL`.

## Out of scope
- Changing the tools server’s tool set or adding any tool that writes to Kubernetes, AWS, or the history store.
- New GitHub secrets or variables; the existing Secrets tokens continue to authenticate the read-only calls.
- A new Python package; `mcp==1.30.0` is reused.
- Embeddings or pgvector, TLS, per-learner LiteLLM keys, ingesting AWS documentation, and any change to cluster state.
- Tool use in quiz mode or changes to quiz-mode answer behavior.
- Changing `TutorAnswer` fields beyond `Citation.tool`.

## Open questions
- The approved piece lists `describe_node` in `TOOLS`, while `aws-assist-tools/server.py` exposes `node_details`. Assumption: this change keeps `mcptools.TOOLS` exactly as approved and does not resolve or add the `describe_node` to `node_details` mapping.
- The approved piece names `ToolPlan` but not its module or exact Pydantic field types. Assumption: it is an internal `tutor.py` payload with `calls` capped at three, and an invalid tool name is not passed to the toolbox.
- The approved text says `ToolUnavailable` prevents a tool plan but not where the fallback lives. Assumption: `tutor.ask` catches it and performs the existing single model call with no tool evidence.
- The approved text does not say whether a citation with `tool` must also be a retrieved chunk. Assumption: citations with `tool` are validated against executed tool names; citations without `tool` keep existing chunk/source validation.
- The exact prompt/body shape for tool evidence is unspecified. Assumption: evidence is included as text in the answer call body; tests check the evidence text appears in order and is trimmed, not a new public field.
