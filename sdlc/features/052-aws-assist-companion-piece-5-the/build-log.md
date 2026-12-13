# Build log: 052 aws-assist-companion-piece-5-the

## Phase 1: Add the read-only MCP client
**Status:** done. **Files:** `aws-assist-ui/mcptools.py` (new), `aws-assist-ui/requirements.txt`,
`tests/test_aws_assist_companion_5_mcptools.py` (new).

Added `mcptools` with `TOOLS = {"describe_node", "pod_logs", "cost_report"}`, `ToolUnavailable`, the async
`_call_tool` (`streamablehttp_client` -> `ClientSession.initialize` -> `call_tool`, the first result item's JSON `text`)
and the synchronous `call_tool(url, name, args, timeout=60)` that turns every failure into `ToolUnavailable`. Pinned
`mcp==1.30.0` in the AWS assist UI's requirements. The new test file starts a real FastMCP server subprocess with one
fake tool on a free port.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_5_mcptools.py -v` -> 3 passed. On this Windows host the
  connection test first failed with `ToolUnavailable` because a system proxy makes httpx route loopback through it;
  with `NO_PROXY=*` for the run, the same three tests pass. The ubuntu Phase check is authoritative.

Deviations: none.

## Phase 2: Add the tutor tool plan, evidence, and tool-citation validation
**Status:** done. **Files:** `aws-assist-ui/models.py`, `aws-assist-ui/tutor.py`,
`tests/test_aws_assist_companion_5_tutor.py` (new).

`Citation` gained `tool: str | None = None`. `tutor` gained `TOOL_EVIDENCE_LIMIT`, `TOOL_PLAN_PROMPT`, `ToolPlanCall`,
`ToolPlan`, `_parse_tool_plan` (known tools only, dict args only, first three), `_evidence_text` (compact JSON cut to
4000), `_tool_plan_body`, `_execute_tool_plan` (evidence in plan order, `ToolUnavailable` aborts the plan) and
`_with_tool_evidence`; `_validate` now takes `allowed_tools` and validates a citation with a `tool` against
`mcptools.TOOLS` and the tools actually called, leaving chunk validation for citations without one; `ask` gained
`toolbox=None`, requests a plan first when it is set, and keeps the one answer plus one retry.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_5_tutor.py tests/test_aws_assist_ui_tutor.py tests/test_aws_assist_companion_1.py -v`
  -> 28 passed.

Deviations:

- `_tool_plan_body` drops `response_format` from the plan request. The plan's text copies the answer body as-is, but that
  body carries the `TutorAnswer` JSON schema, which would force the model to answer with a `TutorAnswer` instead of the
  `ToolPlan` the same plan (and the document's piece 5) asks the first call for; without that schema the call can return
  `{"calls": [...]}`. The phase's tests do not pin `response_format`, and the answer call keeps it.
- `_parse_tool_plan` returns an empty plan when the content is not a JSON object, rather than raising; a model answer
  that is not an object is treated as "no tools", which is the same path as an empty plan.
