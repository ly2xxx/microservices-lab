<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/dev-console-settings.md#rules-for-every-piece,docs/dev-console-settings.md#facts-the-plan-must-not-guess,docs/dev-console-settings.md#done,docs/dev-console-settings.md#piece-2@31b1b9b -->
## Approach
The smallest change is to add one complete `docs/settings.md` with the five required tables and intro, link it from `README.md` and `docs/litellm-console.md`, and add one offline pytest module that scans the local workflow, Terraform, Kubernetes, script, README and doc files as text and validates every watched name and table row. No production source, workflow, Terraform, manifest or script behaviour changes.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `docs/settings.md` exists with the sections `## GitHub secrets`, `## GitHub variables`, `## Terraform variables`, `## Service environment`, and `## gco dev instance settings`, each a table with `Name | Required | Default | Used by | What it does`; rows include `DEPLOY_PROFILE`, names that may be a variable or a secret say so, `Required` is `yes`, `no`, or `for <feature>`, and `Used by` names only `infrastructure`, `deploy`, `video-streaming`, `s3-storage`, `db`, `litellm`, `gco-dev`, or `sdlc`. | 1, 8, 9, 10, 11, 12 | 1 |
| `docs/settings.md` opens with a short intro explaining where to set each kind: repository secrets and variables, GitHub Environments overriding them, and `terraform.tfvars`; it also states that secrets are write-only. | 2, 3 | 1 |
| `README.md` links to `docs/settings.md` from `## Prerequisites`, and `docs/litellm-console.md` links to it. | 13, 14 | 1 |
| `tests/test_settings_doc.py` verifies that every `secrets.X` and `vars.X` in `.github/workflows/*.y*ml`, every `variable "x"` in `terraform/*.tf`, every env name in `kubernetes/deploy.yaml` containers, and every `secrets_toml` key in `scripts/gco-dev-up.sh` appears in `docs/settings.md` as `` `X` ``; every table row has an allowed `Required` value; and the README links to `docs/settings.md`. | 4, 5, 6, 7, 10, 11, 12, 13, 15, 16, 17 | 1 |
| The existing tests still pass. | 18 | 1 |

## Phase 1: Settings reference, links, and completeness test
<!-- phase: 1 -->
<!-- targets: docs/settings.md, README.md, docs/litellm-console.md, tests/test_settings_doc.py -->
<!-- frozen: .github/workflows/*.y*ml, terraform/*.tf, kubernetes/deploy.yaml, scripts/gco-dev-up.sh, tests/test_readme_personal_instances.py, tests/test_litellm_ui.py, tests/test_litellm_gateway.py, tests/test_litellm_db.py, tests/test_gco_dev_workflow.py, tests/test_deploy_workflow.py -->

**Goal:** Add a complete settings page, link it from the README and LiteLLM console doc, and add an offline pytest that fails when any watched setting name is missing or a table row is invalid.

**Changes:**
- `docs/settings.md`: create it with this opening text before the first `## GitHub secrets` heading:
  - A title such as `# Settings reference`.
  - One short intro that explicitly says repository secrets and repository variables are set in GitHub `Settings -> Secrets and variables -> Actions`, GitHub Environments can override them for jobs that name an environment, Terraform inputs are set in `terraform.tfvars` or with `-var`, and secrets are write-only (`Secrets are write-only`).
  - The five headings exactly in this order: `## GitHub secrets`, `## GitHub variables`, `## Terraform variables`, `## Service environment`, `## gco dev instance settings`.
  - In every section, one Markdown table whose header row is exactly `| Name | Required | Default | Used by | What it does |`, followed by a `| :-- | :-- | :-- | :-- | :-- |` separator.
  - Every `Name` cell contains exactly one backticked setting name, e.g. `` `AWS_REGION` ``.
  - Every `Used by` cell contains only comma-separated names from `infrastructure`, `deploy`, `video-streaming`, `s3-storage`, `db`, `litellm`, `gco-dev`, `sdlc`.
  - Every `Required` cell is `yes`, `no`, or `for <non-empty feature description>`.

  Write these rows, using these exact names and allowed values:

  `## GitHub secrets`:
  - `` `AWS_ACCESS_KEY_ID` `` | `yes` | `none` | `deploy, gco-dev` | AWS access key id used by Terraform, EKS and ECR steps.
  - `` `AWS_SECRET_ACCESS_KEY` `` | `yes` | `none` | `deploy, gco-dev` | AWS secret access key used by Terraform, EKS and ECR steps.
  - `` `LITELLM_MASTER_KEY` `` | `for the LiteLLM gateway` | `none` | `deploy, litellm, gco-dev` | LiteLLM master/admin key; the deploy gateway step skips when it is empty.
  - `` `LITELLM_OLLAMA_API_KEY` `` | `no` | `none` | `deploy, litellm, gco-dev` | Ollama Cloud key used by LiteLLM model configuration.
  - `` `GCO_DEV_ADMIN_TOKEN` `` | `for gco-dev` | `none` | `gco-dev` | Admin token written into a gco dev instance `secrets.toml`.
  - `` `GCO_OLLAMA_API_KEY` `` | `no` | `none` | `gco-dev` | Optional Ollama key for a gco dev instance.
  - `` `GCO_LEAGUE_UPLOAD_CODE` `` | `no` | `none` | `gco-dev` | Optional scorecard league upload code for gco.
  - `` `OLLAMA_API_KEY` `` | `for sdlc` | `none` | `sdlc` | Ollama Cloud API key for the SDLC pipeline.
  - `` `LLM_API_KEY` `` | `no` | `none` | `sdlc` | Optional gateway or model-provider key for the SDLC pipeline.
  - `` `SDLC_PR_TOKEN` `` | `no` | `none` | `sdlc` | Optional token that lets the SDLC pipeline open or approve pull requests.

  `## GitHub variables`:
  - `` `AWS_REGION` `` | `no` | `eu-west-1` | `deploy, gco-dev` | May be a variable or a secret. AWS region for EKS, ECR and S3.
  - `` `EKS_CLUSTER_NAME` `` | `no` | `flixtube` | `deploy, gco-dev` | May be a variable or a secret. EKS cluster name.
  - `` `S3_AWS_REGION` `` | `for s3-storage` | `none` | `deploy, s3-storage` | May be a variable or a secret. AWS region of the S3 bucket.
  - `` `S3_BUCKET` `` | `for s3-storage` | `none` | `deploy, s3-storage` | May be a variable or a secret. S3 bucket containing videos.
  - `` `S3_KEY_PREFIX` `` | `no` | `none` | `deploy, s3-storage` | May be a variable or a secret. Key prefix for S3 objects.
  - `` `FREE_TIER_ONLY` `` | `no` | `true` | `deploy, litellm` | Limits LiteLLM model configuration to free-tier models.
  - `` `LITELLM_UI_ALLOWED_CIDRS` `` | `no` | `blank` | `deploy, litellm, gco-dev` | CIDR allowlist or `off` for the LiteLLM console; blank opens in dev and fails closed in production.
  - `` `DEPLOY_PROFILE` `` | `no` | `dev` | `deploy, litellm, gco-dev` | Selects `dev` or `production` behaviour for the LiteLLM console.
  - `` `GCO_OLLAMA_MODEL` `` | `no` | `none` | `gco-dev` | Ollama model name for a gco dev instance.
  - `` `OLLAMA_MODEL` `` | `no` | `pipeline default` | `sdlc` | Ollama model used by the SDLC pipeline.
  - `` `OLLAMA_THINK` `` | `no` | `none` | `sdlc` | Thinking setting passed to SDLC Ollama calls.
  - `` `OLLAMA_HOST` `` | `no` | `https://ollama.com` | `sdlc` | Ollama API host for SDLC; empty uses `https://ollama.com`.

  `## Terraform variables`:
  - `` `app_name` `` | `no` | `flixtube` | `infrastructure` | Name used for the ECR repository, EKS cluster and related IAM roles.
  - `` `aws_region` `` | `no` | `eu-west-1` | `infrastructure` | AWS region in which to create infrastructure.
  - `` `kubernetes_version` `` | `no` | `1.37` | `infrastructure` | EKS minor version.
  - `` `ecr_repositories` `` | `no` | `["video-streaming", "s3-storage", "gco"]` | `infrastructure` | ECR repositories to create.
  - `` `node_instance_type` `` | `no` | `c7i-flex.large` | `infrastructure` | EC2 instance type for the default node group.
  - `` `node_count` `` | `no` | `1` | `infrastructure` | Desired initial node count.
  - `` `node_min_count` `` | `no` | `1` | `infrastructure` | Minimum node count.
  - `` `node_max_count` `` | `no` | `3` | `infrastructure` | Maximum node count and cost cap.

  `## Service environment`:
  - `` `PORT` `` | `yes` | `set in manifest` | `video-streaming, s3-storage` | Container listen port.
  - `` `AWS_REGION` `` | `yes` | `from workflow setting` | `s3-storage` | May be a variable or a secret. S3 region passed to s3-storage.
  - `` `S3_BUCKET` `` | `yes` | `from workflow setting` | `s3-storage` | May be a variable or a secret. S3 bucket passed to s3-storage.
  - `` `S3_KEY_PREFIX` `` | `no` | `from workflow setting` | `s3-storage` | May be a variable or a secret. S3 key prefix passed to s3-storage.
  - `` `CB_FAILURE_THRESHOLD` `` | `no` | `set in manifest` | `s3-storage` | Circuit-breaker failure threshold.
  - `` `DBHOST` `` | `yes` | `set in manifest` | `video-streaming` | Mongo host used by video-streaming.
  - `` `DBNAME` `` | `yes` | `set in manifest` | `video-streaming` | Mongo database name used by video-streaming.
  - `` `VIDEO_STORAGE_HOST` `` | `yes` | `set in manifest` | `video-streaming` | Storage service host used by video-streaming.
  - `` `VIDEO_STORAGE_PORT` `` | `yes` | `set in manifest` | `video-streaming` | Storage service port used by video-streaming.

  `## gco dev instance settings`:
  - `` `ADMIN_TOKEN` `` | `yes` | `none` | `gco-dev` | Required admin token in the gco dev `secrets.toml`.
  - `` `OLLAMA_API_KEY` `` | `no` | `none` | `gco-dev` | Optional Ollama key in the gco dev `secrets.toml`.
  - `` `OLLAMA_MODEL` `` | `no` | `none` | `gco-dev` | Optional Ollama model name in the gco dev `secrets.toml`.
  - `` `LITELLM_API_KEY` `` | `no` | `none` | `gco-dev` | Optional LiteLLM API key for gco.
  - `` `LITELLM_BASE_URL` `` | `no` | `none` | `gco-dev` | Optional LiteLLM base URL for gco.
  - `` `GCO_CHECKPOINT_DB_URL` `` | `no` | `none` | `gco-dev` | Optional checkpoint database URL for gco scorecard.
  - `` `LEAGUE_UPLOAD_CODE` `` | `no` | `none` | `gco-dev` | Optional league upload code; enables upload when set.

- `README.md`: inside the existing `## Prerequisites` section only, add one sentence containing a Markdown link to `docs/settings.md`, e.g. `See the [settings reference](docs/settings.md) for every secret, variable and setting used by the lab.` Do not move or remove existing prerequisite text.

- `docs/litellm-console.md`: add one sentence containing a Markdown link whose target is exactly `docs/settings.md`, e.g. `See the [settings reference](docs/settings.md) for every secret and variable used by the console and the rest of the lab.`

- `tests/test_settings_doc.py`: create a pytest module with no dependencies beyond `pytest` and the standard library. Use these constants and helpers exactly:
  - `ROOT = Path(__file__).resolve().parents[1]`
  - `SETTINGS = ROOT / "docs/settings.md"`
  - `WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))`
  - `TERRAFORM = sorted((ROOT / "terraform").glob("*.tf"))`
  - `DEPLOY_YAML = ROOT / "kubernetes" / "deploy.yaml"`
  - `GCO_UP = ROOT / "scripts" / "gco-dev-up.sh"`
  - `README = ROOT / "README.md"`
  - `LITELLM_DOC = ROOT / "docs" / "litellm-console.md"`
  - `SECTIONS = ["GitHub secrets", "GitHub variables", "Terraform variables", "Service environment", "gco dev instance settings"]`
  - `HEADER = ["Name", "Required", "Default", "Used by", "What it does"]`
  - `ALLOWED_USERS = {"infrastructure", "deploy", "video-streaming", "s3-storage", "db", "litellm", "gco-dev", "sdlc"}`
  - `def _read(path: Path) -> str: return path.read_text(encoding="utf-8")`
  - `def _section_text(text: str, heading: str) -> str`: return the text from the line exactly matching `## <heading>` up to the next `## ` heading or end of text.
  - `def _table_rows(text: str, section: str) -> list[list[str]]`: find the first pipe table in `_section_text(text, section)`; split each pipe line on `|`, strip outer empty cells and whitespace; assert every table line has five cells; skip the header row and any separator row whose cells match `:?-{3,}:?`; return data rows as lists of five strings.
  - `def _documented_names(text: str) -> set[str]`: over all rows from all `SECTIONS`, use `re.search(r"`([A-Za-z_][A-Za-z0-9_]*)`", row[0])` and collect group 1; assert each Name cell has a backticked name.
  - `def _workflow_names_from_text(text: str) -> set[str]: return set(re.findall(r"\b(?:secrets|vars)\.([A-Za-z_][A-Za-z0-9_]*)", text))`
  - `def _terraform_names_from_text(text: str) -> set[str]: return set(re.findall(r'^\s*variable\s+"([^"]+)"', text, re.MULTILINE))`
  - `def _env_names_from_text(text: str) -> set[str]`: line scanner; when a stripped line is exactly `env:`, record its indentation; scan following lines while blank or indented more than `env:`; match `^\s*-\s+name:\s*([A-Za-z_][A-Za-z0-9_]*)\s*$` and collect group 1; stop at the first non-blank line with indentation less than or equal to the `env:` indentation.
  - `def _secrets_toml_keys_from_text(text: str) -> set[str]: return set(re.findall(r'([A-Z][A-Z0-9_]*) = \\"', text))`
  - `def _assert_names_documented(names: set[str], documented: set[str]) -> None: missing = sorted(names - documented); assert not missing, f"missing settings from docs/settings.md: {missing}"`

**Definition of done:**
- [ ] `tests/test_settings_doc.py`, `test_settings_doc_has_required_sections_and_tables`: proves spec behaviours 1 and 12. Read `docs/settings.md`; assert the five `##` headings appear in `SECTIONS` order; assert each section has header `HEADER` and its data rows each have exactly five cells with a backticked name. No fixtures or teardown needed.
- [ ] `tests/test_settings_doc.py`, `test_intro_explains_where_to_set_and_secrets_are_write_only`: proves spec behaviours 2 and 3. Take `_read(SETTINGS).split("## GitHub secrets", 1)[0].lower()` and assert it contains `repository secrets`, `repository variables`, `github environments`, `terraform.tfvars`, and `write-only`.
- [ ] `tests/test_settings_doc.py`, `test_deploy_profile_and_variable_or_secret_rows`: proves spec behaviours 8 and 9. Assert `` `DEPLOY_PROFILE` `` is in `_documented_names(text)`. For each of `AWS_REGION`, `EKS_CLUSTER_NAME`, `S3_AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`, find rows in the `GitHub variables` table whose Name cell contains that backticked name and assert the `What it does` cell contains the case-insensitive phrase `may be a variable or a secret`.
- [ ] `tests/test_settings_doc.py`, `test_workflow_names_are_documented`: proves spec behaviour 4. Scan every `WORKFLOWS` file with `_workflow_names_from_text`; assert the union is non-empty for the current repository names; call `_assert_names_documented(names, _documented_names(settings_text))`.
- [ ] `tests/test_settings_doc.py`, `test_terraform_names_are_documented`: proves spec behaviour 5. Scan every `TERRAFORM` file with `_terraform_names_from_text`; assert the union is non-empty; call `_assert_names_documented`.
- [ ] `tests/test_settings_doc.py`, `test_kubernetes_env_names_are_documented`: proves spec behaviour 6. Scan `DEPLOY_YAML` with `_env_names_from_text`; assert the union is non-empty; call `_assert_names_documented`.
- [ ] `tests/test_settings_doc.py`, `test_gco_dev_secrets_toml_keys_are_documented`: proves spec behaviour 7. Scan `GCO_UP` with `_secrets_toml_keys_from_text`; assert the union is non-empty; call `_assert_names_documented`.
- [ ] `tests/test_settings_doc.py`, `test_table_rows_have_allowed_required_and_used_by`: proves spec behaviours 10 and 11. For every data row in every section, assert `Required` is `yes`, `no`, or starts with `for ` followed by non-whitespace; split `Used by` on commas, strip entries, assert non-empty and every entry is in `ALLOWED_USERS`.
- [ ] `tests/test_settings_doc.py`, `test_readme_prerequisites_links_to_settings`: proves spec behaviour 13. Take `_section_text(_read(README), "Prerequisites")` and assert `re.search(r"\[[^\]]+\]\(docs/settings\.md\)", section)`.
- [ ] `tests/test_settings_doc.py`, `test_litellm_console_links_to_settings`: proves spec behaviour 14. Assert `re.search(r"\[[^\]]+\]\(docs/settings\.md\)", _read(LITELLM_DOC))`.
- [ ] `tests/test_settings_doc.py`, `test_scanners_ignore_text_without_matching_settings`: proves spec behaviour 15. Assert `_workflow_names_from_text("no settings") == set()`, `_terraform_names_from_text("no variables") == set()`, `_env_names_from_text("containers:\n  - name: app\n") == set()`, and `_secrets_toml_keys_from_text("no keys") == set()`.
- [ ] `tests/test_settings_doc.py`, `test_missing_documented_name_is_rejected`: proves spec behaviour 16. Use `pytest.raises(AssertionError, match="MISSING_NAME")` around `_assert_names_documented({"MISSING_NAME"}, set())`.
- [ ] `tests/test_settings_doc.py` proves spec behaviour 17 by construction: it imports only `re`, `pathlib`, and `pytest`, reads local repository files with `Path.read_text(encoding="utf-8")`, starts no processes, uses no network, no secrets, and no cluster.
- [ ] Existing tests are not edited; the pipeline's final whole-suite verification remains the regression check for spec behaviour 18.

**Verify:**
```bash
python -m pytest tests/test_settings_doc.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The Markdown table parser could misread a separator or a row if the table is malformed; `test_settings_doc_has_required_sections_and_tables` and `test_table_rows_have_allowed_required_and_used_by` catch this.
- A workflow, Terraform, Kubernetes or gco dev setting name could be omitted from `docs/settings.md`; the four scan tests fail with the exact missing name.
- The README link could be added outside `## Prerequisites`; `test_readme_prerequisites_links_to_settings` fails.
- The `docs/litellm-console.md` link target could be `../docs/settings.md` instead of `docs/settings.md`; `test_litellm_console_links_to_settings` fails.
- The scan includes every `.github/workflows/*.y*ml`, including `.github/workflows/sdlc-phase.yml`; if that file contains a real `secrets.X` or `vars.X` not in the approved facts, `test_workflow_names_are_documented` fails and the doc must add a row for that real name before the phase is complete.
- Editing `README.md` could disturb existing README assertions; the final whole-suite verification catches that, and this phase changes no existing test expectations.

## Open questions
None

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/023-dev-console-piece-2-settings-reference/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/023-dev-console-piece-2-settings-reference`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

