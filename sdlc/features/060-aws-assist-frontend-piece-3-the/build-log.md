# Build log: 060-aws-assist-frontend-piece-3-the

## Phase 1: Harden tutor tool plans and MCP results

**Status:** done. **Files:** `aws-assist-ui/tutor.py`, `aws-assist-ui/mcptools.py`, `tests/test_aws_assist_frontend_3.py`
(new).

`_parse_tool_plan` returns an empty plan for empty or non-JSON content and for `calls` that is not a list, instead of
raising. `mcptools.call_tool` raises `ToolUnavailable` only for the transport (no server, refused connection, timeout);
an MCP error result, missing content or non-JSON text comes back as `{"error": <first 200 characters>}`, so
`_execute_tool_plan` (unchanged: it already kept a call's error dict as evidence) keeps the other calls' evidence.

- `sdlc_stage.py verify --feature 060-aws-assist-frontend-piece-3-the --phase 1`: PASSED (10 passed; scope inside
  targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1383 passed, 11 skipped.

**Deviations:**
- `call_tool` catches `Exception` around the transport call, not only `(TimeoutError, OSError)`. Shown here: a call to
  a closed port raises an `ExceptionGroup` (anyio/httpx), which is neither, so the plan's catch would break the frozen
  `tests/test_aws_assist_companion_5_mcptools.py::test_call_tool_raises_tool_unavailable_when_no_server`. The result is
  read after that `try`, so a tool error is still data, never `ToolUnavailable`.
- `_call_tool` now returns the MCP result as a dict (`result.model_dump(mode="json")`), the shape the plan's tests give
  `call_tool`. A dict with neither `content` nor `isError` is returned as it is: the frozen
  `tests/test_aws_assist_workspace_2.py::test_mcptools_call_tool_forwards_request_id` fakes `_call_tool` returning `{}`
  and expects `{}` back.
- `_parse_tool_plan` keeps its existing filtering (known tools, dict args, the first three) rather than
  `ToolPlan(calls=decoded["calls"])`, which would drop it; the plan says the existing parsing stays unchanged.
- `_execute_tool_plan` needed no change. Its test builds `ToolPlanCall(tool=...)` with real tool names (the model's
  field is `tool`, not `name`, as the plan's Risks allow) and checks the real return value
  `(evidence, executed, unreachable)`: `unreachable is False` where the plan wrote `used is True`.
- Extra test: `test_call_tool_returns_the_json_of_a_good_result`.
