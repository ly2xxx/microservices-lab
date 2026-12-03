<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#done,docs/s3-storage-circuit-breaker.md#piece-3@e245e1d -->
# Intent: Circuit breaker piece 3 — NetworkPolicy outage demo

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators and developers cannot currently reproduce an S3 outage for the running `s3-storage` pod, because the EKS VPC CNI does not enforce NetworkPolicy and no demo manifest or instructions exist. That makes it impossible to show the breaker moving through CLOSED/OPEN/HALF_OPEN on a real cluster, so the outage behavior is only covered by unit tests and not observable to a human. It also risks ad-hoc cluster changes that are not repeatable or safely reversible.

## Outcome
An operator can enable NetworkPolicy in the cluster, apply one `s3-storage` egress policy to simulate S3 becoming unreachable, and watch the breaker open, half-open, and close with documented commands, expected logs, and `/health/circuit`. The cluster configuration supplies the breaker timeouts as literal environment values, and the demo assets live under `s3-storage/demo/` with the root README linking to them.

## Done when
- `kubernetes/deploy.yaml` gives the `s3-storage` container the literal env values `CB_FAILURE_THRESHOLD="5"`, `CB_RESET_TIMEOUT_MS="15000"`, `S3_CONNECTION_TIMEOUT_MS="1000"`, and `S3_REQUEST_TIMEOUT_MS="3000"`, with no other changes in that file.
- `terraform/kubernetes-cluster.tf` includes an `aws_eks_addon` `vpc_cni` for `aws_eks_cluster.cluster.name` with `addon_name = "vpc-cni"`, `enableNetworkPolicy = "true"` in `configuration_values`, create/update conflict resolution `OVERWRITE`, and no version pin.
- `s3-storage/demo/s3-outage-networkpolicy.yaml` exists as a `networking.k8s.io/v1` `NetworkPolicy` named `s3-storage-outage`, selects `app: s3-storage`, has only `Egress` in `policyTypes`, allows only port 53 over UDP and TCP, and has a top comment explaining what it does plus the apply/delete commands.
- `s3-storage/demo/README.md` explains the fig. 11.16 demo mapped to CLOSED/OPEN/HALF_OPEN, prerequisites including how to check/enable the VPC CNI NetworkPolicy setting with the one-off `aws eks` commands, three terminals, the step table, expected log lines, troubleshooting, and safety, and names the YAML file, `kubectl apply -f`, `kubectl delete -f`, and `/health/circuit`; the root `README.md` has one short section linking to it.
- `tests/test_s3_storage_demo.py` text-checks the policy kind/name/selector/Egress-only/port-53 rule, the four deploy env values, the `vpc_cni` addon with `enableNetworkPolicy`, and the demo README references; verify runs the s3-storage suite itself and `python -m pytest tests -q`.
- The existing tests still pass.

## Not in scope
- Changing `video-streaming/`, `scripts/`, `e2e/`, or `.github/workflows/`.
- Bucket policies or IAM changes.
- Sharing breaker state between replicas.
- Readiness/liveness probes tied to the breaker.
- Changing any other part of `kubernetes/deploy.yaml` or pinning a VPC CNI addon version.

## Open questions
- The placement of the short root `README.md` section is not specified; assume it goes near the existing layout/documentation pointers and only links to `s3-storage/demo/README.md`.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/s3-storage-circuit-breaker.md#rules-for-every-piece`
- `docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess`
- `docs/s3-storage-circuit-breaker.md#done`
- `docs/s3-storage-circuit-breaker.md#piece-3`

