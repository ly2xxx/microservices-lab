# AWS assist UI: status

Design: [`docs/aws-assist-ui.md`](../../docs/aws-assist-ui.md) · Base branch: `epic/aws-assist-ui` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The infrastructure graph | microservices-lab | 030-aws-assist-ui-piece-1-infrastructure | #230 | #235 | merged |
| 2: The diagram page | microservices-lab | 031-aws-assist-ui-piece-2-diagram | #237 | #241 | merged |
| 3: Deploy and destroy with the cluster | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: a new `aws-assist-ui` module, starting with a diagram of the connections between the cluster's
  AWS resources (public IPs, load balancers, nodes, EKS), to open side by side with the pod inspector; an
  `aws-assist-mcp` module for admins comes later, using retrieval over what aws-assist-ui collects. As before, the
  user merges only the final epic pull request.
- Made here: links come only from AWS records (ENIs, target groups, attachments, tags), not from an LLM; no
  Kubernetes API (Services come from the load balancers' `kubernetes.io/service-name` tag), no Cost Explorer;
  the AWS client is the pod inspector's `aws.py`, shipped in this module's ConfigMap rather than copied (to move
  to a shared place with aws-assist-mcp); own namespace `aws-assist`, own read-only Pod Identity role, the pod
  inspector's login and exposure (its own public NLB in dev, about $0.40 a day plus its public IPs; production:
  port-forward); graph cached 60 s.

## Next

Piece 3: open its `sdlc` issue with the design lines (including `#done`).

## Deviations and follow-ups

- Piece 1: EIP label is the public IP (allocation id in detail); one `_guarded` helper per fetch; shared tag fetcher.
  After the Ollama review (#236): target health follows pages, "no targets" is never set when a target call failed,
  only `<ns>/<name>` tags make Services, stricter type checks. Not testable here: the real account (whether NLB
  public IPs show in `DescribeAddresses`; if not, the NLBs link straight to the internet).
- Piece 2: empty kind columns are left out and columns have titles; edge labels show for the selected box only;
  the detail panel lists fields and connections. After the Ollama review (#242): the access log is written before the
  body (a test raced 1 run in 5), and a refresh that waited behind another returns that fresh result instead of
  collecting again. Kept: labels on selection, no DOM tests (checked by hand in Chromium against a fake account).
