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
