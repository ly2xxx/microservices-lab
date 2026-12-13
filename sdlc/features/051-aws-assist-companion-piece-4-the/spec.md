<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-4@5409641 -->
## Summary
The `aws-assist-tools` MCP server is built into an image from `aws-assist-tools/`, deployed beside the AWS assist UI into the `aws-assist` namespace, and torn down by the existing deploy workflow. Terraform gains the `aws-assist-tools` ECR repository and a newest-10 lifecycle policy, and `docs/settings.md` plus `aws-assist-tools/README.md` document the reachable address and IDE connection commands. No new GitHub secret, variable or Python package is introduced.

## Behaviour
1. Given `aws-assist-tools/Dockerfile`, when read, then it starts from `python:3.13.18-slim`, runs `pip install --no-cache-dir -r aws-assist-tools/requirements.txt`, copies `aws-assist-tools/server.py` to `/app/server.py`, sets `USER 65534`, and uses `CMD ["python", "-B", "/app/server.py"]`.

2. Given the root `.dockerignore`, when read, then it contains `!aws-assist-tools/`.

3. Given `aws-assist-tools/requirements.txt` and root `requirements-dev.txt`, when read, then the tools file still pins `mcp==1.30.0` and the dev file still includes `-r aws-assist-tools/requirements.txt`, with no new Python package.

4. Given `ECR_REGISTRY` and `VERSION` are set, when `aws-assist-tools/deploy/build-image.sh` runs from the repository root with a fake `docker` on `PATH`, then it builds from `aws-assist-tools/Dockerfile`, tags and pushes `"${ECR_REGISTRY}/aws-assist-tools:${VERSION}"`, writes Docker output to stderr, and writes only that image reference to stdout.

5. Given either `ECR_REGISTRY` or `VERSION` is unset, when `aws-assist-tools/deploy/build-image.sh` runs, then it exits `2`, names the missing variable on stderr, and does not invoke `docker`.

6. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when parsed, then it contains a Deployment named `aws-assist-tools` and a Service named `aws-assist-tools` in namespace `aws-assist`, the Service is type `LoadBalancer`, port `80` targets `8080`, and the container image is `__IMAGE__` with container port `8080`.

7. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when parsed, then the container environment maps `ASSIST_UI_TOKEN` from Secret `aws-assist-ui` key `token` and `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`.

8. Given `aws-assist-tools/deploy/aws-assist-tools.yaml`, when parsed, then the container security context sets `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, and `capabilities.drop: ["ALL"]`.

9. Given `AWS_ASSIST_TOOLS_IMAGE` is set, when `aws-assist-tools/deploy/up.sh` runs with a fake `kubectl`, then it applies `aws-assist-tools/deploy/aws-assist-tools.yaml` with `__IMAGE__` replaced by that image and prints the Service load-balancer address.

10. Given `AWS_ASSIST_TOOLS_IMAGE` is unset, when `aws-assist-tools/deploy/up.sh` runs, then it exits non-zero before invoking `kubectl`.

11. Given the tools resources are deployed, when `aws-assist-tools/deploy/down.sh` runs with a fake `kubectl`, then it invokes `kubectl delete` for `aws-assist-tools/deploy/aws-assist-tools.yaml`.

12. Given Terraform's `ecr_repositories`, when read, then it includes `"aws-assist-tools"`.

13. Given `terraform/container-registry.tf`, when parsed, then it contains a lifecycle policy whose repository is `aws_ecr_repository.app["aws-assist-tools"].name` and whose rule keeps the newest `10` images with an expire action.

14. Given `.github/workflows/deploy.yaml`, when its steps are read, then a step named `Build and push AWS assist tools image` appears after `Build and push AWS assist UI image`, runs `aws-assist-tools/deploy/build-image.sh`, and writes `AWS_ASSIST_TOOLS_IMAGE` into `$GITHUB_ENV`.

15. Given `.github/workflows/deploy.yaml`, when its deploy job is read, then a step named `Deploy AWS assist tools` appears after `Deploy AWS assist UI` and runs `aws-assist-tools/deploy/up.sh`.

16. Given `.github/workflows/deploy.yaml`, when its destroy job is read, then a step running `aws-assist-tools/deploy/down.sh` appears directly after `Delete AWS assist UI (releases its load balancer)`, and no existing step name has changed.

17. Given `.github/workflows/deploy.yaml`, when read, then it references no new `secrets.*` or `vars.*` entry and `AWS_ASSIST_TOOLS_IMAGE` comes from the build step output.

18. Given `docs/settings.md`, when read, then it has rows named `AWS_ASSIST_URL`, `POD_INSPECTOR_URL`, and `AWS_ASSIST_TOOLS_IMAGE`.

19. Given `aws-assist-tools/README.md`, when read, then it contains the in-cluster address `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`, the port-forward command `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`, the NLB option, and `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`.

20. Given the full pytest suite runs offline with no network, Docker, Kubernetes, secrets or manual steps, when it completes, then all existing tests and the new tests for criteria 1-19 pass.

## Interfaces
- **`aws-assist-tools/Dockerfile`** — new file. Build context is the repository root. Exact declarations: `FROM python:3.13.18-slim`, `pip install --no-cache-dir -r aws-assist-tools/requirements.txt`, `COPY aws-assist-tools/server.py /app/server.py`, `USER 65534`, `CMD ["python", "-B", "/app/server.py"]`.

- **`.dockerignore`** — add the exact line `!aws-assist-tools/`.

- **`aws-assist-tools/deploy/build-image.sh`** — new executable shell script, no positional arguments. Required environment: `ECR_REGISTRY: str`, `VERSION: str`. Stdout is exactly `"${ECR_REGISTRY}/aws-assist-tools:${VERSION}\n"` on success. Exit `2` when either required env var is missing; exit `0` on successful build and push. Docker build and push output goes to stderr.

- **`aws-assist-tools/deploy/aws-assist-tools.yaml`** — new manifest. Exact Kubernetes names and fields:
  - Deployment `aws-assist-tools` in namespace `aws-assist`
  - Service `aws-assist-tools` in namespace `aws-assist`
  - Service `spec.type: LoadBalancer`
  - Service `spec.ports[0].port: 80`, `targetPort: 8080`
  - Container image `__IMAGE__`, container port `8080`
  - Env `ASSIST_UI_TOKEN` from Secret `aws-assist-ui` key `token`
  - Env `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`
  - Container `securityContext.runAsNonRoot: true`, `securityContext.readOnlyRootFilesystem: true`, `securityContext.capabilities.drop: ["ALL"]`

- **`aws-assist-tools/deploy/up.sh`** — new executable shell script, no positional arguments. Required environment: `AWS_ASSIST_TOOLS_IMAGE: str`. Applies `aws-assist-tools/deploy/aws-assist-tools.yaml` with `__IMAGE__` replaced by `AWS_ASSIST_TOOLS_IMAGE`, then prints the Service load-balancer address to stdout. Exits non-zero if `AWS_ASSIST_TOOLS_IMAGE` is unset.

- **`aws-assist-tools/deploy/down.sh`** — new executable shell script, no positional arguments. Deletes the resources from `aws-assist-tools/deploy/aws-assist-tools.yaml` with `kubectl delete`.

- **`terraform/variables.tf`** — `ecr_repositories` includes the exact value `"aws-assist-tools"`.

- **`terraform/container-registry.tf`** — add a lifecycle policy resource whose `repository` is `aws_ecr_repository.app["aws-assist-tools"].name` and whose policy keeps the newest `10` images with the existing expire rule shape.

- **`.github/workflows/deploy.yaml`** — step names and commands:
  - New step `Build and push AWS assist tools image` after `Build and push AWS assist UI image`; runs `aws-assist-tools/deploy/build-image.sh`; writes `AWS_ASSIST_TOOLS_IMAGE` to `$GITHUB_ENV`.
  - New step `Deploy AWS assist tools` after `Deploy AWS assist UI`; runs `aws-assist-tools/deploy/up.sh`.
  - New destroy step after `Delete AWS assist UI (releases its load balancer)`; runs `aws-assist-tools/deploy/down.sh`. See Open questions for the step name.

- **`docs/settings.md`** — add rows for the exact names `AWS_ASSIST_URL`, `POD_INSPECTOR_URL`, and `AWS_ASSIST_TOOLS_IMAGE`.

- **`aws-assist-tools/README.md`** — document the in-cluster address `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`, the exact port-forward command `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`, the NLB route, and the exact command `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`.

- **`aws-assist-tools/server.py`** — no change to any existing function signature, MCP tool name, request shape or response shape.

## Out of scope
- Changing the five MCP tools, their request shapes, their response shapes, or their tests beyond what deploying them requires.
- Pointing the tutor or the AWS assist UI at the tools server; this change makes the server reachable but does not rewrite the app to call it.
- Adding any new GitHub secret or GitHub variable.
- Adding any new Python package; the tools server keeps reusing `mcp==1.30.0` from `aws-assist-mcp/requirements.txt`.
- TLS, ingress, autoscaling, or any tool that changes the cluster.
- Changing any existing workflow step name.

## Open questions
- The design does not name the new destroy step. Assumed the step is named `Delete AWS assist tools` and runs `aws-assist-tools/deploy/down.sh` directly after `Delete AWS assist UI (releases its load balancer)`; existing step names remain unchanged.
- The intent's open question assumed the `aws-assist-tools` Service is `LoadBalancer` so the NLB address exists. If it should be `ClusterIP` only, the README's NLB route would be removed and only the port-forward path documented.
- The NLB hostname is allocated at deploy time. Assumed the README documents the in-cluster Service DNS and how to read the NLB address from the Service rather than a literal hostname checked into the repository.
- The manifest's pod/Service selector labels are not specified. Assumed consistent labels chosen by the implementer; tests should assert that the Service selector matches the Deployment pod labels rather than pinning a specific label value.
- The exact `__IMAGE__` substitution mechanism in `up.sh` is not specified. Assumed any offline-testable substitution that replaces `__IMAGE__` with `AWS_ASSIST_TOOLS_IMAGE`; tests assert the applied manifest content, not the substitution tool.
- The exact `kubectl delete` flags in `down.sh` are not specified. Assumed it targets `aws-assist-tools/deploy/aws-assist-tools.yaml`; tests assert the manifest target, not optional flags such as `--ignore-not-found`.
