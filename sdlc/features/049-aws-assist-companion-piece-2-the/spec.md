<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-2@55d6d53 -->
## Summary
Learners opening the AWS assist Tutor tab will get a learn-mode chat about the selected diagram by default, with exam practice behind an unchecked Practice switch. Tutor answers will accept learn/explain/compare output without exam-only fields, while quiz answers and existing stored answers keep validating. Selecting a diagram box now anchors a learn conversation and focuses the question box instead of automatically asking the tutor.

## Behaviour
1. Given a TutorAnswer payload with `schema_version` `"1"`, the required fields, and no `exam_domain`, `architect_lens` or `common_traps`, when validated, then it succeeds with `exam_domain` None, `architect_lens` `{}` and `common_traps` `[]`.
2. Given a TutorAnswer payload missing any one of `services`, `summary`, `key_concepts`, `in_this_cluster`, `citations` or `confidence`, when validated, then it fails validation.
3. Given a stored TutorAnswer payload from before this change that has `schema_version` `"1"` and includes `exam_domain`, `architect_lens` and `common_traps`, when validated, then it still succeeds.
4. Given `tutor.SYSTEM_PROMPT`, when read, then it states that `check` and `exam_domain` are included only in quiz mode, left out in learn/explain/compare mode, and that `architect_lens` is used only for a pillar the question really raises.
5. Given a stored quiz answer with `check`, `exam_domain` and non-empty `services`, when the existing quiz route handles it, then it proceeds as before and does not return 404 for those fields.
6. Given a stored tutor answer missing `check`, missing `exam_domain`, or having an empty `services` list, when the existing quiz route handles it, then it returns HTTP 404.
7. Given the Tutor tab HTML, when inspected, then it contains a `#practice` checkbox that is unchecked by default.
8. Given `practiceVisibility(false)` and `practiceVisibility(true)`, when called, then the false result hides `#progress` and `#mode` and the true result shows both.
9. Given `#practice` is unchecked, when a new conversation is created, then its mode is `learn`.
10. Given `#practice` is checked and `#mode` has a value from `MODES`, when a new conversation is created, then its mode is that `#mode` value.
11. Given a tutor answer with content in only summary, key_concepts, in_this_cluster and citations, when `answerSections(answer)` is called, then it returns only those section titles in the existing `ANSWER_SECTIONS` order and omits the titles with no content.
12. Given a tutor answer with no section content, when `answerSections(answer)` is called, then it returns an empty list.
13. Given a learner selects a box in the detail panel, when `anchorNode(node)` completes, then a conversation is created with mode `learn`, a title derived from that box, `node_id` set to the box id, and no tutor question is sent.
14. Given `anchorNode(node)` completes, when the page state is inspected, then `#question` has focus and `#ask-status` textContent equals `nodeAnchorText(node)`.
15. Given a graph node, when `nodeAnchorText(node)` is called, then it returns a string that names the node's label.
16. Given the existing offline pytest suite, when run, then it still passes.

## Interfaces
- **`aws-assist-ui/models.py`** — change `TutorAnswer` to:
  - `exam_domain: ExamDomain | None = None`
  - `architect_lens: dict[ArchitectLensKey, str] = Field(default_factory=dict)`
  - `common_traps: list[str] = Field(default_factory=list)`
  - Keep unchanged: `schema_version: Literal["1"]`, `services: list[str] = Field(min_length=1)`, `summary: str = Field(max_length=600)`, `key_concepts: list[str] = Field(min_length=2, max_length=6)`, `in_this_cluster: list[ClusterEvidence]`, `check: CheckQuestion | None = None`, `citations: list[Citation] = Field(min_length=1)`, `confidence: Literal["high", "medium", "low"]`.

- **`aws-assist-ui/tutor.py`** — change `SYSTEM_PROMPT: str` to contain the approved conditional rule: “in quiz mode include `check` and `exam_domain`; in learn, explain and compare mode leave both out and use `architect_lens` only for a pillar the question really raises”.
- **`aws-assist-ui/tutor.py`** — keep `ask(question: str, mode: str, history: list, chunks: list, graph: dict, llm: Callable[[dict], dict], focus: dict | None = None) -> tuple[TutorAnswer, dict]` unchanged, including `SYSTEM_PROMPT_VERSION = "aws-assist-tutor-v2"`.

- **`aws-assist-ui/index.html`** — add an unchecked checkbox `#practice`.
- **`aws-assist-ui/index.html`** — add pure page function `practiceVisibility(on)`; parameter `on`; return shape is not specified in the approved facts (see Open questions).
- **`aws-assist-ui/index.html`** — add pure page function `nodeAnchorText(node) -> string`; parameter is the graph node; exact text is not specified (see Open questions).
- **`aws-assist-ui/index.html`** — replace `explainNode(node)` with `anchorNode(node)`; it creates a `learn` conversation titled after the box, does not ask, focuses `#question`, and sets `#ask-status` textContent to `nodeAnchorText(node)`.
- **`aws-assist-ui/index.html`** — change `answerSections(answer) -> string[]` so it returns only titles whose answer content is present, preserving the existing `ANSWER_SECTIONS` order.
- **`aws-assist-ui/index.html`** — existing `newConversation` uses `#mode` when `#practice` is checked and `learn` otherwise.

- **`aws-assist-ui/app.py`** — no `_quiz` signature change; it keeps returning 404 unless the stored answer has `check`, `exam_domain` and non-empty `services`.
- **`aws-assist-ui/store.py`** — `MODES` remains `("learn", "quiz", "compare", "explain")`.

## Out of scope
- The tools server, new Python packages, deployment/workflow/Terraform changes, or new settings.
- Any write tool or change to Kubernetes, AWS, or the history store.
- Changing `_quiz`’s 404 behavior, `schema_version`, or migrating stored answers.
- Embeddings, pgvector, TLS, per-learner LiteLLM keys, ingesting AWS documentation, or cluster-changing tools.
- New routes, new response shapes beyond the answer validation and page behavior above, or new GitHub secrets/variables.

## Open questions
- The approved facts do not give the exact return shapes or wording for the pure page functions. Assumption: `practiceVisibility(on)` returns the visibility state used for `#progress` and `#mode` (hidden when `on` is false, shown when true), and `nodeAnchorText(node)` returns a short status string containing the node’s `label`.
- `anchorNode(node)` is not given an explicit return type. Assumption: it keeps the async page-function style of the `explainNode` it replaces and creates the conversation before focusing `#question` and setting `#ask-status`.
- The exact conversation title for `anchorNode` is not given beyond “titled after the box”. Assumption: it uses the selected node’s `label`.
