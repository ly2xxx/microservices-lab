<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#piece-1@668c928 -->
## Summary
The AWS assist UI will ship as a versioned ECR image built from the repository root, carrying the approved Pydantic and Postgres driver dependencies. Maintainers and operators will get reproducible image-based rollouts while the UI’s existing secret, region, load-balancer and port-forward behaviour stays unchanged.

## Behaviour
1. Given `aws-assist-ui/requirements.txt`, when read, then it contains exactly two requirement lines: `pydantic==2.14.4` and `psycopg[binary]==3.3.9`.
2. Given root `requirements-dev.txt`, when read, then it contains `-r aws-assist-ui/requirements.txt`.
3. Given `aws-assist-ui/Dockerfile`, when read, then its base image is `python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`.
4. Given `aws-assist-ui/Dockerfile`, when read, then it installs the requirements from `aws-assist-ui/requirements.txt` with `pip install --no-cache-dir -r`.
5. Given `aws-assist-ui/Dockerfile`, when read, then it copies `aws-assist-ui/*.py`, `aws-assist-ui/index.html`, and `pod-inspector/aws.py` into `/app`.
6. Given `aws-assist-ui/Dockerfile`, when read, then it sets `USER 65534` and `CMD ["python", "-B", "/app/app.py"]`.
7. Given root `.dockerignore`, when read, then it contains `*`, `!aws-assist-ui/`, and `!pod-inspector/aws.py`.
8. Given `ECR_REGISTRY` and `VERSION` are set, when `aws-assist-ui/deploy/build-image.sh` runs, then it invokes `docker build -f aws-assist-ui/Dockerfile -t <registry>/aws-assist-ui:<version> .`, pushes that same image reference, and writes only that image reference to standard output.
9. Given `ECR_REGISTRY` or `VERSION` is unset or empty, when `aws-assist-ui/deploy/build-image.sh` runs, then it exits with a non-zero status without invoking `docker`.
10. Given the Terraform variables, when evaluated, then `ecr_repositories` contains `video-streaming`, `s3-storage`, `gco`, and `aws-assist-ui`.
11. Given `aws_ecr_lifecycle_policy.aws_assist_ui`, when evaluated, then it targets `aws_ecr_repository.app["aws-assist-ui"].name` and has a lifecycle rule that keeps only the newest 10 images.
12. Given `.github/workflows/deploy.yaml`, when read, then the step `Build and push AWS assist UI image` appears after `Push images to ECR` and before `Deploy AWS assist UI`.
13. Given the `Build and push AWS assist UI image` workflow step, when read, then it receives `ECR_REGISTRY` from `steps.login-ecr.outputs.registry` and writes `AWS_ASSIST_UI_IMAGE=<image-ref>` to `$GITHUB_ENV`.
14. Given the `Deploy AWS assist UI` workflow step, when read, then it passes `AWS_ASSIST_UI_IMAGE` so `aws-assist-ui/deploy/up.sh` can read it.
15. Given the pre-existing workflow, when the deploy workflow is compared after the change, then every existing step name is unchanged.
16. Given `AWS_ASSIST_UI_IMAGE` is unset or empty, when `aws-assist-ui/deploy/up.sh` runs, then it exits with status 2 before any `kubectl` action.
17. Given `AWS_ASSIST_UI_IMAGE` is set, when `aws-assist-ui/deploy/up.sh` applies `aws-assist-ui/deploy/aws-assist-ui.yaml`, then `__IMAGE__` is replaced by that image reference.
18. Given `aws-assist-ui/deploy/aws-assist-ui.yaml`, when read, then the container image field is `__IMAGE__`.
19. Given `aws-assist-ui/deploy/aws-assist-ui.yaml`, when read, then it contains no `__CHECKSUM__` and no `checksum/config` annotation.
20. Given `aws-assist-ui/deploy/aws-assist-ui.yaml`, when read, then it contains no ConfigMap volume or volume mount named `app`.
21. Given an existing ConfigMap `aws-assist-ui-app`, when `aws-assist-ui/deploy/up.sh` runs, then it deletes that ConfigMap with `--ignore-not-found` and does not create or update any ConfigMap.
22. Given `AWS_ASSIST_UI_TOKEN`, when `aws-assist-ui/deploy/up.sh` runs, then it applies Secret `aws-assist-ui` with key `token` set to that value and prints no token.
23. Given `REGIONS` is set or defaulted, when `aws-assist-ui/deploy/up.sh` applies the manifest, then `__REGIONS__` is replaced with the region value.
24. Given `aws-assist-ui/deploy/aws-assist-ui.yaml`, when read, then the container keeps `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, and `capabilities.drop: ["ALL"]`.
25. Given `DEPLOY_PROFILE` is unset or `dev` and `AWS_ASSIST_UI_TOKEN` is non-empty, when `aws-assist-ui/deploy/up.sh` completes, then it applies `aws-assist-ui/deploy/public.yaml`, waits for the `aws-assist-ui-public` load balancer hostname, and prints the existing `AWS assist UI: http://<host>/ ...` line.
26. Given `DEPLOY_PROFILE` is `production` or `AWS_ASSIST_UI_TOKEN` is empty, when `aws-assist-ui/deploy/up.sh` completes, then it deletes Service `aws-assist-ui-public` with `--ignore-not-found` and prints the existing `kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80` command.
27. Given an invalid `DEPLOY_PROFILE` or an invalid `REGIONS` value, when `aws-assist-ui/deploy/up.sh` runs, then it exits with status 2 before any `kubectl` action.
28. Given the new environment name `AWS_ASSIST_UI_IMAGE`, when `docs/settings.md` is checked, then `AWS_ASSIST_UI_IMAGE` is documented.
29. Given the repository test suite, when run offline without network access, secrets, Docker or Kubernetes, then all existing tests pass.

## Interfaces

- `aws-assist-ui/requirements.txt`: exactly `pydantic==2.14.4` and `psycopg[binary]==3.3.9`.
- `requirements-dev.txt`: includes `-r aws-assist-ui/requirements.txt`.
- `aws-assist-ui/Dockerfile`: base image `python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`; installs `aws-assist-ui/requirements.txt`; copies `aws-assist-ui/*.py`, `aws-assist-ui/index.html`, and `pod-inspector/aws.py` into `/app`; `USER 65534`; `CMD ["python", "-B", "/app/app.py"]`.
- `.dockerignore`: `*`, `!aws-assist-ui/`, `!pod-inspector/aws.py`.
- `aws-assist-ui/deploy/build-image.sh`:
  - `ECR_REGISTRY: str` required.
  - `VERSION: str` required.
  - stdout: exactly `<ECR_REGISTRY>/aws-assist-ui:<VERSION>` on success.
  - missing or empty `ECR_REGISTRY` or `VERSION`: non-zero exit before `docker`.
- `terraform/variables.tf`: `variable "ecr_repositories"` type `list(string)`, default contains `video-streaming`, `s3-storage`, `gco`, and `aws-assist-ui`.
- `terraform/container-registry.tf`: `aws_ecr_lifecycle_policy.aws_assist_ui`, repository `aws_ecr_repository.app["aws-assist-ui"].name`, lifecycle rule keeping the newest 10 images.
- `.github/workflows/deploy.yaml`:
  - new step `name: Build and push AWS assist UI image`, after `Push images to ECR`.
  - env `ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}`.
  - writes `AWS_ASSIST_UI_IMAGE=<image-ref>` to `$GITHUB_ENV`.
  - `Deploy AWS assist UI` passes `AWS_ASSIST_UI_IMAGE` to the deploy.
- `aws-assist-ui/deploy/aws-assist-ui.yaml`: container image `__IMAGE__`; no `__CHECKSUM__`; no `checksum/config` annotation; no ConfigMap volume or mount named `app`; keeps Secret `aws-assist-ui` key `token`; keeps `REGIONS` via `__REGIONS__`.
- `aws-assist-ui/deploy/up.sh`:
  - `AWS_ASSIST_UI_IMAGE: str` required; unset or empty exits 2 before any `kubectl`.
  - `AWS_ASSIST_UI_TOKEN: str` optional, default empty.
  - `DEPLOY_PROFILE: str` optional, allowed values `""`, `dev`, `production`.
  - `REGIONS: str` optional, default `eu-west-1`.
  - deletes ConfigMap `aws-assist-ui-app` with `--ignore-not-found`; applies Secret `aws-assist-ui`; substitutes `__IMAGE__` and `__REGIONS__`; preserves NLB and port-forward behaviour.
- `docs/settings.md`: documents `AWS_ASSIST_UI_IMAGE`.

## Out of scope
- Tutor features themselves: answer models, learner tenancy, storage, LiteLLM calls and MCP integration.
- Embeddings or pgvector.
- Ingesting AWS documentation.
- Per-learner LiteLLM keys.
- TLS.
- MCP tools that change the cluster.
- New GitHub secrets or variables.
- Changes to the UI’s web framework, routes, authentication model or diagram content.

## Open questions
None.
