<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#done,docs/aws-assist-ui.md#piece-2@0f2c41f -->
# Intent: AWS assist UI diagram page

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
AWS operators in this lab must mentally join Elastic IPs, load balancers, NAT gateways, Kubernetes services, instances, volumes and EKS clusters from separate AWS views. That slows down incident triage and makes it easy to miss an unattached or unlinked resource. The AWS assist UI has collected the graph facts but has no page that makes those relationships visible.

## Outcome
The `aws-assist-ui` module gains a read-only diagram page: a person can run or open the app, sign in with the approved login, choose a region and see the collected AWS facts as an SVG diagram with generated time, local errors, labelled edges, flagged nodes and a node detail panel. It works at phone width, uses only the approved read-only free calls, keeps AWS errors local, draws unlinked resources unconnected and flagged, and follows the pod inspector deployment pattern with no new GitHub secret or variable. `README.md` explains local run, settings, routes and IAM actions, and notes that `aws-assist-mcp` comes next.

## Done when
- `aws-assist-ui/app.py` provides `Settings` and `make_handler(settings, page, collect=None)` with `/healthz` open, `/`, `/api/graph`, the pod inspector's Basic login, headers and access log; `PORT` defaults to 8080, `ASSIST_UI_TOKEN` supplies the token, and `REGIONS` defaults to `eu-west-1` with the pod inspector's region check.
- `/api/graph` returns the graph, caches for 60 seconds, `refresh=1` forces a fresh collection, allows one run at a time, and returns 503 when `collect` is None.
- `aws-assist-ui/index.html` has a region select, Refresh, generated time and per-region errors; its SVG uses one column per kind in the approved order, nodes sorted by label, curved labelled edges, warning outlines for flagged nodes, click-to-highlight with a detail side panel, a legend, phone-width scrolling, and writes values only through `textContent`.
- `aws-assist-ui/README.md` documents what it is, local run, settings, routes, IAM actions and that `aws-assist-mcp` comes next.
- `tests/test_aws_assist_ui_app.py` covers routes, login, cache, 503, region parsing, and Node tests for `layout` (columns, no overlap, edge endpoints), `neighbours`, and page text (no CDN, no `innerHTML`).
- The existing tests still pass.

## Not in scope
New AWS resource kinds or calls, Cost Explorer, the Kubernetes API, an LLM, CDN assets, new authentication, or new GitHub secrets and variables. Changes to Piece 1's graph shape, node kinds and edge rules, and `aws-assist-mcp` itself or moving `pod-inspector/aws.py` to a shared place before then.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-ui.md#rules-for-every-piece`
- `docs/aws-assist-ui.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-ui.md#done`
- `docs/aws-assist-ui.md#piece-2`

