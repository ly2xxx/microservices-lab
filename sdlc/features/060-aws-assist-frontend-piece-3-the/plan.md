<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-3@1ac8c6e -->
## Approach
Add the smallest defensive changes in four reviewable phases: harden tutor/MCP tool-result parsing, serialize asks and make quiz writes atomic, make graph reads cached/nonblocking and tolerate missing network interfaces, then update deployment memory and Postgres role returns. Each phase adds offline pytest coverage in `tests/test_aws_assist_frontend_3.py` and leaves the existing suite untouched.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `tutor._parse_tool_plan` returns an empty `ToolPlan()` for content that is not JSON or `calls` that is not a list; `mcptools.call_tool` raises `ToolUnavailable` only when the server cannot be reached or times out, while a result with `isError`, no content or non-JSON text returns `{"error": <first 200 characters>}` via `_result_dict` (`ERROR_CHARS = 200`), so `_execute_tool_plan` keeps the other calls’ evidence, and the module docstring is updated. | Behaviours 1–7 | Phase 1 |
| For one learner, parallel asks cannot pass the daily limit: the per-learner lock dictionary inside `make_handler`, guarded by its own lock, covers the `questions_today` check through the stored message, and the body after the lock is `_ask_locked(learner, conversation, question)`. | Behaviours 8–9 | Phase 2 |
| `Store.add_quiz_result(learner_id, domain, service, correct: bool)` atomically adds one quiz attempt and sets `last_seen` to now in Postgres and under a `threading.Lock` in `MemoryStore`; `_quiz` calls it, while `record_quiz` stays for existing tests and MCP seeding. | Behaviours 10–15 | Phase 2 |
| `get_graph` returns a fresh cached graph at once; after a failed collect it keeps returning the last good graph (`{"graphs": []}` if none) for `GRAPH_RETRY_SECONDS = 30.0` before retrying, using `cache["failed_at"]` for that window, and takes the existing collect `lock` with `acquire(blocking=False)` so a running collect returns the last good graph; `graph._fetch_network_interfaces` retries one id at a time when the batch call fails with `InvalidNetworkInterfaceID.NotFound`, skips those ids, and still sends any other error to `_guarded`. | Behaviours 16–23 | Phase 3 |
| `deploy/aws-assist-ui.yaml` requests 96Mi and limits 256Mi memory with cpu unchanged; `PostgresStore.verify_token`, `disable_learner`, `reset_token` and `session` return the row’s `role`, tested with a fake `_tx` cursor returning dict rows; and `tests/test_aws_assist_frontend_3.py` has one or more tests for each failure and those role returns. | Behaviours 24–31 | Phase 4 |
| The existing tests still pass. | Behaviour 31 and all existing assertions | Phase 1, Phase 2, Phase 3, Phase 4 |

## Phase 1: Harden tutor tool plans and MCP results
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/tutor.py, aws-assist-ui/mcptools.py, tests/test_aws_assist_frontend_3.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/store.py, aws-assist-ui/graph.py, aws-assist-ui/deploy/aws-assist-ui.yaml, tests/test_aws_assist_accounts_*.py, tests/test_aws_assist_companion_*.py, tests/test_aws_assist_frontend_1*.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_ui*.py, tests/test_aws_assist_tutor*.py, tests/test_aws_assist_workspace_*.py -->

**Goal:** Malformed tool plans and MCP error results become safe data, so one bad tool call no longer crashes or truncates a tutor answer.

**Changes:**
- `aws-assist-ui/tutor.py`: modify `_parse_tool_plan(response: dict) -> ToolPlan` so it never raises on malformed content. Read the content with the existing `_content(response)`. If the result is not a `str`, or `content.strip()` is empty, return `ToolPlan()`. Wrap `json.loads(content)` in `except (TypeError, ValueError, json.JSONDecodeError): return ToolPlan()`. If the decoded value is not a `dict`, or `decoded.get("calls")` is not a `list`, return `ToolPlan()`. Then return the existing parsed plan with `try: return ToolPlan(calls=decoded["calls"]) except (TypeError, ValueError): return ToolPlan()` so the existing `ToolPlanCall` fields and parsing are unchanged.
- `aws-assist-ui/tutor.py`: in `_execute_tool_plan`, treat a returned `dict` containing `"error"` as ordinary evidence and continue the loop; do not raise or abort the plan when one call returns an error result. Keep the existing return type `tuple[list[dict], set[str], bool]` and existing evidence serialization for valid results.
- `aws-assist-ui/mcptools.py`: add module constant `ERROR_CHARS = 200`. Add:
  ```python
  def _result_dict(result: dict) -> dict:
      content = result.get("content")
      text = ""
      if isinstance(content, list):
          parts = []
          for item in content:
              if isinstance(item, dict) and isinstance(item.get("text"), str):
                  parts.append(item["text"])
          text = "".join(parts)
      return {"error": text[:ERROR_CHARS]}
  ```
- `aws-assist-ui/mcptools.py`: in `call_tool(url: str, name: str, args: dict, timeout: int = 60, request_id: str | None = None) -> dict`, wrap `asyncio.run(_call_tool(...))` in `try` and catch only `(TimeoutError, OSError)` (which includes `ConnectionError`) to raise `ToolUnavailable(str(exc)) from exc`. If `result.get("isError")` is true, return `_result_dict(result)`. If `result.get("content")` is missing or empty, return `_result_dict(result)`. If the first content item is not a dict or its `"text"` is not a `str`, return `_result_dict(result)`. Try `json.loads(text)` and return it when valid; on `json.JSONDecodeError`, return `_result_dict(result)`. Keep the existing signature and return type.
- `aws-assist-ui/mcptools.py`: update the module docstring to state exactly that `ToolUnavailable` is raised only when the MCP server cannot be reached or times out, and that MCP error results, missing content and non-JSON text are returned as `{"error": ...}` data.
- `tests/test_aws_assist_frontend_3.py`: create the new test file with `ROOT = Path(__file__).resolve().parents[1]`, `sys.path.insert(0, str(ROOT / "aws-assist-ui"))`, and imports `app, graph, mcptools, store, tutor`.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_parse_tool_plan_returns_empty_for_non_json`: monkeypatch `tutor._content` with `lambda response: "not json"`, call `tutor._parse_tool_plan({})`, and assert `isinstance(plan, tutor.ToolPlan)` and `plan.calls == []`; proves Behaviour 1.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_parse_tool_plan_returns_empty_for_calls_not_list`: monkeypatch `tutor._content` with `lambda response: '{"calls": {}}'`, call `tutor._parse_tool_plan({})`, and assert `plan.calls == []`; proves Behaviour 2.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_call_tool_raises_tool_unavailable_on_unreachable_or_timeout`: parameterise an async fake `_call_tool` raising `ConnectionError("down")` and `TimeoutError("slow")`, monkeypatch `mcptools._call_tool`, and assert `pytest.raises(mcptools.ToolUnavailable)` around `mcptools.call_tool("http://x", "tool", {})`; proves Behaviour 3.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_call_tool_returns_error_dict_for_error_results`: parameterise async fakes returning `{"isError": True, "content": [{"type": "text", "text": "x" * 250}]}`, `{"content": []}` and `{"content": [{"type": "text", "text": "not json"}]}`; assert `mcptools.call_tool(...)` returns a dict with `"error"`, that the first case truncates to exactly 200 characters, and that no case raises `ToolUnavailable`; proves Behaviours 4–5.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_execute_tool_plan_keeps_valid_evidence_when_one_call_errors`: build `plan = tutor.ToolPlan(calls=[tutor.ToolPlanCall(name="ok", args={}), tutor.ToolPlanCall(name="bad", args={})])`; pass a toolbox returning `{"value": 1}` for `"ok"` and `{"error": "boom"}` for `"bad"`; assert `used is True`, `len(evidence) == 2`, and `"value"` and `"boom"` both occur in `json.dumps(evidence)`; proves Behaviour 6.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_mcptools_docstring_documents_error_handling`: read `mcptools.__doc__ or ""`, assert it contains `"ToolUnavailable"`, `"unreachable"`, `"timeout"` and `"error"`; proves Behaviour 7.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Serialize asks and make quiz writes atomic
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/app.py, aws-assist-ui/store.py, tests/test_aws_assist_frontend_3.py -->
<!-- frozen: aws-assist-ui/tutor.py, aws-assist-ui/mcptools.py, aws-assist-ui/graph.py, aws-assist-ui/deploy/aws-assist-ui.yaml, tests/test_aws_assist_accounts_*.py, tests/test_aws_assist_companion_*.py, tests/test_aws_assist_frontend_1*.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_ui*.py, tests/test_aws_assist_tutor*.py, tests/test_aws_assist_workspace_*.py -->

**Goal:** Parallel asks for one learner cannot pass the daily limit, and quiz attempts are stored atomically in both stores.

**Changes:**
- `aws-assist-ui/app.py`: inside `make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)`, add:
  ```python
  learner_locks: dict[int, threading.Lock] = {}
  learner_locks_guard = threading.Lock()

  def _learner_lock(learner_id: int) -> threading.Lock:
      with learner_locks_guard:
          return learner_locks.setdefault(learner_id, threading.Lock())
  ```
- `aws-assist-ui/app.py`: move the existing ask body after authentication/validation, starting at the `questions_today` check and ending after the stored message, into `def _ask_locked(learner, conversation, question):` inside `make_handler`. Keep the existing return type and behaviour exactly.
- `aws-assist-ui/app.py`: make the existing ask wrapper acquire the per-learner lock before calling the moved body:
  ```python
  def _ask(learner, conversation, question):
      lock = _learner_lock(learner.id)
      with lock:
          return _ask_locked(learner, conversation, question)
  ```
  Keep the existing `_ask` signature and call sites.
- `aws-assist-ui/app.py`: after the `Handler` class definition, add `Handler._learner_lock = staticmethod(_learner_lock)` for offline tests.
- `aws-assist-ui/store.py`: add `def add_quiz_result(self, learner_id: int, domain: str, service: str, correct: bool) -> None:` to `Store` with `raise NotImplementedError`.
- `aws-assist-ui/store.py`: in `MemoryStore.__init__`, add `self._quiz_lock = threading.Lock()`. Implement `MemoryStore.add_quiz_result` under `self._quiz_lock` by reading `self.progress(learner_id)`, finding the row whose `"domain"` and `"service"` match, then calling `self.record_quiz(learner_id, domain, service, old_correct + (1 if correct else 0), old_total + 1)`. Use `old_correct = 0` and `old_total = 0` when no row exists. Do not change `record_quiz`.
- `aws-assist-ui/store.py`: implement `PostgresStore.add_quiz_result` with one atomic statement through `with self._tx(learner_id, False) as cur:`:
  ```sql
  INSERT INTO progress (learner_id, domain, service, quiz_correct, quiz_total, last_seen)
  VALUES (%s, %s, %s, %s, 1, now())
  ON CONFLICT (learner_id, domain, service)
  DO UPDATE SET quiz_correct = progress.quiz_correct + EXCLUDED.quiz_correct,
                quiz_total = progress.quiz_total + 1,
                last_seen = now()
  ```
  Pass `(learner_id, domain, service, 1 if correct else 0)`.
- `aws-assist-ui/app.py`: in the existing local `_quiz` handling path, after `domain`, `service` and boolean `correct` are known, replace the read-progress-then-`record_quiz` block with exactly one call `store.add_quiz_result(learner.id, domain, service, correct)`. Leave `record_quiz` in `store.py` for tests and MCP seeding.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_memory_add_quiz_result_new_and_existing_rows`: create `store.MemoryStore()`, create learner `alice`, call `add_quiz_result(learner.id, "ec2", "instances", False)`, assert one progress row with `quiz_total == 1`, `quiz_correct == 0`, `last_seen` not `None`; call `...(..., True)` twice and assert `quiz_total == 3`, `quiz_correct == 2`; create a second learner and call `...(..., True)` and assert `quiz_total == 1`, `quiz_correct == 1`; proves Behaviours 10–11.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_memory_add_quiz_result_concurrent`: create `store.MemoryStore()`, create learner, start 20 threads with a `threading.Barrier`, 10 calls with `correct=True` and 10 with `correct=False`, join all, and assert stored `quiz_total == 20` and `quiz_correct == 10`; proves Behaviour 12.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_postgres_add_quiz_result_uses_atomic_upsert`: create `pg = object.__new__(store.PostgresStore)`, monkeypatch `pg._tx` with a context manager returning a fake cursor that records `(sql, params)`; call `pg.add_quiz_result(1, "d", "s", True)` and `False`; assert the SQL contains `"ON CONFLICT (learner_id, domain, service)"`, `"quiz_total = progress.quiz_total + 1"` and `"last_seen = now()"`, and params are `(1, "d", "s", 1)` and `(1, "d", "s", 0)`; proves Behaviours 13–14.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_quiz_path_uses_add_quiz_result_only`: read `aws-assist-ui/app.py` text and assert `"add_quiz_result"` occurs and `"record_quiz"` does not occur; proves Behaviour 15.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_ask_lock_is_per_learner_and_serializes`: create `Handler = app.make_handler(types.SimpleNamespace(token="t"), "<html>", collect=lambda: {"graphs": []}, store=None)`; assert `Handler._learner_lock(1) is Handler._learner_lock(1)` and `Handler._learner_lock(1) is not Handler._learner_lock(2)`; then use `Handler._learner_lock(1)` in two threads incrementing a shared counter with a short `time.sleep(0.02)` inside the lock, join both, and assert the counter is `2`; proves the per-learner lock mechanism for Behaviour 8.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_ask_delegates_to_ask_locked_under_lock`: read `aws-assist-ui/app.py` text and assert it contains `"_ask_locked(learner, conversation, question)"`, `"with lock:"` and `"_learner_lock(learner.id)"`; proves the wiring required by Behaviour 9.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Cache and bound graph collection; tolerate missing network interfaces
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, aws-assist-ui/graph.py, tests/test_aws_assist_frontend_3.py -->
<!-- frozen: aws-assist-ui/tutor.py, aws-assist-ui/mcptools.py, aws-assist-ui/store.py, aws-assist-ui/deploy/aws-assist-ui.yaml, tests/test_aws_assist_accounts_*.py, tests/test_aws_assist_companion_*.py, tests/test_aws_assist_frontend_1*.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_ui*.py, tests/test_aws_assist_tutor*.py, tests/test_aws_assist_workspace_*.py -->

**Goal:** The tutor graph read never blocks on a running collect, retries failed collects no sooner than 30 seconds, and survives missing network interfaces.

**Changes:**
- `aws-assist-ui/app.py`: add module constant `GRAPH_RETRY_SECONDS = 30.0` next to the existing graph cache constants.
- `aws-assist-ui/app.py`: in `make_handler`, extend the existing `cache` dict with `"failed_at": None` while keeping the existing cache keys unchanged.
- `aws-assist-ui/app.py`: replace the local `get_graph() -> dict` body with this ordered logic, reusing the existing cache freshness expression:
  1. If the cached graph exists and is fresh, return it immediately.
  2. If `cache["failed_at"]` is not `None` and `time.monotonic() - cache["failed_at"] < GRAPH_RETRY_SECONDS`, return `cache["graph"]` when it is not `None`, otherwise return `{"graphs": []}`.
  3. Try `lock.acquire(blocking=False)`. If it fails, return `cache["graph"]` when it is not `None`, otherwise return `{"graphs": []}`.
  4. With the lock held, re-check the fresh-cache and failed-window conditions above.
  5. Call `collect()` (or use `{"graphs": []}` if `collect is None`) inside `try`. On any `Exception`, set `cache["failed_at"] = time.monotonic()` and return the last good graph (`cache["graph"]` or `{"graphs": []}`).
  6. On success set `cache["graph"] = graph`, `cache["at"] = time.monotonic()`, `cache["failed_at"] = None`, and return `graph`.
  7. Release the lock in `finally`.
- `aws-assist-ui/app.py`: after the `Handler` class definition, add `Handler.get_graph = staticmethod(get_graph)` for offline tests.
- `aws-assist-ui/graph.py`: in `_fetch_network_interfaces(client, region: str, addresses: list, errors: list) -> dict`, factor the existing `_query_ec2_pages(... "DescribeNetworkInterfaces" ...)` request and existing interface-key mapping into a local `fetch(ids: list) -> dict`. Extract interface ids from `addresses` using the existing address key shape already consumed by the function. On the batch call:
  - If it raises the existing AWS error type with `response["Error"]["Code"] == "InvalidNetworkInterfaceID.NotFound"`, iterate the ids one at a time, call `fetch([id])`, merge successful results, and skip only ids that raise that same code.
  - If a per-id retry raises any other code, call `_guarded(errors, "network interfaces", fail)` where `fail` re-raises that exception, and do not include that id.
  - If the batch call raises any other code, call `_guarded` once with that exception and return `{}` without per-id retries.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_get_graph_returns_cached_graph_without_collect`: monkeypatch `app.time.monotonic` and `app.time.time` to a mutable `now` list; create a `collect` that increments a counter and returns `{"graphs": [{"id": "good"}]}`; create `Handler = app.make_handler(types.SimpleNamespace(token="t"), "<html>", collect=collect, store=None)`; assert `Handler.get_graph() == {"graphs": [{"id": "good"}]}`, a second call returns the same graph, and `collect` ran once; proves Behaviour 16.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_get_graph_failed_collect_returns_empty_until_retry_window`: make `collect` raise `RuntimeError("boom")`; assert first `Handler.get_graph()` returns `{"graphs": []}`; advance `now` by 1 second and assert a second call still returns `{"graphs": []}` without calling `collect` again; advance `now` by 31 seconds, switch `collect` to return `{"graphs": [{"id": "new"}]}`, assert `Handler.get_graph()` calls `collect` and returns the new graph; proves Behaviours 17 and 19.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_get_graph_failed_collect_returns_last_good_until_retry_window`: first call `collect` returns `{"graphs": [{"id": "good"}]}`; advance `now` by `10**9` seconds; make `collect` raise; assert `Handler.get_graph()` returns the good graph and caches `failed_at`; advance 1 second, assert the good graph is returned and `collect` was not called again; advance 31 seconds, make `collect` return `{"graphs": [{"id": "new"}]}`, assert the new graph is returned; proves Behaviours 18–19.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_get_graph_does_not_block_when_collect_lock_held`: first call caches a good graph; advance `now` by `10**9` seconds; replace `collect` with one that sets a `threading.Event` `started`, waits for `release`, then returns `{"graphs": [{"id": "new"}]}`; start a thread calling `Handler.get_graph()`, wait for `started`, call `Handler.get_graph()` in the main thread and assert it returns the good graph without starting a second collect; finally set `release`, join the thread, and assert no thread remains; proves Behaviour 20.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_fetch_network_interfaces_retries_missing_ids_one_by_one`: monkeypatch `graph._query_ec2_pages` with a fake that records requested id lists, raises `botocore.exceptions.ClientError({"Error": {"Code": "InvalidNetworkInterfaceID.NotFound"}}, "DescribeNetworkInterfaces")` for the batch and for `["eni-missing"]`, and returns `[{"NetworkInterfaceId": "eni-1"}]` for `["eni-1"]`; call `graph._fetch_network_interfaces(None, "eu-west-1", [{"NetworkInterfaceId": "eni-1"}, {"NetworkInterfaceId": "eni-missing"}], [])`; assert `"eni-1"` is in the result, `"eni-missing"` is absent, the first recorded request was the batch, and `errors == []`; proves Behaviour 21.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_fetch_network_interfaces_sends_other_per_id_errors_to_guarded`: fake the batch call to raise `InvalidNetworkInterfaceID.NotFound`, fake `["eni-1"]` to return a valid interface, fake `["eni-bad"]` to raise `ClientError` code `"UnauthorizedOperation"`, monkeypatch `graph._guarded` to append a marker and call the supplied `fetch`; assert one marker is recorded, `"eni-1"` is in the result, and `"eni-bad"` is absent; proves Behaviour 22.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_fetch_network_interfaces_sends_other_batch_errors_to_guarded`: fake the batch call to raise `ClientError` code `"UnauthorizedOperation"`; monkeypatch `graph._guarded` to append a marker and call the supplied `fetch`; assert exactly one `_query_ec2_pages` call was made, no per-id retry happened, `_guarded` was called once, and the result is `{}`; proves Behaviour 23.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Raise deployment memory and return Postgres roles
<!-- phase: 4 -->
<!-- targets: aws-assist-ui/deploy/aws-assist-ui.yaml, aws-assist-ui/store.py, tests/test_aws_assist_frontend_3.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/graph.py, aws-assist-ui/tutor.py, aws-assist-ui/mcptools.py, tests/test_aws_assist_accounts_*.py, tests/test_aws_assist_companion_*.py, tests/test_aws_assist_frontend_1*.py, tests/test_aws_assist_frontend_2.py, tests/test_aws_assist_ui*.py, tests/test_aws_assist_tutor*.py, tests/test_aws_assist_workspace_*.py -->

**Goal:** The UI deployment gets the approved memory headroom, and Postgres learners carry their stored role.

**Changes:**
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: in the `aws-assist-ui` container resources, set `requests.memory: 96Mi` and `limits.memory: 256Mi`. Leave `requests.cpu: 25m` and do not add `limits.cpu`.
- `aws-assist-ui/store.py`: in `PostgresStore.verify_token(name: str, token: str) -> Learner | None`, when a row is returned, construct the learner with `role=row["role"]` in addition to the existing fields; return `None` when no row exists.
- `aws-assist-ui/store.py`: in `PostgresStore.disable_learner(name: str) -> Learner | None`, when a row is returned, construct the learner with `role=row["role"]`; return `None` when no row exists.
- `aws-assist-ui/store.py`: in `PostgresStore.reset_token(name: str) -> tuple[Learner, str] | None`, when a row is returned, construct the learner with `role=row["role"]`; return `None` when no row exists.
- `aws-assist-ui/store.py`: in `PostgresStore.session(token: str) -> tuple[Learner | None, bool] | None`, when a learner row is returned, construct the learner with `role=row["role"]`; keep the existing admin/session boolean and `None` behaviour for no row.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_deploy_memory_requests_and_limits`: read `aws-assist-ui/deploy/aws-assist-ui.yaml` as text and assert it contains `memory: 96Mi` under requests and `memory: 256Mi` under limits, still contains `cpu: 25m` under requests, and contains no `cpu:` entry under the same `limits:` block; proves Behaviours 24–25.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_postgres_verify_token_returns_role`: create `pg = object.__new__(store.PostgresStore)`, monkeypatch `_tx` with a context manager returning a fake cursor whose `fetchone()` returns `{"id": 1, "name": "alice", "disabled": False, "created_at": datetime(2024, 1, 1, tzinfo=timezone.utc), "role": "admin"}`; assert `pg.verify_token("alice", "token").role == "admin"`; repeat with `"learner"`; proves Behaviour 26.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_postgres_disable_learner_returns_role`: same fake `_tx` pattern with `fetchone()` row `role="admin"`; assert `pg.disable_learner("alice").role == "admin"`; repeat with `"learner"`; proves Behaviour 27.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_postgres_reset_token_returns_role`: same fake `_tx` pattern with `fetchone()` row `role="admin"`; call `learner, token = pg.reset_token("alice")` and assert `learner.role == "admin"`; repeat with `"learner"`; proves Behaviour 28.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_postgres_session_returns_role`: same fake `_tx` pattern with `fetchone()` row containing `role="admin"` and `admin=True`; call `learner, admin = pg.session("token")`, assert `learner.role == "admin"` and `admin is True`; repeat with `role="learner", admin=False`; proves Behaviour 29.
- [ ] `tests/test_aws_assist_frontend_3.py`, test `test_postgres_role_methods_return_none_without_row`: parameterise `verify_token`, `disable_learner`, `reset_token` and `session` with a fake cursor whose `fetchone()` returns `None`; assert every method returns `None`; proves Behaviour 30.
- [ ] `tests/test_aws_assist_frontend_3.py` contains at least one test named for each of Behaviours 1–30 and the role-return methods; proves Behaviour 31 together with the existing suite.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_3.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `tutor.ToolPlanCall` field names may differ from the `name`/`args` used in the Phase 1 test. The plan preserves the existing parser; if the real fields differ, the builder must update only the test constructor to the existing fields, not rename production fields.
- The Phase 2 ask-lock test uses the new `Handler._learner_lock` test hook plus source assertions rather than a full HTTP race, because the ask path has LLM and corpus dependencies. The lock helper is exercised concurrently, and the wiring is checked directly; a later integration test can add HTTP coverage without changing behaviour.
- `graph._query_ec2_pages` may return flat interface rows or pages. The Phase 3 test should mirror the shape already consumed by `_fetch_network_interfaces`; the production change keeps the existing parsing path and only adds retry/merge logic.
- The Postgres table/column names in the quiz upsert must match `schema.sql`. The Phase 2 test asserts the approved SQL text; if the schema differs, stop and revise the plan rather than guessing a new table.
- Source-text assertions can be brittle if wording moves. They are intentional for wiring checks that cannot be reached offline without the full ask path; behavioural tests cover the stores, graph cache and MCP parsing.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/060-aws-assist-frontend-piece-3-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/060-aws-assist-frontend-piece-3-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

