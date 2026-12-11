# Build log: 042-aws-assist-tutor-piece-6-aws

## Phase 1: MCP server skeleton, auth, and error plumbing

- Files: `aws-assist-mcp/server.py`, `aws-assist-mcp/requirements.txt`, `requirements-dev.txt`, `tests/test_aws_assist_mcp.py` (PR #340).
- Verify: `python -m pytest tests/test_aws_assist_mcp.py -v -k "server_lists or api_"`: 8 passed. Whole suite: 1071 passed. Phase check: success.
- Deviations: none in behaviour. The timeout is a module constant `TIMEOUT = 60`; the missing-variable messages add what the variable is; docstrings say more for the MCP client.

## Phase 2: Tool behaviour against the real app handler

- Files: `tests/test_aws_assist_mcp.py` (PR #341); `server.py` needed no change.
- Verify: `python -m pytest tests/test_aws_assist_mcp.py -v -k "tool_"`: 9 passed. Phase check: success.
- Deviation (the plan contradicted the code): `GET /api/progress` always returns the four SAA-C03 domains (`app.DOMAINS`), each summed from the store's progress rows (`quiz_correct`, `quiz_total`) and `domain_counts`. A `progress` stub returning `[{"domain": "secure"}]` would make the route raise `KeyError`, and an empty learner gets four zero rows, not `[]`. So `test_tool_learner_progress_returns_api_domains` records a quiz with `MemoryStore.record_quiz` and asserts the tool's result equals the API's, the four domains in order and `secure` at 1 of 2; `test_tool_learner_progress_empty` expects the four zero rows.

## Phase 3: README, setup docs, and dependency assertions

- Files: `aws-assist-mcp/README.md`, `README.md` (the `## AWS assist UI` pointer replaces "comes next"; a layout line), `tests/test_aws_assist_mcp.py` (PR #342).
- Verify: `python -m pytest tests/test_aws_assist_mcp.py -v -k "requirements or readme"`: 3 passed. Whole suite: 1083 passed. Phase check: success.
- Also checked: `python3 aws-assist-mcp/server.py` driven over real stdio by the `mcp` client (`stdio_client`, `ClientSession`) against a running aws-assist-ui with a MemoryStore: the five tools listed, `create_learner` and `list_learners` worked.
- Deviations: none.
- Not testable here: the server against a deployed UI through the NLB or a port-forward.
