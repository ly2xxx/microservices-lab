<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/dev-console-settings.md#rules-for-every-piece,docs/dev-console-settings.md#facts-the-plan-must-not-guess,docs/dev-console-settings.md#done,docs/dev-console-settings.md#piece-2@43765cc -->
# Intent: Settings reference for the dev console

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Developers and operators configuring the lab must find each secret, variable, Terraform input, service environment setting, and gco dev instance setting by reading workflows, Terraform files, Kubernetes manifests and scripts. This costs time and causes avoidable misconfiguration, especially around whether a value is a secret or a variable and whether it is required.

## Outcome
A single settings reference in `docs/settings.md` tells a developer every secret, variable and setting, whether it is required, its default, who uses it and what it does. It explains where each kind is set and that secrets are write-only, and it is linked from the README and the LiteLLM console doc. Tests keep the page complete as workflows, Terraform, manifests and gco dev scripts change.

## Done when
- `docs/settings.md` exists with the sections `## GitHub secrets`, `## GitHub variables`, `## Terraform variables`, `## Service environment`, and `## gco dev instance settings`, each a table with `Name | Required | Default | Used by | What it does`; rows include `DEPLOY_PROFILE`, names that may be a variable or a secret say so, `Required` is `yes`, `no`, or `for <feature>`, and `Used by` names only `infrastructure`, `deploy`, `video-streaming`, `s3-storage`, `db`, `litellm`, `gco-dev`, or `sdlc`.
- `docs/settings.md` opens with a short intro explaining where to set each kind: repository secrets and variables, GitHub Environments overriding them, and `terraform.tfvars`; it also states that secrets are write-only.
- `README.md` links to `docs/settings.md` from `## Prerequisites`, and `docs/litellm-console.md` links to it.
- `tests/test_settings_doc.py` verifies that every `secrets.X` and `vars.X` in `.github/workflows/*.y*ml`, every `variable "x"` in `terraform/*.tf`, every env name in `kubernetes/deploy.yaml` containers, and every `secrets_toml` key in `scripts/gco-dev-up.sh` appears in `docs/settings.md` as `` `X` ``; every table row has an allowed `Required` value; and the README links to `docs/settings.md`.
- The existing tests still pass.

## Not in scope
Changing, renaming or adding any secret, variable, Terraform input, Kubernetes environment value, workflow behaviour or gco dev script behaviour; storing or printing secret values. Also out of scope: TLS or a domain name, authentication in front of LiteLLM, Terraform changes, changing the AWS Load Balancer Controller or `kubernetes/litellm-ui.yaml` annotations, and gco code.

## Open questions
None

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/dev-console-settings.md#rules-for-every-piece`
- `docs/dev-console-settings.md#facts-the-plan-must-not-guess`
- `docs/dev-console-settings.md#done`
- `docs/dev-console-settings.md#piece-2`

