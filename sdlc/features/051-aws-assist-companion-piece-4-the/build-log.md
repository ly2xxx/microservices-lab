# Build log: 051 aws-assist-companion-piece-4-the

## Phase 1: Image, manifest, deploy scripts and README
**Status:** done. **Files:** `aws-assist-tools/Dockerfile` (new), `.dockerignore`, `aws-assist-tools/deploy/build-image.sh` (new), `aws-assist-tools/deploy/aws-assist-tools.yaml` (new), `aws-assist-tools/deploy/up.sh` (new), `aws-assist-tools/deploy/down.sh` (new), `aws-assist-tools/README.md`, `tests/test_aws_assist_companion_4_deploy.py` (new).

Packed the existing tools server as `python:3.13.18-slim` with its pinned requirements, allowed `aws-assist-tools/` through
the Docker context, added the Deployment and LoadBalancer Service (`aws-assist`, 80 -> 8080, the two existing Secrets,
non-root read-only container), the build/up/down scripts, and the README's cluster section with the in-cluster address,
the port-forward, the NLB hostname lookup and the `claude mcp add --transport http` command. The new test file checks the
Dockerfile and manifest text and drives the scripts with fake `docker` and `kubectl` executables on `PATH`.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_4_deploy.py -v` -> 8 passed, 3 failed locally: Windows resolves a
  bare `bash` to `C:\Windows\System32\bash.exe` (WSL), not Git Bash, so the three script cases ran under WSL. The same
  cases pass through Git Bash (`C:\Program Files\Git\bin\bash.exe`), which was how they were checked: all 11 cases,
  including both `test_build_image_missing_env` parameters, passed. The Phase check on ubuntu is authoritative.

Deviations:

- The manifest test parses the YAML as text with `re`, not with `yaml.safe_load_all`: PyYAML is not installed by the
  pipeline, which `tests/test_aws_assist_ui_deploy.py` already records ("PyYAML isn't on every runner").
- The tests run the scripts as `bash <script>`, the convention of the existing deploy tests, instead of executing them
  directly: a shebang script is not executable on Windows.
- The fake `docker` appends one tab-separated argument line per call (no JSON), which the test splits back into argv.
- `runAsNonRoot: true` is on the container security context as well as the pod's, so the container-level claim the
  document makes holds; the Service selector equals the Deployment's pod labels.

## Phase 2: Terraform ECR repository and lifecycle
**Status:** done. **Files:** `terraform/variables.tf`, `terraform/container-registry.tf`,
`tests/test_aws_assist_companion_4_terraform.py` (new).

Added `"aws-assist-tools"` to `ecr_repositories` (the real declaration is `terraform/variables.tf`) and a dedicated
`aws_ecr_lifecycle_policy.aws_assist_tools` keeping the newest 10 images. The existing `gco` and `aws_assist_ui`
policies are explicit resources, not a `for_each`, so nothing had to be excluded.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_4_terraform.py -v` -> 2 passed.

Deviations: none.

## Phase 3: Workflow build, deploy and destroy steps
**Status:** done. **Files:** `.github/workflows/deploy.yaml`, `tests/test_aws_assist_companion_4_workflow.py` (new).

Added `Build and push AWS assist tools image` directly after the UI image build (it writes `AWS_ASSIST_TOOLS_IMAGE` to
`$GITHUB_ENV`), `Deploy AWS assist tools` directly after `Deploy AWS assist UI`, and `Delete AWS assist tools` directly
after `Delete AWS assist UI (releases its load balancer)`. No step was renamed or reordered, and no new secret or
variable is referenced.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_4_workflow.py -v` -> 4 passed.
- The workflow parses as YAML (checked locally with PyYAML, not a test dependency): four jobs, 25 deploy steps.

Deviations:

- The workflow test locates steps by name as text instead of `yaml.safe_load`, because PyYAML is not installed by the
  pipeline. The plan's `env.VERSION` reference is right: the workflow's top-level `env` defines it as `${{ github.sha }}`.

## Phase 4: Settings documentation rows
**Status:** done. **Files:** `docs/settings.md`, `tests/test_aws_assist_companion_4_docs.py` (new).

Added `AWS_ASSIST_URL` and `POD_INSPECTOR_URL` rows to `docs/settings.md`'s "Service environment" table, an
`AWS_ASSIST_TOOLS_IMAGE` row (the deploy workflow's image reference for `up.sh`), and extended the existing
`ASSIST_UI_TOKEN` and `INSPECTOR_TOKEN` rows' "Used by" to `aws-assist-tools` (the tools server reads the same two
Secret keys as its admin passwords) instead of duplicating them.

Commands and results:

- `python -m pytest tests/test_aws_assist_companion_4_docs.py -v` -> 1 passed.

Deviations:

- The existing table has five columns (Name, Required, Default, Used by, What it does), so each new row follows that
  convention rather than the plan's two-cell form, as the document's rules ask. The two token rows were edited in place
  instead of duplicated. A first attempt named the test `tests/test_aws_assist_companion_4_settings.py`; the Phase check
  failed on the plan's Verify path, and the phase's test is now the planned `tests/test_aws_assist_companion_4_docs.py`
  with `test_settings_has_tools_rows`, covering `AWS_ASSIST_URL`, `POD_INSPECTOR_URL` and `AWS_ASSIST_TOOLS_IMAGE`.
