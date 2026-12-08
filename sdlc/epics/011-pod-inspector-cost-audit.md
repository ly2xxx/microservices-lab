# Pod inspector AWS cost audit: status

Design: [`docs/pod-inspector-cost-audit.md`](../../docs/pod-inspector-cost-audit.md) · Base branch: `epic/pod-inspector-cost-audit` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The cost audit in the app | microservices-lab | | | | planned |
| 2: The deployed pod can read AWS | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: the checks of their `aws-cost-audit.ps1` (identity, Cost Explorer by service and by usage
  type, and per-region inventory of EC2, load balancers, Classic ELBs, unattached EBS, Elastic IPs, NAT gateways and
  EKS) in the pod inspector, and the script kept in the repository as one copy to extend later. As before, the user
  merges only the final epic pull request.
- Made here: standard library only (a small SigV4 client), checks as one `CHECKS` list; in the cluster a read-only
  IAM role through EKS Pod Identity (three Terraform resources, no new secret or variable, the deploy's keys never
  in the pod); regions from the deploy's `AWS_REGION` and `S3_AWS_REGION` (the script's eu-west-1 and ap-east-1);
  the audit runs only on request and is cached for an hour, because Cost Explorer charges $0.01 per request; the
  script lives at `scripts/aws-cost-audit.ps1`; the audit sits behind the same login.

## Next

Piece 1: open its `sdlc` issue with the design lines.
