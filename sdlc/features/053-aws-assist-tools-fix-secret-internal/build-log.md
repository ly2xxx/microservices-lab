# Build log: 053-aws-assist-tools-fix-secret-internal

## Phase 1: Own Secret and rollout wait

- Status: built. Files: `.github/workflows/deploy.yaml`, `aws-assist-tools/deploy/up.sh`, `aws-assist-tools/deploy/aws-assist-tools.yaml`, `tests/test_aws_assist_companion_4_deploy.py`, `tests/test_aws_assist_tools_fix.py`.
- The deploy step passes `INSPECTOR_TOKEN` from `LITELLM_MASTER_KEY`; `up.sh` writes Secret `aws-assist-tools` (key `inspector_token`) through stdin, stamps the pod template with the token's hash, applies, waits for the rollout and prints the in-cluster MCP URL; the manifest reads `INSPECTOR_TOKEN` from that Secret.
- Verify: `bash -n aws-assist-tools/deploy/up.sh` exit 0; `python -m pytest tests/test_aws_assist_companion_4_deploy.py tests/test_aws_assist_tools_fix.py -v`: 17 passed.
- Deviations: the Secret's heredoc delimiter is `SECRET` (not `EOF`), so it reads as what it is; same content.
- Found outside the plan (not changed here): `main` already fails five Python tests (`test_aws_assist_ui_deploy.py::test_workflow_deploy_step_position`, `test_aws_assist_ui_image.py::test_requirements_pin_exactly_two_runtime_dependencies` and `::test_dockerignore_allows_only_image_context`, `test_aws_assist_ui_tutor_models.py::test_json_schema_is_what_the_model_is_asked_for`, `test_settings_doc.py::test_table_rows_have_allowed_required_and_used_by`), reproduced on a clean checkout of `main`; the pipeline's whole-suite `test-command` runs only the npm tests, so they went unnoticed. This feature neither causes nor fixes them.

## Phase 2: Internal-only Service and NetworkPolicy

- Status: built. Files: `aws-assist-tools/deploy/aws-assist-tools.yaml`, `aws-assist-tools/README.md`, `tests/test_aws_assist_companion_4_deploy.py`, `tests/test_aws_assist_tools_fix.py`.
- The Service has no `type` (ClusterIP; applying it removes the old load balancer); NetworkPolicy `aws-assist-tools` admits only `app: aws-assist-ui` pods on TCP 8080; the README drops the NLB hostname and says the server has no login of its own, so it is reachable only from the UI's pods or a port-forward.
- Verify: `python -m pytest tests/test_aws_assist_companion_4_deploy.py tests/test_aws_assist_tools_fix.py -v`: 20 passed. No `kubectl get service` or `loadBalancer.ingress` left in `up.sh` or the README.
- Deviations: none.
