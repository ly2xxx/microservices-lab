# Build log: 036-repo-layout-piece-3-flixtube-platform

## Phase 1: Move FlixTube deploy assets and update references

- Files: 6 `git mv` moves to `flixtube/deploy/` (`flixtube.yaml`, `up.sh`, `down.sh`, `seed-db.sh`, `build-images.sh`,
  `push-images.sh`); `.github/workflows/deploy.yaml`, `README.md`, `docs/settings.md`, the moved scripts and manifest
  header; `tests/test_settings_doc.py`, `test_deploy_workflow.py`, `test_cluster_autoscaler.py`, `test_s3_storage_demo.py`
  (PR #274).
- Verify: the plan's block — passed (120 tests). Whole suite: 868.
- Deviations: the block's last line, `grep -R -n -E '(^|[[:space:]])cd([[:space:]]|$)|\\$\\(dirname' …`, is an invalid
  regex (grep: "Unmatched ( or \("), so with `|| true` it passes without checking. The intended check,
  `grep -R -n -E '(^|[[:space:]])cd([[:space:]]|$)|\$\(dirname' flixtube/deploy`, was run too and finds nothing.
  `tests/test_readme_personal_instances.py` named none of the moved paths (unchanged).

## Phase 2: Move platform core scripts and autoscaler manifest

- Files: 9 `git mv` moves to `platform/` (`cluster-autoscaler.yaml`, `cluster-autoscaler-up.sh`,
  `aws-load-balancer-controller-up.sh`, `preflight-node-type.sh`, `reconcile-nodegroups.sh`, `delete-nodegroups.sh`,
  `verify-cluster.sh`, `eks-diagnostics.sh`, `wait-for-endpoint.sh`), `kubernetes/` removed; `deploy.yaml` (root calls
  and the `working-directory: terraform` calls, now `bash ../platform/<name>`), `gco-dev.yaml`, `README.md`,
  `docs/settings.md`, `terraform/iam.tf`; tests `test_cluster_autoscaler`, `test_aws_load_balancer_controller`,
  `test_eks_cleanup`, `test_eks_plan_apply`, `test_eks_preflight`, `test_wait_for_endpoint`, `test_deploy_workflow`,
  `test_gco_dev_platform`, `test_gco_dev_workflow` (PR #275).
- Verify: the plan's block — passed (364 tests). Whole suite: 868.
- Deviations: the same invalid last `grep` as phase 1; the corrected check on `platform/` finds nothing.
  `gco-dev-sweep.yaml`, `test_settings_doc.py`, `test_gco_dev_llm.py`, `test_gco_dev_sweep.py`,
  `test_readme_personal_instances.py` and `test_s3_storage_demo.py` named none of this phase's paths (unchanged).

## Phase 3: Move platform sweeps, remove `scripts/`, and add the piece-3 guard

- Files: 3 `git mv` moves (`platform/sweep-ebs-volumes.sh`, `platform/sweep-legacy-lbc-iam.sh`,
  `scripts/sweep-litellm-ui-lb.sh` → `platform/sweep-service-nlb.sh`), `scripts/` removed; `deploy.yaml`, `README.md`
  (`## Layout` shows the new tree), `platform/storage-class.yaml`, `terraform/iam.tf`; tests `test_pod_inspector_deploy`,
  `test_litellm_ui`, `test_litellm_storage`, `test_aws_load_balancer_controller`; new `tests/test_repo_layout_piece3.py`
  (PR #276).
- Verify: the plan's block — passed (312 tests). Whole suite: 870.
- Deviations: the same invalid last `grep`; the corrected check on `platform/` finds nothing. `docs/settings.md`,
  `gco-dev.yaml`, `gco-dev-sweep.yaml`, `test_gco_dev_sweep.py`, `test_deploy_workflow.py`, `test_settings_doc.py`,
  `test_readme_personal_instances.py` and `test_gco_dev_workflow.py` named none of the sweep paths (unchanged).
- Not testable here: a real Deploy, Destroy, gco dev run and sweep with the moved scripts (closing checklist).
