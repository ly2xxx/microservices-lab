<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/dev-console-settings.md#rules-for-every-piece,docs/dev-console-settings.md#facts-the-plan-must-not-guess,docs/dev-console-settings.md#piece-1@d619806 -->
## Approach
Make `scripts/litellm-up.sh` the single decision point: validate `DEPLOY_PROFILE`, resolve `UI_CIDRS` from `LITELLM_UI_ALLOWED_CIDRS`, announce any open console before the first `kubectl` call, and append the warning after the console URL in `GITHUB_STEP_SUMMARY`. Update the pinned Python tests and helper environments so their existing `kubectl` sequences stay valid, then pass `DEPLOY_PROFILE` from both workflows and update the script/manifest headers and README section with tests that read them as text.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| With `DEPLOY_PROFILE` unset/empty or `dev` and `LITELLM_UI_ALLOWED_CIDRS` blank, a dev deployment exposes the console at `http://<host>/ui`; the run prints the approved `::warning title=LiteLLM console is public::...` before the first `kubectl` call and appends the approved warning line after the console URL when `GITHUB_STEP_SUMMARY` is set. | 1, 3, 4, 5, 6 | Phase 1 |
| `LITELLM_UI_ALLOWED_CIDRS=off` (after trimming) removes the console, a blank value removes it in production, and a CIDR list restricts the console; `0.0.0.0/0` alone or in a list collapses to the open console with warning in dev and exits 2 with `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production` in production. | 7, 8, 9, 10, 11 | Phase 1 |
| Any other `/0`, malformed CIDR, or leading-zero octet exits 2 in both profiles, and any `DEPLOY_PROFILE` other than `dev`/`production` exits 2 (`DEPLOY_PROFILE must be dev or production`); all checks happen before any `kubectl` call, and no secret is printed. | 2, 12, 13, 14, 15, 16 | Phase 1 |
| Both `.github/workflows/deploy.yaml` and `.github/workflows/gco-dev.yaml` `Deploy LiteLLM gateway` steps pass `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}` in `env:`. | 17, 18 | Phase 2 |
| Header comments in `scripts/litellm-up.sh` and `kubernetes/litellm-ui.yaml` and the README `## LiteLLM console` section are updated; `tests/test_litellm_ui.py` covers each table row, the warning, summary line, invalid profile, and caller variables; pinned tests are updated and the two other helpers set `LITELLM_UI_ALLOWED_CIDRS=off`. | 19, 20, 21, 22, 23 | Phase 1 (tests/helpers), Phase 2 (docs/workflows) |
| The existing tests still pass. | 24 | Phase 2 |

## Phase 1: Resolve and announce console access
<!-- phase: 1 -->
<!-- targets: scripts/litellm-up.sh, tests/test_litellm_ui.py, tests/test_litellm_db.py, tests/test_litellm_gateway.py -->
<!-- frozen: .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, kubernetes/litellm-ui.yaml, README.md, tests/test_deploy_workflow.py, tests/test_gco_dev_workflow.py -->

**Goal:** A reviewer can run the LiteLLM UI tests and see that profile/CIDR combinations resolve exactly as the table says, the public warning is printed before any `kubectl` mutation, and the summary gets the warning line.

**Changes:**
- `scripts/litellm-up.sh`: rewrite `parse_ui_cidrs()` with no positional parameters. It must read `profile="${DEPLOY_PROFILE:-}"`; empty means `dev`; any value other than `dev` or `production` must `echo "DEPLOY_PROFILE must be dev or production" >&2` and `exit 2`. It clears the global array `UI_CIDRS=()`.
- `scripts/litellm-up.sh`: in `parse_ui_cidrs()`, read `${LITELLM_UI_ALLOWED_CIDRS:-}` and trim the whole value with the existing `trim_cidr` helper. If the whole trimmed value is empty: `dev` sets `UI_CIDRS=(0.0.0.0/0)`, `production` leaves it empty, then return `0`. If the whole trimmed value is exactly `off`, leave `UI_CIDRS` empty and return `0`.
- `scripts/litellm-up.sh`: otherwise split `LITELLM_UI_ALLOWED_CIDRS` on commas without dropping empty fields. For each field, set `cidr="$(trim_cidr "$field")"`. An empty field must `echo "LITELLM_UI_ALLOWED_CIDRS contains an empty CIDR" >&2` and `exit 2`.
- `scripts/litellm-up.sh`: validate each `cidr` with `[[ "$cidr" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$ ]]`. On failure, `echo "LITELLM_UI_ALLOWED_CIDRS contains an invalid CIDR: $cidr" >&2` and `exit 2`.
- `scripts/litellm-up.sh`: split each validated CIDR into address and prefix. Reject any IPv4 octet greater than `255`, and reject any octet with length greater than `1` whose first character is `0`, with `echo "LITELLM_UI_ALLOWED_CIDRS contains an invalid IPv4 octet: $cidr" >&2` and `exit 2`. If the prefix is `0` and `cidr` is not exactly `0.0.0.0/0`, `echo "LITELLM_UI_ALLOWED_CIDRS must not contain a /0 range other than 0.0.0.0/0: $cidr" >&2` and `exit 2`. Track `has_open=1` when `cidr` is exactly `0.0.0.0/0`.
- `scripts/litellm-up.sh`: after the loop, if `has_open=1` and profile is `production`, `echo "LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production" >&2` and `exit 2`. If `has_open=1` and profile is `dev`, set `UI_CIDRS=(0.0.0.0/0)`. Otherwise set `UI_CIDRS` to the validated list. Return `0`. This function must run before any `kubectl` call.
- `scripts/litellm-up.sh`: after `parse_ui_cidrs()` and after the existing required-environment checks, before the first `kubectl` call, print this exact line to stdout when `UI_CIDRS` has exactly one element equal to `0.0.0.0/0`:
  `::warning title=LiteLLM console is public::The LiteLLM console is open to the internet (0.0.0.0/0, DEPLOY_PROFILE=dev) over plain HTTP. Set LITELLM_UI_ALLOWED_CIDRS to CIDRs to restrict it, or off to remove it.`
- `scripts/litellm-up.sh`: modify `apply_or_delete_ui()` (no positional parameters; reads `UI_CIDRS` and `GITHUB_STEP_SUMMARY`; returns `0`, exits `1` on `kubectl` or hostname failure). Empty `UI_CIDRS` still runs `kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found`. When non-empty, it still renders and applies the manifest and waits for the hostname. After the hostname is obtained, set `console_line="LiteLLM console: http://${host}/ui"`, print it once, and when `GITHUB_STEP_SUMMARY` is non-empty append `console_line` plus a newline to that file. If `UI_CIDRS` is exactly one element equal to `0.0.0.0/0`, append this exact line immediately after the console line:
  `⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP.`
  Do not append the console line twice.
- `tests/test_litellm_ui.py`: update `test_script_deletes_ui_when_cidrs_unset_or_empty` to cover only the cases that delete: `DEPLOY_PROFILE=production` with `LITELLM_UI_ALLOWED_CIDRS` unset, empty, or whitespace-only; and `LITELLM_UI_ALLOWED_CIDRS` equal to `off` or `"  off  "` in both `dev` and `production`. Assert exit `0`, the last recorded `kubectl` call is `delete service,networkpolicy litellm-ui -n llm --ignore-not-found`, and stdout contains no `::warning title=LiteLLM console is public::`.
- `tests/test_litellm_ui.py`: add `test_script_dev_blank_cidrs_opens_console_and_warns`, parametrized over `LITELLM_UI_ALLOWED_CIDRS` values `None`, `""`, and `"   "` with `DEPLOY_PROFILE=dev`. Use the existing `_run_up(tmp_path, env, ui_hostname="ui.example.test")` and `_recorded_calls`/`_ui_apply_stdin` helpers. Assert exit `0`, stdout contains the exact public warning and `LiteLLM console: http://ui.example.test/ui`, and the apply stdin has exactly one `0.0.0.0/0` in `loadBalancerSourceRanges` and exactly one `0.0.0.0/0` in the NetworkPolicy `ipBlock.cidr`.
- `tests/test_litellm_ui.py`: add `test_script_restricts_ui_to_cidr_list` with `DEPLOY_PROFILE=dev` and `LITELLM_UI_ALLOWED_CIDRS="10.0.0.0/8, 192.168.0.0/16"`. Assert exit `0`, no public warning, and the apply stdin has exactly those two CIDRs, one per `loadBalancerSourceRanges` entry and one per `ipBlock.cidr`.
- `tests/test_litellm_ui.py`: add `test_script_dev_open_cidr_collapses_to_open_with_warning`, parametrized over `"0.0.0.0/0"` and `"10.0.0.0/8,0.0.0.0/0,192.168.0.0/16"`. Assert exit `0`, the apply stdin contains only `0.0.0.0/0` in both rendered fields, the exact public warning is printed, and the console URL is printed.
- `tests/test_litellm_ui.py`: add `test_script_production_open_cidr_exits_2`, parametrized over `"0.0.0.0/0"` and `"10.0.0.0/8,0.0.0.0/0"` with `DEPLOY_PROFILE=production`. Assert exit `2`, stderr contains exactly `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production`, and recorded `kubectl` calls are empty.
- `tests/test_litellm_ui.py`: update `test_script_rejects_malformed_or_open_cidrs` to parametrize both profiles over invalid values including `10.0.0.0/0`, `192.168.0.0/0`, `10.0.0.0/33`, `10.0.0.0`, `10.0.0.256/24`, `010.0.0.1/24`, `10.0.0.1/8,,192.168.0.0/16`, `,10.0.0.0/8`, and `10.0.0.0/8,`. Assert exit `2`, stderr starts with `LITELLM_UI_ALLOWED_CIDRS`, and recorded `kubectl` calls are empty.
- `tests/test_litellm_ui.py`: add `test_script_invalid_profile_exits_2_before_kubectl` with `DEPLOY_PROFILE=staging` and required secret/cluster env set. Assert exit `2`, stderr contains `DEPLOY_PROFILE must be dev or production`, and recorded `kubectl` calls are empty.
- `tests/test_litellm_ui.py`: add `test_script_prints_public_warning_before_first_kubectl`. Use `tmp_path/"bin"/"kubectl"` fake that records calls, prints `KUBECTL_CALL` to stdout for `apply`/`delete`, and prints `ui.example.test` for `get`. Run `scripts/litellm-up.sh` with `stdout=PIPE`, `stderr=STDOUT`, `DEPLOY_PROFILE=dev`, no `LITELLM_UI_ALLOWED_CIDRS`, and the normal required env. Assert `out.index(expected_warning) < out.index("KUBECTL_CALL")`.
- `tests/test_litellm_ui.py`: add `test_script_appends_console_and_warning_to_summary`. Use `DEPLOY_PROFILE=dev`, blank `LITELLM_UI_ALLOWED_CIDRS`, `GITHUB_STEP_SUMMARY=tmp_path/"summary.md"`, and `ui_hostname="ui.example.test"`. Assert the summary text contains `LiteLLM console: http://ui.example.test/ui\n⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP.` as an immediate pair.
- `tests/test_litellm_ui.py`: keep `test_script_does_not_print_secret_values` and extend it to run a valid open dev case and an invalid profile case with sentinel `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY` values. Assert neither sentinel appears in stdout, stderr, or the `GITHUB_STEP_SUMMARY` file.
- `tests/test_litellm_db.py`: in `_fake_script_env(tmp_path: Path) -> tuple[dict[str, str], Path]`, add `LITELLM_UI_ALLOWED_CIDRS=off` to the returned env. Keep `test_script_orders_storage_database_and_litellm` passing with the UI delete last.
- `tests/test_litellm_gateway.py`: in `_run_litellm_up(tmp_path: Path, env: dict[str, str], fail_on: str | None = None)`, build/set `LITELLM_UI_ALLOWED_CIDRS=off` in the script environment. Keep `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` passing with exactly 13 `kubectl` calls and the UI delete last.

**Definition of done:**
- [ ] `tests/test_litellm_ui.py`, tests above for dev blank, production blank, `off`, CIDR list, dev `0.0.0.0/0`, production `0.0.0.0/0`, invalid CIDRs, invalid profile, warning order, and summary line: prove spec behaviours 1-16 with fake `kubectl` under `tmp_path`; no process, server, or background thread is started, so no teardown beyond pytest’s `tmp_path` cleanup is needed.
- [ ] `tests/test_litellm_db.py` and `tests/test_litellm_gateway.py` helper updates keep the existing call-sequence tests green and set `LITELLM_UI_ALLOWED_CIDRS=off`.
- [ ] Observable check: `bash -n scripts/litellm-up.sh` succeeds via the existing `test_script_passes_bash_syntax_check`.

**Verify:**
```bash
python -m pytest tests/test_litellm_ui.py tests/test_litellm_db.py tests/test_litellm_gateway.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Pass the profile and document the console
<!-- phase: 2 -->
<!-- targets: .github/workflows/deploy.yaml, .github/workflows/gco-dev.yaml, scripts/litellm-up.sh, kubernetes/litellm-ui.yaml, README.md, tests/test_litellm_ui.py -->
<!-- frozen: tests/test_litellm_db.py, tests/test_litellm_gateway.py, tests/test_deploy_workflow.py, tests/test_gco_dev_workflow.py, .github/workflows/gco-dev-sweep.yaml, .github/workflows/sdlc.yml, .github/workflows/sdlc-phase.yml -->

**Goal:** A reviewer can read the two workflow steps, the script and manifest headers, and the README section and see the same approved profile/CIDR table, warning, and production fail-closed rule, with tests that read those files.

**Changes:**
- `.github/workflows/deploy.yaml`: in the `Deploy LiteLLM gateway` step’s `env:` block, add exactly `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`. Keep the existing `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` line and all other step content unchanged.
- `.github/workflows/gco-dev.yaml`: in the `Deploy LiteLLM gateway` step’s `env:` block, add exactly `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`. Keep the existing `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` line and all other step content unchanged.
- `scripts/litellm-up.sh`: replace only the header comment block between the shebang and `set -euo pipefail` with documentation containing: required env `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, `EKS_CLUSTER_NAME`; optional `DEPLOY_PROFILE` with allowed values `dev` and `production` and `dev` when unset/empty; the `LITELLM_UI_ALLOWED_CIDRS` table row for unset/blank, `off`, CIDR list, and `0.0.0.0/0` alone or in a list; the exact public warning line from Phase 1; how to restrict with a CIDR list and remove with `off`; that other `/0`, malformed CIDRs, empty list items, leading-zero octets, and octets greater than 255 exit `2`; that invalid `DEPLOY_PROFILE` exits `2`; and that production fails closed. Do not change code below the header in this phase.
- `kubernetes/litellm-ui.yaml`: replace only the leading comment block before the first `---` with the same operator documentation: `DEPLOY_PROFILE`, the `LITELLM_UI_ALLOWED_CIDRS` table, the exact public warning line, how to restrict/remove the console, and that production fails closed. Do not change any Kubernetes kind, metadata, annotation, selector, port, template marker, Service field, or NetworkPolicy field.
- `README.md`: replace the content of the existing `## LiteLLM console` section, up to the next `## ` heading, with a table covering `LITELLM_UI_ALLOWED_CIDRS` values unset/blank, `off`, CIDR lists, and `0.0.0.0/0` alone or in a list under `DEPLOY_PROFILE=dev` and `DEPLOY_PROFILE=production`; describe restricting with a CIDR list and removing with `off`; include the exact public warning line and the exact summary warning line; state that production fails closed and that invalid `/0`, malformed CIDRs, empty list items, leading-zero octets, octets greater than 255, and invalid profiles exit `2` before any `kubectl` call. Do not add a new section name.
- `tests/test_litellm_ui.py`: update `test_deploy_workflow_passes_ui_cidrs()` to read `.github/workflows/deploy.yaml` through the existing `_workflow_text`, `_job_block`, and `_step_block` helpers, select the `Deploy LiteLLM gateway` step, and assert its env block contains both `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` and `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`.
- `tests/test_litellm_ui.py`: update `test_gco_dev_workflow_passes_ui_cidrs()` to read `.github/workflows/gco-dev.yaml` the same way and assert the `Deploy LiteLLM gateway` step env block contains both `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` and `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`.
- `tests/test_litellm_ui.py`: add `test_script_header_documents_console_settings()` reading `scripts/litellm-up.sh` as text and asserting the header contains `DEPLOY_PROFILE`, `LITELLM_UI_ALLOWED_CIDRS`, `0.0.0.0/0`, `off`, the exact public warning line, `production`, `restrict`, `remove`, and `fails closed`.
- `tests/test_litellm_ui.py`: add `test_ui_manifest_header_documents_console_settings()` reading `kubernetes/litellm-ui.yaml`, taking the text before the first `---`, and asserting the same required substrings.
- `tests/test_litellm_ui.py`: update `test_readme_litellm_console_section_documents_operator_details()` to extract from `## LiteLLM console` to the next `## ` heading and assert the table mentions unset/blank, `off`, CIDR list, and `0.0.0.0/0`; asserts the exact public warning line and exact summary warning line; asserts `restrict`, `remove`, and `fails closed`; and asserts the production refusal message `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production`.

**Definition of done:**
- [ ] `tests/test_litellm_ui.py`, test `test_deploy_workflow_passes_ui_cidrs`: proves spec behaviour 17 by parsing `deploy.yaml`, selecting the `Deploy LiteLLM gateway` step, and asserting the exact `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}` env line is present with the existing CIDR variable line.
- [ ] `tests/test_litellm_ui.py`, test `test_gco_dev_workflow_passes_ui_cidrs`: proves spec behaviour 18 the same way for `.github/workflows/gco-dev.yaml`.
- [ ] `tests/test_litellm_ui.py`, test `test_script_header_documents_console_settings`: proves spec behaviour 19 by reading the script header as text and asserting the profile values, CIDR table terms, exact warning, restrict/remove instructions, and production fail-closed statement.
- [ ] `tests/test_litellm_ui.py`, test `test_ui_manifest_header_documents_console_settings`: proves spec behaviour 20 by reading only the manifest header before the first `---` and asserting the same operator details.
- [ ] `tests/test_litellm_ui.py`, test `test_readme_litellm_console_section_documents_operator_details`: proves spec behaviour 21 by extracting the `## LiteLLM console` section and asserting the table rows, exact warning lines, restrict/remove instructions, and production fail-closed statement.
- [ ] Observable check: `python -m pytest tests -v` passes the whole Python suite without network access or a cluster, proving spec behaviour 24 and keeping spec behaviours 22-23 green through the Phase 1 tests.

**Verify:**
```bash
python -m pytest tests -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The script could print the public warning after the first `kubectl` call or fail to collapse dev `0.0.0.0/0` lists; Phase 1’s warning-order, open-list, and rendered-manifest tests catch this.
- Changing the default dev blank behavior can break the pinned call-sequence tests in `tests/test_litellm_db.py` and `tests/test_litellm_gateway.py`; Phase 1 explicitly sets `LITELLM_UI_ALLOWED_CIDRS=off` in both helpers and runs those files.
- The summary could duplicate the console line or omit the warning; Phase 1’s summary test checks the console line and warning are immediately adjacent.
- Invalid profile/CIDR handling could reach `kubectl`; Phase 1’s invalid-profile and invalid-CIDR tests assert zero recorded calls.
- Adding workflow env could break YAML parsing or exact step-env tests; Phase 2 runs the full Python suite, including workflow text tests and existing workflow tests.
- Documentation tests can be brittle; Phase 2 defines the required substrings and exact warning lines up front and tests only those operator-visible facts.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/022-dev-console-piece-1-open-dev/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/022-dev-console-piece-1-open-dev`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

