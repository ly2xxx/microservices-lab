<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-2@d53b537 -->
## Approach
Relax `TutorAnswer`’s exam-only fields while keeping stored quiz answers valid, add the conditional rule to the tutor prompt, then make the Tutor tab learn-first with an unchecked `#practice` switch, content-aware answer sections, and a non-asking `anchorNode`. Tests live in `tests/test_aws_assist_companion_2.py` and reuse the existing pytest/node patterns.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `TutorAnswer` accepts a learn/explain/compare answer without `exam_domain`, defaults `architect_lens` to `{}` and `common_traps` to `[]`, still requires the other fields, and keeps `schema_version` as `"1"` so stored answers from before still validate. | 1, 2, 3 | Phase 1 |
| The tutor system prompt includes `check` and `exam_domain` only in quiz mode, leaves both out in learn/explain/compare, uses `architect_lens` only for a pillar the question really raises, and `_quiz` still answers 404 when those exam fields are missing. | 4, 5, 6 | Phase 1 |
| The Tutor tab has an unchecked `#practice` checkbox; `practiceVisibility(on)` shows `#progress` and `#mode` only when it is on, and new conversations use the chosen mode, defaulting to `learn` when unchecked. | 7, 8, 9, 10 | Phase 2 |
| `answerSections(answer)` returns only the titles the answer has content for, in the existing order, so a chat answer shows summary, concepts, cluster evidence, and sources. | 11, 12 | Phase 2 |
| The detail panel no longer auto-asks; `anchorNode` creates a `learn` conversation titled after the box, does not ask, focuses `#question`, and shows `nodeAnchorText(node)` in `#ask-status`, with `practiceVisibility` and `nodeAnchorText` tested as pure functions. | 13, 14, 15 | Phase 3 |
| The existing tests still pass. | 16 | All phases (final full suite) |

## Phase 1: Backend learn answers and prompt

<!-- phase: 1 -->
<!-- targets: aws-assist-ui/models.py, aws-assist-ui/tutor.py, tests/test_aws_assist_companion_2.py -->
<!-- frozen: tests/test_aws_assist_ui_tutor_models.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** A learn answer validates without exam-only fields, stored quiz answers still validate, and the tutor prompt states the conditional exam-field rule.

**Changes:**
- `aws-assist-ui/models.py`: in `TutorAnswer` only, change these three fields to:
  - `exam_domain: ExamDomain | None = None`
  - `architect_lens: dict[ArchitectLensKey, str] = Field(default_factory=dict)`
  - `common_traps: list[str] = Field(default_factory=list)`
  Keep every other field and default exactly as it is today: `schema_version: Literal["1"]`, `services: list[str] = Field(min_length=1)`, `summary: str = Field(max_length=600)`, `key_concepts: list[str] = Field(min_length=2, max_length=6)`, `in_this_cluster: list[ClusterEvidence]`, `check: CheckQuestion | None = None`, `citations: list[Citation] = Field(min_length=1)`, `confidence: Literal["high", "medium", "low"]`. Keep all existing imports and add `Field` only if it is not already imported.
- `aws-assist-ui/tutor.py`: in `SYSTEM_PROMPT`, include the exact approved rule: `in quiz mode include `check` and `exam_domain`; in learn, explain and compare mode leave both out and use `architect_lens` only for a pillar the question really raises`. Keep `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v2"` and the `ask` signature unchanged.
- `tests/test_aws_assist_companion_2.py`: create the file with the import setup already used by the tutor tests: insert `aws-assist-ui` on `sys.path`, then `import models` and `import tutor`. Define `BASE_ANSWER` exactly as:
  ```python
  BASE_ANSWER = {
      "schema_version": "1",
      "services": ["s3"],
      "summary": "S3 stores objects.",
      "key_concepts": ["bucket", "object"],
      "in_this_cluster": [{"node_id": "i-123", "why": "hosts the app"}],
      "citations": [{"chunk_id": "c1", "source": "aws-assist-ui/notes/storage-ebs-s3.md"}],
      "confidence": "high",
  }
  ```

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_tutor_answer_accepts_learn_answer_without_exam_fields`: proves spec 1. Construct `models.TutorAnswer(**BASE_ANSWER)` and assert `answer.exam_domain is None`, `answer.architect_lens == {}`, `answer.common_traps == []`, and `answer.schema_version == "1"`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_tutor_answer_requires_each_required_field`: proves spec 2. Parametrize over `["services", "summary", "key_concepts", "in_this_cluster", "citations", "confidence"]`; for each field copy `BASE_ANSWER`, delete that key, and assert `pytest.raises(ValidationError)` around `models.TutorAnswer(**payload)`. Import `ValidationError` from `pydantic`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_tutor_answer_accepts_stored_answer_with_exam_fields`: proves spec 3. Build `stored = {**BASE_ANSWER, "exam_domain": "secure", "architect_lens": {}, "common_traps": ["public bucket"]}`; validate it and assert those three values and `schema_version == "1"`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_system_prompt_has_conditional_exam_fields_rule`: proves spec 4. Normalize `tutor.SYSTEM_PROMPT` with `" ".join(tutor.SYSTEM_PROMPT.split())` and assert it contains the exact approved sentence from the Changes block. Also assert `tutor.SYSTEM_PROMPT_VERSION == "aws-assist-tutor-v2"`.
- [ ] Any other observable check: run the existing unchanged `tests/test_aws_assist_ui_tutor_routes.py::test_quiz_route_404_before_storing_when_the_answer_lacks_domain_or_services`; it exits 0, proving spec 5 and 6 remain intact.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_2.py -v -k "tutor_answer or system_prompt"
python -m pytest tests/test_aws_assist_ui_tutor_routes.py::test_quiz_route_404_before_storing_when_the_answer_lacks_domain_or_services -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Practice switch and content-aware sections

<!-- phase: 2 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_companion_2.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor_models.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py -->

**Goal:** The Tutor tab has an unchecked `#practice` switch, new conversations default to `learn` when it is off, and `answerSections` drops absent sections while preserving existing order.

**Changes:**
- `aws-assist-ui/index.html`: add an unchecked checkbox in the Tutor tab controls with exact markup compatible with the page style: `<label><input type="checkbox" id="practice"> Practice</label>`. The `checked` attribute must not be present.
- `aws-assist-ui/index.html`: add these pure functions before `if (typeof document !== "undefined")`:
  ```javascript
  function practiceVisibility(on) {
    return { progress: Boolean(on), mode: Boolean(on) };
  }

  function conversationMode(practiceOn, selectedMode) {
    return practiceOn ? selectedMode : "learn";
  }

  function hasContent(value) {
    if (value === null || value === undefined) return false;
    if (Array.isArray(value)) return value.length > 0;
    if (typeof value === "string") return value.trim().length > 0;
    if (typeof value === "object") return Object.keys(value).length > 0;
    return Boolean(value);
  }

  const ANSWER_KEYS = ["summary", "key_concepts", "in_this_cluster", "architect_lens", "exam_domain", "common_traps", "check", "citations"];

  function sectionKey(section) {
    if (Array.isArray(section)) {
      return section.find((value) => ANSWER_KEYS.includes(value)) || section[0];
    }
    return section.key ?? section.field ?? section.id;
  }

  function sectionTitle(section) {
    if (Array.isArray(section)) {
      return section.find((value) => !ANSWER_KEYS.includes(value)) || section[1];
    }
    return section.title;
  }
  ```
  Replace `answerSections(answer)` with:
  ```javascript
  function answerSections(answer) {
    return ANSWER_SECTIONS
      .filter((section) => hasContent(answer[sectionKey(section)]))
      .map((section) => sectionTitle(section));
  }
  ```
  Do not rename or reorder the existing `ANSWER_SECTIONS` entries.
- `aws-assist-ui/index.html`: after the document guard, add:
  ```javascript
  function applyPracticeVisibility() {
    const visible = practiceVisibility(document.getElementById("practice").checked);
    document.getElementById("progress").hidden = !visible.progress;
    document.getElementById("mode").hidden = !visible.mode;
  }
  ```
  Wire it with `document.getElementById("practice").addEventListener("change", applyPracticeVisibility);` and call `applyPracticeVisibility()` once during the existing page initialisation so the unchecked default hides `#progress` and `#mode` immediately.
- `aws-assist-ui/index.html`: in `newConversation`, replace the mode selection with:
  ```javascript
  const mode = conversationMode(
    document.getElementById("practice").checked,
    document.getElementById("mode").value
  );
  ```
  Use that `mode` value in the existing `/api/conversations` POST body. Do not change `store.py`; `MODES` already contains `"learn"`.
- `tests/test_aws_assist_companion_2.py`: add the same `_node(extra)` helper used by `tests/test_aws_assist_ui_app.py` (copy its implementation exactly) so Phase 2 tests can run the page’s pre-document pure functions under `node`.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_index_html_has_unchecked_practice_checkbox`: proves spec 7. Read `aws-assist-ui/index.html`, find `<input[^>]*id="practice"[^>]*>`, assert the tag contains `type="checkbox"` and does not contain `checked`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_practice_visibility_false_hides_progress_and_mode`: proves spec 8. Run `_node('process.stdout.write(JSON.stringify(practiceVisibility(false)))')` and assert the decoded JSON is `{"progress": False, "mode": False}`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_practice_visibility_true_shows_progress_and_mode`: proves spec 8. Run the same with `true` and assert `{"progress": True, "mode": True}`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_conversation_mode_defaults_to_learn_when_practice_unchecked`: proves spec 9. Assert `_node('process.stdout.write(conversationMode(false, "quiz"))') == "learn"`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_conversation_mode_uses_selected_mode_when_practice_checked`: proves spec 10. Assert `_node('process.stdout.write(conversationMode(true, "quiz"))') == "quiz"`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_answer_sections_returns_only_present_titles_in_existing_order`: proves spec 11. In one `_node` call build a base answer with empty values, then call `answerSections` for answers containing only `summary`, only `key_concepts`, only `in_this_cluster`, only `citations`, and finally all four together. Also call it with only `architect_lens`, only `exam_domain`, only `common_traps`, and only `check` to learn their titles. Assert each single-section result has length 1, the combined result equals `[summaryTitle, keyConceptsTitle, clusterTitle, citationsTitle]`, and none of the four absent-section titles appears in the combined result.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_answer_sections_returns_empty_for_empty_answer`: proves spec 12. Pass an answer with `summary: ""`, empty arrays for `key_concepts`, `in_this_cluster`, `citations`, `architect_lens: {}`, `exam_domain: null`, `common_traps: []`, `check: null`, and assert `answerSections(answer)` returns `[]`.
- [ ] Any other observable check: run the existing `tests/test_aws_assist_ui_app.py::test_answer_sections_order`; it exits 0, proving the existing order is preserved.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_2.py -v -k "practice_visibility or conversation_mode or practice_checkbox or answer_sections"
python -m pytest tests/test_aws_assist_ui_app.py::test_answer_sections_order -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Anchor the box instead of asking

<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_companion_2.py -->
<!-- frozen: tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor_models.py, tests/test_aws_assist_ui_tutor.py, tests/test_aws_assist_ui_tutor_routes.py, aws-assist-ui/models.py, aws-assist-ui/tutor.py -->

**Goal:** Selecting a diagram box creates a learn conversation anchored to that box, focuses `#question`, shows `nodeAnchorText(node)`, and never sends a tutor question from the detail panel.

**Changes:**
- `aws-assist-ui/index.html`: add this pure function before `if (typeof document !== "undefined")`:
  ```javascript
  function nodeAnchorText(node) {
    return "Selected " + node.label;
  }
  ```
- `aws-assist-ui/index.html`: rename/rewrite the existing `explainNode(node)` as `async function anchorNode(node)`. Reuse the exact conversation-creation call that `explainNode` currently uses, but pass mode `"learn"`, title `node.label`, and keep the existing `node.id` argument. Delete the call to `explainQuestion(node)` and send no tutor question. After the conversation creation completes, call:
  ```javascript
  document.getElementById("question").focus();
  document.getElementById("ask-status").textContent = nodeAnchorText(node);
  ```
  The final shape must be equivalent to:
  ```javascript
  async function anchorNode(node) {
    await <existing conversation creation call>("learn", node.label, node.id);
    document.getElementById("question").focus();
    document.getElementById("ask-status").textContent = nodeAnchorText(node);
  }
  ```
- `aws-assist-ui/index.html`: wherever the detail panel currently calls `explainNode(node)` (the `#explain` button handler or the selection wiring), replace that call with `anchorNode(node)`. Do not call `explainQuestion(node)` from the detail panel. Keep the `explainQuestion` pure function itself because existing tests still cover it.
- `tests/test_aws_assist_companion_2.py`: extend the existing `_node` helper usage with the Phase 3 tests below.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_node_anchor_text_names_node_label`: proves spec 15. Assert `_node('process.stdout.write(nodeAnchorText({id:"i-123",label:"Web server"}))') == "Selected Web server"`.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_index_html_has_anchor_node_and_no_explain_node`: proves spec 13 and 14 at the page-wiring level. Read `aws-assist-ui/index.html`; assert `"function anchorNode("` is present, `"function explainNode("` is absent, and `"explainQuestion(node)"` is absent.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_anchor_node_focuses_question_and_sets_status`: proves spec 14. Read `aws-assist-ui/index.html`; assert it contains `document.getElementById("question").focus()`, `document.getElementById("ask-status").textContent = nodeAnchorText(node)`, `"learn"`, `node.label`, and `node.id` in the anchor wiring.
- [ ] `tests/test_aws_assist_companion_2.py`, test `test_detail_panel_does_not_auto_ask`: proves the detail panel no longer auto-asks. Read `aws-assist-ui/index.html`; assert `"explainNode("` is absent and `"explainQuestion(node)"` is absent.
- [ ] Any other observable check: run the existing `tests/test_aws_assist_ui_app.py::test_explain_question_names_the_node`; it exits 0, proving the retained pure question-text helper still works.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_2.py -v -k "node_anchor_text or anchor_node or detail_panel"
python -m pytest tests/test_aws_assist_ui_app.py::test_explain_question_names_the_node -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Phase 1 model defaults could silently make quiz-only fields optional in the wrong context; the existing `_quiz` route test named in Phase 1 catches the required 404 behaviour.
- The stored-answer Phase 1 test uses `architect_lens: {}` because the approved facts do not list `ArchitectLensKey` values; a non-empty stored lens is not exercised by the new test, so the full suite and review must catch any enum mismatch.
- Phase 2 `answerSections` filtering could drop a section a stored answer still renders; the pure tests plus the existing `test_answer_sections_order` catch order/content regressions.
- Phase 2 wiring assumes `#progress` and `#mode` can be hidden with the `hidden` property; if the page uses a different visibility mechanism, the pure tests still pass but manual review must confirm the switch actually hides them.
- Phase 3 source-level tests prove `anchorNode` no longer calls the old ask path, but they do not execute the browser conversation creation; review must confirm the reused conversation-creation call still targets `/api/conversations` with the existing auth/session handling.

## Open questions
- Assumed `practiceVisibility(on)` returns `{ progress: boolean, mode: boolean }`, where `true` means show and `false` means hide.
- Assumed `nodeAnchorText(node)` returns exactly `"Selected " + node.label`.
- Added `conversationMode(practiceOn, selectedMode)` as a small pure helper so the unchecked-default and checked-mode rules are directly testable; it returns `"learn"` when `practiceOn` is false.
- Assumed `anchorNode` reuses the existing conversation-creation call from `explainNode`, with mode `"learn"`, title `node.label`, and `node_id` `node.id`.
- The exact `ANSWER_SECTIONS` titles and entry shape are not retyped in this plan; Phase 2 tests derive the existing titles from the page’s own `ANSWER_SECTIONS` order to avoid guessing.
- `_quiz`’s 404 behaviour is intentionally unchanged and is proven by the existing route test named in Phase 1.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/049-aws-assist-companion-piece-2-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/049-aws-assist-companion-piece-2-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

