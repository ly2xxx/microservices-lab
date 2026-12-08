<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#piece-1@56c45a6 -->
# Intent: AWS Assist UI Piece 1: Infrastructure Graph

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators of the lab have to inspect EC2, load balancers, EKS and related resources piecemeal across AWS consoles and CLIs, so seeing how network paths, targets, volumes and clusters relate is slow and error-prone. That makes diagnosing connectivity problems and spotting idle or unattached resources costly.

## Outcome
A read-only `aws-assist-ui/graph.py` module can collect a region's AWS resources and build an infrastructure graph using only the approved free describe/list calls. Each region's graph has `region`, `nodes`, `edges` and `errors`; nodes and edges follow the approved kinds, ids, direction and labels, and flags mark idle EIPs, unattached volumes, load balancers without targets, unhealthy targets and stopped instances. Edges exist only where an AWS field links the resources; anything unlinked is still included and flagged. `collect` returns one graph per requested region with a UTC ISO generation timestamp, and a failing AWS call is reported in that region's `errors` without stopping the rest of the graph.

## Done when
- Building a region's graph produces `{"region", "nodes", "edges", "errors"}`, with node ids that do not repeat and node/edge shapes matching the approved rules.
- The graph contains the approved resource kinds and flags, and edges point only in the approved directions when an AWS field links the two resources.
- Resources that cannot be linked remain in the graph, unconnected and flagged.
- A failing AWS call adds `{"step", "error"}` to its region's `errors` and the rest of that region's graph is still produced; `collect` returns the generation timestamp, region list and one graph per region.
- `tests/test_aws_assist_ui_graph.py` covers the approved fake account, exact edges and flags, paging, 20-ARN tag batches, error isolation and unique node ids.
- The existing tests still pass.

## Not in scope
- The web server, HTML page and browser rendering; this piece produces graph data only.
- Deployment to the cluster, public NLB, login and IAM/Terraform changes for the UI.
- Cost Explorer, Kubernetes API calls, LLM use, cost calculation or resource mutation.
- New GitHub secrets or variables; changes to resources in AWS.

## Open questions
- Does "drawn" mean rendering in this piece? Assumption: no; piece 1 builds the graph data and a later piece renders it.
- Which regions are collected? Assumption: `collect` receives the region list from its caller; this piece does not decide or expose deployment configuration.
- Does piece 1 create `app.py`, `index.html`, `README.md` or deployment files? Assumption: no; the approved piece 1 defines `graph.py` and its tests, and the later UI/deployment pieces add the page and deployment.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-ui.md#rules-for-every-piece`
- `docs/aws-assist-ui.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-ui.md#piece-1`

