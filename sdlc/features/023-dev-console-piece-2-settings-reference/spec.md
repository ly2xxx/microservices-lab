<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/dev-console-settings.md#rules-for-every-piece,docs/dev-console-settings.md#facts-the-plan-must-not-guess,docs/dev-console-settings.md#done,docs/dev-console-settings.md#piece-2@7a1f2db -->
## Summary
Adds a single settings reference at `docs/settings.md` covering every GitHub secret, GitHub variable, Terraform variable, service environment setting, and gco dev instance setting, with required status, default, users, and purpose. Links it from the README prerequisites and LiteLLM console doc, and adds an offline pytest check that keeps the page complete as the referenced files change.

## Behaviour

1. Given `docs/settings.md`, when it is read, then it contains the sections `## GitHub secrets`, `## GitHub variables`, `## Terraform variables`, `## Service environment`, and `## gco dev instance settings`, and each section has a Markdown table with header cells `Name`, `Required`, `Default`, `Used by`, and `What it does`.
2. Given `docs/settings.md`, when text before the first `## GitHub secrets` heading is read, then it explains where to set repository secrets, repository variables, GitHub Environments overriding them, and `terraform.tfvars`.
3. Given `docs/settings.md`, when text before the first `## GitHub secrets` heading is read, then it states that secrets are write-only.
4. Given `.github/workflows/*.y*ml`, when every `secrets.X` and `vars.X` expression is collected, then each name `X` appears in `docs/settings.md` as `` `X` ``.
5. Given `terraform/*.tf`, when every `variable "x"` declaration is collected, then each name `x` appears in `docs/settings.md` as `` `x` ``.
6. Given `kubernetes/deploy.yaml`, when every environment name in every container is collected, then each name appears in `docs/settings.md` as `` `name` ``.
7. Given `scripts/gco-dev-up.sh`, when every `secrets_toml` key is collected, then each key appears in `docs/settings.md` as `` `key` ``.
8. Given `DEPLOY_PROFILE`, when `docs/settings.md` is read, then it has a row for `` `DEPLOY_PROFILE` ``.
9. Given `AWS_REGION`, `EKS_CLUSTER_NAME`, `S3_AWS_REGION`, `S3_BUCKET`, and `S3_KEY_PREFIX`, when their rows in `docs/settings.md` are read, then each states that it may be a variable or a secret.
10. Given a data row in any of the five tables in `docs/settings.md`, when its `Required` cell is parsed, then the value is `yes`, `no`, or starts with `for ` followed by a non-empty feature description.
11. Given a data row in any of the five tables in `docs/settings.md`, when its `Used by` cell is parsed as comma-separated names, then every name is one of `infrastructure`, `deploy`, `video-streaming`, `s3-storage`, `db`, `litellm`, `gco-dev`, or `sdlc`.
12. Given a data row in any of the five tables in `docs/settings.md`, when it is parsed, then it has five cells and its `Name` cell contains a backticked setting name.
13. Given `README.md`, when the `## Prerequisites` section is read, then it contains a Markdown link whose target is `docs/settings.md`.
14. Given `docs/litellm-console.md`, when it is read, then it contains a Markdown link whose target is `docs/settings.md`.
15. Given a watched source file contains no matching setting expression, when `tests/test_settings_doc.py` scans it, then no setting name is required from that file and the test still passes.
16. Given any watched source name is absent from `docs/settings.md` as a backticked name, when `tests/test_settings_doc.py` runs, then the test fails.
17. Given the repository with no network access, no secrets, and no cluster, when `tests/test_settings_doc.py` runs, then it reads only local repository files as text and completes without external steps.
18. Given the existing test suite, when it runs after this change, then it still passes.

## Interfaces

### `docs/settings.md` (new)
Markdown file containing exactly these sections, in this order:
- `## GitHub secrets`
- `## GitHub variables`
- `## Terraform variables`
- `## Service environment`
- `## gco dev instance settings`

Each section uses a Markdown table with these header cells:
`Name | Required | Default | Used by | What it does`

Before `## GitHub secrets`, include the short intro required by Behaviour criteria 2 and 3.

Rows must cover every name found by the test scans in:
- `.github/workflows/*.y*ml` for `secrets.X` and `vars.X`
- `terraform/*.tf` for `variable "x"`
- `kubernetes/deploy.yaml` for container environment names
- `scripts/gco-dev-up.sh` for `secrets_toml` keys

Rows must include `` `DEPLOY_PROFILE` `` and the variable-or-secret names `` `AWS_REGION` ``, `` `EKS_CLUSTER_NAME` ``, `` `S3_AWS_REGION` ``, `` `S3_BUCKET` ``, and `` `S3_KEY_PREFIX` ``.

`Required` values are exactly `yes`, `no`, or `for <feature>`.
`Used by` values are comma-separated names drawn only from `infrastructure`, `deploy`, `video-streaming`, `s3-storage`, `db`, `litellm`, `gco-dev`, and `sdlc`.

### `README.md`
Add a Markdown link whose target is `docs/settings.md` inside the `## Prerequisites` section.

### `docs/litellm-console.md`
Add a Markdown link whose target is `docs/settings.md`.

### `tests/test_settings_doc.py` (new)
Pytest module that reads the local files above as text and asserts Behaviour criteria 4 through 17. No production code functions, classes, routes, CLI parameters, workflow inputs, Terraform variables, Kubernetes environment names, or gco dev script settings are added or changed.

## Out of scope
Changing, renaming, or adding any secret, variable, Terraform input, Kubernetes environment value, workflow behaviour, or gco dev script behaviour. Storing or printing secret values. TLS or a domain name. Authentication in front of LiteLLM. Terraform changes. Changing the AWS Load Balancer Controller or `kubernetes/litellm-ui.yaml` annotations. gco code.

## Open questions
None
