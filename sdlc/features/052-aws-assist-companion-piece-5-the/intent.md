<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-5@7dac17b -->
# Intent: Tutor asks the tools server for live evidence

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Learners using the AWS assist tutor can get an answer that sounds authoritative while it is grounded only in the notes and the cached cluster graph. When a question depends on live cluster state, they must leave the tutor, query the tools server or its underlying UIs, and reconcile the result by hand. That costs time and makes answers harder to trust or audit when live evidence should have been cited.

## Outcome
Once this is done, a non-quiz tutor answer can ask the read-only tools server for live cluster evidence when `ASSIST_TOOLS_URL` is configured, and its citations can name the tool call that supplied the evidence. If the setting is absent or the tools server is unavailable, the tutor keeps today's single-call behavior and the page still works. This belongs in `aws-assist-ui/`, with the new setting documented in `docs/settings.md`.

## Done when
- `mcptools.call_tool` succeeds against a real FastMCP server on `127.0.0.1` with one fake tool and returns the first result item's JSON `text`.
- The tutor's tool plan accepts only `describe_node`, `pod_logs`, and `cost_report`, is parsed and capped at three calls; each call's JSON evidence is passed to the answer call, trimmed to 4000 characters, and a failed call becomes `{"error": ...}` evidence.
- A tool-grounded answer validates only citations for tools actually called; an invented tool name or a citation for an uncalled tool is rejected.
- The ask route supplies a toolbox only when `ASSIST_TOOLS_URL` is set and the mode is not `quiz`, and `docs/settings.md` documents that setting; without a toolbox, or when `mcptools.ToolUnavailable` prevents a tool plan, the existing single model call is unchanged and the page keeps working.
- The page shows a `Tool evidence` section for citations that have a `tool`, and `answerSections` includes that title only when such citations are present.
- The existing tests still pass.

## Not in scope
- Changing the tools server's tool set, or adding any tool that writes to Kubernetes, AWS or the history store.
- New GitHub secrets or variables; the existing Secrets tokens continue to authenticate the read-only calls.
- A new Python package; `mcp==1.30.0` is reused.
- Embeddings or pgvector, TLS, per-learner LiteLLM keys, ingesting AWS documentation, and any change to cluster state.
- Tool use in quiz mode or changes to quiz-mode answer behavior.

## Open questions
- The approved piece lists `describe_node` in `TOOLS`, while the existing tools server exposes `node_details`. Assumption: the approved piece is authoritative for this intent, and the later spec resolves whether `describe_node` maps to the existing `node_details` tool before code.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-companion.md#rules-for-every-piece`
- `docs/aws-assist-companion.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-companion.md#done`
- `docs/aws-assist-companion.md#piece-5`

