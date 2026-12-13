# 018 aws-assist-companion

The design is `docs/aws-assist-companion.md`. Every piece is one `sdlc-github` feature and one pull request into
`main`; a piece starts only after the piece before it is merged.

| Piece | Feature | Pull request | State |
| :-- | :-- | :-- | :-- |
| 1. The selected node reaches the answer | `048-aws-assist-companion-piece-1-the` | #394 | merged |
| 2. The chat comes first | `049-aws-assist-companion-piece-2-the` | #400 | merged |
| 3. The tools server | `050-aws-assist-companion-piece-3-the` | #406 | merged |
| 4. The tools server deploys | `051-aws-assist-companion-piece-4-the` | #413 | merged |
| 5. The tutor asks the tools server | `052-aws-assist-companion-piece-5-the` | #420 | in review |

## Deviations

- Piece 1: the question route answers `201` for a created message, not the `200` its Definition of done said; the
  tests follow the code. The plan's `_answer` import collides with the companion test module's own helper, so the
  routes' helper is imported as `_route_answer`. The document's retrieval expression is `focus['label']` /
  `focus['kind']` (top level, as `focus_node` returns them).
- Piece 2: `ANSWER_SECTIONS` holds plain titles, so `ANSWER_SECTION_KEYS` + `hasContent` replace the plan's
  `sectionKey`/`sectionTitle`; the frozen `test_answer_sections_order` pins `answerSections({})` to all eight titles,
  so an answer-less call keeps the skeleton and only real answers are filtered. `newConversation` honours an explicit
  mode, so `anchorNode` is always `learn` and the New button keeps the practice rule. Windows cannot run the `_node`
  helper (`node -e` argument limit), so page assertions are judged by the phase check on ubuntu. Open cosmetic gap for
  piece 5: hiding `#mode` leaves its "Mode" label text visible, and `#practice` sits with the conversation controls.
- Piece 3: `node_details` resolves each edge's other end through an id -> node map over every graph's `nodes`, so a
  link whose other end is absent from the graphs is dropped (the plan said `_node_ref(target)` without saying where
  the record comes from). FastMCP returns `(unstructured, structured)` for a `-> str` tool, so the test helper
  `_tool_text` unwraps the tuple before reading `[0].text`. Piece 3's review notes three test-robustness gaps for
  later work: the handshake test binds a fixed 127.0.0.1:8080 and does not disable proxy environment handling, the
  fake backend records only GET, and `pod_logs` validates `tail` before requiring `INSPECTOR_TOKEN`.
- Piece 4: the manifest and workflow tests parse text (regex, step blocks) because PyYAML is not installed by the
  pipeline; the deploy tests run the scripts as `bash <script>` (a shebang script is not executable on Windows) with a
  fake `docker` that logs tab-separated arguments; `runAsNonRoot` sits on both pod and container security contexts; the
  new settings rows follow the document's five columns and the two token rows were edited in place, not duplicated. The
  phase 4 test file was first named `tests/test_aws_assist_companion_4_settings.py`; the Phase check failed on the
  planned Verify path, so it is `tests/test_aws_assist_companion_4_docs.py` with the planned
  `test_settings_has_tools_rows`.
- Piece 4's review (advisory) notes for later work: `up.sh` prints the NLB hostname immediately after `apply`, so a real
  deploy usually prints an empty line; `deploy.yaml` runs the scripts directly while the tests use `bash`; and the
  `"aws-assist-tools"` assertion against `container-registry.tf` is also satisfied by the lifecycle resource.
- Piece 5: `_tool_plan_body` drops `response_format` from the plan request, because the answer body carries the
  `TutorAnswer` JSON schema and would force an answer instead of a `ToolPlan`; `_parse_tool_plan` treats content that is
  not a JSON object as an empty plan instead of raising. The approved tool set keeps `describe_node` although piece 3's
  server exposes `node_details`, so that call becomes `{"error": ...}` evidence (a follow-up should add `node_details`).
  The page's `toolCitations` shares `citations` with `sources`, so a tool citation appears under both headings. Phase 4's
  first attempt used a different page shape (a fixed `"tools consulted"` section plus a `#tools` row in `selectNode`)
  with its own `tests/test_aws_assist_companion_5_page.py`; the Phase check rejected that file as outside the plan's
  targets, so the page is built exactly as the plan says and that file is gone. Windows cannot run the `_node` helper, so
  page assertions are judged by the phase check on ubuntu. One check also failed because `__pycache__` is not in
  `.gitignore` and a `git add -A tests/` picked up `.pyc` files; they were untracked again before the check passed.
- Piece 5's review (advisory) notes for later work: a non-JSON plan reply raises `JSONDecodeError`/`TypeError` from
  `tutor._parse_tool_plan` instead of being caught, and no test covers it; the `renderAnswer` section loop now renders an
  empty `Tool evidence` block (heading only) before `renderToolEvidence` adds the real one, so the heading appears twice;
  the route test only asserts the toolbox is callable instead of invoking it with the URL and args; piece 5's behaviour
  16 is exercised for `learn` only (`compare`/`explain` untested) and behaviour 10's "single LLM call" is not asserted;
  `_parse_tool_plan` slices the raw list before filtering, so `[unknown, unknown, unknown, valid]` executes nothing; and
  the planned `test_docs_settings_documents_assist_tools_url` never landed, so the `docs/settings.md` row is unverified.

