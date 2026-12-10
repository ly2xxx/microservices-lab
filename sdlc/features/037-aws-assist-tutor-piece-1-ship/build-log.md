# Build log: 037-aws-assist-tutor-piece-1-ship

## Phase 1: Build the AWS assist UI image

- Files: `aws-assist-ui/requirements.txt`, `requirements-dev.txt`, `aws-assist-ui/Dockerfile`, `.dockerignore`,
  `aws-assist-ui/deploy/build-image.sh`, `tests/test_aws_assist_ui_image.py` (PR #285).
- Verify: `python -m pytest tests/test_aws_assist_ui_image.py -v` — passed (10). Whole suite: 881.
- Deviations: one extra test, `test_build_image_script_is_executable` (the workflow runs the script directly). The
  image was also built and run for real in the build session (a scratch copy of the Dockerfile adding only the
  session's TLS-proxy CA): it imports pydantic 2.14.4, psycopg 3.3.9, `app`, `graph`, `aws`, and serves `/healthz`
  and `/` as user 65534 on a read-only root filesystem.

## Phase 2: Create the ECR repository and workflow image step

- Files: `terraform/variables.tf`, `terraform/container-registry.tf`, `.github/workflows/deploy.yaml`,
  `docs/settings.md`, `tests/test_aws_assist_ui_release.py` (PR #286).
- Verify: the plan's block — passed (25). Whole suite: 887.
- Deviations: `Deploy AWS assist UI` keeps `run: bash aws-assist-ui/deploy/up.sh` and passes
  `AWS_ASSIST_UI_IMAGE: ${{ env.AWS_ASSIST_UI_IMAGE }}` in `env` (the plan's new `run:` body would break
  `test_workflow_deploy_step_env`, which pins it; `up.sh` refuses an empty image itself). The settings tables'
  columns are Name/Required/Default/Used by/What it does (not the plan's), so the `AWS_ASSIST_UI_IMAGE` row is in
  "Service environment", marked as set by the deploy. `tests/test_deploy_workflow.py` has no exact step list
  (unchanged).

## Phase 3: Deploy the image and remove the ConfigMap path

- Files: `aws-assist-ui/deploy/up.sh`, `aws-assist-ui/deploy/aws-assist-ui.yaml`,
  `tests/test_aws_assist_ui_deploy.py`, `tests/test_aws_assist_ui_up_image.py` (PR #287).
- Verify: the plan's block — passed (45). Whole suite: 897.
- Deviations: the Secret stays base64 `data` (not raw `stringData`: no token is written raw into YAML, and
  `test_aws_assist_ui_up_secret_uses_base64_token` pins it); the namespace stays `get || create`
  (`test_aws_assist_ui_up_creates_the_namespace`); kubectl calls keep the script's `-n <ns> --ignore-not-found`
  order (the existing port-forward test pins it), so the new tests match those lines. `up.sh` also rejects an image
  reference outside `[A-Za-z0-9._/:@-]` (it goes into `sed`). In `tests/test_aws_assist_ui_deploy.py`, `_up` and the
  poll test pass a default image.
- Review follow-up after the first verification (PRs #289, #290): `test_existing_workflow_step_names_are_unchanged`
  checks the deploy job's step names against a constant list instead of `git show` on the approval tag (which fails
  in a clone without it); the deploy-step test checks the exact `AWS_ASSIST_UI_IMAGE: ${{ env.AWS_ASSIST_UI_IMAGE }}`
  line; the fake `docker` writes progress to stdout, so the stdout test fails if `build-image.sh` stops redirecting
  it (checked: 5 failures without the redirects). Whole suite: 897.
- Not testable here: a real Deploy (Terraform creating the `aws-assist-ui` repository, the image step, the pod
  starting from ECR) — closing checklist.
