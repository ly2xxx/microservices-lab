<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-5@6e4342c -->
## Approach
Add a small `mcptools` MCP client, then extend `tutor.ask` with an optional toolbox path that requests a capped `ToolPlan`, executes read-only tools, passes trimmed evidence into the answer call, and validates `Citation.tool` against executed tools. Wire `app.py` to supply the toolbox only when `ASSIST_TOOLS_URL` is set and the mode is not `quiz`, document the setting, and add a conditional `Tool evidence` page section rendered with `textContent`.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `mcptools.call_tool` succeeds against a real FastMCP server on `127.0.0.1` with one fake tool and returns the first result item's JSON `text`. | 1, 2, 3 | 1 |
| The tutor's tool plan accepts only `describe_node`, `pod_logs`, and `cost_report`, is parsed and capped at three calls; each call's JSON evidence is passed to the answer call, trimmed to 4000 characters, and a failed call becomes `{"error": ...}` evidence. | 3, 5, 6, 7, 8, 9, 10 | 2 |
| A tool-grounded answer validates only citations for tools actually called; an invented tool name or a citation for an uncalled tool is rejected. | 11, 12, 13, 14 | 2 |
| The ask route supplies a toolbox only when `ASSIST_TOOLS_URL` is set and the mode is not `quiz`, and `docs/settings.md` documents that setting; without a toolbox, or when `mcptools.ToolUnavailable` prevents a tool plan, the existing single model call is unchanged and the page keeps working. | 4, 10, 15, 16, 17, 21, 22 | 2, 3 |
| The page shows a `Tool evidence` section for citations that have a `tool`, and `answerSections` includes that title only when such citations are present. | 18, 19, 20 | 4 |
| The existing tests still pass. | 22 | 1, 2, 3, 4 |

## Phase 1: Add the read-only MCP client

<!-- phase: 1 -->
<!-- targets: aws-assist-ui/mcptools.py, aws-assist-ui/requirements.txt, tests/test_aws_assist_companion_5_mcptools.py -->
<!-- frozen: aws-assist-tools/server.py, aws-assist-tools/requirements.txt, tests/test_aws_assist_companion_3.py, tests/test_aws_assist_ui_tutor.py -->

**Goal:** `mcptools.call_tool` can call a real FastMCP tool on `127.0.0.1` and returns the first result item's decoded JSON `text`.

**Changes:**
- `aws-assist-ui/mcptools.py`: create the file with:
  - `import asyncio`, `import json`
  - `from mcp import ClientSession`
  - `from mcp.client.streamable_http import streamablehttp_client`
  - `TOOLS = {"describe_node", "pod_logs", "cost_report"}`
  - `class ToolUnavailable(Exception): pass`
  - `async def _call_tool(url: str, name: str, args: dict) -> dict`: use `async with streamablehttp_client(url) as (read, write, _):`, then `async with ClientSession(read, write) as session:`, `await session.initialize()`, `result = await session.call_tool(name, args)`, `return json.loads(result.content[0].text)`.
  - `def call_tool(url: str, name: str, args: dict, timeout: int = 60) -> dict`: run `asyncio.run(asyncio.wait_for(_call_tool(url, name, args), timeout=timeout))`; catch any `Exception` and raise `ToolUnavailable(str(exc)) from exc`. Empty content, non-JSON text, connection failure, and timeout all become `ToolUnavailable`.
- `aws-assist-ui/requirements.txt`: add `mcp==1.30.0` if it is not already present. Do not add a new package or change `aws-assist-tools/requirements.txt`.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_5_mcptools.py`, `test_tools_constant_matches_approved_set`: assert `mcptools.TOOLS == {"describe_node", "pod_logs", "cost_report"}`.
- [ ] `tests/test_aws_assist_companion_5_mcptools.py`, `test_call_tool_returns_first_result_item_json_text`: start a real FastMCP server subprocess on `127.0.0.1` on a free port with `FastMCP("fake-tools", host="127.0.0.1", port=port, streamable_http_path="/mcp", json_response=True, stateless_http=True)`, register one tool `def fake_tool(node_id: str) -> dict: return {"node_id": node_id, "ok": True}`, call `server.run(transport="streamable-http")` in the subprocess, wait for the port with `socket.create_connection(("127.0.0.1", port), timeout=0.2)` retried for 10 seconds, then call `mcptools.call_tool(f"http://127.0.0.1:{port}/mcp", "fake_tool", {"node_id": "i-123"})` and assert the result is `{"node_id": "i-123", "ok": True}`. Teardown calls `proc.terminate()`, `proc.wait(timeout=10)`, and on timeout `proc.kill(); proc.wait()`.
- [ ] `tests/test_aws_assist_companion_5_mcptools.py`, `test_call_tool_raises_tool_unavailable_when_no_server`: choose an unused local port with a bound then closed socket; assert `pytest.raises(mcptools.ToolUnavailable)` around `mcptools.call_tool(f"http://127.0.0.1:{port}/mcp", "fake_tool", {}, timeout=2)`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_5_mcptools.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Add the tutor tool plan, evidence, and tool-citation validation

<!-- phase: 2 -->
<!-- targets: aws-assist-ui/models.py, aws-assist-ui/tutor.py, tests/test_aws_assist_companion_5_tutor.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/mcptools.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_companion_1.py -->

**Goal:** `tutor.ask(..., toolbox=None)` keeps today's single-call behavior, while a non-None toolbox can request at most three approved tool calls, pass trimmed evidence to the answer call, and accept only citations naming executed tools.

**Changes:**
- `aws-assist-ui/models.py`: add `tool: str | None = None` to `Citation` after `source`. Do not change other `TutorAnswer` fields.
- `aws-assist-ui/tutor.py`:
  - Add `import json`, `from pydantic import BaseModel, Field`, and `import mcptools`.
  - Add `TOOL_EVIDENCE_LIMIT = 4000`.
  - Add `TOOL_PLAN_PROMPT = 'Return JSON only: {"calls": [{"tool": "...", "args": {...}}]} using only describe_node, pod_logs, cost_report; at most 3 calls.'`
  - Add `class ToolPlanCall(BaseModel): tool: str; args: dict = Field(default_factory=dict)`.
  - Add `class ToolPlan(BaseModel): calls: list[ToolPlanCall] = Field(default_factory=list)`.
  - Change `_validate` to `def _validate(content, chunks: list, node_ids: set, allowed_tools: set[str] | None = None) -> tuple[TutorAnswer | None, list[str]]`. Treat `allowed_tools is None` as `set()`. For each raw citation: if it has a non-empty `tool`, reject when `tool not in mcptools.TOOLS` or `tool not in allowed_tools`, and skip the existing chunk/source validation for that citation; if it has no `tool`, keep the existing chunk/source validation unchanged.
  - Add `def _parse_tool_plan(response: dict) -> ToolPlan`: use existing `_content(response)`, `json.loads` only when the content is a string, read `raw.get("calls", [])`, iterate only `raw["calls"][:3]`, skip non-dict entries, skip entries whose `tool` is not in `mcptools.TOOLS`, skip entries whose `args` is not a dict, and return the remaining `ToolPlanCall`s in order.
  - Add `def _evidence_text(value: object) -> str`: return `json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))[:TOOL_EVIDENCE_LIMIT]`.
  - Add `def _tool_plan_body(body: dict) -> dict`: shallow-copy `body`, copy `body["messages"]`, append `{"role": "system", "content": TOOL_PLAN_PROMPT}`, and return the copy.
  - Add `def _execute_tool_plan(plan: ToolPlan, toolbox: Callable[[str, dict], dict]) -> tuple[list[dict], set[str], bool]`: for each call in `plan.calls`, add `call.tool` to `executed`, call `toolbox(call.tool, call.args)`; on success append `{"tool": call.tool, "args": call.args, "text": _evidence_text(result)}`; on `mcptools.ToolUnavailable` return `([], set(), True)`; on any other `Exception as exc` append `{"tool": call.tool, "args": call.args, "text": _evidence_text({"error": str(exc)})}`. Return `(evidence, executed, False)`.
  - Add `def _with_tool_evidence(body: dict, evidence: list[dict]) -> dict`: if `evidence` is empty return a shallow copy of `body`; otherwise shallow-copy `body`, copy `body["messages"]`, append one system message whose `content` starts with `"Tool evidence:\n"` followed by, in plan order, each entry as `f"{entry['tool']} {json.dumps(entry['args'], sort_keys=True)}\n{entry['text']}"` separated by newlines, and return the copy.
  - Change `ask` signature to `def ask(question: str, mode: str, history: list, chunks: list, graph: dict, llm: Callable[[dict], dict], focus: dict | None = None, toolbox: Callable[[str, dict], dict] | None = None) -> tuple[TutorAnswer, dict]:`.
  - In `ask`, build the existing base request body once. If `toolbox is None`, make exactly one answer `llm(base_body)` call and validate with `allowed_tools=set()`. If `toolbox is not None`, first call `llm(_tool_plan_body(base_body))`, parse that response with `_parse_tool_plan`, execute with `_execute_tool_plan`, then make the answer call with `_with_tool_evidence(base_body, evidence)`. When `_execute_tool_plan` reports `ToolUnavailable`, discard evidence and allowed tools, and make the answer call with the original base body and `allowed_tools=set()`.
  - Keep the existing retry behavior: on validation errors, append the same validation feedback to the answer body and call `llm` once more; validate with the same `allowed_tools`; raise `TutorInvalid` if the second answer is still invalid.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_without_toolbox_makes_one_llm_call`: use a local `FakeLLM(*responses)` with one answer response, call `tutor.ask(..., toolbox=None)`, and assert `len(llm.bodies) == 1` and no `ToolPlan` request was made.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_caps_tool_plan_to_first_three_calls`: first `FakeLLM` response is a `ToolPlan` with four valid calls; second is a valid answer. A recording toolbox appends `(tool, args)`. Assert the toolbox received exactly the first three calls in plan order.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_skips_unknown_tool_name`: `ToolPlan` contains `delete_pod` plus `pod_logs`; recording toolbox proves `delete_pod` is never passed to `toolbox`.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_passes_trimmed_evidence_in_plan_order`: plan has `pod_logs` returning `{"log": "a"}` and `cost_report` returning `{"blob": "x" * 5000}`; assert the answer call body contains `tutor._evidence_text({"log": "a"})` before `tutor._evidence_text({"blob": "x" * 5000})`, and assert the second evidence text length is exactly 4000.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_turns_tool_exception_into_error_evidence`: toolbox raises `ValueError("boom")`; assert the answer call body contains `tutor._evidence_text({"error": "boom"})` and the answer call still happens.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_falls_back_when_toolbox_raises_tool_unavailable`: toolbox raises `mcptools.ToolUnavailable("down")`; assert the answer call body contains no `"Tool evidence:"` and a valid answer is returned.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_validate_accepts_citations_for_executed_tools`: call `tutor._validate(content, chunks, node_ids, allowed_tools={"pod_logs", "cost_report"})` with citations whose `tool` is `pod_logs` and `cost_report`; assert no errors.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_validate_rejects_uncalled_and_unknown_tools`: call `_validate` with `allowed_tools={"pod_logs"}` and citations using `describe_node` and `delete_pod`; assert both are rejected.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_validate_keeps_chunk_validation_without_tool`: a citation without `tool` and an unknown `chunk_id` still produces the existing chunk validation error.
- [ ] `tests/test_aws_assist_companion_5_tutor.py`, `test_ask_retries_then_raises_for_uncalled_tool_citation`: first `FakeLLM` response is a valid `ToolPlan` with `pod_logs`; the next two answer responses cite `describe_node`; assert `tutor.TutorInvalid` is raised after the retry.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_5_tutor.py tests/test_aws_assist_ui_tutor.py tests/test_aws_assist_companion_1.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Wire `ASSIST_TOOLS_URL` into the ask route and document it

<!-- phase: 3 -->
<!-- targets: aws-assist-ui/app.py, docs/settings.md, tests/test_aws_assist_companion_5_routes.py, tests/test_aws_assist_companion_1.py, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/tutor.py, aws-assist-ui/models.py, aws-assist-ui/mcptools.py, tests/test_aws_assist_companion_5_mcptools.py, tests/test_aws_assist_companion_5_tutor.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** The ask route passes a real toolbox only when `ASSIST_TOOLS_URL` is non-empty and the conversation mode is not `quiz`, and the setting is documented.

**Changes:**
- `aws-assist-ui/app.py`:
  - Add `import mcptools`.
  - Add `assist_tools_url: str | None = None` to `Settings`.
  - In `load_settings`, read `env.get("ASSIST_TOOLS_URL")`; store `None` for unset or empty string, otherwise the stripped non-empty value.
  - In `_ask`, keep the existing signature. Build:
    - `toolbox = None`
    - if `settings.assist_tools_url` is truthy and `conversation.mode != "quiz"`, set `url = settings.assist_tools_url` and `toolbox = lambda name, args: mcptools.call_tool(url, name, args)`.
  - Call `tutor.ask` with the keyword `toolbox=toolbox` in both cases, keeping the existing `focus` keyword and all other arguments unchanged.
- `docs/settings.md`: add a Markdown table row whose first cell is `ASSIST_TOOLS_URL`; describe it as the optional read-only MCP tools server URL, state that unset or empty disables tool grounding, and state that quiz mode never uses tools.
- `tests/test_aws_assist_companion_1.py`: update its `recording_ask` helper to accept `focus=None, toolbox=None` and record the `toolbox` value. Existing assertions remain unchanged except that the recorded toolbox is `None` for tests without `ASSIST_TOOLS_URL`.
- `tests/test_aws_assist_ui_app.py`: extend `test_load_settings_defaults_and_overrides` so the default case asserts `settings.assist_tools_url is None`, the override case sets `ASSIST_TOOLS_URL` to `http://tools/mcp` and asserts the value, and an empty-string case asserts `None`.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_5_routes.py`, `test_load_settings_reads_assist_tools_url_and_empty_as_none`: call `app.load_settings` with `ASSIST_TOOLS_URL` missing, empty, and set; assert `None`, `None`, and the exact URL.
- [ ] `tests/test_aws_assist_companion_5_routes.py`, `test_route_passes_none_toolbox_when_url_unset`: use a local HTTP server fixture copied from `tests/test_aws_assist_ui_tutor_routes.py` (`app.make_handler(settings, "<html>PAGE-BODY</html>", collect=lambda: {"graphs": []}, store=store)`), monkeypatch `app.tutor.ask` with a recorder, create a learner and `learn` conversation, POST the same ask route shape as `tests/test_aws_assist_companion_1.py::_ask_route`, and assert the recorded `toolbox is None`.
- [ ] `tests/test_aws_assist_companion_5_routes.py`, `test_route_passes_toolbox_for_non_quiz_modes`: parametrize `learn`, `compare`, and `explain`; use `settings.assist_tools_url = "http://tools/mcp"`, monkeypatch `app.mcptools.call_tool` to record `(url, name, args)` and return `{"ok": True}`, and make the recorded `tutor.ask` call the provided toolbox with `("pod_logs", {"namespace": "aws-assist", "pod": "p", "container": "c", "tail": 10})`; assert `mcptools.call_tool` received `"http://tools/mcp"` and the tool name/args.
- [ ] `tests/test_aws_assist_companion_5_routes.py`, `test_route_passes_none_toolbox_for_quiz`: set `settings.assist_tools_url = "http://tools/mcp"` and conversation mode `quiz`; assert the recorded `toolbox is None`.
- [ ] `tests/test_aws_assist_companion_5_routes.py`, `test_docs_settings_documents_assist_tools_url`: read `docs/settings.md` and assert `"ASSIST_TOOLS_URL"` is present.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_5_routes.py tests/test_aws_assist_companion_1.py tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Render the conditional `Tool evidence` section

<!-- phase: 4 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_ui_app.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/tutor.py, aws-assist-ui/models.py, aws-assist-ui/mcptools.py, docs/settings.md, tests/test_aws_assist_companion_1.py, tests/test_aws_assist_companion_5_mcptools.py, tests/test_aws_assist_companion_5_tutor.py, tests/test_aws_assist_companion_5_routes.py -->

**Goal:** `answerSections(answer)` adds `"Tool evidence"` only when a citation has a non-empty `tool`, and `renderAnswer` renders those citations in a `Tool evidence` section using only `textContent`.

**Changes:**
- `aws-assist-ui/index.html`:
  - Add a pure function before the `if (typeof document !== "undefined")` boundary:
    - `function toolCitations(answer)` returns `[]` when `answer` or `answer.citations` is missing; otherwise returns `answer.citations.filter((citation) => citation && typeof citation.tool === "string" && citation.tool.trim() !== "")`.
  - In `answerSections(answer)`, keep the existing section list logic unchanged and append `"Tool evidence"` at the end only when `toolCitations(answer).length > 0`.
  - Add `function renderToolEvidence(answer)`: if `toolCitations(answer)` is empty return `null`; otherwise create a `section`, an `h3` whose `textContent` is `"Tool evidence"`, and a `ul`; for each citation create an `li`, a `strong` whose `textContent` is `citation.tool`, a space text node, and a `span` whose `textContent` is `citation.source || citation.chunk_id || ""`; append all with `textContent` only, never `innerHTML`; return the section.
  - In `renderAnswer(answer)`, after the existing answer sections are rendered, call `const toolEvidence = renderToolEvidence(answer);` and append it to the same answer container already used by `renderAnswer` when it is not `null`.
- `tests/test_aws_assist_ui_app.py`: add tests using the existing `_node(extra)` helper and the existing source-scan style.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_app.py`, `test_answer_sections_includes_tool_evidence_only_when_tool_citation_present`: run `_node` with `answerSections` checks for an answer with a citation `{"chunk_id": "t1", "source": "pod_logs", "tool": "pod_logs"}` and assert the returned list includes `"Tool evidence"`; also check an answer with no citations, an answer with a citation without `tool`, and an answer with `tool: ""`, and assert none include `"Tool evidence"` and none throw.
- [ ] `tests/test_aws_assist_ui_app.py`, `test_render_tool_evidence_uses_textcontent_and_no_innerhtml`: read `aws-assist-ui/index.html`, slice the text from `function renderToolEvidence` to the next `function `, assert the slice contains `"Tool evidence"` and `"textContent"`, and assert the slice does not contain `"innerHTML"`; also assert the `renderAnswer` body calls `renderToolEvidence`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_app.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The real FastMCP subprocess in Phase 1 can be flaky if the port is taken or startup exceeds 10 seconds; the phase test uses a free-port helper, waits for the socket, and always terminates the subprocess.
- The exact ToolPlan/evidence request body shape is not publicly specified; Phase 2 tests assert evidence strings, order, truncation, and error evidence rather than a new public schema.
- `app.py` now always passes `toolbox=` to `tutor.ask`; Phase 3 explicitly updates the existing `recording_ask` helper in `tests/test_aws_assist_companion_1.py` and the settings test in `tests/test_aws_assist_ui_app.py`.
- Adding `"Tool evidence"` to `answerSections` could break renderers that index fixed section keys; Phase 4 handles that title explicitly inside `renderAnswer` and checks it with the page tests.
- The approved `describe_node` name may not exist on the tools server, which currently exposes `node_details`; this plan keeps `mcptools.TOOLS` exactly as approved, so a `describe_node` call may surface as `{"error": ...}` evidence.

## Open questions
- The approved piece lists `describe_node` while `aws-assist-tools/server.py` exposes `node_details`. Assumption: keep `mcptools.TOOLS` exactly as approved and do not map `describe_node` to `node_details`; failures become error evidence.
- The exact ToolPlan and evidence request-body shape is unspecified. Assumption: `ToolPlan` is an internal `tutor.py` Pydantic payload, the plan request adds a system instruction, and evidence is passed to the answer call as a system message containing the trimmed evidence texts in plan order.
- The location of the `ToolUnavailable` fallback is unspecified. Assumption: `tutor.ask` catches `mcptools.ToolUnavailable` while executing the plan, discards evidence and executed-tool allowance, and makes the existing answer call with no tool evidence.
- Whether a citation with `tool` must also name a retrieved chunk is unspecified. Assumption: citations with a non-empty `tool` are validated only against `mcptools.TOOLS` and the executed tool names; citations without `tool` keep existing chunk/source validation.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/052-aws-assist-companion-piece-5-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/052-aws-assist-companion-piece-5-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

