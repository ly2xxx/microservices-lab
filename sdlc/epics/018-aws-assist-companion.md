# 018 aws-assist-companion

The design is `docs/aws-assist-companion.md`. Every piece is one `sdlc-github` feature and one pull request into
`main`; a piece starts only after the piece before it is merged.

| Piece | Feature | Pull request | State |
| :-- | :-- | :-- | :-- |
| 1. The selected node reaches the answer | `048-aws-assist-companion-piece-1-the` | #394 | merged |
| 2. The chat comes first | `049-aws-assist-companion-piece-2-the` | #400 | merged |
| 3. The tools server | `050-aws-assist-companion-piece-3-the` | #406 | merged |
| 4. The tools server deploys | `051-aws-assist-companion-piece-4-the` | #413 | merged |
| 5. The tutor asks the tools server | | | planned |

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

