# Build log: 040-aws-assist-tutor-piece-4-tutor

## Phase 1: Store quiz, progress and domain counts

- Files: `aws-assist-ui/store.py`, `tests/test_aws_assist_ui_store.py` (PR #315).
- Verify: `python -m pytest tests/test_aws_assist_ui_store.py -v` — passed (21). Whole suite: 1013.
- Deviations: none. Checked on a real Postgres 17: one-time `answer_quiz` (`AlreadyAnswered` on the second),
  learner-scoped `get_message`, per-learner `progress` and `domain_counts`.

## Phase 2: Learner auth, quiz and progress routes

- Files: `aws-assist-ui/app.py`, `tests/test_aws_assist_ui_learners.py`, `tests/test_aws_assist_ui_tutor_routes.py`
  (PR #316).
- Verify: the plan's block — passed (49). Whole suite: 1027.
- Deviations: `GET /api/me` keeps piece 2's `{"name", "admin"}` (the plan assumed `{"role", "name", "learner"}`), and
  `POST /api/admin/learners` keeps piece 2's `201 {"name", "token"}` (the plan assumed a new 200 route and said to keep
  an existing one); the design and piece 2's tests pin both. `record_quiz` stores totals, so the quiz route adds to
  the row it reads from `progress`.

## Phase 3: Learner Tutor tab and answer rendering

- Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_ui_app.py` (PR #317).
- Verify: `python -m pytest tests/test_aws_assist_ui_app.py -v` — passed (58). Whole suite: 1035.
- Deviations: `canExplain` accepts `/api/me`'s `{name, admin}` as well as the plan's `{role}`; check options come from
  `check.options` (the real field). Extra: `explainQuestion(node)` and its test. Real check in Chromium (real
  Postgres, a fake LiteLLM): all 8 sections rendered, model text with `<b>` stayed text, the check question answered
  "Right." and progress moved, the node link selected the NLB in the diagram, Explain this asked its question.

## Phase 4: Admin learner view

- Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_ui_app.py` (PR #318).
- Verify: `python -m pytest tests/test_aws_assist_ui_app.py -v` — passed (62). Whole suite: 1039.
- Deviations: the admin also does not see the empty messages panel. Real check in Chromium as the admin: list, add
  (token shown once), duplicate, disable, and no Explain button.
- Review follow-up (PRs #320, #321): the quiz route checks the stored answer's `check.answer_index`, `exam_domain`
  and `services` before storing the choice (404, nothing stored, instead of a 500 after storing); the check result
  names the right option (`checkResultText`); an answer without a check keeps the "check question" heading. Kept: the
  ask box appears once a conversation is open. Whole suite: 1042.
- Not testable here: a learner's browser login prompt against the real NLB, and real model answers — closing
  checklist.
