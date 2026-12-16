<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-3@91c3f1c -->
## Summary
This change hardens the AWS assist tutor and its stores so malformed tool plans, MCP error results, parallel asks, quiz progress updates, and diagram collection no longer crash, truncate answers, exceed the daily limit, or lose progress. It also raises the UI deployment’s memory limits and makes the Postgres store return account roles as piece 2 requires.

## Behaviour
1. Given `tutor._parse_tool_plan` receives content that is empty, whitespace, or not valid JSON, when it is called, then it returns an empty `ToolPlan()` and does not raise.
2. Given `tutor._parse_tool_plan` receives JSON whose `calls` value is missing or is not a list, when it is called, then it returns an empty `ToolPlan()` and does not raise.
3. Given the MCP server cannot be reached or times out, when `mcptools.call_tool` is called, then it raises `ToolUnavailable`.
4. Given an MCP result has `isError` true or non-JSON text, when `mcptools.call_tool` returns it, then it returns `_result_dict(result)`, a dict whose `"error"` value is the first `ERROR_CHARS` (200) characters of the result text, without raising `ToolUnavailable`.
5. Given an MCP result has no content, when `mcptools.call_tool` returns it, then it returns a dict containing an `"error"` key without raising `ToolUnavailable`.
6. Given one tool call returns a valid result and another tool call returns an error result (`isError`, no content, or non-JSON text), when `_execute_tool_plan` executes the plan, then the valid call’s evidence is kept and the error result is treated as data rather than aborting the plan.
7. Given `aws-assist-ui/mcptools.py`, when its module docstring is inspected, then it documents that `ToolUnavailable` is only for an unreachable server or timeout and that error results are returned as `{"error": ...}` data.
8. Given two concurrent asks for the same learner and the daily limit allows exactly one more question, when both asks execute, then only one stored message is added, the other receives the existing daily-limit outcome, and `questions_today` never exceeds the configured limit.
9. Given an ask for a learner, when it is handled, then the `questions_today` check through storing the message occurs while holding that learner’s lock, and the post-lock body calls `_ask_locked(learner, conversation, question)`.
10. Given `MemoryStore.add_quiz_result(learner_id, domain, service, correct)` is called for a learner/domain/service with no existing progress row, when it returns, then progress has `quiz_total` 1, `quiz_correct` 1 when `correct` is true and 0 otherwise, and `last_seen` set to that call’s time.
11. Given existing progress with `quiz_correct` C and `quiz_total` T, when `add_quiz_result(..., correct=True)` is called, then `quiz_correct` becomes C + 1 and `quiz_total` becomes T + 1; when `correct=False`, `quiz_correct` stays C and `quiz_total` becomes T + 1.
12. Given N concurrent `add_quiz_result` calls for the same learner/domain/service, when all return, then the stored `quiz_total` equals the prior total plus N and the stored `quiz_correct` equals the prior correct plus the number of `correct=True` calls.
13. Given `PostgresStore.add_quiz_result(..., correct=True)` is called, when it executes, then one atomic insert-or-update adds 1 to `quiz_total`, adds 1 to `quiz_correct`, and sets `last_seen` to now for that learner/domain/service row.
14. Given `PostgresStore.add_quiz_result(..., correct=False)` is called, when it executes, then one atomic insert-or-update adds 1 to `quiz_total`, leaves `quiz_correct` unchanged, and sets `last_seen` to now for that learner/domain/service row.
15. Given the quiz handling path completes a quiz attempt, when the attempt is stored, then it calls `Store.add_quiz_result` exactly once for that attempt and does not use a read-then-`record_quiz` sequence.
16. Given `cache` holds a cached graph from a successful collect and no failed-collect window is active, when `get_graph()` is called, then it returns the cached graph at once without calling `collect`.
17. Given the last collect failed and there is no last good graph, when `get_graph()` is called before `GRAPH_RETRY_SECONDS` (30.0 seconds) have elapsed since `cache["failed_at"]`, then it returns `{"graphs": []}` and does not start a new collect.
18. Given the last collect failed and there is a last good graph, when `get_graph()` is called before `GRAPH_RETRY_SECONDS` (30.0 seconds) have elapsed since `cache["failed_at"]`, then it returns the last good graph and does not start a new collect.
19. Given `cache["failed_at"]` is older than `GRAPH_RETRY_SECONDS`, when `get_graph()` is called, then it attempts a new collect.
20. Given the existing collect lock is already held, when `get_graph()` is called, then it acquires the lock with `acquire(blocking=False)`, returns the last good graph (`{"graphs": []}` if none), and does not block or start another collect.
21. Given the batch `DescribeNetworkInterfaces` call fails with an `AwsError` code of `InvalidNetworkInterfaceID.NotFound`, when `graph._fetch_network_interfaces` runs, then it retries one id at a time, includes results for ids that succeed, and skips ids that fail with that same code.
22. Given a per-id retry inside `graph._fetch_network_interfaces` fails with an `AwsError` code other than `InvalidNetworkInterfaceID.NotFound`, when it runs, then that error is passed to `_guarded` and is not skipped as a missing network interface.
23. Given the batch `DescribeNetworkInterfaces` call fails with an `AwsError` code other than `InvalidNetworkInterfaceID.NotFound`, when `graph._fetch_network_interfaces` runs, then the error is passed to `_guarded` without per-id retries.
24. Given `deploy/aws-assist-ui.yaml`, when the container resources are read, then `requests.memory` is `96Mi` and `limits.memory` is `256Mi`.
25. Given `deploy/aws-assist-ui.yaml`, when the container resources are read, then `requests.cpu` is still `25m` and no `limits.cpu` is added.
26. Given `PostgresStore.verify_token(name, token)` returns a learner from a row whose `role` is `learner` or `admin`, when it returns, then the returned `Learner.role` equals the row’s `role`.
27. Given `PostgresStore.disable_learner(name)` returns a learner from a row whose `role` is `learner` or `admin`, when it returns, then the returned `Learner.role` equals the row’s `role`.
28. Given `PostgresStore.reset_token(name)` returns a learner from a row whose `role` is `learner` or `admin`, when it returns, then the returned learner’s `role` equals the row’s `role`.
29. Given `PostgresStore.session(token)` returns a learner from a row whose `role` is `learner` or `admin`, when it returns, then the returned learner’s `role` equals the row’s `role`.
30. Given `PostgresStore.verify_token`, `disable_learner`, `reset_token`, or `session` receives no matching row, when it is called, then it returns `None` as before.
31. Given `tests/test_aws_assist_frontend_3.py`, when the offline pytest suite runs, then it contains at least one test for each Behaviour criterion and for each role-return method, and all existing tests still pass without network access, secrets, or manual steps.

## Interfaces
```python
# aws-assist-ui/tutor.py
def _parse_tool_plan(content) -> ToolPlan
    # existing parameter name and signature; returns ToolPlan()
```

```python
# aws-assist-ui/mcptools.py
ERROR_CHARS = 200

def _result_dict(result) -> dict
    # returns {"error": <first ERROR_CHARS characters>}

# mcptools.call_tool keeps its existing signature and return type.
# It raises ToolUnavailable only when the server cannot be reached or times out.
# Module docstring updated to describe this behaviour.
```

```python
# aws-assist-ui/app.py
GRAPH_RETRY_SECONDS = 30.0

def make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)
    def get_graph() -> dict
    def _ask_locked(learner, conversation, question)  # existing ask response type
    # local per-learner lock dictionary plus its own guarding threading.Lock
    # cache["failed_at"] is used for the GRAPH_RETRY_SECONDS window
```

```python
# aws-assist-ui/store.py
class Store:
    def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None

class MemoryStore(Store):
    def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None

class PostgresStore(Store):
    def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None
    def verify_token(self, name: str, token: str) -> Learner | None
    def disable_learner(self, name: str) -> Learner | None
    def reset_token(self, name: str) -> tuple[Learner, str] | None
    def session(self, token: str) -> tuple[Learner | None, bool] | None
```

```python
# aws-assist-ui/graph.py
# _fetch_network_interfaces keeps its existing signature and return shape.
# Behaviour changes only as described in Behaviour criteria 21-23.
```

```yaml
# aws-assist-ui/deploy/aws-assist-ui.yaml
spec.template.spec.containers[0].resources.requests.memory: 96Mi
spec.template.spec.containers[0].resources.limits.memory: 256Mi
# cpu unchanged: requests.cpu: 25m, no limits.cpu
```

```text
# tests/test_aws_assist_frontend_3.py
# Add offline tests for every Behaviour criterion and for the PostgresStore role returns.
```

## Out of scope
- Changing the `/api/graph` route.
- Removing `record_quiz`; it stays for existing tests and MCP seeding.
- Changing tutor prompts, models, the daily-limit value, or adding Python dependencies.
- Changing cpu requests or limits, replicas, or designing for more than one replica.
- Frontend page, TypeScript, styling, diagram SVG, or per-kind colour work.
- Fixing unrelated quality findings or changing the quiz schema.

## Open questions
None.
