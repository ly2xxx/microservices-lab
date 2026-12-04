<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/gco-dev-instances.md#rules-for-every-piece,docs/gco-dev-instances.md#facts-the-plan-must-not-guess,docs/gco-dev-instances.md#done,docs/gco-dev-instances.md#piece-2@0b12edd -->
## Summary

This adds the platform for disposable gco dev instances on the existing EKS cluster: Terraform registry/node settings, a namespace helper, a parameterized Kubernetes manifest, and up/down scripts. Operators can create, update, and remove an isolated gco namespace with dev-only secrets and a LoadBalancer endpoint, while existing flixtube deploy/destroy behaviour and tests remain unchanged.

## Behaviour

1. Given `terraform/variables.tf`, when read, then the `ecr_repositories` default contains `"video-streaming"`, `"s3-storage"`, and `"gco"`.
2. Given `terraform/container-registry.tf`, when read, then an `aws_ecr_lifecycle_policy` targets `aws_ecr_repository.app["gco"]` with a rule that keeps only the newest 30 images.
3. Given `terraform/variables.tf`, when read, then `node_instance_type` is a string variable defaulting to `"t3.medium"` and `node_count` is a number variable defaulting to `1`.
4. Given `terraform/kubernetes-cluster.tf`, when read, then the node group uses `instance_types = [var.node_instance_type]` and its desired, minimum, and maximum sizes each use `var.node_count`.
5. Given `ECR_REPOSITORIES` is unset, when `scripts/verify-cluster.sh` is read, then the repository list defaults to `video-streaming s3-storage`.
6. Given `ECR_REPOSITORIES` is set to a space-separated list, when `scripts/verify-cluster.sh` runs with a fake `aws` that records `ecr describe-repositories` calls, then it checks each listed repository.
7. Given `Alice_Smith`, when `scripts/gco-dev-namespace.sh "Alice_Smith"` runs, then it prints `gco-alice-smith` and exits 0.
8. Given a GitHub user value that normalizes to a namespace longer than 63 characters, when `scripts/gco-dev-namespace.sh` runs, then the printed namespace is at most 63 characters.
9. Given a GitHub user value whose normalized-and-truncated namespace would end in `-`, when `scripts/gco-dev-namespace.sh` runs, then the printed namespace does not end in `-`.
10. Given an empty argument, when `scripts/gco-dev-namespace.sh ""` runs, then it exits 2 and writes a non-empty message to stderr.
11. Given `NAMESPACE`, `OWNER`, `EXPIRES_AT`, and `GCO_IMAGE`, when `kubernetes/gco-dev.yaml` is rendered with `envsubst '${NAMESPACE} ${OWNER} ${EXPIRES_AT} ${GCO_IMAGE}'`, then the rendered Namespace is named `${NAMESPACE}` and has labels `app.kubernetes.io/part-of: gco-dev`, `gco-dev/owner: ${OWNER}`, and `gco-dev/expires-at: "${EXPIRES_AT}"`.
12. Given that rendered manifest, when read, then Deployment `gco` has 1 replica, `strategy: Recreate`, and pod securityContext `runAsUser`, `runAsGroup`, and `fsGroup` set to 1000.
13. Given that rendered manifest, when read, then the `gco` Deployment container uses image `${GCO_IMAGE}`, `imagePullPolicy: Always`, and container port 8501.
14. Given that rendered manifest, when read, then the `gco` Deployment container requests cpu `100m` and memory `320Mi` and has a memory limit of `768Mi`.
15. Given that rendered manifest, when read, then the `gco` Deployment container has readiness and liveness probes using `httpGet` path `/_stcore/health` on port 8501.
16. Given that rendered manifest, when read, then the `gco` Deployment mounts Secret `gco-secrets` key `secrets.toml` at `/app/.streamlit/secrets.toml` with `subPath: secrets.toml` and read-only, and mounts an `emptyDir` at `/app/data`.
17. Given that rendered manifest, when read, then Service `gco` is type LoadBalancer with port 80 targeting port 8501.
18. Given that rendered manifest, when read, then it contains no `GITHUB_` string.
19. Given any of `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, or `ADMIN_TOKEN` is unset, when `scripts/gco-dev-up.sh` runs with a fake `kubectl` that records calls, then the script exits non-zero and no kubectl call is recorded.
20. Given any provided `scripts/gco-dev-up.sh` environment value contains `"` or `\`, when the script runs with a fake `kubectl` that records calls, then the script exits non-zero and no kubectl call is recorded.
21. Given all required env vars and no `OLLAMA_API_KEY` or `OLLAMA_MODEL`, when `scripts/gco-dev-up.sh` runs with a fake `kubectl` that records arguments and stdin, then the applied Secret `gco-secrets` has key `secrets.toml` whose contents contain `ADMIN_TOKEN` and omit `OLLAMA_API_KEY`, `OLLAMA_MODEL`, and every `GITHUB_` entry.
22. Given `OLLAMA_API_KEY` and/or `OLLAMA_MODEL` set, when `scripts/gco-dev-up.sh` runs, then the `secrets.toml` payload contains each Ollama key that was set, omits each Ollama key that was not set, and contains no `GITHUB_` entry.
23. Given all required env vars, when `scripts/gco-dev-up.sh` runs with a fake `kubectl` that records arguments and stdin, then it applies the rendered manifest, applies the `gco-secrets` Secret via `--dry-run=client -o yaml | kubectl apply`, and then invokes `kubectl rollout status deployment/gco -n "$NAMESPACE" --timeout=300s`.
24. Given an existing namespace, when `scripts/gco-dev-up.sh` runs again with a changed `GCO_IMAGE` or `EXPIRES_AT`, then the manifest applied by kubectl contains the new value or values.
25. Given `ADMIN_TOKEN`, `OLLAMA_API_KEY`, or `OLLAMA_MODEL` is set, when `scripts/gco-dev-up.sh` runs with a fake `kubectl`, then the script's stdout and stderr do not contain any of those values.
26. Given `NAMESPACE` is unset, when `scripts/gco-dev-down.sh` runs with a fake `kubectl` that records calls, then the script exits non-zero and no kubectl call is recorded.
27. Given `NAMESPACE` is set, when `scripts/gco-dev-down.sh` runs, then it invokes `kubectl delete namespace "$NAMESPACE" --ignore-not-found --wait=true --timeout=300s`.
28. Given the namespace is already absent, when `scripts/gco-dev-down.sh` runs, then it exits 0.
29. Given `scripts/gco-dev-namespace.sh`, `scripts/gco-dev-up.sh`, and `scripts/gco-dev-down.sh`, when `bash -n` runs on each, then each exits 0.
30. Given `tests/test_gco_dev_platform.py`, when it is read, then it contains tests for the Terraform text, the rendered manifest labels/probes/mounts/resources and absence of `GITHUB_`, the namespace rule, and the up/down scripts using a fake `kubectl` that records arguments and stdin, including no `GITHUB_` in the secret and missing-env failure before any kubectl call.
31. Given the repository after this change, when `pytest tests/test_gco_dev_platform.py` runs without AWS credentials, network access, docker, secrets, or manual steps, then it passes.
32. Given the repository after this change, when the existing pytest suite under `tests/` runs, then it passes.

## Interfaces

- `terraform/variables.tf`
  - `ecr_repositories` (`list(string)`, existing): default includes `"video-streaming"`, `"s3-storage"`, and `"gco"`.
  - `node_instance_type` (`string`, new): default `"t3.medium"`.
  - `node_count` (`number`, new): default `1`.
- `terraform/kubernetes-cluster.tf`
  - `aws_eks_node_group.default.instance_types`: set to `[var.node_instance_type]`.
  - `aws_eks_node_group.default.scaling_config.desired_size`, `min_size`, `max_size`: each set to `var.node_count`.
- `terraform/container-registry.tf`
  - Add an `aws_ecr_lifecycle_policy` targeting `aws_ecr_repository.app["gco"]`; the policy expires images beyond the newest 30.
- `scripts/verify-cluster.sh`
  - Existing positional arguments: none.
  - Existing env: `AWS_REGION`, `EKS_CLUSTER_NAME`.
  - New env: `ECR_REPOSITORIES` (`string`, space-separated, default `"video-streaming s3-storage"`).
  - Exit status: existing semantics, `0` when the cluster and all repositories exist, non-zero otherwise.
- `scripts/gco-dev-namespace.sh`
  - New executable Bash script.
  - Signature: `scripts/gco-dev-namespace.sh <github user>`.
  - Stdout: normalized namespace string plus newline.
  - Exit status: `0` on success; `2` for an empty argument, with a message on stderr.
- `kubernetes/gco-dev.yaml`
  - New `envsubst` template.
  - Substitution variables: `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE` only.
  - Resources: Namespace, Deployment `gco`, Service `gco`; Secret volume references `gco-secrets`.
- `scripts/gco-dev-up.sh`
  - New executable Bash script.
  - Signature: no positional arguments.
  - Required env: `NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN`.
  - Optional env: `OLLAMA_API_KEY`, `OLLAMA_MODEL`.
  - Rejects any provided environment value containing `"` or `\`.
  - Exit status: `0` when apply and rollout succeed; non-zero on validation or kubectl failure.
- `scripts/gco-dev-down.sh`
  - New executable Bash script.
  - Signature: no positional arguments.
  - Required env: `NAMESPACE`.
  - Exit status: `0` when the delete succeeds or the namespace is absent; non-zero when `NAMESPACE` is missing or kubectl fails.
- `tests/test_gco_dev_platform.py`
  - New pytest module. No new production Python API is introduced.
  - Covers Terraform text, the rendered manifest labels/probes/mounts/resources and absence of `GITHUB_`, the namespace rule, and up/down with a fake `kubectl` recording arguments and stdin, including no `GITHUB_` in the secret, missing-env failure before any kubectl call, and `bash -n` for new scripts.

## Out of scope

- Cluster autoscaler, ALB/Ingress controllers, HTTPS or DNS names, per-PR preview instances, or persistence beyond the pod.
- Building or changing the gco image, or adding the GitHub Actions workflow/UI that requests dev instances.
- Any change to existing flixtube deployment behaviour beyond the explicitly named Terraform node-size/count, `gco` ECR lifecycle, and `verify-cluster.sh` parameterization changes.
- Migration or syncing of production data; dev instances remain disposable and store data in the pod.
- Calculating or enforcing the 8-hour default or 1–72 hour range for `EXPIRES_AT`.

## Open questions

- The intent requires `EXPIRES_AT` but does not specify where the 8-hour default or the 1–72 hour range is calculated or enforced. Assumption: the caller supplies a valid expiry for this piece; calculation and enforcement remain outside it.
- The approved design gives no exact exit codes for `gco-dev-up.sh` and `gco-dev-down.sh` when required env is missing or an input contains `"` or `\`; it only requires failure before any kubectl call. Assumption: any non-zero exit is acceptable for those scripts, and only `gco-dev-namespace.sh` is required to exit `2`.
- The approved design does not name the container inside Deployment `gco`. Assumption: the container name is an implementation detail, and the required checks target Deployment `gco` and the specified container fields.
- The approved design does not give a Terraform local resource label for the new `aws_ecr_lifecycle_policy`. Assumption: the label is an implementation detail as long as the policy targets `aws_ecr_repository.app["gco"]` and keeps the newest 30 images.
