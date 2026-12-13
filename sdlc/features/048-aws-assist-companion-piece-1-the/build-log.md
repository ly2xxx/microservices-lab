# Feature 048 AWS assist companion piece 1: the selected node reaches the answer

## Phase 1: Focus record and focused tutor prompt

Status: built.

Files changed:
- `aws-assist-ui/tutor.py`
- `tests/test_aws_assist_ui_tutor.py`
- `tests/test_aws_assist_companion_1.py` (new)

Built `tutor.focus_node(graph, node_id)`: it returns `None` for an empty or unknown id, and otherwise the selected
node's `id`, `kind`, `label`, `detail`, `flags` plus one `links` entry per touching edge, in graph order, each with its
`label`, `direction` (`out` when the node is the edge's `from`, `in` when it is the `to`) and the other endpoint as
`{"id", "kind", "label"}`. `tutor.ask` gained `focus=None`; when a focus is given the system message ends with
`Focus node: <json>` and the grounding rule, and `SYSTEM_PROMPT_VERSION` is `aws-assist-tutor-v2`.

Commands and results:
- `python -m pytest tests/test_aws_assist_companion_1.py tests/test_aws_assist_ui_tutor.py -q` -> `15 passed in 1.78s`
- `python <pipeline>/sdlc_stage.py verify --feature 048-aws-assist-companion-piece-1-the --phase 1` -> the scope,
  frozen-file and contract checks load the plan; its Verify block runs through `bash -lc`, and on this workstation
  `bash` is WSL without a `python` on PATH (`/bin/bash: line 1: python: command not found`, exit 127). The PR's SDLC
  Phase Check on ubuntu is the authoritative run of that block.

Deviations: none.
