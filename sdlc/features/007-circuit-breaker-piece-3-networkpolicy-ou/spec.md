<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#done,docs/s3-storage-circuit-breaker.md#piece-3@04ec2cf -->
## Summary
Adds literal circuit-breaker timeout environment values to the `s3-storage` deployment, enables VPC CNI NetworkPolicy enforcement in Terraform, and introduces a documented egress NetworkPolicy outage demo under `s3-storage/demo/` with text contract tests and a root README link. Operators can use the demo to observe the breaker move through `CLOSED`/`OPEN`/`HALF_OPEN` on a real cluster without changing S3 or IAM.

## Behaviour
1. Given `kubernetes/deploy.yaml`, when the `s3-storage` container's `env` list is inspected, then it contains the literal entries `CB_FAILURE_THRESHOLD` = `"5"`, `CB_RESET_TIMEOUT_MS` = `"15000"`, `S3_CONNECTION_TIMEOUT_MS` = `"1000"`, and `S3_REQUEST_TIMEOUT_MS` = `"3000"`.
2. Given `kubernetes/deploy.yaml`, when read as text, then the existing `s3-storage` environment entries `PORT`, `AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`, the `AWS_ACCESS_KEY_ID` secret ref, and the `AWS_SECRET_ACCESS_KEY` secret ref remain present, and no other environment entry is added to that container.
3. Given `terraform/kubernetes-cluster.tf`, when read as text, then it contains `resource "aws_eks_addon" "vpc_cni"` with `cluster_name = aws_eks_cluster.cluster.name`, `addon_name = "vpc-cni"`, `configuration_values = jsonencode({ enableNetworkPolicy = "true" })`, `resolve_conflicts_on_create = "OVERWRITE"`, and `resolve_conflicts_on_update = "OVERWRITE"`.
4. Given the `aws_eks_addon` `vpc_cni` resource, when its arguments are inspected, then it has no `version` argument.
5. Given `s3-storage/demo/s3-outage-networkpolicy.yaml`, when read as text, then it declares `apiVersion: networking.k8s.io/v1`, `kind: NetworkPolicy`, `metadata.name: s3-storage-outage`, and `spec.podSelector.matchLabels.app: s3-storage`.
6. Given `s3-storage/demo/s3-outage-networkpolicy.yaml`, when its policy types are inspected, then `spec.policyTypes` is `[Egress]` only and there is no ingress policy type.
7. Given `s3-storage/demo/s3-outage-networkpolicy.yaml`, when its egress rule is inspected, then it has one egress rule allowing only port `53` with protocol `UDP` and port `53` with protocol `TCP`, with no other protocol or port entries.
8. Given `s3-storage/demo/s3-outage-networkpolicy.yaml`, when its top comment is inspected, then it explains that the policy simulates S3 becoming unreachable by limiting the pod's egress to DNS only and includes `kubectl apply -f` and `kubectl delete -f` commands naming this YAML file.
9. Given `s3-storage/demo/README.md`, when read as text, then it maps the fig. 11.16 demo to `CLOSED`, `OPEN`, and `HALF_OPEN` and states prerequisites: cluster deployed and NetworkPolicy enforced.
10. Given `s3-storage/demo/README.md`, when read as text, then it explains how to check the `vpc-cni` addon configuration and includes the one-off `aws eks create-addon`/`update-addon` command with `--configuration-values '{"enableNetworkPolicy":"true"}'` for clusters not applied from Terraform.
11. Given `s3-storage/demo/README.md`, when read as text, then it documents three terminals using `kubectl logs -f deploy/s3-storage`, `kubectl port-forward svc/video-storage 8080:80` with `curl localhost:8080/health/circuit`, and a `curl -r 0-1023 -w "%{http_code} %{time_total}s"` loop on the `video-streaming` LoadBalancer using seeded id `5d9e690ad76fe06a3d7ae416`.
12. Given `s3-storage/demo/README.md`, when read as text, then it contains a step table covering normal `206`, applying the policy, five `500`s taking about `1 s` each (`~3 s` on a reused keep-alive connection), fast `503`s, a trial every `15 s`, deleting the policy, and `CLOSED`/`206`.
13. Given `s3-storage/demo/README.md`, when read as text, then it contains expected log lines for failures, `CLOSED -> OPEN`, and OPEN request rejection.
14. Given `s3-storage/demo/README.md`, when read as text, then it contains troubleshooting for still `206` (policy not enforced or reused keep-alive connection) and `503` for up to `15 s` after delete, and safety notes that only this pod's egress changes, S3/IAM are untouched, and the policy must always be deleted at the end.
15. Given `s3-storage/demo/README.md`, when read as text, then it names `s3-outage-networkpolicy.yaml`, `kubectl apply -f`, `kubectl delete -f`, and `/health/circuit`.
16. Given root `README.md`, when read as text, then it contains a short section with a Markdown link whose target is `s3-storage/demo/README.md`.
17. Given `tests/test_s3_storage_demo.py`, when `python -m pytest tests/test_s3_storage_demo.py -q` runs, then it passes and its text-only assertions cover the policy kind/name/selector/Egress-only/port-53 UDP/TCP rule, the four deploy env values, the `vpc_cni` addon with `enableNetworkPolicy`, and the demo README references.
18. Given either required demo file, `s3-storage/demo/s3-outage-networkpolicy.yaml` or `s3-storage/demo/README.md`, is missing or empty, when `python -m pytest tests/test_s3_storage_demo.py -q` runs, then the suite fails.
19. Given the pipeline verify configuration, when verify runs, then it invokes `npm --prefix s3-storage ci && npm --prefix s3-storage test` and `python -m pytest tests -q`, and both commands succeed with the existing tests still passing.

## Interfaces
- `kubernetes/deploy.yaml`, under `Deployment` `s3-storage` → `spec.template.spec.containers[name="s3-storage"].env`, add exactly these literal entries and no other environment entries:
  - `{ name: "CB_FAILURE_THRESHOLD", value: "5" }`
  - `{ name: "CB_RESET_TIMEOUT_MS", value: "15000" }`
  - `{ name: "S3_CONNECTION_TIMEOUT_MS", value: "1000" }`
  - `{ name: "S3_REQUEST_TIMEOUT_MS", value: "3000" }`
- `terraform/kubernetes-cluster.tf`, add:
  ```hcl
  resource "aws_eks_addon" "vpc_cni" {
    cluster_name                = aws_eks_cluster.cluster.name
    addon_name                  = "vpc-cni"
    configuration_values        = jsonencode({ enableNetworkPolicy = "true" })
    resolve_conflicts_on_create = "OVERWRITE"
    resolve_conflicts_on_update = "OVERWRITE"
  }
  ```
  No `version` argument is added.
- `s3-storage/demo/s3-outage-networkpolicy.yaml`, new file:
  - `apiVersion: networking.k8s.io/v1`
  - `kind: NetworkPolicy`
  - `metadata.name: s3-storage-outage`
  - `spec.podSelector.matchLabels.app: s3-storage`
  - `spec.policyTypes: ["Egress"]`
  - one `spec.egress` rule with only `ports` entries `{ protocol: UDP, port: 53 }` and `{ protocol: TCP, port: 53 }`
  - top comment explaining the outage simulation and naming the `kubectl apply -f` / `kubectl delete -f` commands for this file.
- `s3-storage/demo/README.md`, new file. It must contain the exact required strings `s3-outage-networkpolicy.yaml`, `kubectl apply -f`, `kubectl delete -f`, `/health/circuit`, `CLOSED`, `OPEN`, `HALF_OPEN`, `fig. 11.16`, `vpc-cni`, `--configuration-values '{"enableNetworkPolicy":"true"}'`, `kubectl logs -f deploy/s3-storage`, `kubectl port-forward svc/video-storage 8080:80`, `curl localhost:8080/health/circuit`, `curl -r 0-1023 -w "%{http_code} %{time_total}s"`, and `5d9e690ad76fe06a3d7ae416`.
- Root `README.md`, add one short section near the existing layout/documentation pointers containing a Markdown link to `s3-storage/demo/README.md`.
- `tests/test_s3_storage_demo.py`, new pytest module. It uses text-only checks, does not use PyYAML, and checks the policy kind/name/selector/Egress-only/port-53 UDP/TCP rule, the four deploy env values, the `vpc_cni` addon with `enableNetworkPolicy`, and the demo README references `s3-outage-networkpolicy.yaml`, `kubectl apply -f`, `kubectl delete -f`, and `/health/circuit`. Individual pytest function names are not prescribed.
- No changes to `s3-storage/src/index.ts`, `s3-storage/src/circuit-breaker.ts`, `s3-storage/package.json`, or `s3-storage/package-lock.json`.
- The pipeline verify command must run `npm --prefix s3-storage ci && npm --prefix s3-storage test` and `python -m pytest tests -q`; this does not edit `.github/workflows/`.

## Out of scope
- Changing `video-streaming/`, `scripts/`, `e2e/`, or `.github/workflows/`.
- Bucket policies or IAM changes.
- Sharing breaker state between replicas.
- Readiness/liveness probes tied to the breaker.
- Changing any other part of `kubernetes/deploy.yaml`.
- Pinning a VPC CNI addon version.
- Changing `s3-storage` runtime source, dependencies, or its existing test script.
- Running `kubectl apply`/`kubectl delete` or contacting a live cluster as part of automated tests; the demo instructions are operator-run and the repository tests are text-only.

## Open questions
- The placement of the short root `README.md` section is not specified; assumption: it goes near the existing layout/documentation pointers and only links to `s3-storage/demo/README.md`.
- The exact heading of that root README section and the individual pytest function names in `tests/test_s3_storage_demo.py` are not prescribed; assumption: any short descriptive heading and any test function names are acceptable as long as the required content and checks are present.
- The exact prose of `s3-storage/demo/README.md` and the NetworkPolicy top comment is not prescribed; assumption: the required states, commands, filenames, endpoint, step table content, troubleshooting, and safety notes must be present and may be worded freely.
- The approved design requires verify to run the s3-storage suite and pytest while the intent forbids editing `.github/workflows/`; assumption: the verify `test-command` is supplied outside those workflow files or already supports this command, and no `.github/workflows/` file is edited.
