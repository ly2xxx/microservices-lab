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

## Phase 2: Route focus into retrieval and the tutor

Status: built.

Files changed:
- `aws-assist-ui/app.py`
- `tests/test_aws_assist_companion_1.py`

`_ask` now takes the graph once, resolves `tutor.focus_node(graph, conversation.node_id)`, seeds retrieval with
`f"{title} {focus['label']} {focus['kind']} {question}"` when a focus matches (otherwise the old
`f"{title} {question}"`), and passes `focus=focus` to `tutor.ask`; the fallback query, daily limit and validation are
untouched. The two route tests record the queries, the focus each ask received and the LiteLLM body.

Commands and results:
- `python -m pytest tests/test_aws_assist_companion_1.py tests/test_aws_assist_ui_tutor_routes.py -q` -> `34 passed`
  (in a venv with `-r requirements-dev.txt`, because `app.py` imports `psycopg`)
- `python -m pytest tests -q -k "aws_assist or settings_doc"` -> 62 failed, 368 passed; every failure is a bash-script
  test failing on this Windows workstation (`/bin/bash: set: pipefail: invalid option name`, WSL reading CRLF
  scripts), not an assertion about the code. The same suite on ubuntu in CI is the authority.

Deviations:
- The plan's Definition of done asserts the question route answers `200`; the route answers `201` for a created
  message (`app.py`'s `_ask` `_send(201, ...)`). The tests assert `201`, following the code.
- The plan imports `_answer` from `test_aws_assist_ui_tutor_routes`, which this module also defines for the phase 1
  unit tests; the routes' helper is imported as `_route_answer` so each test uses the answer matching its own graph and
  chunk id.
- The plan's own Open question stands: the design document's retrieval expression reads `focus['node']['label']`, but
  the approved `focus_node` shape puts `label` and `kind` at the top level, so `_ask` reads `focus['label']` and
  `focus['kind']`. The document is corrected between pieces.
