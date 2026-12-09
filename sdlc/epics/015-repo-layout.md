# Repository layout by component: status

Design: [`docs/repo-layout.md`](../../docs/repo-layout.md) · Base branch: `epic/repo-layout` (one pull request into `main` at the end) · State: complete (pending the epic pull request into `main`)

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: The path guard, and the two modules | microservices-lab | 034-repo-layout-piece-1-guard-and | #255, #259, #262 | #263 | merged |
| 2: LiteLLM and gco dev | microservices-lab | 035-repo-layout-piece-2-litellm-and | #266, #268 | #271 | merged |
| 3: The original app, the platform, and the old folders gone | microservices-lab | 036-repo-layout-piece-3-flixtube-platform | #273, #278 | #279 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: grouping the Kubernetes manifests and scripts by component (the layout proposed in
  conversation: each component's deploy files next to it, a `platform/` folder for cluster-wide pieces, `tools/`
  for the cost-audit script), as an epic. As before, the user merges only the final epic pull request.
- Made here: a pure move with `git mv` (no behaviour change); scripts keep running from the repository root;
  inside a component folder the prefix goes (`pod-inspector/deploy/up.sh`, `public.yaml`); the original app is
  `flixtube/deploy/` with `kubernetes/deploy.yaml` → `flixtube.yaml` and `deploy.sh`/`delete.sh` → `up.sh`/`down.sh`;
  shared scripts (`verify-cluster.sh`, `wait-for-endpoint.sh`) and the cluster-wide `storage-class.yaml` go to
  `platform/`; `sweep-litellm-ui-lb.sh` becomes `platform/sweep-service-nlb.sh` (it sweeps any Service's NLB);
  workflow step names never change; historical design docs, `sdlc/` and the gco repo stay as written; a new test
  guards every path reference.

## Next

Close the epic: merge `main` into `epic/repo-layout`, drop the `base:` line from `sdlc.yml`, open the epic's pull request into `main` (the user merges it).

## Deviations and follow-ups

- Piece 1, first run (feature 033, issue #252): stopped after its phase 1 (the path guard, PR #253 into the feature
  branch). Its plan moved the pod inspector in one phase while freezing `tests/test_aws_assist_ui_deploy.py`, which reads
  the pod inspector's manifests, so that phase could not pass its own guard. The design now says a move and every file
  naming it change in the same phase, and lists the cross-references; piece 1 runs again as a new feature.
- Piece 1, second run (feature 034, issue #255): built (PRs #256, #257); every test passes and the 9 renames check
  out, but the run's Verify failed: the plan's history check forbade any change under `sdlc/` except two docs, so the
  required `build-log.md` failed it. The design now says Verify blocks exclude the feature's own folder; the plan is
  rewritten (`start: plan`) on the same feature, keeping the built code.
- Piece 1, re-plan (issue #259, tag `1424d992a196`): the run went straight to Verify, because `build-log.md` already
  logged both phases, and failed on the new plan's `tests/test_repo_layout_piece1.py`. The plan's named tests were
  added on the reused phase branches (#260, #261; the build log unlogged phase 2 meanwhile so neither merge started a
  run), and a `start: build` issue (#262) passed: whole suite, both Verify blocks, security scan. PR #263 merged.
  Ollama's one concern (spec behaviour 15: "both module READMEs") misread the design's "both READMEs", which are
  `README.md` and `pod-inspector/README.md`; both name `tools/aws-cost-audit.ps1`, and `aws-assist-ui/README.md` never
  named the script. The first build's `tests/test_repo_layout_moves.py` stays beside `tests/test_repo_layout_piece1.py`
  (they overlap; both pass). Whole suite: 857.
- Piece 2 (feature 035): the first plan (issue #266) pinned files to its approval tag in tests (`git diff` against
  `sdlc/.../approved`), which breaks in a later clone and in piece 3; the run was cancelled before building, the design
  now says tests read the working tree only (#267), and the re-plan (issue #268) was built (#269, #270). Verify and the
  security scan passed; PR #271 merged. Deviations: the storage-class header test pins the name `sweep-ebs-volumes.sh`
  (piece 3 moves it); `tests/test_litellm_ui.py` matched steps by the old script name as a substring, now the new path.
  Ollama's concerns: the build log wrongly said `test_litellm_storage.py` was unchanged (corrected before merge); the
  `"cd "` check is literal, as the spec words it. Whole suite: 868.
- Piece 3 (feature 036): built (#274, #275, #276), verify passed; review follow-up #277 added
  `test_moved_scripts_run_from_the_repository_root` (each phase's Verify `grep` for `cd`/`$(dirname` was an invalid
  regex, passing vacuously) and fixed the README tree. The security scan failed on KSV-0014 and KSV-0118 at
  `flixtube/deploy/flixtube.yaml`: the same findings the base has at `kubernetes/deploy.yaml`, counted as new because
  the scan keys findings by path and the file was renamed. Not fixed (a behaviour change) and not ignored
  (`.trivyignore` is repository-wide); step 6 therefore didn't open the PR, so #279 was opened by hand with the
  run's reports (run 48083781796) and merged. Follow-up outside this repository: the scan in `ly2xxx/.github` could
  treat a renamed file's findings as already on the base. Whole suite: 871.
