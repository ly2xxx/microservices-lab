# Build log: 025-pod-inspector-piece-2-deploy-and

## Phase 1: Inspector documentation and settings allow-list

- Files: `README.md`, `docs/settings.md`, `tests/test_settings_doc.py`, `tests/test_pod_inspector_deploy.py` (PR #187).
- Verify: `python -m pytest tests/test_pod_inspector_deploy.py tests/test_settings_doc.py -v` — passed (16).
- Deviations: the `docs/settings.md` rows say a little more than the plan's text (the login is HTTP Basic with any user
  name; the token is read on every call; the CA falls back to the system CAs), and the `Service environment` intro
  now says the pod inspector's settings are in `kubernetes/pod-inspector.yaml`. README `## Pod inspector` sits
  before `## Prerequisites`, right after `## S3 outage demo`.

## Phase 2: Kubernetes manifests

- Files: `kubernetes/pod-inspector.yaml`, `kubernetes/pod-inspector-public.yaml`, `tests/test_pod_inspector_deploy.py`
  (PR #188).
- Verify: `python -m pytest tests/test_pod_inspector_deploy.py tests/test_settings_doc.py -v` — passed locally (22);
  the first Phase check failed: `ModuleNotFoundError: No module named 'yaml'` (the plan's PyYAML risk).
- Deviation: as in `tests/test_litellm_ui.py` and `tests/test_gco_dev_workflow.py`, the parsed-manifest tests call
  `pytest.importorskip("yaml")`, and a text test that always runs
  (`test_manifests_as_text_read_only_rbac_pinned_image_and_internet_facing_nlb`) pins the RBAC verbs and resources,
  the image, the checksum marker, the security settings and the NLB annotations. Second Phase check: passed. The
  probes also set periods, and both Services name their port `http`.

## Phase 3: Lifecycle scripts and `SERVICE_NAME`-aware sweep

- Files: `scripts/pod-inspector-up.sh`, `scripts/pod-inspector-down.sh`, `scripts/sweep-litellm-ui-lb.sh`,
  `tests/test_pod_inspector_deploy.py` (PR #189).
- Verify: `python -m pytest tests/test_pod_inspector_deploy.py tests/test_litellm_ui.py -v` — passed (107).
- Deviations: the sweep passes the name to `jq` with `--arg name` (the literal was inside a single-quoted filter);
  an empty hostname after 30 polls exits 1 with `Timed out after 300s …`; the warning adds "Set
  DEPLOY_PROFILE=production to remove its load balancer."; the no-token reason names `LITELLM_MASTER_KEY`.
  Extra tests: the timeout, the token reaching the cluster only as the Secret's base64 value on stdin, and (with
  PyYAML) the ConfigMap holding `app.py` and `index.html` byte for byte.

## Phase 4: Workflow wiring

- Files: `.github/workflows/deploy.yaml`, `tests/test_pod_inspector_deploy.py` (PR #190).
- Verify: `python -m pytest tests/test_pod_inspector_deploy.py tests/test_deploy_workflow.py tests/test_litellm_ui.py tests/test_eks_cleanup.py -v` — passed (173).
- Deviation, found by the whole suite after the phase (committed with this log): `Deploy pod inspector` now comes
  directly after `Deploy LiteLLM gateway`, not directly after `Install AWS Load Balancer Controller`, because
  `tests/test_aws_load_balancer_controller.py::test_deploy_job_installs_controller_before_litellm` and
  `tests/test_litellm_gateway.py::test_deploy_workflow_has_litellm_step_after_eks` pin the LiteLLM step there. It is
  still after the controller; `test_deploy_step_follows_the_controller_and_litellm` pins both. The whole suite
  passes (591).
- Checked by hand: the app runs as uid 65534 from root-owned read-only files with `python -B` (no writes), serves
  `/healthz`, pods and logs; `KubeClient` over HTTPS verifies a server with the CA file, sends the bearer token,
  and gives 502 when the CA does not match.
- Not testable here: the real cluster (RBAC, the Python image pulled on a node, the AWS Load Balancer Controller
  making the NLB, the namespace delete waiting for it) — no Docker daemon or cluster in this sandbox.
