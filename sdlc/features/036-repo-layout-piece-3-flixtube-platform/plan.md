<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/repo-layout.md#rules-for-every-piece,docs/repo-layout.md#facts-the-plan-must-not-guess,docs/repo-layout.md#done,docs/repo-layout.md#piece-3@48d2471 -->
## Approach
Move the FlixTube deployment files under `flixtube/deploy/` and the shared cluster files under `platform/` with `git mv`, updating every in-repo path reference in the same phase as its move; then remove the empty old folders and add a focused guard test. Keep shell contracts, object names, workflow step names and test assertions unchanged except for path strings and header comments.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The original app deployment lives under `flixtube/deploy/`: the FlixTube manifest, its `up`/`down` scripts, and the build, push and seed scripts. | 1, 2, 9, 12, 13, 14 | 1 |
| Shared cluster tooling lives under `platform/`, including the autoscaler, load-balancer-controller, nodegroup, preflight, diagnostics, endpoint, volume-sweep and legacy-IAM scripts, and the service-NLB sweep under its new name. | 3, 4, 10, 11, 12, 13, 15, 16, 19 | 2, 3 |
| `kubernetes/` and `scripts/` no longer exist, and no workflow names `../scripts/`. | 5, 6, 7, 8, 13 | 2, 3 |
| All references to moved paths are updated across workflows, scripts, manifest header comments, tests, README including its layout and manual-deploy sections, `docs/settings.md`, and `terraform/iam.tf` comments; `tests/test_repo_paths.py` passes. | 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21 | 1, 2, 3 |
| `tests/test_repo_layout_piece3.py` checks that `kubernetes/` and `scripts/` are gone and that no workflow names `../scripts/`. | 22, 23, 24 | 3 |
| The existing tests still pass. | 20 | 1, 2, 3 |

## Phase 1: Move FlixTube deploy assets and update references
<!-- phase: 1 -->
<!-- targets: kubernetes/deploy.yaml, flixtube/deploy/flixtube.yaml, scripts/deploy.sh, flixtube/deploy/up.sh, scripts/delete.sh, flixtube/deploy/down.sh, scripts/seed-db.sh, flixtube/deploy/seed-db.sh, scripts/build-images.sh, flixtube/deploy/build-images.sh, scripts/push-images.sh, flixtube/deploy/push-images.sh, .github/workflows/deploy.yaml, README.md, docs/settings.md, tests/test_settings_doc.py, tests/test_deploy_workflow.py, tests/test_cluster_autoscaler.py, tests/test_s3_storage_demo.py, tests/test_readme_personal_instances.py -->
<!-- frozen: tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_piece2.py, tests/test_repo_layout_moves.py -->

**Goal:** A reviewer can see all six FlixTube deploy assets under `flixtube/deploy/`, no old FlixTube deploy path anywhere, and the guard plus FlixTube-related tests pass.

**Changes:**
- Use `git mv` for each move: `kubernetes/deploy.yaml` → `flixtube/deploy/flixtube.yaml`; `scripts/deploy.sh` → `flixtube/deploy/up.sh`; `scripts/delete.sh` → `flixtube/deploy/down.sh`; `scripts/seed-db.sh` → `flixtube/deploy/seed-db.sh`; `scripts/build-images.sh` → `flixtube/deploy/build-images.sh`; `scripts/push-images.sh` → `flixtube/deploy/push-images.sh`.
- `flixtube/deploy/up.sh` and `flixtube/deploy/down.sh`: replace every `kubernetes/deploy.yaml` with `flixtube/deploy/flixtube.yaml`. Keep no `cd` and no `$(dirname "$0")`; paths remain repository-root-relative.
- `flixtube/deploy/flixtube.yaml`: update any header comment that names `kubernetes/deploy.yaml` or an old FlixTube deploy script path to the new `flixtube/deploy/` path.
- `flixtube/deploy/build-images.sh`, `push-images.sh`, `seed-db.sh`: update only header comments or path references that name a moved FlixTube path; keep environment-variable and positional-argument contracts exactly as before.
- `.github/workflows/deploy.yaml`: update root-relative `run:` occurrences, preserving each step `name:` and existing `bash ./` or `bash ` style: `scripts/build-images.sh` → `flixtube/deploy/build-images.sh`; `scripts/push-images.sh` → `flixtube/deploy/push-images.sh`; `scripts/deploy.sh` → `flixtube/deploy/up.sh`; `scripts/seed-db.sh` → `flixtube/deploy/seed-db.sh`; `scripts/delete.sh` → `flixtube/deploy/down.sh`.
- `README.md`: update the `## Layout` FlixTube entries and manual-deploy commands so the six moved files appear only under `flixtube/deploy/`; remove those entries from the `scripts/` block and remove the old `kubernetes/deploy.yaml` entry. Leave still-existing platform paths under `scripts/` for Phase 2.
- `docs/settings.md`: replace references to the six moved FlixTube paths with `flixtube/deploy/...` paths.
- `tests/test_settings_doc.py`: set `DEPLOY_YAML = "flixtube/deploy/flixtube.yaml"`; keep `GCO_UP = "gco-dev/deploy/up.sh"` (or confirm it already is that value). Do not rename constants or weaken assertions.
- `tests/test_deploy_workflow.py`: in `DEPLOYMENT_SCRIPTS`, replace the FlixTube entries `scripts/build-images.sh`, `scripts/push-images.sh`, `scripts/deploy.sh`, `scripts/seed-db.sh`, `scripts/delete.sh` with `flixtube/deploy/build-images.sh`, `flixtube/deploy/push-images.sh`, `flixtube/deploy/up.sh`, `flixtube/deploy/seed-db.sh`, `flixtube/deploy/down.sh`. Keep existing test function names.
- `tests/test_cluster_autoscaler.py`: any read of `kubernetes/deploy.yaml` becomes `flixtube/deploy/flixtube.yaml`; keep assertions about container requests unchanged.
- `tests/test_s3_storage_demo.py` and `tests/test_readme_personal_instances.py`: update any FlixTube path strings or README path assertions to the new `flixtube/deploy/` names. Do not change unrelated assertions.

**Definition of done:**
- [ ] `tests/test_settings_doc.py`, test `test_settings_doc_rows_and_allowed_users` and related module constants: `DEPLOY_YAML` names `flixtube/deploy/flixtube.yaml`; `GCO_UP` names an existing current path; assertions unchanged. Proves spec behaviours 17 and 15.
- [ ] `tests/test_deploy_workflow.py`, tests `test_deploy_job_runs_video_streaming_tests`, `test_deploy_job_runs_s3_storage_tests`, `test_test_steps_run_before_existing_deployment_steps`, `test_test_steps_are_fail_fast`, `test_deployment_steps_are_not_always_run`, `test_deploy_job_runs_playwright_e2e_checks_after_seed`: `DEPLOYMENT_SCRIPTS` contains only current FlixTube paths and the existing workflow text; assertions unchanged. Proves spec behaviour 18.
- [ ] `tests/test_cluster_autoscaler.py`, test `test_deploy_manifest_container_requests` and any manifest read helper: reads `flixtube/deploy/flixtube.yaml`, not the old path. Proves spec behaviours 9 and 12.
- [ ] `tests/test_s3_storage_demo.py` and `tests/test_readme_personal_instances.py`: any tests that read README or FlixTube path strings pass with `flixtube/deploy/...`; no network, no server, no cleanup needed beyond existing `tmp_path`.
- [ ] Observable file checks: `flixtube/deploy/flixtube.yaml`, `up.sh`, `down.sh`, `build-images.sh`, `push-images.sh`, `seed-db.sh` exist; `kubernetes/deploy.yaml`, `scripts/deploy.sh`, `scripts/delete.sh`, `scripts/seed-db.sh`, `scripts/build-images.sh`, `scripts/push-images.sh` do not exist.
- [ ] Shell checks: every `flixtube/deploy/*.sh` passes `bash -n`; `flixtube/deploy` contains no `cd` and no `$(dirname` path handling.

**Verify:**
```bash
python -m pytest tests/test_settings_doc.py tests/test_deploy_workflow.py tests/test_cluster_autoscaler.py tests/test_repo_paths.py tests/test_s3_storage_demo.py tests/test_readme_personal_instances.py -v
test -f flixtube/deploy/flixtube.yaml
test -f flixtube/deploy/up.sh
test -f flixtube/deploy/down.sh
test -f flixtube/deploy/build-images.sh
test -f flixtube/deploy/push-images.sh
test -f flixtube/deploy/seed-db.sh
test ! -e kubernetes/deploy.yaml
test ! -e scripts/deploy.sh
test ! -e scripts/delete.sh
test ! -e scripts/seed-db.sh
test ! -e scripts/build-images.sh
test ! -e scripts/push-images.sh
for f in flixtube/deploy/*.sh; do bash -n "$f"; done
test -z "$(grep -R -n -E '(^|[[:space:]])cd([[:space:]]|$)|\\$\\(dirname' flixtube/deploy || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Move platform core scripts and autoscaler manifest
<!-- phase: 2 -->
<!-- targets: kubernetes/cluster-autoscaler.yaml, platform/cluster-autoscaler.yaml, scripts/cluster-autoscaler-up.sh, platform/cluster-autoscaler-up.sh, scripts/aws-load-balancer-controller-up.sh, platform/aws-load-balancer-controller-up.sh, scripts/preflight-node-type.sh, platform/preflight-node-type.sh, scripts/reconcile-nodegroups.sh, platform/reconcile-nodegroups.sh, scripts/delete-nodegroups.sh, platform/delete-nodegroups.sh, scripts/verify-cluster.sh, platform/verify-cluster.sh, scripts/eks-diagnostics.sh, platform/eks-diagnostics.sh, scripts/wait-for-endpoint.sh, platform/wait-for-endpoint.sh, kubernetes/, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, README.md, docs/settings.md, terraform/iam.tf, tests/test_cluster_autoscaler.py, tests/test_aws_load_balancer_controller.py, tests/test_eks_cleanup.py, tests/test_eks_plan_apply.py, tests/test_eks_preflight.py, tests/test_wait_for_endpoint.py, tests/test_deploy_workflow.py, tests/test_settings_doc.py, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, tests/test_gco_dev_llm.py, tests/test_gco_dev_sweep.py, tests/test_readme_personal_instances.py, tests/test_s3_storage_demo.py -->
<!-- frozen: tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_piece2.py, tests/test_repo_layout_moves.py, tests/test_pod_inspector_deploy.py, tests/test_litellm_ui.py, tests/test_litellm_storage.py -->

**Goal:** A reviewer can see the autoscaler manifest and eight shared cluster scripts under `platform/`, `kubernetes/` gone, and no workflow still calls the moved core scripts or `../scripts/` for them.

**Changes:**
- Use `git mv` for each move: `kubernetes/cluster-autoscaler.yaml` → `platform/cluster-autoscaler.yaml`; `scripts/cluster-autoscaler-up.sh` → `platform/cluster-autoscaler-up.sh`; `scripts/aws-load-balancer-controller-up.sh` → `platform/aws-load-balancer-controller-up.sh`; `scripts/preflight-node-type.sh` → `platform/preflight-node-type.sh`; `scripts/reconcile-nodegroups.sh` → `platform/reconcile-nodegroups.sh`; `scripts/delete-nodegroups.sh` → `platform/delete-nodegroups.sh`; `scripts/verify-cluster.sh` → `platform/verify-cluster.sh`; `scripts/eks-diagnostics.sh` → `platform/eks-diagnostics.sh`; `scripts/wait-for-endpoint.sh` → `platform/wait-for-endpoint.sh`.
- Remove the now-empty `kubernetes/` directory after the move.
- `platform/cluster-autoscaler-up.sh`: replace `kubernetes/cluster-autoscaler.yaml` with `platform/cluster-autoscaler.yaml`; keep the required `EKS_CLUSTER_NAME` contract and exit-status behaviour. Update any header comment that names the old manifest path.
- Moved platform scripts: update only path references/header comments that name moved platform paths. Keep positional arguments, environment contracts, and root-relative paths unchanged; do not add `cd` or `$(dirname "$0")`.
- `.github/workflows/deploy.yaml`: update `run:` strings only, preserving every step `name:`:
  - root calls: `bash ./scripts/cluster-autoscaler-up.sh` → `bash ./platform/cluster-autoscaler-up.sh`; `bash ./scripts/aws-load-balancer-controller-up.sh` → `bash ./platform/aws-load-balancer-controller-up.sh`; `bash ./scripts/verify-cluster.sh` → `bash ./platform/verify-cluster.sh`; `bash ./scripts/wait-for-endpoint.sh` → `bash ./platform/wait-for-endpoint.sh`; `bash scripts/delete-nodegroups.sh` → `bash platform/delete-nodegroups.sh`.
  - `working-directory: terraform` steps must invoke `bash ../platform/preflight-node-type.sh`, `bash ../platform/reconcile-nodegroups.sh`, and `bash ../platform/eks-diagnostics.sh` at the existing call sites (including both diagnostics calls).
- `.github/workflows/gco-dev.yaml` and `.github/workflows/gco-dev-sweep.yaml`: update any `run:` references to the moved core platform scripts, preserving step names.
- `terraform/iam.tf`: update comments that name `scripts/aws-load-balancer-controller-up.sh` to `platform/aws-load-balancer-controller-up.sh`. Leave `scripts/sweep-legacy-lbc-iam.sh` for Phase 3.
- `README.md`: update the `## Layout` and manual-deploy references for the moved core platform scripts/manifest to `platform/...`; keep still-existing sweep scripts under `scripts/` until Phase 3.
- `docs/settings.md`: update references to the moved core platform scripts/manifest to `platform/...`.
- `tests/test_cluster_autoscaler.py`: replace `kubernetes/cluster-autoscaler.yaml` reads with `platform/cluster-autoscaler.yaml`; update script invocation paths to `platform/cluster-autoscaler-up.sh`; keep all assertions.
- `tests/test_aws_load_balancer_controller.py`: update `_run_up` and up-script tests to `platform/aws-load-balancer-controller-up.sh`; leave `_run_sweep` and sweep tests for Phase 3. Keep assertions.
- `tests/test_eks_cleanup.py`: update every `run_script(...)` script argument for `platform/preflight-node-type.sh`, `reconcile-nodegroups.sh`, `delete-nodegroups.sh`, and `eks-diagnostics.sh`; update workflow step path assertions to `../platform/...`. Keep all existing `tmp_path` fake-`aws` fixtures and teardown.
- `tests/test_eks_plan_apply.py`, `tests/test_eks_preflight.py`, `tests/test_wait_for_endpoint.py`: update the expected script/workflow paths to `platform/...`; keep assertions.
- `tests/test_deploy_workflow.py`: update any `DEPLOYMENT_SCRIPTS` entries for the core platform scripts to `platform/...`.
- `tests/test_settings_doc.py`, `tests/test_gco_dev_platform.py`, `tests/test_gco_dev_workflow.py`, `tests/test_gco_dev_llm.py`, `tests/test_gco_dev_sweep.py`, `tests/test_readme_personal_instances.py`, `tests/test_s3_storage_demo.py`: update any remaining core platform path references to `platform/...`; do not change unrelated behaviour.

**Definition of done:**
- [ ] `tests/test_cluster_autoscaler.py`, tests `test_cluster_autoscaler_manifest_upstream_objects_and_image`, `test_cluster_autoscaler_script_applies_substituted_manifest_and_waits`, `test_cluster_autoscaler_script_fails_when_apply_fails`, `test_cluster_autoscaler_script_fails_when_rollout_fails`, `test_cluster_autoscaler_script_passes_bash_syntax_check`: read `platform/cluster-autoscaler.yaml` and invoke `platform/cluster-autoscaler-up.sh`; existing `tmp_path` fake `kubectl`/`envsubst` cleanup unchanged. Proves spec behaviours 10 and 12.
- [ ] `tests/test_aws_load_balancer_controller.py`, tests `test_up_script_passes_bash_syntax_check`, `test_up_script_requires_region_and_cluster_name`, `test_up_script_fails_when_vpc_unknown`, `test_up_script_installs_pinned_chart_with_correct_values`: invoke `platform/aws-load-balancer-controller-up.sh`; sweep tests stay on the old path until Phase 3. Proves spec behaviours 3 and 4.
- [ ] `tests/test_eks_cleanup.py`, all tests using `run_script(...)` (for example `test_reconcile_requires_aws_region`, `test_delete_nodegroups_deletes_every_nodegroup_and_waits`, `test_diagnostics_reports_cluster_nodegroup_and_issues`, `test_all_new_scripts_pass_bash_syntax_check`): pass with `platform/` paths and `../platform/` workflow assertions. Existing fake-`aws` `bin_dir` teardown remains.
- [ ] `tests/test_eks_plan_apply.py`, `test_plan_job_commands_and_artifact`; `tests/test_eks_preflight.py`, all tests; `tests/test_wait_for_endpoint.py`, all tests: pass with `platform/` path strings.
- [ ] `tests/test_deploy_workflow.py`, `DEPLOYMENT_SCRIPTS` and workflow-text tests: pass with core platform paths.
- [ ] `tests/test_repo_paths.py`, `test_repo_paths_exist`: returns no missing paths on the working tree.
- [ ] Observable file checks: the nine new `platform/` files exist; the nine old `scripts/`/`kubernetes/` paths do not exist; `kubernetes/` does not exist; no `.github/workflows/*.yaml` contains `../scripts/`.

**Verify:**
```bash
python -m pytest tests/test_cluster_autoscaler.py tests/test_aws_load_balancer_controller.py tests/test_eks_cleanup.py tests/test_eks_plan_apply.py tests/test_eks_preflight.py tests/test_wait_for_endpoint.py tests/test_deploy_workflow.py tests/test_settings_doc.py tests/test_gco_dev_platform.py tests/test_gco_dev_workflow.py tests/test_gco_dev_llm.py tests/test_gco_dev_sweep.py tests/test_readme_personal_instances.py tests/test_s3_storage_demo.py tests/test_repo_paths.py -v
test -f platform/cluster-autoscaler.yaml
test -f platform/cluster-autoscaler-up.sh
test -f platform/aws-load-balancer-controller-up.sh
test -f platform/preflight-node-type.sh
test -f platform/reconcile-nodegroups.sh
test -f platform/delete-nodegroups.sh
test -f platform/verify-cluster.sh
test -f platform/eks-diagnostics.sh
test -f platform/wait-for-endpoint.sh
test ! -e kubernetes/cluster-autoscaler.yaml
test ! -e scripts/cluster-autoscaler-up.sh
test ! -e scripts/aws-load-balancer-controller-up.sh
test ! -e scripts/preflight-node-type.sh
test ! -e scripts/reconcile-nodegroups.sh
test ! -e scripts/delete-nodegroups.sh
test ! -e scripts/verify-cluster.sh
test ! -e scripts/eks-diagnostics.sh
test ! -e scripts/wait-for-endpoint.sh
test ! -e kubernetes
test -z "$(grep -R -n --fixed-strings '../scripts/' .github/workflows || true)"
for f in platform/*.sh; do bash -n "$f"; done
test -z "$(grep -R -n -E '(^|[[:space:]])cd([[:space:]]|$)|\\$\\(dirname' platform || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Move platform sweeps, remove `scripts/`, and add the piece-3 guard
<!-- phase: 3 -->
<!-- targets: scripts/sweep-ebs-volumes.sh, platform/sweep-ebs-volumes.sh, scripts/sweep-legacy-lbc-iam.sh, platform/sweep-legacy-lbc-iam.sh, scripts/sweep-litellm-ui-lb.sh, platform/sweep-service-nlb.sh, scripts/, platform/storage-class.yaml, .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, .github/workflows/gco-dev-sweep.yaml, README.md, docs/settings.md, terraform/iam.tf, tests/test_repo_layout_piece3.py, tests/test_pod_inspector_deploy.py, tests/test_litellm_ui.py, tests/test_litellm_storage.py, tests/test_gco_dev_sweep.py, tests/test_aws_load_balancer_controller.py, tests/test_deploy_workflow.py, tests/test_settings_doc.py, tests/test_readme_personal_instances.py, tests/test_gco_dev_workflow.py -->
<!-- frozen: tests/test_repo_paths.py, tests/test_repo_layout_piece1.py, tests/test_repo_layout_piece2.py, tests/test_repo_layout_moves.py -->

**Goal:** A reviewer can see the three sweep scripts under `platform/` (with the service-NLB script renamed), `scripts/` gone, and the new piece-3 test proving both old directories are absent and no workflow names `../scripts/`.

**Changes:**
- Use `git mv` for each move: `scripts/sweep-ebs-volumes.sh` → `platform/sweep-ebs-volumes.sh`; `scripts/sweep-legacy-lbc-iam.sh` → `platform/sweep-legacy-lbc-iam.sh`; `scripts/sweep-litellm-ui-lb.sh` → `platform/sweep-service-nlb.sh`.
- Remove the now-empty `scripts/` directory after the moves.
- `platform/sweep-service-nlb.sh`: keep the optional `SERVICE_NAME` default `llm/litellm-ui`, the required `AWS_REGION` contract, and no `cd`/`$(dirname "$0")`. Update any header comment naming `scripts/sweep-litellm-ui-lb.sh` to `platform/sweep-service-nlb.sh`.
- `platform/sweep-ebs-volumes.sh` and `platform/sweep-legacy-lbc-iam.sh`: update only header comments/path references that name their old `scripts/` location.
- `platform/storage-class.yaml`: update the header comment from `scripts/sweep-ebs-volumes.sh` to `platform/sweep-ebs-volumes.sh`.
- `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, `.github/workflows/gco-dev-sweep.yaml`: update any `run:` references to the three sweep scripts, preserving every step `name:`:
  - `scripts/sweep-ebs-volumes.sh` → `platform/sweep-ebs-volumes.sh`
  - `scripts/sweep-legacy-lbc-iam.sh` → `platform/sweep-legacy-lbc-iam.sh`
  - `scripts/sweep-litellm-ui-lb.sh` → `platform/sweep-service-nlb.sh`
- `terraform/iam.tf`: update the remaining comment `scripts/sweep-legacy-lbc-iam.sh` to `platform/sweep-legacy-lbc-iam.sh`; confirm the load-balancer-controller comment already names `platform/aws-load-balancer-controller-up.sh`.
- `README.md`: finish the `## Layout` section so it shows `flixtube/deploy/` and `platform/` and does not show `kubernetes/` or `scripts/`. Update manual-deploy references for the sweep scripts to their new `platform/` paths.
- `docs/settings.md`: update remaining sweep references to `platform/sweep-ebs-volumes.sh`, `platform/sweep-legacy-lbc-iam.sh`, and `platform/sweep-service-nlb.sh`; ensure no removed path remains.
- Add `tests/test_repo_layout_piece3.py` with these exact functions and no `git` calls:
  - `ROOT = Path(__file__).resolve().parents[1]`
  - `OLD_DIRS = ("".join(("kuber", "netes")), "".join(("scr", "ipts")))`
  - `OLD_RELATIVE_SCRIPTS = "/".join(("..", "scr" + "ipts", ""))`
  - `test_old_layout_directories_are_gone()`: assert `[name for name in OLD_DIRS if (ROOT / name).exists()] == []`.
  - `test_no_workflow_names_the_relative_old_scripts_directory()`: iterate `(ROOT / ".github" / "workflows").glob("*.y*ml")`, read UTF-8 text, collect filenames whose text contains `OLD_RELATIVE_SCRIPTS`, assert the list is empty.
  - No fixtures, teardown, processes, servers, or network are needed; the test reads the working tree only.
- `tests/test_pod_inspector_deploy.py`: update its sweep command and pinned workflow `run:` line from `scripts/sweep-litellm-ui-lb.sh` to `platform/sweep-service-nlb.sh`; keep test names and assertions except for that path.
- `tests/test_litellm_ui.py`: update any sweep script path to `platform/sweep-service-nlb.sh`.
- `tests/test_litellm_storage.py`: update any `scripts/sweep-ebs-volumes.sh` or storage-class header assertion to `platform/sweep-ebs-volumes.sh`.
- `tests/test_gco_dev_sweep.py`: update any `scripts/sweep-ebs-volumes.sh` reference to `platform/sweep-ebs-volumes.sh`.
- `tests/test_aws_load_balancer_controller.py`: update `_run_sweep` and the sweep tests (`test_sweep_script_passes_bash_syntax_check`, `test_sweep_script_is_noop_when_legacy_role_absent`, `test_sweep_script_detaches_then_deletes_legacy_role_without_deleting_policy`) to invoke `platform/sweep-legacy-lbc-iam.sh`; update workflow sweep path assertions.
- `tests/test_deploy_workflow.py`, `tests/test_settings_doc.py`, `tests/test_readme_personal_instances.py`, `tests/test_gco_dev_workflow.py`: update any remaining sweep/README/docs path strings to the new `platform/` names; keep assertions and test names.

**Definition of done:**
- [ ] `tests/test_repo_layout_piece3.py`, `test_old_layout_directories_are_gone`: asserts neither fragment-built old directory exists; covers spec behaviours 22 and 24.
- [ ] `tests/test_repo_layout_piece3.py`, `test_no_workflow_names_the_relative_old_scripts_directory`: reads every `.github/workflows/*.y*ml` and asserts no file contains `OLD_RELATIVE_SCRIPTS`; covers spec behaviours 23 and 24.
- [ ] `tests/test_pod_inspector_deploy.py`, the test that pins the sweep workflow line and the test that runs the sweep command: use `platform/sweep-service-nlb.sh` and not `scripts/sweep-litellm-ui-lb.sh`; covers spec behaviour 19.
- [ ] `tests/test_litellm_ui.py`, `tests/test_litellm_storage.py`, `tests/test_gco_dev_sweep.py`: pass with `platform/sweep-service-nlb.sh` or `platform/sweep-ebs-volumes.sh` path strings; covers spec behaviours 11 and 15.
- [ ] `tests/test_aws_load_balancer_controller.py`, sweep tests: invoke `platform/sweep-legacy-lbc-iam.sh`; existing `tmp_path` fake-`aws` fixtures clean up as before. Covers spec behaviours 3, 4 and 16.
- [ ] `tests/test_deploy_workflow.py`, `tests/test_settings_doc.py`, `tests/test_readme_personal_instances.py`, `tests/test_gco_dev_workflow.py`: pass with final README/docs/workflow sweep paths.
- [ ] `tests/test_repo_paths.py`, `test_repo_paths_exist`: returns no missing paths on the final working tree.
- [ ] Observable file checks: three new `platform/` sweep files exist; three old `scripts/sweep-*` files do not exist; `kubernetes/` and `scripts/` do not exist; no `.github/workflows/*.yaml` contains `../scripts/`.

**Verify:**
```bash
python -m pytest tests/test_repo_layout_piece3.py tests/test_repo_paths.py tests/test_pod_inspector_deploy.py tests/test_litellm_ui.py tests/test_litellm_storage.py tests/test_gco_dev_sweep.py tests/test_aws_load_balancer_controller.py tests/test_deploy_workflow.py tests/test_settings_doc.py tests/test_readme_personal_instances.py tests/test_gco_dev_workflow.py -v
test -f platform/sweep-ebs-volumes.sh
test -f platform/sweep-legacy-lbc-iam.sh
test -f platform/sweep-service-nlb.sh
test ! -e scripts/sweep-ebs-volumes.sh
test ! -e scripts/sweep-legacy-lbc-iam.sh
test ! -e scripts/sweep-litellm-ui-lb.sh
test ! -e kubernetes
test ! -e scripts
test -z "$(grep -R -n --fixed-strings '../scripts/' .github/workflows || true)"
for f in platform/*.sh; do bash -n "$f"; done
test -z "$(grep -R -n -E '(^|[[:space:]])cd([[:space:]]|$)|\\$\\(dirname' platform || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The path guard in `tests/test_repo_paths.py` fails if any scanned file keeps a removed `kubernetes/` or `scripts/` path. Phases 1–3 run it in every Verify block, and Phase 3 additionally runs the new directory/relative-path guard.
- A workflow `run:` string or a test-pinned workflow line could be missed. `tests/test_deploy_workflow.py`, `tests/test_eks_cleanup.py`, `tests/test_eks_plan_apply.py`, `tests/test_aws_load_balancer_controller.py`, and `tests/test_pod_inspector_deploy.py` catch those pinned paths.
- Moving shell scripts could change working-directory assumptions. The Verify blocks run `bash -n` on moved scripts and check for `cd`/`$(dirname`; all paths stay repository-root-relative.
- Removing `kubernetes/` or `scripts/` before all references move would break the guard. Phase 2 removes only `kubernetes/` after its two files move; Phase 3 removes `scripts/` only after all three sweep files move.
- The new test could itself contain a forbidden literal. Its old directory and relative-path strings are built from fragments as required; `tests/test_repo_paths.py` and the final whole-suite run still execute it.

## Open questions
None

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/036-repo-layout-piece-3-flixtube-platform/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/036-repo-layout-piece-3-flixtube-platform`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

