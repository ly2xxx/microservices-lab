# Build log: 031-aws-assist-ui-piece-2-diagram

## Phase 1: Server, settings, auth and graph cache

- Files: `aws-assist-ui/app.py`, `aws-assist-ui/index.html` (placeholder), `tests/test_aws_assist_ui_app.py` (PR #238).
- Verify: `python -m pytest tests/test_aws_assist_ui_app.py -v` — passed (22).
- Deviations: `_parse_regions` keeps the pod inspector's behaviour exactly (an empty value means `eu-west-1`; the
  plan's text also said an empty value raises, which the copied code doesn't). Every method reaches `_handle` through
  `__getattr__` (as the pod inspector's), so TRACE gets 405 too; the password compare uses `hmac.compare_digest`.
  Extra tests: bad `PORT`, wrong password, 502 when collecting raises.

## Phase 2: Diagram page

- Files: `aws-assist-ui/index.html`, `tests/test_aws_assist_ui_app.py` (PR #239).
- Verify: `python -m pytest tests/test_aws_assist_ui_app.py -v` — passed (33).
- Deviations: columns without nodes are left out (the diagram stays narrow) and have titles; boxes are 180 wide with
  64 between columns; each box shows its label and a second line (what it is, or its flags); edge labels show only
  for the selected box's links; the detail panel lists the box's fields and its connections (a list, not raw JSON);
  unconnected nodes stay opaque when dimmed. Extra Node tests: `graphForRegion`, `subtitle`, edges to missing nodes.
- Found while checking: `test_access_log_omits_query_and_shows_method_path_status` failed 1 run in 5 (the log line
  was written after the body, so the client could read the log first). The fix (log before the body) is in
  `app.py`, which this phase froze, so it comes in the follow-up into the epic branch; 15 runs in a row pass with it.
- Checked by hand: Chromium (1600 px dark, 390 px light), the real `app.py` → `graph.py` → `aws.py` against a fake
  account shaped like the owner's (2 NLBs with 3 public IPs each, a Classic ELB, one node, the LiteLLM volume, EKS):
  16 boxes and 21 lines, clicking the pod inspector's NLB highlights its 3 IPs, its Service and its node (31234
  healthy), the detail panel lists them, failed calls show above the diagram, no page errors.

## Phase 3: README and existing-suite guard

- Files: `aws-assist-ui/README.md`, `tests/test_aws_assist_ui_app.py` (PR #240).
- Verify: the app, graph, pod inspector app and AWS tests — passed (197); the whole suite: 737 passed in 42.65s.
- Deviations: the README also names the AWS_ENDPOINT_URL setting and explains the flags.
- Not testable here: the real account (piece 3 deploys it).
