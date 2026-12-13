<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#done,docs/aws-assist-companion.md#piece-4@57823a9 -->
## Approach
Add only the deployment surface for the existing tools server: a root-context `Dockerfile`, shell deploy scripts and manifest, the ECR repository/lifecycle entry, workflow steps that mirror the UI's build/deploy/destroy pattern, and the two documentation surfaces. No `server.py`, tool behaviour, Python package, GitHub secret or variable changes.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The tools server has an image and `aws-assist-tools/deploy/` holds `build-image.sh`, the Deployment and Service `aws-assist-tools`, `up.sh` and `down.sh`. | 1-11 | Phase 1 |
| Terraform's `ecr_repositories` includes `aws-assist-tools`, with a lifecycle policy keeping the newest 10 images. | 12-13 | Phase 2 |
| `deploy.yaml` builds and pushes the tools image after the UI image, deploys it beside the UI, and deletes it directly after the UI load-balancer release. | 14-17 | Phase 3 |
| `docs/settings.md` has the three rows, and `aws-assist-tools/README.md` gives the address, both IDE routes, and the `claude mcp add` command. | 18-19 | Phase 1 (README), Phase 4 (settings) |
| Tests cover the Dockerfile, `build-image.sh` with a fake `docker`, the manifest and `up.sh` with a fake `kubectl`, the ECR list and lifecycle, the new workflow steps and their order, and the settings rows. | 1-19 | Phases 1-4 |
| The existing tests still pass. | 20 | All phases; final verification |

## Phase 1: Image, manifest, deploy scripts and README
<!-- phase: 1 -->
<!-- targets: aws-assist-tools/Dockerfile, .dockerignore, aws-assist-tools/deploy/build-image.sh, aws-assist-tools/deploy/aws-assist-tools.yaml, aws-assist-tools/deploy/up.sh, aws-assist-tools/deploy/down.sh, aws-assist-tools/README.md, tests/test_aws_assist_companion_4_deploy.py -->
<!-- frozen: aws-assist-tools/server.py, aws-assist-tools/requirements.txt, requirements-dev.txt, tests/test_aws_assist_companion_1.py, tests/test_aws_assist_companion_3.py, tests/test_aws_assist_ui_app.py, tests/test_aws_assist_ui_tutor.py, tests/test_pod_inspector_deploy.py -->

**Goal:** A reviewer can read the new Dockerfile, manifest, scripts and README and see the tools server packaged and deployable without touching the server code.

**Changes:**
- `aws-assist-tools/Dockerfile`: new file with exactly:
```dockerfile
FROM python:3.13.18-slim
WORKDIR /
COPY aws-assist-tools/requirements.txt /aws-assist-tools/requirements.txt
RUN pip install --no-cache-dir -r aws-assist-tools/requirements.txt
COPY aws-assist-tools/server.py /app/server.py
USER 65534
CMD ["python", "-B", "/app/server.py"]
```
- `.dockerignore`: append the exact line `!aws-assist-tools/`.
- `aws-assist-tools/deploy/build-image.sh`: new executable (`chmod 0755`), no arguments:
```bash
#!/usr/bin/env bash
set -euo pipefail

missing=0
if [[ -z "${ECR_REGISTRY:-}" ]]; then
  echo "ECR_REGISTRY is required" >&2
  missing=1
fi
if [[ -z "${VERSION:-}" ]]; then
  echo "VERSION is required" >&2
  missing=1
fi
if [[ "${missing}" -ne 0 ]]; then
  exit 2
fi

image="${ECR_REGISTRY}/aws-assist-tools:${VERSION}"
docker build -f aws-assist-tools/Dockerfile -t "${image}" . >&2
docker push "${image}" >&2
printf '%s\n' "${image}"
```
- `aws-assist-tools/deploy/aws-assist-tools.yaml`: new manifest with Deployment and Service named `aws-assist-tools` in namespace `aws-assist`; Service `type: LoadBalancer`, `port: 80`, `targetPort: 8080`; container image `__IMAGE__`, container port `8080`; env `ASSIST_UI_TOKEN` from Secret `aws-assist-ui` key `token`; env `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`; container security context `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`. Use labels `app: aws-assist-tools` and make `Service.spec.selector` exactly equal `Deployment.spec.template.metadata.labels`.
- `aws-assist-tools/deploy/up.sh`: new executable (`chmod 0755`), no arguments:
```bash
#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${AWS_ASSIST_TOOLS_IMAGE:-}" ]]; then
  echo "AWS_ASSIST_TOOLS_IMAGE is required" >&2
  exit 1
fi

manifest="aws-assist-tools/deploy/aws-assist-tools.yaml"
tmp="$(mktemp)"
trap 'rm -f "${tmp}"' EXIT
sed "s|__IMAGE__|${AWS_ASSIST_TOOLS_IMAGE}|g" "${manifest}" > "${tmp}"
kubectl apply -f "${tmp}" >&2
kubectl get service aws-assist-tools -n aws-assist -o jsonpath='{.status.loadBalancer.ingress[0].hostname}{"\n"}'
```
- `aws-assist-tools/deploy/down.sh`: new executable (`chmod 0755`), no arguments:
```bash
#!/usr/bin/env bash
set -euo pipefail
kubectl delete -f aws-assist-tools/deploy/aws-assist-tools.yaml --ignore-not-found
```
- `aws-assist-tools/README.md`: append a section named `## Running in the cluster` containing the exact in-cluster URL `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`, the exact port-forward command `kubectl port-forward -n aws-assist svc/aws-assist-tools 8080:80`, the text `NLB` describing reading the hostname from the Service, and the exact command `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`.
- `tests/test_aws_assist_companion_4_deploy.py`: new pytest file. Use `Path(__file__).resolve().parents[1]` as repository root, `yaml.safe_load_all` for the manifest, `subprocess.run` with `cwd=ROOT`, `tmp_path` for fake executables, and JSON-line logs. No network, Docker, Kubernetes, or background services.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_dockerfile_contract`: reads `aws-assist-tools/Dockerfile`, asserts first non-comment line is `FROM python:3.13.18-slim`, contains `RUN pip install --no-cache-dir -r aws-assist-tools/requirements.txt`, `COPY aws-assist-tools/server.py /app/server.py`, `USER 65534`, and `CMD ["python", "-B", "/app/server.py"]`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_dockerignore_allows_tools`: asserts `!aws-assist-tools/` is a line in root `.dockerignore`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_requirements_unchanged`: asserts `aws-assist-tools/requirements.txt` contains `mcp==1.30.0` and root `requirements-dev.txt` contains `-r aws-assist-tools/requirements.txt`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_build_image_success`: creates `tmp_path/bin/docker` as an executable Python script that appends `json.dumps(sys.argv[1:])` to `$DOCKER_LOG` and prints `docker-output`; runs `aws-assist-tools/deploy/build-image.sh` with `ECR_REGISTRY=123.dkr.ecr.eu-west-1.amazonaws.com`, `VERSION=abc123`, `PATH` prefixed with `tmp_path/bin`; asserts exit `0`, stdout exactly `123.dkr.ecr.eu-west-1.amazonaws.com/aws-assist-tools:abc123\n`, stderr contains `docker-output`, first call is `["build", "-f", "aws-assist-tools/Dockerfile", "-t", "123.dkr.ecr.eu-west-1.amazonaws.com/aws-assist-tools:abc123", "."]`, second call is `["push", "123.dkr.ecr.eu-west-1.amazonaws.com/aws-assist-tools:abc123"]`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_build_image_missing_env` parametrized over `ECR_REGISTRY` and `VERSION`: removes that variable, runs the script, asserts exit `2`, stderr contains the missing variable name, and `$DOCKER_LOG` does not exist.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_manifest_contract`: parses all YAML documents, finds Deployment and Service; asserts names/namespace, Service `type: LoadBalancer`, port `80` -> `targetPort: 8080`, container image `__IMAGE__`, container port `8080`, env secret refs exactly `{"name": "aws-assist-ui", "key": "token"}` and `{"name": "pod-inspector", "key": "token"}`, container security context booleans and `capabilities.drop == ["ALL"]`, and `Service.spec.selector == Deployment.spec.template.metadata.labels`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_up_script_applies_replaced_manifest_and_prints_address`: creates `tmp_path/bin/kubectl` executable that logs JSON args to `$KUBECTL_LOG`, copies `apply -f` target content to `$KUBECTL_APPLIED`, and prints `tools.example.com` for `get`; runs `up.sh` with `AWS_ASSIST_TOOLS_IMAGE=123.dkr.ecr.eu-west-1.amazonaws.com/aws-assist-tools:abc123`; asserts exit `0`, stdout stripped `tools.example.com`, applied YAML contains the image and not `__IMAGE__`, and logged `apply` args start with `["apply", "-f"]`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_up_script_requires_image`: removes `AWS_ASSIST_TOOLS_IMAGE`, runs `up.sh`, asserts non-zero exit and no `$KUBECTL_LOG`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_down_script_deletes_manifest`: runs `down.sh` with fake `kubectl`; asserts logged args start with `["delete", "-f", "aws-assist-tools/deploy/aws-assist-tools.yaml"]` and include `--ignore-not-found`.
- [ ] `tests/test_aws_assist_companion_4_deploy.py`, `test_readme_documents_cluster_access`: asserts README contains the exact in-cluster URL, exact port-forward command, `NLB`, and exact `claude mcp add --transport http aws-assist-tools http://127.0.0.1:8080/mcp`.
- [ ] The three new shell scripts are executable; the tests invoke them directly rather than through `bash`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_4_deploy.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Terraform ECR repository and lifecycle
<!-- phase: 2 -->
<!-- targets: terraform/variables.tf, terraform/container-registry.tf, tests/test_aws_assist_companion_4_terraform.py -->
<!-- frozen: terraform/iam.tf, terraform/kubernetes-cluster.tf, terraform/network.tf, terraform/outputs.tf, terraform/providers.tf, tests/test_pod_inspector_deploy.py, tests/test_litellm_storage.py, tests/test_gco_dev_sweep.py -->

**Goal:** Terraform declares `aws-assist-tools` as an ECR repository and gives it a newest-10 expire lifecycle rule.

**Changes:**
- `terraform/variables.tf` / `terraform/container-registry.tf`: add the exact string `"aws-assist-tools"` to the existing `ecr_repositories` collection in the file that actually declares it. The facts name `terraform/container-registry.tf`; the spec names `terraform/variables.tf`. Add it once, to the real declaration, and do not duplicate the variable.
- `terraform/container-registry.tf`: add:
```hcl
resource "aws_ecr_lifecycle_policy" "aws_assist_tools" {
  repository = aws_ecr_repository.app["aws-assist-tools"].name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep the newest 10 images"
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
If an existing generic `aws_ecr_lifecycle_policy.app` uses `for_each = aws_ecr_repository.app`, exclude the new repository from that `for_each` so Terraform does not create two lifecycle policies for the same repository:
```hcl
for_each = { for name, repo in aws_ecr_repository.app : name => repo if name != "aws-assist-tools" }
```
- `tests/test_aws_assist_companion_4_terraform.py`: text-level Terraform checks; no Terraform binary, AWS credentials, or network.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_4_terraform.py`, `test_ecr_repositories_include_aws_assist_tools`: reads both `terraform/variables.tf` and `terraform/container-registry.tf`; asserts `ecr_repositories` appears and the exact quoted value `"aws-assist-tools"` appears in the declaration file.
- [ ] `tests/test_aws_assist_companion_4_terraform.py`, `test_tools_lifecycle_keeps_newest_10`: reads `terraform/container-registry.tf`; asserts it contains `resource "aws_ecr_lifecycle_policy" "aws_assist_tools"`, `repository = aws_ecr_repository.app["aws-assist-tools"].name`, `countNumber = 10`, and `type = "expire"`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_4_terraform.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Workflow build, deploy and destroy steps
<!-- phase: 3 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_aws_assist_companion_4_workflow.py -->
<!-- frozen: tests/test_pod_inspector_deploy.py, tests/test_litellm_storage.py, tests/test_gco_dev_sweep.py, tests/test_aws_assist_companion_4_deploy.py, tests/test_aws_assist_companion_4_terraform.py -->

**Goal:** `deploy.yaml` builds and pushes the tools image after the UI image, deploys the tools server after the UI, and deletes it directly after the UI load-balancer release, without adding secrets or variables.

**Changes:**
- `.github/workflows/deploy.yaml`, deploy job: immediately after the existing step named `Build and push AWS assist UI image`, add:
```yaml
      - name: Build and push AWS assist tools image
        run: |
          image="$(aws-assist-tools/deploy/build-image.sh)"
          echo "AWS_ASSIST_TOOLS_IMAGE=${image}" >> "$GITHUB_ENV"
        env:
          ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}
          VERSION: ${{ env.VERSION }}
```
- `.github/workflows/deploy.yaml`, deploy job: after the existing step named `Deploy AWS assist UI`, add:
```yaml
      - name: Deploy AWS assist tools
        run: aws-assist-tools/deploy/up.sh
```
- `.github/workflows/deploy.yaml`, destroy job: directly after the existing step named `Delete AWS assist UI (releases its load balancer)`, add:
```yaml
      - name: Delete AWS assist tools
        run: aws-assist-tools/deploy/down.sh
```
Do not rename or reorder any existing step. Do not add any `secrets.*` or `vars.*` reference for `AWS_ASSIST_TOOLS_IMAGE`.
- `tests/test_aws_assist_companion_4_workflow.py`: parse with `yaml.safe_load(Path(".github/workflows/deploy.yaml").read_text())` and inspect `jobs.deploy.steps` and `jobs.destroy.steps`.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_4_workflow.py`, `test_tools_build_step_follows_ui_build_and_writes_env`: asserts `Build and push AWS assist tools image` appears after `Build and push AWS assist UI image`; its `run` contains `aws-assist-tools/deploy/build-image.sh`, `AWS_ASSIST_TOOLS_IMAGE`, and `$GITHUB_ENV`; its serialized step contains neither `secrets.` nor `vars.`.
- [ ] `tests/test_aws_assist_companion_4_workflow.py`, `test_tools_deploy_step_follows_ui_deploy`: asserts `Deploy AWS assist tools` appears after `Deploy AWS assist UI` and its `run` contains `aws-assist-tools/deploy/up.sh`.
- [ ] `tests/test_aws_assist_companion_4_workflow.py`, `test_tools_destroy_step_directly_follows_ui_delete`: asserts the step immediately after `Delete AWS assist UI (releases its load balancer)` is named `Delete AWS assist tools` and its `run` contains `aws-assist-tools/deploy/down.sh`.
- [ ] `tests/test_aws_assist_companion_4_workflow.py`, `test_existing_step_names_and_image_source_unchanged`: asserts the three existing UI step names are present, and the raw workflow contains neither `secrets.AWS_ASSIST_TOOLS_IMAGE` nor `vars.AWS_ASSIST_TOOLS_IMAGE`.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_4_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Settings documentation rows
<!-- phase: 4 -->
<!-- targets: docs/settings.md, tests/test_aws_assist_companion_4_docs.py -->
<!-- frozen: tests/test_aws_assist_companion_3.py, tests/test_aws_assist_companion_4_deploy.py, tests/test_aws_assist_companion_4_terraform.py, tests/test_aws_assist_companion_4_workflow.py -->

**Goal:** `docs/settings.md` has Markdown table rows for the three required settings.

**Changes:**
- `docs/settings.md`: add three Markdown table rows, preserving every existing row and table:
```markdown
| `AWS_ASSIST_URL` | In-cluster AWS assist UI base URL (`http://aws-assist-ui.aws-assist.svc.cluster.local`). |
| `POD_INSPECTOR_URL` | In-cluster pod-inspector base URL (`http://pod-inspector.pod-inspector.svc.cluster.local`). |
| `AWS_ASSIST_TOOLS_IMAGE` | Tools server image reference built by CI (`$ECR_REGISTRY/aws-assist-tools:$VERSION`). |
```
If the existing table has more than two columns, put the name in the first cell and the description in the second, following the file's existing column convention.
- `tests/test_aws_assist_companion_4_docs.py`: read `docs/settings.md`; assert each name appears on a line whose first non-space character is `|`.

**Definition of done:**
- [ ] `tests/test_aws_assist_companion_4_docs.py`, `test_settings_has_tools_rows`: for each of `AWS_ASSIST_URL`, `POD_INSPECTOR_URL`, `AWS_ASSIST_TOOLS_IMAGE`, asserts there is a line with `line.lstrip().startswith("|")` and the name in that line.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_companion_4_docs.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The Dockerfile test is text-only, so a syntactically present but unbuildable Dockerfile could pass the phase; Phase 1 asserts the requirements copy line and exact install/copy/CMD lines to reduce that risk.
- `up.sh` uses `sed` into a temporary manifest; Phase 1's fake `kubectl` test catches a failure to replace `__IMAGE__` or to print only the address.
- The Terraform checks are text-level and do not run `terraform validate`; Phase 2 catches the required repository string, explicit tools lifecycle resource, `countNumber = 10`, and `expire` action, but not provider-level validity.
- The workflow tests parse YAML rather than run Actions; Phase 3 catches the required step names, order, commands and absence of new `secrets.*`/`vars.*` in the new steps.
- Adding README/settings rows could break an existing content-pinning test; Phase 1 and Phase 4 keep existing files' required content and the final full-suite run catches any unforeseen pin.

## Open questions
- Service type: assumed `LoadBalancer` as approved in the spec, so the README's NLB route is real.
- Env keys: assumed `ASSIST_UI_TOKEN` from Secret `aws-assist-ui` key `token` and `INSPECTOR_TOKEN` from Secret `pod-inspector` key `token`, matching `server.py`.
- Destroy step name: assumed `Delete AWS assist tools`, with existing step names unchanged.
- Manifest labels: assumed `app: aws-assist-tools`; the test asserts the Service selector equals the Deployment pod labels rather than pinning an unapproved label.
- `up.sh` substitution: assumed `sed` into a temporary manifest; the test asserts applied manifest content, not the substitution tool.
- `down.sh` flags: assumed `--ignore-not-found` is acceptable; the test asserts the manifest target and flag.
- NLB hostname: assumed no literal hostname is checked in; the README tells the reader to obtain it from the Service.
- Terraform `ecr_repositories` location: the spec names `terraform/variables.tf`, while the facts name `terraform/container-registry.tf`; the plan targets both and instructs the builder to add the value once to the real declaration.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/051-aws-assist-companion-piece-4-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/051-aws-assist-companion-piece-4-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

