# Repository layout by component

Today `kubernetes/` (11 manifests) and `scripts/` (29 files) are flat folders shared by five unrelated parts of the
lab, told apart only by name prefixes. This epic moves every manifest and script next to the component it deploys,
so a component is one folder (removing it means deleting that folder) and a new module (`aws-assist-mcp`) has an
obvious place. It is a **pure move**: no behaviour changes, only paths. Built in 3 pieces, in order, merged into
`epic/repo-layout`. Each piece leaves the repository working with the whole test suite passing.

## Rules for every piece

- **Moves use `git mv`**, so history follows each file. A move's plan lists both its old and its new path as
  targets. File contents change only where a path inside them changes (plus the header comment that names it).
- **Scripts still run from the repository root** (`bash pod-inspector/deploy/up.sh`), and paths inside them stay
  relative to the root. No `cd`, no `$(dirname "$0")`.
- **Every reference moves with its file**: workflows (`deploy.yaml`, `gco-dev.yaml`, `gco-dev-sweep.yaml`), scripts,
  manifest header comments, tests (string paths and `ROOT / "dir" / "file"` joins), `terraform/iam.tf` comments,
  `README.md`, `docs/settings.md`, module READMEs, `pod-inspector/audit.py`'s comment. A workflow step's `name:` never
  changes (tests pin them); only its `run:` path does.
- **History stays as written**: the epic design documents under `docs/` (all but `docs/settings.md` and this file),
  everything under `sdlc/`, and the gco repository describe the code as it was. Don't edit them.
- **A move and every edit of a file that names the moved path are in the same phase**, whichever component that
  file belongs to (a test of one component can read another's manifest), and no phase freezes a file that names a
  path it moves. Plan the moves of a piece as one phase, then the README and docs edits; the guard runs in every
  phase's Verify.
- **`tests/test_repo_paths.py`** (piece 1) fails when a scanned file names a path under a component, `kubernetes/` or
  `scripts/` that doesn't exist. Every piece keeps it passing.
- **Tests**: pytest, offline. Change existing tests only to update paths; never weaken an assertion.
- **A test never writes a moved-away path as a literal**: the guard reads `tests/*.py`, so old paths are built from
  fragments (`"/".join(("scripts", "litellm-up.sh"))`). Piece N's own move checks go in a new
  `tests/test_repo_layout_piece<N>.py`; earlier pieces' `test_repo_layout_*.py` files stay unchanged.
- **Tests read the working tree only**: no test runs `git` or compares with a tag, branch or commit (an `sdlc/*`
  tag is gone from a later clone, and a later piece changes files on purpose, e.g. piece 3 edits `terraform/iam.tf`
  comments). That a file is a rename, and that history files and step names are unchanged, is shown by the Verify
  block's commands (`git diff --find-renames`), not by a test.
- **Verify blocks never fail on the feature's own records**: a check that history files are untouched excludes
  `docs/settings.md`, `docs/repo-layout.md` and the whole `sdlc/features/<this feature>/` folder (its `build-log.md`
  is added at hand-back, after the phases).
- **Never in scope**: behaviour changes, renaming workflow steps, Kubernetes object names or namespaces, Terraform
  resources, the app code under `video-streaming/`, `s3-storage/`, `db-fixture/`, `e2e/`.

## Facts the plan must not guess

Read from the code on 2026-12-08 (commit 9ec7938). Use these exactly.

- Scripts name manifests relative to the root, e.g. `scripts/pod-inspector-up.sh` runs `kubectl apply -f
  kubernetes/pod-inspector-public.yaml` and `sed ... kubernetes/pod-inspector.yaml`; `scripts/aws-assist-ui-up.sh`
  the same for `kubernetes/aws-assist-ui*.yaml` and its ConfigMap `files=(aws-assist-ui/app.py ... pod-inspector/aws.py)`;
  `scripts/litellm-up.sh` reads `kubernetes/litellm-ui.yaml`, `storage-class.yaml`, `litellm-db.yaml`, `litellm.yaml`;
  `scripts/gco-dev-up.sh` reads `kubernetes/gco-dev.yaml`; `scripts/gco-dev-down.sh` and `scripts/gco-dev-sweep.sh` run
  `bash scripts/gco-dev-db.sh drop ...`; `scripts/deploy.sh` and `delete.sh` read `kubernetes/deploy.yaml`;
  `scripts/cluster-autoscaler-up.sh` reads `kubernetes/cluster-autoscaler.yaml`.
- Workflows call scripts as `bash ./scripts/<name>` or `bash scripts/<name>` in `run:` lines.
- Tests that name these paths: `test_pod_inspector_deploy.py`, `test_aws_assist_ui_deploy.py`,
  `test_pod_inspector_aws.py` (`aws-cost-audit.ps1`), `test_litellm_db.py`, `test_litellm_gateway.py`,
  `test_litellm_ui.py`, `test_litellm_storage.py`, `test_gco_dev_platform.py`, `test_gco_dev_workflow.py`,
  `test_gco_dev_checkpoint_db.py`, `test_gco_dev_sweep.py`, `test_gco_dev_llm.py`, `test_readme_personal_instances.py`,
  `test_settings_doc.py` (`DEPLOY_YAML`, `GCO_UP`), `test_cluster_autoscaler.py`, `test_deploy_workflow.py`
  (`DEPLOYMENT_SCRIPTS`), `test_eks_cleanup.py`, `test_eks_plan_apply.py`, `test_eks_preflight.py`,
  `test_aws_load_balancer_controller.py`, `test_wait_for_endpoint.py`, `test_s3_storage_demo.py`. Some copy scripts and
  manifests into a temporary repository at the same relative paths (e.g.
  `test_up_configmap_survives_a_last_line_without_newline`).
- Files that name another component's paths (they move with that component's piece): `test_aws_assist_ui_deploy.py`
  reads `kubernetes/pod-inspector.yaml` and `kubernetes/pod-inspector-public.yaml` (image and annotation
  comparisons); `test_cluster_autoscaler.py` reads `kubernetes/gco-dev.yaml` and `kubernetes/deploy.yaml`;
  `test_litellm_db.py` and `kubernetes/litellm-db.yaml` name `scripts/gco-dev-db.sh`; `test_gco_dev_checkpoint_db.py`
  reads `kubernetes/litellm-db.yaml`; `kubernetes/storage-class.yaml` names `scripts/sweep-ebs-volumes.sh`;
  `test_litellm_ui.py` and `test_pod_inspector_deploy.py` name `scripts/sweep-litellm-ui-lb.sh` (and its workflow
  `run:` line); `pod-inspector/audit.py`, `test_pod_inspector_aws.py`, `README.md` and `pod-inspector/README.md` name
  `scripts/aws-cost-audit.ps1` (`aws-assist-ui/README.md` does not).
- `.gitleaksignore` comments name `scripts/litellm-up.sh` and `scripts/gco-dev-db.sh`: update the comment text only;
  its fingerprint lines name `tests/` files, which don't move, and stay as they are.
- `deploy.yaml` steps with `working-directory: terraform` call `bash ../scripts/preflight-node-type.sh`,
  `../scripts/reconcile-nodegroups.sh` and `../scripts/eks-diagnostics.sh` (twice); they become `../platform/<name>`.
  The guard does not read `../` paths, so piece 3's own test checks them. Other steps run from the root
  (`bash ./scripts/<name>` or `bash scripts/<name>`).
- `scripts/deploy.sh` and `delete.sh` read `kubernetes/deploy.yaml`; `scripts/cluster-autoscaler-up.sh` reads
  `kubernetes/cluster-autoscaler.yaml`; `terraform/iam.tf` comments name `scripts/aws-load-balancer-controller-up.sh`
  and `scripts/sweep-legacy-lbc-iam.sh`; `tests/test_pod_inspector_deploy.py` runs `bash scripts/sweep-litellm-ui-lb.sh`
  and pins its workflow `run:` line; `tests/test_repo_layout_piece2.py` pins only the name `sweep-ebs-volumes.sh`.
- `tests/test_repo_paths.py` exists (written for piece 1's first run, feature 033, which was stopped): its
  `find_missing_paths(repo_root)` and `missing_paths_message(missing)` are as Piece 1 says. Piece 1 adds it as is.
- `pod-inspector/deploy/up.sh` must keep shipping `pod-inspector/*.py` and `index.html` only: the glob stays
  `pod-inspector/*.py` (it does not reach into `deploy/`).

## Done

- **Piece 1** (PR #263): `tests/test_repo_paths.py` (`find_missing_paths(repo_root) -> list[tuple[str, str]]`,
  `missing_paths_message(missing) -> str`, `test_repo_paths_exist`); `pod-inspector/deploy/{pod-inspector,public}.yaml`,
  `pod-inspector/deploy/{up,down}.sh`, `aws-assist-ui/deploy/{aws-assist-ui,public}.yaml`,
  `aws-assist-ui/deploy/{up,down}.sh`, `tools/aws-cost-audit.ps1`; `deploy.yaml` runs `bash pod-inspector/deploy/up.sh`
  etc. Tests `tests/test_repo_layout_piece1.py` and `tests/test_repo_layout_moves.py` pin the moves. Test fixtures
  build paths from fragments (`"/".join(...)`) so the guard never reads a path that should not exist. Whole suite: 857.

- **Piece 2** (PR #271): `litellm/deploy/{litellm,litellm-db,litellm-ui}.yaml`, `litellm/deploy/{up,down}.sh`,
  `platform/storage-class.yaml`, `gco-dev/deploy/gco-dev.yaml`, `gco-dev/deploy/{up,down,namespace,db,smoke,sweep}.sh`;
  workflows run `bash ./litellm/deploy/up.sh`, `bash ./gco-dev/deploy/sweep.sh` etc. `tests/test_repo_layout_piece2.py`
  pins the moves and scans `tests/*.py` for its old paths. Whole suite: 868.

- **Piece 3** (PR #279): `flixtube/deploy/{flixtube.yaml,up.sh,down.sh,seed-db.sh,build-images.sh,push-images.sh}`;
  `platform/` holds `cluster-autoscaler.yaml`, `cluster-autoscaler-up.sh`, `aws-load-balancer-controller-up.sh`,
  `preflight-node-type.sh`, `reconcile-nodegroups.sh`, `delete-nodegroups.sh`, `verify-cluster.sh`, `eks-diagnostics.sh`,
  `wait-for-endpoint.sh`, `sweep-ebs-volumes.sh`, `sweep-legacy-lbc-iam.sh`, `sweep-service-nlb.sh`, `storage-class.yaml`;
  `kubernetes/` and `scripts/` are gone. `tests/test_repo_layout_piece3.py` checks they stay gone, that no workflow
  names `../scripts/`, and that no moved script uses `cd` or `$(dirname`. Whole suite: 871.

## Piece 1: The path guard, and the two modules

**`tests/test_repo_paths.py`**: scans `.github/workflows/*.y*ml`, `README.md`, `docs/settings.md`, every `README.md`
one level down, `tests/*.py`, `terraform/*.tf`, and every `*.sh`, `*.yaml`, `*.py`, `*.ps1` under `kubernetes/`,
`scripts/`, `pod-inspector/`, `aws-assist-ui/`, `litellm/`, `gco-dev/`, `flixtube/`, `platform/`, `tools/`. It finds
paths `(kubernetes|scripts|pod-inspector|aws-assist-ui|litellm|gco-dev|flixtube|platform|tools)/…` ending in `.sh`,
`.yaml`, `.yml`, `.ps1`, `.py` or `.html`, plus `"dir" / "file"` joins in tests, and asserts each exists. It reports
every missing path with the file that names it, in one failure.

**Moves:**

| From | To |
| :-- | :-- |
| `kubernetes/pod-inspector.yaml` | `pod-inspector/deploy/pod-inspector.yaml` |
| `kubernetes/pod-inspector-public.yaml` | `pod-inspector/deploy/public.yaml` |
| `scripts/pod-inspector-up.sh`, `-down.sh` | `pod-inspector/deploy/up.sh`, `down.sh` |
| `kubernetes/aws-assist-ui.yaml` | `aws-assist-ui/deploy/aws-assist-ui.yaml` |
| `kubernetes/aws-assist-ui-public.yaml` | `aws-assist-ui/deploy/public.yaml` |
| `scripts/aws-assist-ui-up.sh`, `-down.sh` | `aws-assist-ui/deploy/up.sh`, `down.sh` |
| `scripts/aws-cost-audit.ps1` | `tools/aws-cost-audit.ps1` |

Update their references (`deploy.yaml` steps, the scripts, manifest headers, `README.md`, `docs/settings.md`, both
module READMEs, `audit.py`, the three test files). Tests: the guard passes; the moved scripts' tests pass unchanged
except for paths.

## Piece 2: LiteLLM and gco dev

**Moves:**

| From | To |
| :-- | :-- |
| `kubernetes/litellm.yaml`, `litellm-db.yaml`, `litellm-ui.yaml` | `litellm/deploy/` (same names) |
| `scripts/litellm-up.sh`, `litellm-down.sh` | `litellm/deploy/up.sh`, `down.sh` |
| `kubernetes/storage-class.yaml` | `platform/storage-class.yaml` (cluster-wide; LiteLLM applies it) |
| `kubernetes/gco-dev.yaml` | `gco-dev/deploy/gco-dev.yaml` |
| `scripts/gco-dev-up.sh`, `-down.sh`, `-namespace.sh`, `-db.sh`, `-smoke.sh`, `-sweep.sh` | `gco-dev/deploy/up.sh`, `down.sh`, `namespace.sh`, `db.sh`, `smoke.sh`, `sweep.sh` |

Update their references (`deploy.yaml`, `gco-dev.yaml`, `gco-dev-sweep.yaml`, the scripts, manifest headers, README,
`docs/settings.md`, the LiteLLM and gco dev tests, `test_settings_doc.py` `GCO_UP`). Tests: the guard passes; the
moved scripts' tests pass unchanged except for paths.

## Piece 3: The original app, the platform, and the old folders gone

**Moves:**

| From | To |
| :-- | :-- |
| `kubernetes/deploy.yaml` | `flixtube/deploy/flixtube.yaml` |
| `scripts/deploy.sh`, `delete.sh` | `flixtube/deploy/up.sh`, `down.sh` |
| `scripts/seed-db.sh`, `build-images.sh`, `push-images.sh` | `flixtube/deploy/` (same names) |
| `kubernetes/cluster-autoscaler.yaml`, `scripts/cluster-autoscaler-up.sh`, `aws-load-balancer-controller-up.sh`, `preflight-node-type.sh`, `reconcile-nodegroups.sh`, `delete-nodegroups.sh`, `verify-cluster.sh`, `eks-diagnostics.sh`, `wait-for-endpoint.sh`, `sweep-ebs-volumes.sh`, `sweep-legacy-lbc-iam.sh` | `platform/` (same names) |
| `scripts/sweep-litellm-ui-lb.sh` | `platform/sweep-service-nlb.sh` (it sweeps any Service's NLB by `SERVICE_NAME`) |

`kubernetes/` and `scripts/` are then empty and removed. Update their references (all three workflows, the
scripts, `README.md` — its manual-deploy section too — `docs/settings.md`, `terraform/iam.tf` comments, the tests,
`test_settings_doc.py` `DEPLOY_YAML`, `test_deploy_workflow.py` `DEPLOYMENT_SCRIPTS`). README `## Layout` describes
the new tree. Tests: the guard passes; `tests/test_repo_layout_piece3.py` asserts `kubernetes/` and `scripts/` no longer
exist and that no workflow names `../scripts/`.
