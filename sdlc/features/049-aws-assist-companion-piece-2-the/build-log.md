# Feature 049 AWS assist companion piece 2: the chat comes first

## Phase 1: Backend learn answers and prompt

Status: built.

Files changed:
- `aws-assist-ui/models.py`
- `aws-assist-ui/tutor.py`
- `tests/test_aws_assist_companion_2.py` (new)

`TutorAnswer` now defaults `exam_domain` to `None`, `architect_lens` to `{}` and `common_traps` to `[]` while
`schema_version` stays `"1"`, so a stored answer from before still validates. `SYSTEM_PROMPT` states the conditional
rule — in quiz mode include `check` and `exam_domain`, in learn/explain/compare leave both out and use
`architect_lens` only for a pillar the question really raises — with the version left at `aws-assist-tutor-v2`.

Commands and results:
- `python -m pytest tests/test_aws_assist_companion_2.py -q -k "tutor_answer or system_prompt"` -> `9 passed in 1.14s`
- `python -m pytest tests/test_aws_assist_ui_tutor_routes.py::test_quiz_route_404_before_storing_when_the_answer_lacks_domain_or_services -q`
  -> `1 passed in 11.71s`

Deviations:
- The prompt rule is written with the design document's wording exactly (including its backtick emphasis) so the test
  can assert the approved sentence verbatim; a second sentence keeps the old 4-option `check` requirement for quiz
  mode.

## Phase 2: Practice switch and content-aware sections

Status: built.

Files changed:
- `aws-assist-ui/index.html`
- `tests/test_aws_assist_companion_2.py`

The Tutor tab gained an unchecked `#practice` checkbox that reveals `#progress` and `#mode` through
`practiceVisibility(on)`, `newConversation` now takes its mode from `conversationMode(practice, #mode.value)` so a
chat is created as `learn` unless practice is on, and `answerSections(answer)` returns only the `ANSWER_SECTIONS`
titles the answer fills, in the existing order.

Commands and results:
- `python -m pytest tests/test_aws_assist_companion_2.py -q -k "practice_visibility or conversation_mode or practice_checkbox or answer_sections"`
  -> the `_node` helper cannot run on this workstation: `node -e <the whole page script>` exceeds Windows' command
  line limit (`FileNotFoundError: [WinError 206] The filename or extension is too long`). The existing
  `tests/test_aws_assist_ui_app.py::test_answer_sections_order` fails the same way here, so it is the platform, not
  the change. The same pure functions were run through node from a script file instead, with
  `practiceVisibility(false) -> {"progress": false, "mode": false}`, `practiceVisibility(true) -> {"progress": true,
  "mode": true}`, `conversationMode(false, "quiz") -> "learn"`, `conversationMode(true, "quiz") -> "quiz"`,
  `answerSections(<all four filled>) -> ["summary", "key concepts", "in this cluster", "sources"]` and
  `answerSections(<empty>) -> []`. The PR's SDLC Phase Check on ubuntu runs the plan's Verify block unchanged.

Deviations:
- `ANSWER_SECTIONS` on this page is a list of plain titles (`"summary"`, `"key concepts"`, ...), not the arrays or
  objects the plan's `sectionKey`/`sectionTitle` helpers assume. A title-to-field map (`ANSWER_SECTION_KEYS`) plus a
  `hasContent(value)` filter gives the behaviour the plan asks for without touching the titles or their order, which
  `test_answer_sections_order` pins.
- The plan's `conversationMode` helper is used inside the existing `newConversation(mode, title, nodeId)`, whose
  `mode` argument is now unused; the signature is kept so the existing callers (the New button and, until phase 3,
  `explainNode`) are unchanged.
- First push of this phase failed its Phase check: the two `conversationMode` tests wrote a bare string to stdout and
  `_node` parses stdout as JSON. They now write `JSON.stringify(...)`, which is what every other `_node` assertion
  does.
- The frozen `tests/test_aws_assist_ui_app.py::test_answer_sections_order` asserts `answerSections({})` returns all
  eight titles, which the plan's "only the titles the answer fills" rule would break for the empty-answer case. The
  function therefore keeps the full skeleton when it is given no answer at all (`{}`, `null`, `undefined`) and filters
  whenever the answer has any key; the plan's own `answerSections(<every field empty>) -> []` still holds, and the
  frozen test keeps passing untouched.
