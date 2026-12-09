<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-3@2bd7102 -->
## Summary
This change moves the original FlixTube deployment assets under `flixtube/deploy/`, moves shared cluster tooling under `platform/`, and removes the obsolete `kubernetes/` and `scripts/` directories. It updates every in-repo reference to the moved paths so behaviour, Kubernetes object names, Terraform resources and application code remain unchanged.

## Behaviour
1. Given the repository root, when the FlixTube deploy paths are checked, then `flixtube/deploy/flixtube.yaml`, `flixtube/deploy/up.sh`, `flixtube/deploy/down.sh`, `flixtube/deploy/build-images.sh`, `flixtube/deploy/push-images.sh`, and `flixtube/deploy/seed-db.sh` exist.
2. Given the repository root, when the old FlixTube paths are checked, then `kubernetes/deploy.yaml`, `scripts/deploy.sh`, `scripts/delete.sh`, `scripts/seed-db.sh`, `scripts/build-images.sh`, and `scripts/push-images.sh` do not exist.
3. Given the repository root, when the new platform paths are checked, then `platform/cluster-autoscaler.yaml`, `platform/cluster-autoscaler-up.sh`, `platform/aws-load-balancer-controller-up.sh`, `platform/preflight-node-type.sh`, `platform/reconcile-nodegroups.sh`, `platform/delete-nodegroups.sh`, `platform/verify-cluster.sh`, `platform/eks-diagnostics.sh`, `platform/wait-for-endpoint.sh`, `platform/sweep-ebs-volumes.sh`, `platform/sweep-legacy-lbc-iam.sh`, and `platform/sweep-service-nlb.sh` exist.
4. Given the repository root, when the old platform paths are checked, then `kubernetes/cluster-autoscaler.yaml` and the corresponding old files under `scripts/` for the platform scripts named in criterion 3, including `scripts/sweep-litellm-ui-lb.sh`, do not exist.
5. Given the repository root, when the old directory names are assembled from fragments and checked, then neither `kubernetes/` nor `scripts/` exists.
6. Given every file in `.github/workflows/`, when scanned for removed paths, then no workflow `run:` line names a removed path under `kubernetes/` or `scripts/`.
7. Given every file in `.github/workflows/`, when scanned for the relative platform invocation, then no workflow `run:` line names `../scripts/`.
8. Given `.github/workflows/deploy.yaml`, when steps with `working-directory: terraform` are read, then their `run:` lines invoke `../platform/preflight-node-type.sh`, `../platform/reconcile-nodegroups.sh`, and `../platform/eks-diagnostics.sh` at the existing call sites.
9. Given `flixtube/deploy/up.sh` and `flixtube/deploy/down.sh`, when their file contents are read, then they reference `flixtube/deploy/flixtube.yaml` and do not reference `kubernetes/deploy.yaml`.
10. Given `platform/cluster-autoscaler-up.sh`, when its file contents are read, then it references `platform/cluster-autoscaler.yaml` and does not reference `kubernetes/cluster-autoscaler.yaml`.
11. Given `platform/storage-class.yaml`, when its header comment is read, then it names `platform/sweep-ebs-volumes.sh` and does not name `scripts/sweep-ebs-volumes.sh`.
12. Given the moved shell scripts under `flixtube/deploy/` and `platform/`, when their path handling is checked, then they contain no `cd` and no `$(dirname "$0")`, and their remaining paths are relative to the repository root.
13. Given `README.md`, when its `## Layout` section is read, then it shows `flixtube/deploy/` and `platform/` and does not show `kubernetes/` or `scripts/`.
14. Given `README.md`, when its manual-deploy guidance is read, then commands and references for moved scripts and manifests use their new `flixtube/deploy/` or `platform/` paths.
15. Given `docs/settings.md`, when read, then references to moved scripts and manifests use their new paths and no removed path.
16. Given `terraform/iam.tf`, when its comments are read, then they name `platform/aws-load-balancer-controller-up.sh` and `platform/sweep-legacy-lbc-iam.sh`, and do not name `scripts/aws-load-balancer-controller-up.sh` or `scripts/sweep-legacy-lbc-iam.sh`.
17. Given `tests/test_settings_doc.py`, when its `DEPLOY_YAML` and `GCO_UP` constants are read, then each value names an existing current path for the file it denotes and not a removed path.
18. Given `tests/test_deploy_workflow.py`, when its `DEPLOYMENT_SCRIPTS` entries are read, then each entry names an existing current path for the deployment script it denotes and not a removed `kubernetes/` or `scripts/` path.
19. Given `tests/test_pod_inspector_deploy.py`, when its sweep command and pinned workflow `run:` line are read, then they use `platform/sweep-service-nlb.sh` and not `scripts/sweep-litellm-ui-lb.sh`.
20. Given the updated tests that mention moved paths, when the pytest suite runs offline, then all existing tests pass.
21. Given `tests/test_repo_paths.py`, when `find_missing_paths(repo_root)` is called on the working tree, then it returns an empty list.
22. Given `tests/test_repo_layout_piece3.py`, when it is run, then it checks that `kubernetes/` and `scripts/` no longer exist.
23. Given `tests/test_repo_layout_piece3.py`, when it is run, then it checks that no workflow names `../scripts/`.
24. Given `tests/test_repo_layout_piece3.py`, when its source is inspected, then any removed path it checks is assembled from fragments rather than written as a single literal.

## Interfaces
**Moved paths** — each move uses `git mv`; shell positional arguments, environment-variable contracts and exit-status behaviour stay unchanged except where a path reference or header comment names a moved path.

| From | To |
|---|---|
| `kubernetes/deploy.yaml` | `flixtube/deploy/flixtube.yaml` |
| `scripts/deploy.sh` | `flixtube/deploy/up.sh` |
| `scripts/delete.sh` | `flixtube/deploy/down.sh` |
| `scripts/seed-db.sh` | `flixtube/deploy/seed-db.sh` |
| `scripts/build-images.sh` | `flixtube/deploy/build-images.sh` |
| `scripts/push-images.sh` | `flixtube/deploy/push-images.sh` |
| `kubernetes/cluster-autoscaler.yaml` | `platform/cluster-autoscaler.yaml` |
| `scripts/cluster-autoscaler-up.sh` | `platform/cluster-autoscaler-up.sh` |
| `scripts/aws-load-balancer-controller-up.sh` | `platform/aws-load-balancer-controller-up.sh` |
| `scripts/preflight-node-type.sh` | `platform/preflight-node-type.sh` |
| `scripts/reconcile-nodegroups.sh` | `platform/reconcile-nodegroups.sh` |
| `scripts/delete-nodegroups.sh` | `platform/delete-nodegroups.sh` |
| `scripts/verify-cluster.sh` | `platform/verify-cluster.sh` |
| `scripts/eks-diagnostics.sh` | `platform/eks-diagnostics.sh` |
| `scripts/wait-for-endpoint.sh` | `platform/wait-for-endpoint.sh` |
| `scripts/sweep-ebs-volumes.sh` | `platform/sweep-ebs-volumes.sh` |
| `scripts/sweep-legacy-lbc-iam.sh` | `platform/sweep-legacy-lbc-iam.sh` |
| `scripts/sweep-litellm-ui-lb.sh` | `platform/sweep-service-nlb.sh` |

**Known shell interfaces preserved by the moves:**
- `flixtube/deploy/up.sh`: no positional arguments; required env `ECR_REGISTRY`, `VERSION`, `S3_AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`.
- `flixtube/deploy/down.sh`: no positional arguments; required env `ECR_REGISTRY`, `VERSION`, `S3_AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`.
- `flixtube/deploy/build-images.sh`, `flixtube/deploy/push-images.sh`: no positional arguments; required env `ECR_REGISTRY`, `VERSION`.
- `flixtube/deploy/seed-db.sh`: no positional arguments; optional env `DBNAME`.
- `platform/cluster-autoscaler-up.sh`: no positional arguments; required env `EKS_CLUSTER_NAME`.
- `platform/aws-load-balancer-controller-up.sh`: no positional arguments; required env `AWS_REGION`, `EKS_CLUSTER_NAME`.
- `platform/verify-cluster.sh`: no positional arguments; required env `AWS_REGION`, `EKS_CLUSTER_NAME`; optional env `ECR_REPOSITORIES`.
- `platform/wait-for-endpoint.sh`: no positional arguments; required env `SERVICE`; optional env `NAMESPACE`, `TIMEOUT_SECONDS`, `INTERVAL_SECONDS`.
- `platform/sweep-ebs-volumes.sh`: no positional arguments; required env `EKS_CLUSTER_NAME`.
- `platform/sweep-service-nlb.sh`: no positional arguments; required env `AWS_REGION`; optional env `SERVICE_NAME` with the existing default `llm/litellm-ui`.
- All other moved platform scripts keep the same positional-argument and environment-variable contract as the file they replace.

**New test interface:**
- `tests/test_repo_layout_piece3.py`: new pytest module. It checks that `kubernetes/` and `scripts/` no longer exist and that no workflow names `../scripts/`; old path strings in its source are built from fragments.

**Existing test interfaces to update without renaming:**
- `tests/test_repo_paths.py`: keep `find_missing_paths(repo_root) -> list[tuple[str, str]]`, `missing_paths_message(missing) -> str`, and `test_repo_paths_exist`.
- `tests/test_settings_doc.py`: update the values of `DEPLOY_YAML` and `GCO_UP`; keep the constant names.
- `tests/test_deploy_workflow.py`: update the entries of `DEPLOYMENT_SCRIPTS`; keep the constant name.
- `tests/test_pod_inspector_deploy.py`: update its sweep command and pinned workflow `run:` line to `platform/sweep-service-nlb.sh`.

**Workflow interface:**
- `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, and `.github/workflows/gco-dev-sweep.yaml` keep their file paths and every workflow step `name:` unchanged.
- Only `run:` path strings and the relative commands used by `working-directory: terraform` steps change to the new moved locations.

## Out of scope
- Behaviour changes, workflow step renames, Kubernetes object names or namespaces, Terraform resources, or application code under `video-streaming/`, `s3-storage/`, `db-fixture/`, or `e2e/`.
- Changing file contents beyond path references and header comments.
- Editing historical design documents under `docs/` other than `docs/settings.md`; anything under `sdlc/`; or the gco repository description.
- Weakening any existing test assertion.
- Adding network access, secrets, or manual steps to the test suite.

## Open questions
None.
