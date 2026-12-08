# AWS assist UI: status

Design: [`docs/aws-assist-ui.md`](../../docs/aws-assist-ui.md) · Base branch: `epic/aws-assist-ui` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The infrastructure graph | microservices-lab | | | | planned |
| 2: The diagram page | microservices-lab | | | | planned |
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

Piece 1: open its `sdlc` issue with the design lines.
