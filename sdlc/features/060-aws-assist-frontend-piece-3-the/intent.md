<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-3@d80b863 -->
# Intent: AWS assist frontend piece 3: the tutor and its store hold up

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Learners and admins using the AWS assist tutor depend on it to answer questions, keep quiz progress, and show a current diagram. The quality run found seven failures where malformed tool data or MCP errors can crash or truncate a tutor answer, parallel asks can pass the daily limit, quiz progress can be lost, and graph collection can block or fail on one missing network interface. Those failures cost learners correct answers and progress, and cost operators a stale or unavailable diagram and a pod that may run out of memory.

## Outcome
The seven failures from the quality run stop happening in `aws-assist-ui`. Malformed tool plans and MCP error results are handled as data, asks are serialized per learner, quiz progress increments atomically, graph reads return cached or last-good data with a bounded retry and nonblocking collection, partial network-interface failures are tolerated, the deployment's memory is raised, and the Postgres store returns account roles as piece 2 requires. A prototype of exactly this change breaks no existing test.

## Done when
- `tutor._parse_tool_plan` returns an empty `ToolPlan()` for content that is not JSON or `calls` that is not a list instead of raising; `mcptools.call_tool` raises `ToolUnavailable` only when the server cannot be reached or times out, while a result with `isError`, no content or non-JSON text returns `{"error": <first 200 characters>}` via `_result_dict` (`ERROR_CHARS = 200`), so `_execute_tool_plan` keeps the other calls' evidence, and the module docstring is updated.
- For one learner, parallel asks cannot pass the daily limit: the per-learner lock dictionary inside `make_handler`, guarded by its own lock, covers the `questions_today` check through the stored message, and the body after the lock is `_ask_locked(learner, conversation, question)`.
- `Store.add_quiz_result(learner_id, domain, service, correct: bool)` atomically adds one quiz attempt and sets `last_seen` to now in Postgres and under a `threading.Lock` in `MemoryStore`; `_quiz` calls it, while `record_quiz` stays for existing tests and MCP seeding.
- `get_graph` returns a fresh cached graph at once; after a failed collect it keeps returning the last good graph (`{"graphs": []}` if none) for `GRAPH_RETRY_SECONDS = 30.0` before retrying, using `cache["failed_at"]` for that window, and takes the existing collect `lock` with `acquire(blocking=False)` so a running collect returns the last good graph; `graph._fetch_network_interfaces` retries one id at a time when the batch call fails with `InvalidNetworkInterfaceID.NotFound`, skips those ids, and still sends any other error to `_guarded`.
- `deploy/aws-assist-ui.yaml` requests 96Mi and limits 256Mi memory with cpu unchanged; `PostgresStore.verify_token`, `disable_learner`, `reset_token` and `session` return the row's `role`, tested with a fake `_tx` cursor returning dict rows; and `tests/test_aws_assist_frontend_3.py` has one or more tests for each failure and those role returns.
- The existing tests still pass.

## Not in scope
- Changing the `/api/graph` route; it remains unchanged.
- Removing `record_quiz`, which stays for tests and MCP seeding.
- Changing tutor prompts, models, the daily-limit value, or adding Python dependencies.
- Changing cpu requests or limits, replicas, or designing for more than one replica.
- Frontend page, TypeScript, styling, diagram SVG or per-kind colour work.
- Fixing unrelated quality findings or changing the quiz schema.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-frontend.md#rules-for-every-piece`
- `docs/aws-assist-frontend.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-frontend.md#done`
- `docs/aws-assist-frontend.md#piece-3`

