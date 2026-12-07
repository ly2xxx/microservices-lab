# Dev console and settings reference

Two things, in 2 pieces, in order, in `ly2xxx/microservices-lab`; every piece merges into
`epic/dev-console-settings`. First, the LiteLLM admin console of a **dev** deployment opens to any machine on the
internet over HTTP with no setup, says so loudly, and stays configurable (restricted or off) — and a
**production** deployment fails closed. Today an unset `LITELLM_UI_ALLOWED_CIDRS` deletes the console on every
run and `0.0.0.0/0` is refused. Second, `docs/settings.md` lists every secret, variable and setting the repository
uses, kept complete by a test as the lab grows.

## Rules for every piece

- **One place decides.** `scripts/litellm-up.sh` resolves the console's access from two settings that both
  callers pass: `DEPLOY_PROFILE` (`dev` when unset or empty, or `production`) and `LITELLM_UI_ALLOWED_CIDRS`.
  The workflows never compute defaults.
- **Behaviour** (`LITELLM_UI_ALLOWED_CIDRS` → dev / production):
  not set or blank → open to `0.0.0.0/0` with a warning / console removed;
  `off` → removed / removed;
  CIDR list → restricted / restricted;
  exactly `0.0.0.0/0` (alone or in the list) → open with a warning / refused (exit 2).
  Any other `/0`, malformed or leading-zero entry → refused (exit 2) in both. Another `DEPLOY_PROFILE` value →
  exit 2 (`DEPLOY_PROFILE must be dev or production`). All checks happen before any `kubectl` call.
- **Open is announced**, never silent: the script prints a GitHub `::warning::` line and, when
  `GITHUB_STEP_SUMMARY` is set, appends a warning line after the console URL. It never prints a secret.
- **Tests**: pytest, no network, no cluster; scripts run with fake `kubectl` on `PATH`; workflows and docs are
  read as text. Existing tests change only where a piece says so.
- **Never in scope**: TLS or a domain name, authentication in front of LiteLLM, Terraform changes, changing
  the AWS Load Balancer Controller or `kubernetes/litellm-ui.yaml`'s annotations, gco code.

## Facts the plan must not guess

Read from the code on 2026-12-07. Use these exactly.

- `scripts/litellm-up.sh`: `parse_ui_cidrs()` fills the array `UI_CIDRS` from `LITELLM_UI_ALLOWED_CIDRS` (comma
  list, `trim_cidr` each, regex `^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$`, any `/0` refused, octets
  with a leading zero or > 255 refused, messages start `LITELLM_UI_ALLOWED_CIDRS …`, `exit 2`); it runs before any
  kubectl call. `apply_or_delete_ui()` runs last: empty `UI_CIDRS` → `kubectl delete service,networkpolicy
  litellm-ui -n llm --ignore-not-found`; otherwise `render_ui_manifest | kubectl apply -f -`, then
  `wait_for_ui_hostname` and prints `LiteLLM console: http://<host>/ui`, also appended to `$GITHUB_STEP_SUMMARY`
  when set. The rendered Service has `loadBalancerSourceRanges` and the NetworkPolicy one `ipBlock` per CIDR.
- Callers: `.github/workflows/deploy.yaml` step `Deploy LiteLLM gateway` (skips when `LITELLM_MASTER_KEY` is
  empty) and `.github/workflows/gco-dev.yaml` step `Deploy LiteLLM gateway`; both pass
  `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` in the step `env:`.
- Tests that pin today's behaviour: `tests/test_litellm_ui.py` (`test_script_deletes_ui_when_cidrs_unset_or_empty`,
  `test_script_rejects_malformed_or_open_cidrs` with `0.0.0.0/0` cases, `test_deploy_workflow_passes_ui_cidrs`,
  `test_gco_dev_workflow_passes_ui_cidrs`, and the README test expecting `empty` and `0.0.0.0/0`);
  `tests/test_litellm_gateway.py::test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` (exactly
  13 kubectl calls, the UI delete last) and `tests/test_litellm_db.py::test_script_orders_storage_database_and_litellm`
  (UI delete last). Those two modules' script helpers clear `LITELLM_UI_ALLOWED_CIDRS` from the environment.
  `tests/test_gco_dev_workflow.py::test_secrets_expressions_are_only_in_env_blocks` allows only named secrets.
- The console is served by the AWS Load Balancer Controller (installed by deploy step `Install AWS Load Balancer
  Controller`) as an internet-facing NLB; `externalTrafficPolicy: Local` keeps client addresses.
- Workflows read these today (file: names). `deploy.yaml`: secrets `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
  `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`; vars-or-secrets `AWS_REGION` (default `eu-west-1`),
  `EKS_CLUSTER_NAME` (`flixtube`), `S3_AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`; vars `FREE_TIER_ONLY` (`true`),
  `LITELLM_UI_ALLOWED_CIDRS`. `gco-dev.yaml`: AWS and cluster as above, secrets `GCO_DEV_ADMIN_TOKEN`,
  `GCO_OLLAMA_API_KEY`, `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, `GCO_LEAGUE_UPLOAD_CODE`; vars
  `GCO_OLLAMA_MODEL`, `LITELLM_UI_ALLOWED_CIDRS`. `gco-dev-sweep.yaml`: AWS and cluster. `sdlc.yml`: secrets
  `OLLAMA_API_KEY`, `LLM_API_KEY`, `SDLC_PR_TOKEN`; vars `OLLAMA_MODEL`, `OLLAMA_THINK`, `OLLAMA_HOST`.
  Terraform variables (`terraform/variables.tf`): `app_name`, `aws_region`, `kubernetes_version`,
  `ecr_repositories`, `node_instance_type`, `node_count`, `node_min_count`, `node_max_count`. Service env
  (`kubernetes/deploy.yaml`): s3-storage `PORT`, `AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`, `CB_FAILURE_THRESHOLD`;
  video-streaming `PORT`, `DBHOST`, `DBNAME`, `VIDEO_STORAGE_HOST`, `VIDEO_STORAGE_PORT`. gco dev `secrets.toml`
  (`scripts/gco-dev-up.sh`): `ADMIN_TOKEN`, `OLLAMA_API_KEY`, `OLLAMA_MODEL`, `LITELLM_API_KEY`, `LITELLM_BASE_URL`,
  `GCO_CHECKPOINT_DB_URL`, `LEAGUE_UPLOAD_CODE`.

## Done

- Piece 1 (#170): `scripts/litellm-up.sh` resolves the console from `DEPLOY_PROFILE` (`dev` default, `production`)
  and `LITELLM_UI_ALLOWED_CIDRS` per the table (`parse_ui_cidrs`, `ui_is_public`, `UI_PUBLIC_WARNING`,
  `UI_SUMMARY_WARNING`); both `Deploy LiteLLM gateway` steps pass `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`;
  the script and manifest headers and README `## LiteLLM console` carry the table. Tests: `tests/test_litellm_ui.py`;
  the gateway and DB tests run with `LITELLM_UI_ALLOWED_CIDRS=off`. Also fixed on the epic branch:
  `tests/test_aws_load_balancer_controller.py` (#167) and the SIGPIPE flake in `tests/test_gco_dev_llm.py` (#168);
  the whole Python suite passes (468).
- Piece 2 (#174): `docs/settings.md` (five tables: GitHub secrets, GitHub variables, Terraform variables, Service
  environment, gco dev instance settings) linked from README `## Prerequisites` and `docs/litellm-console.md`;
  `tests/test_settings_doc.py` fails when a workflow, Terraform, `kubernetes/deploy.yaml` or `gco-dev-up.sh` reads
  a name the page doesn't list.

## Piece 1: An open dev console, a closed production one

Any machine reaches a dev deployment's console at `http://<host>/ui` with nothing to configure.

- `scripts/litellm-up.sh`: read `DEPLOY_PROFILE` (validated as above) and resolve `UI_CIDRS` per the table:
  `off` (exactly, after trimming) → empty; blank in dev → `0.0.0.0/0`; blank in production → empty; `0.0.0.0/0` in
  the list → in dev the whole list becomes just `0.0.0.0/0`, in production exit 2 with
  `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production`.
- When open: print `::warning title=LiteLLM console is public::The LiteLLM console is open to the internet
  (0.0.0.0/0, DEPLOY_PROFILE=dev) over plain HTTP. Set LITELLM_UI_ALLOWED_CIDRS to CIDRs to restrict it, or off to
  remove it.` before the first kubectl call; after the console line, append to the summary
  `⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP.`
- Both `Deploy LiteLLM gateway` steps pass `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}` in `env:`.
- Update the header comments of `scripts/litellm-up.sh` and `kubernetes/litellm-ui.yaml`, and README
  `## LiteLLM console` (the table, the warning, how to restrict or remove, production fails closed).
- Tests: extend `tests/test_litellm_ui.py` (each table row, the warning, the summary line, invalid profile,
  callers pass `DEPLOY_PROFILE`); update the pinned tests listed in the Facts. The two other modules' helpers
  set `LITELLM_UI_ALLOWED_CIDRS=off` so their call sequences stay.

## Piece 2: docs/settings.md lists every setting

One page tells a developer every secret, variable and setting, whether it is required, and who uses it.

- `docs/settings.md` with sections `## GitHub secrets`, `## GitHub variables`, `## Terraform variables`,
  `## Service environment`, `## gco dev instance settings`, each a table: `Name | Required | Default | Used by |
  What it does`. `Required` is `yes`, `no`, or `for <feature>` (e.g. `for the LiteLLM gateway`). `Used by` names
  modules from: `infrastructure` (Terraform, EKS, ECR), `deploy`, `video-streaming`, `s3-storage`, `db`, `litellm`,
  `gco-dev`, `sdlc`. Names that may be a variable or a secret say so. Include `DEPLOY_PROFILE`.
- A short intro: where to set each kind (repository secrets and variables, GitHub Environments overriding them,
  `terraform.tfvars`), and that secrets are write-only.
- README links to it from `## Prerequisites`; `docs/litellm-console.md` links to it.
- Tests `tests/test_settings_doc.py`: every `secrets.X` and `vars.X` in `.github/workflows/*.y*ml`, every
  `variable "x"` in `terraform/*.tf`, every env name in `kubernetes/deploy.yaml` containers, and every
  `secrets_toml` key in `scripts/gco-dev-up.sh` appears in `docs/settings.md` as `` `X` ``; each table row has a
  `Required` value from the allowed set; README links to `docs/settings.md`.
