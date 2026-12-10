<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#piece-1@2f5b2e9 -->
## Approach
Ship the smallest image-first deploy change: pin the two runtime dependencies, build the UI from the repository root with a deterministic Dockerfile, push it through a required-env script, add the `aws-assist-ui` ECR repository/lifecycle policy, wire the existing deploy workflow to build and pass the image reference, then switch `up.sh` and the manifest from ConfigMap/checksum to `__IMAGE__` while preserving secret, region, NLB and port-forward behaviour. Every phase is proved by offline pytest tests using text checks and fake `docker`/`kubectl` executables.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/requirements.txt` pins exactly `pydantic==2.14.4` and `psycopg[binary]==3.3.9`, and the root `requirements-dev.txt` includes it. | 1, 2 | Phase 1 |
| The AWS assist UI image is built from the repository root and pushed as `<registry>/aws-assist-ui:<version>` by a script that requires `ECR_REGISTRY` and `VERSION` and prints only the image reference. | 3, 4, 5, 6, 7, 8, 9 | Phase 1 |
| Terraform includes an `aws-assist-ui` ECR repository and a lifecycle policy that keeps the newest 10 images. | 10, 11 | Phase 2 |
| The deploy job builds and pushes the AWS assist UI image after `Push images to ECR` and passes its reference to `Deploy AWS assist UI`. | 12, 13, 14, 15, 28 | Phase 2 |
| `aws-assist-ui/deploy/up.sh` exits with status 2 before any kubectl action when `AWS_ASSIST_UI_IMAGE` is missing, applies the manifest with that image, no longer manages the `aws-assist-ui-app` ConfigMap or checksum, and keeps the secret, `REGIONS`, NLB and port-forward behavior. | 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27 | Phase 3 |
| The existing tests still pass. | 29 | Phase 3 |

## Phase 1: Build the AWS assist UI image
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/requirements.txt, requirements-dev.txt, aws-assist-ui/Dockerfile, .dockerignore, aws-assist-ui/deploy/build-image.sh, tests/test_aws_assist_ui_image.py -->
<!-- frozen: aws-assist-ui/app.py, aws-assist-ui/graph.py, aws-assist-ui/index.html, pod-inspector/aws.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_graph.py, tests/test_aws_assist_ui_deploy.py, tests/test_deploy_workflow.py, tests/test_settings_doc.py -->

**Goal:** A root-context Docker build produces the AWS assist UI from the pinned Python base and the two approved runtime pins, and `build-image.sh` builds/pushes only when `ECR_REGISTRY` and `VERSION` are both non-empty.

**Changes:**
- `aws-assist-ui/requirements.txt`: create exactly two non-empty lines:
  ```
  pydantic==2.14.4
  psycopg[binary]==3.3.9
  ```
- `requirements-dev.txt`: append this exact line, keeping every existing line:
  ```
  -r aws-assist-ui/requirements.txt
  ```
- `aws-assist-ui/Dockerfile`: create with this exact content:
  ```dockerfile
  FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
  WORKDIR /app
  COPY aws-assist-ui/requirements.txt /app/requirements.txt
  RUN pip install --no-cache-dir -r /app/requirements.txt
  COPY aws-assist-ui/*.py /app/
  COPY aws-assist-ui/index.html /app/
  COPY pod-inspector/aws.py /app/aws.py
  USER 65534
  CMD ["python", "-B", "/app/app.py"]
  ```
- `.dockerignore`: create with exactly these three lines in this order:
  ```
  *
  !aws-assist-ui/
  !pod-inspector/aws.py
  ```
- `aws-assist-ui/deploy/build-image.sh`: create executable bash script:
  ```bash
  #!/usr/bin/env bash
  set -euo pipefail

  if [ -z "${ECR_REGISTRY:-}" ] || [ -z "${VERSION:-}" ]; then
    echo "ECR_REGISTRY and VERSION must be set" >&2
    exit 2
  fi

  image="${ECR_REGISTRY}/aws-assist-ui:${VERSION}"
  docker build -f aws-assist-ui/Dockerfile -t "$image" . >&2
  docker push "$image" >&2
  printf '%s\n' "$image"
  ```
  Run `chmod +x aws-assist-ui/deploy/build-image.sh`. Docker output goes to stderr so stdout contains only the image reference.
- `tests/test_aws_assist_ui_image.py`: new pytest module. Use `ROOT = Path(__file__).resolve().parents[1]` and helpers that read text. No network or real Docker.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_image.py`, test `test_requirements_pin_exactly_two_runtime_dependencies`: proves spec 1. Read `aws-assist-ui/requirements.txt`, strip blank lines, assert the resulting list equals exactly `["pydantic==2.14.4", "psycopg[binary]==3.3.9"]`.
- [ ] `tests/test_aws_assist_ui_image.py`, test `test_dev_requirements_include_aws_assist_ui`: proves spec 2. Read `requirements-dev.txt`, assert `-r aws-assist-ui/requirements.txt` is one stripped line.
- [ ] `tests/test_aws_assist_ui_image.py`, test `test_dockerfile_uses_pinned_base_and_copies_runtime_files`: proves spec 3–6. Read `aws-assist-ui/Dockerfile`; assert it starts with `FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`; contains `COPY aws-assist-ui/requirements.txt /app/requirements.txt`; contains `RUN pip install --no-cache-dir -r /app/requirements.txt`; contains `COPY aws-assist-ui/*.py /app/`; contains `COPY aws-assist-ui/index.html /app/`; contains `COPY pod-inspector/aws.py /app/aws.py`; contains `USER 65534`; contains `CMD ["python", "-B", "/app/app.py"]`.
- [ ] `tests/test_aws_assist_ui_image.py`, test `test_dockerignore_allows_only_image_context`: proves spec 7. Read `.dockerignore`, strip blank lines, assert the list equals exactly `["*", "!aws-assist-ui/", "!pod-inspector/aws.py"]`.
- [ ] `tests/test_aws_assist_ui_image.py`, test `test_build_image_script_outputs_only_image_reference`: proves spec 8. Use pytest `tmp_path` to create `bin/docker` executable containing:
  ```bash
  #!/usr/bin/env bash
  printf '%s\n' "$*" >> "$DOCKER_LOG"
  ```
  Run `subprocess.run(["bash", "aws-assist-ui/deploy/build-image.sh"], cwd=ROOT, env=env, text=True, capture_output=True)` with `ECR_REGISTRY=registry.example.com`, `VERSION=abc123`, `PATH` prefixed by `tmp_path/bin`, and `DOCKER_LOG` pointing at `tmp_path/docker.log`. Assert return code is 0, stdout equals `registry.example.com/aws-assist-ui:abc123\n`, and the log contains exactly these two lines:
  `build -f aws-assist-ui/Dockerfile -t registry.example.com/aws-assist-ui:abc123 .`
  `push registry.example.com/aws-assist-ui:abc123`
- [ ] `tests/test_aws_assist_ui_image.py`, test `test_build_image_script_requires_both_env_vars`: proves spec 9. Parametrize `ECR_REGISTRY` missing, `ECR_REGISTRY=""`, `VERSION` missing, `VERSION=""`. For each, use the fake `docker` and assert return code is non-zero, stdout is empty, and `DOCKER_LOG` does not exist or is empty. `tmp_path` removes the fake bin and log automatically; no background process is started.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_image.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Create the ECR repository and workflow image step
<!-- phase: 2 -->
<!-- targets: terraform/variables.tf, terraform/container-registry.tf, .github/workflows/deploy.yaml, docs/settings.md, tests/test_aws_assist_ui_release.py, tests/test_deploy_workflow.py -->
<!-- frozen: terraform/iam.tf, terraform/providers.tf, aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/aws-assist-ui.yaml, aws-assist-ui/Dockerfile, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_deploy.py, tests/test_settings_doc.py -->

**Goal:** Terraform retains `aws-assist-ui` images, and the deploy workflow builds/pushes that image after the existing image push and exports `AWS_ASSIST_UI_IMAGE` for the deploy step.

**Changes:**
- `terraform/variables.tf`: change the `ecr_repositories` default to exactly:
  ```hcl
  default     = ["video-streaming", "s3-storage", "gco", "aws-assist-ui"]
  ```
- `terraform/container-registry.tf`: append:
  ```hcl
  resource "aws_ecr_lifecycle_policy" "aws_assist_ui" {
    repository = aws_ecr_repository.app["aws-assist-ui"].name

    policy = jsonencode({
      rules = [
        {
          rulePriority = 1
          description  = "Keep only the newest 10 aws-assist-ui images"
          selection = {
            tagStatus   = "any"
            countType   = "imageCountMoreThan"
            countNumber = 10
          }
          action = {
            type = "expire"
          }
        }
      ]
    })
  }
  ```
- `.github/workflows/deploy.yaml`: insert this step after the existing step named `Push images to ECR` and before the existing step named `Deploy AWS assist UI`, using the file's existing step indentation:
  ```yaml
        - name: Build and push AWS assist UI image
          env:
            ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}
            VERSION: ${{ github.sha }}
          run: |
            image="$(aws-assist-ui/deploy/build-image.sh)"
            echo "AWS_ASSIST_UI_IMAGE=${image}" >> "$GITHUB_ENV"
  ```
- `.github/workflows/deploy.yaml`: keep the `Deploy AWS assist UI` step name unchanged. Change only its `run` body to check and then run the deploy:
  ```yaml
          run: |
            test -n "${AWS_ASSIST_UI_IMAGE:-}"
            aws-assist-ui/deploy/up.sh
  ```
  Keep the existing `AWS_ASSIST_UI_TOKEN` environment wiring and every other existing step name/content unchanged.
- `docs/settings.md`: add this row to the existing environment-variable table whose columns are `Name`, `Description`, `Required`, `Used by`:
  ```markdown
  | `AWS_ASSIST_UI_IMAGE` | Versioned ECR image reference built and pushed by the deploy workflow and applied by the AWS assist UI deploy script. | yes | `.github/workflows/deploy.yaml`; `aws-assist-ui/deploy/up.sh` |
  ```
- `tests/test_aws_assist_ui_release.py`: new pytest module with text checks and one `git show` approved-tag check.
- `tests/test_deploy_workflow.py`: if this file asserts an exact deploy-job step list, insert `Build and push AWS assist UI image` between `Push images to ECR` and `Deploy AWS assist UI`; do not rename or reorder any existing expected step.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_release.py`, test `test_terraform_ecr_repositories_include_aws_assist_ui`: proves spec 10. Read `terraform/variables.tf`; isolate the `variable "ecr_repositories"` block; assert it contains `"video-streaming"`, `"s3-storage"`, `"gco"`, and `"aws-assist-ui"`.
- [ ] `tests/test_aws_assist_ui_release.py`, test `test_terraform_aws_assist_ui_lifecycle_keeps_ten_images`: proves spec 11. Read `terraform/container-registry.tf`; assert it contains `resource "aws_ecr_lifecycle_policy" "aws_assist_ui"`, `repository = aws_ecr_repository.app["aws-assist-ui"].name`, and `countNumber = 10`.
- [ ] `tests/test_aws_assist_ui_release.py`, test `test_deploy_workflow_builds_aws_assist_ui_after_existing_images`: proves spec 12 and 13. Read `.github/workflows/deploy.yaml`; find the indices of `- name: Push images to ECR`, `- name: Build and push AWS assist UI image`, and `- name: Deploy AWS assist UI`; assert `push < build < deploy`. Extract the build step block and assert it contains `ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}`, `aws-assist-ui/deploy/build-image.sh`, and `echo "AWS_ASSIST_UI_IMAGE=${image}" >> "$GITHUB_ENV"`.
- [ ] `tests/test_aws_assist_ui_release.py`, test `test_deploy_workflow_passes_aws_assist_ui_image_to_deploy_step`: proves spec 14. Extract the `Deploy AWS assist UI` step block; assert it contains `AWS_ASSIST_UI_IMAGE` and `aws-assist-ui/deploy/up.sh`.
- [ ] `tests/test_aws_assist_ui_release.py`, test `test_existing_workflow_step_names_are_unchanged`: proves spec 15. Read the old workflow with `subprocess.run(["git", "show", "sdlc/037-aws-assist-tutor-piece-1-ship/approved:.github/workflows/deploy.yaml"], check=True, text=True, capture_output=True)`. Extract step names with regex `^\s*- name:\s*(.+?)\s*$` multiline. Assert the old step-name list is a subsequence of the new step-name list in the same order.
- [ ] `tests/test_aws_assist_ui_release.py`, test `test_settings_doc_documents_aws_assist_ui_image`: proves spec 28. Read `docs/settings.md`; assert `AWS_ASSIST_UI_IMAGE` appears in a table row. The existing `tests/test_settings_doc.py` is also run in this phase to prove the documentation scanner accepts the new name.
- [ ] `tests/test_deploy_workflow.py`: existing workflow assertions still pass with the new step inserted; if an exact step list exists, it now includes `Build and push AWS assist UI image` between the two existing names.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_release.py tests/test_deploy_workflow.py tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Deploy the image and remove the ConfigMap path
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/deploy/up.sh, aws-assist-ui/deploy/aws-assist-ui.yaml, tests/test_aws_assist_ui_deploy.py, tests/test_aws_assist_ui_up_image.py -->
<!-- frozen: aws-assist-ui/deploy/public.yaml, aws-assist-ui/deploy/down.sh, aws-assist-ui/app.py, aws-assist-ui/graph.py, aws-assist-ui/index.html, pod-inspector/aws.py, aws-assist-ui/Dockerfile, .github/workflows/deploy.yaml, terraform/variables.tf, terraform/container-registry.tf, docs/settings.md, tests/test_aws_assist_ui_image.py, tests/test_aws_assist_ui_release.py, tests/test_deploy_workflow.py, tests/test_settings_doc.py -->

**Goal:** `up.sh` requires `AWS_ASSIST_UI_IMAGE`, applies `aws-assist-ui.yaml` with `__IMAGE__` and `__REGIONS__` substituted, deletes the old `aws-assist-ui-app` ConfigMap, and keeps the secret, NLB and port-forward behaviour.

**Changes:**
- `aws-assist-ui/deploy/aws-assist-ui.yaml`:
  - Remove the pod-template `annotations:` block containing `checksum/config: "__CHECKSUM__"`.
  - Replace the container image line with exactly `image: __IMAGE__`.
  - Keep `command: ["python", "-B", "/app/app.py"]`.
  - Remove the container `volumeMounts:` block that mounts name `app`.
  - Remove the pod-spec `volumes:` block whose ConfigMap name is `aws-assist-ui-app`.
  - Keep `env` exactly with `ASSIST_UI_TOKEN` from Secret `aws-assist-ui` key `token` and `REGIONS` value `"__REGIONS__"`.
  - Keep pod security context `runAsNonRoot: true` and `runAsUser: 65534`, and container security context `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, and `capabilities.drop: ["ALL"]`.
  - Update the header comment to say the image comes from `AWS_ASSIST_UI_IMAGE`; no ConfigMap or checksum.
- `aws-assist-ui/deploy/up.sh`:
  - Update the header comment: `AWS_ASSIST_UI_IMAGE` is required; the script no longer ships a ConfigMap.
  - Remove `files=(...)` and the file-existence loop.
  - Add `image="${AWS_ASSIST_UI_IMAGE:-}"`.
  - After the existing `DEPLOY_PROFILE` and `REGIONS` validation, add before any `kubectl` call:
    ```bash
    if [ -z "$image" ]; then
      echo "AWS_ASSIST_UI_IMAGE is required" >&2
      exit 2
    fi
    ```
  - Keep the existing invalid `DEPLOY_PROFILE` and invalid `REGIONS` checks exiting 2 before any `kubectl` call.
  - Ensure the namespace exists before applying the Secret:
    ```bash
    kubectl create namespace "$namespace" --dry-run=client -o yaml | kubectl apply -f -
    ```
  - Apply the Secret through stdin, never a command-line token:
    ```bash
    kubectl -n "$namespace" apply -f - <<EOF
    apiVersion: v1
    kind: Secret
    metadata:
      name: aws-assist-ui
    stringData:
      token: "${token}"
    EOF
    ```
  - Delete the old ConfigMap exactly once with `--ignore-not-found`; do not create or update any ConfigMap:
    ```bash
    kubectl -n "$namespace" delete configmap aws-assist-ui-app --ignore-not-found
    ```
  - Remove all checksum calculation and ConfigMap creation.
  - Apply the manifest with substitutions:
    ```bash
    sed -e "s|__IMAGE__|${image}|g" -e "s|__REGIONS__|${regions}|g" \
      aws-assist-ui/deploy/aws-assist-ui.yaml | kubectl apply -f -
    ```
  - Keep the existing rollout wait, public NLB block, and port-forward block. With `DEPLOY_PROFILE` unset/`dev` and a non-empty token, keep applying `aws-assist-ui/deploy/public.yaml`, waiting for `aws-assist-ui-public`, and printing the existing `AWS assist UI: http://<host>/ ...` line. With `DEPLOY_PROFILE=production` or an empty token, keep deleting Service `aws-assist-ui-public` with `--ignore-not-found` and printing `kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`.
- `tests/test_aws_assist_ui_deploy.py`: remove or rewrite only tests whose source asserts ConfigMap creation, `aws-assist-ui-app`, `__CHECKSUM__`, `checksum/config`, or the `app` volume/mount. Keep every existing secret, invalid-profile, invalid-regions, public-load-balancer and port-forward test otherwise unchanged.
- `tests/test_aws_assist_ui_up_image.py`: new pytest module with a fake `kubectl` fixture. The fake `kubectl` is written under `tmp_path/bin/kubectl`, records each command line by appending to `KUBECTL_LOG`, captures stdin only when the command line contains `apply -f -` into `KUBECTL_STDIN_DIR/stdin.XXXXXX`, prints `lb.example.com` without a newline when the command line contains `get service` or `get svc`, and exits 0. The `tmp_path` fixture removes the fake bin, log and stdin files automatically; no background process is started.

**Definition of done:**
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_manifest_uses_placeholder_image_and_no_configmap`: proves spec 18, 19, 20 and 24. Read `aws-assist-ui/deploy/aws-assist-ui.yaml`; assert it contains `image: __IMAGE__`; assert it does not contain `__CHECKSUM__`, `checksum/config`, `configMap:`, `volumeMounts:`, or `name: app`; assert it contains `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, and `drop: ["ALL"]`.
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_up_requires_image_before_kubectl`: proves spec 16. Use the fake `kubectl`, set `DEPLOY_PROFILE=production`, `AWS_ASSIST_UI_TOKEN=secret-token`, remove `AWS_ASSIST_UI_IMAGE`, run `bash aws-assist-ui/deploy/up.sh`. Assert return code is exactly 2 and `KUBECTL_LOG` does not exist or is empty.
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_up_substitutes_image_and_regions_without_configmap`: proves spec 17 and 23. Set `AWS_ASSIST_UI_IMAGE=registry.example.com/aws-assist-ui:sha123`, `REGIONS=eu-west-1,ap-east-1`, `DEPLOY_PROFILE=production`, `AWS_ASSIST_UI_TOKEN=secret-token`. Run the script and assert return code 0. Read every captured stdin file; find the one containing `kind: Deployment`; assert it contains `image: registry.example.com/aws-assist-ui:sha123`, does not contain `__IMAGE__`, contains `value: "eu-west-1,ap-east-1"`, does not contain `__REGIONS__`, does not contain `__CHECKSUM__`, does not contain `checksum/config`, and does not contain `configMap:`.
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_up_deletes_configmap_and_applies_secret`: proves spec 21 and 22. Set the image, production profile, and `AWS_ASSIST_UI_TOKEN=secret-token`. Run the script; assert the log contains `delete configmap aws-assist-ui-app --ignore-not-found`; assert the log does not contain `create configmap` or an `apply` line naming `aws-assist-ui-app`. Find a captured stdin file containing `kind: Secret`; assert it contains `name: aws-assist-ui` and `token: "secret-token"`. Assert stdout and stderr do not contain `secret-token`.
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_invalid_profile_and_regions_exit_before_kubectl`: proves spec 27. Parametrize `DEPLOY_PROFILE=staging` with a valid image, and `REGIONS=not-a-region` with a valid image. For each, run the script, assert return code 2, and assert `KUBECTL_LOG` does not exist or is empty.
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_production_profile_prints_port_forward`: proves spec 26. Set a valid image, `DEPLOY_PROFILE=production`, and a non-empty token. Run the script; assert return code 0, stdout contains `kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`, and the log contains `delete service aws-assist-ui-public --ignore-not-found`.
- [ ] `tests/test_aws_assist_ui_up_image.py`, test `test_dev_profile_with_token_applies_public_and_prints_url`: proves spec 25. Set a valid image, `DEPLOY_PROFILE=dev`, and a non-empty token. Run the script with the fake `kubectl` returning `lb.example.com` for `get service`; assert return code 0, the log contains an `apply` line for `aws-assist-ui/deploy/public.yaml`, and stdout contains `AWS assist UI: http://lb.example.com/`.
- [ ] `tests/test_aws_assist_ui_deploy.py`: all remaining existing tests, including the existing secret, public-load-balancer and port-forward checks, pass after the ConfigMap/checksum tests are replaced.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_ui_up_image.py tests/test_aws_assist_ui_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `.dockerignore` with `*`, `!aws-assist-ui/`, and `!pod-inspector/aws.py` may depend on Docker pattern semantics for nested files; Phase 1 text tests prove the approved lines, and the final CI Docker build proves the context.
- `build-image.sh` redirects Docker output to stderr; if a future Docker command writes progress to stdout without redirection, Phase 1 `test_build_image_script_outputs_only_image_reference` catches it.
- Terraform lifecycle-policy text tests do not run `terraform validate`; a syntax error in `aws_ecr_lifecycle_policy.aws_assist_ui` is caught by the deploy workflow's Terraform steps, and Phase 2 text checks catch missing fields.
- Workflow step insertion could break indentation or step order; Phase 2 `tests/test_aws_assist_ui_release.py` and `tests/test_deploy_workflow.py` catch order and content, and the final workflow run catches YAML syntax.
- `up.sh` must fail before any `kubectl` when `AWS_ASSIST_UI_IMAGE` is missing; Phase 3 fake-kubectl tests assert the log is empty for missing image, invalid profile and invalid regions.
- The Secret heredoc assumes the token is safe YAML string data. The existing LiteLLM master key format is a single token; Phase 3 `test_up_deletes_configmap_and_applies_secret` proves the applied value and that it is not printed.
- The ConfigMap/checksum tests in `tests/test_aws_assist_ui_deploy.py` are intentionally replaced; Phase 3 runs the updated file and the final whole-suite verification catches any stale assertion left behind.

## Open questions
None. Assumption: the existing `tests/test_deploy_workflow.py` and `tests/test_aws_assist_ui_deploy.py` are the only tests that assert the old workflow step list or the removed ConfigMap/checksum; each phase updates only those assertions that mention the new step or removed ConfigMap/checksum, preserving all other tests.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/037-aws-assist-tutor-piece-1-ship/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/037-aws-assist-tutor-piece-1-ship`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

