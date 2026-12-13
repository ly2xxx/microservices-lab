<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-2@6124c5b -->
# Intent: AWS Assist Companion Piece 2 — Chat First

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Learners opening the AWS assist Tutor tab meet the exam scorecard and quiz controls before they can ask about the diagram. That makes a diagram question feel like a test and costs beginners time and confidence. The chat should be the default, with practice as an explicit switch.

## Outcome
The Tutor tab opens as a learn-mode chat about the selected diagram, and exam practice appears only when the learner turns on Practice. The tutor accepts a normal chat answer without exam-only fields, and selecting a box anchors a learn conversation instead of asking automatically. This belongs in `aws-assist-ui/`, primarily `models.py`, `tutor.py`, and `index.html`.

## Done when
- `TutorAnswer` accepts a learn/explain/compare answer without `exam_domain`, defaults `architect_lens` to `{}` and `common_traps` to `[]`, still requires the other fields, and keeps `schema_version` as `"1"` so stored answers from before still validate.
- The tutor system prompt includes `check` and `exam_domain` only in quiz mode, leaves both out in learn/explain/compare, uses `architect_lens` only for a pillar the question really raises, and `_quiz` still answers 404 when those exam fields are missing.
- The Tutor tab has an unchecked `#practice` checkbox; `practiceVisibility(on)` shows `#progress` and `#mode` only when it is on, and new conversations use the chosen mode, defaulting to `learn` when unchecked.
- `answerSections(answer)` returns only the titles the answer has content for, in the existing order, so a chat answer shows summary, concepts, cluster evidence, and sources.
- The detail panel no longer auto-asks; `anchorNode` creates a `learn` conversation titled after the box, does not ask, focuses `#question`, and shows `nodeAnchorText(node)` in `#ask-status`, with `practiceVisibility` and `nodeAnchorText` tested as pure functions.
- The existing tests still pass.

## Not in scope
- The tools server, new Python packages, deployment/workflow/Terraform changes, or new settings.
- Any write tool or change to Kubernetes, AWS, or the history store.
- Changing `_quiz`'s 404 behavior, `schema_version`, or migrating stored answers.
- Embeddings, pgvector, TLS, per-learner LiteLLM keys, ingesting AWS documentation, or cluster-changing tools.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-companion.md#rules-for-every-piece`
- `docs/aws-assist-companion.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-companion.md#done`
- `docs/aws-assist-companion.md#piece-2`

