<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/litellm-gateway.md#rules-for-every-piece,docs/litellm-gateway.md#facts-the-plan-must-not-guess,docs/litellm-gateway.md#done,docs/litellm-gateway.md#piece-4@6f3785b -->
## Approach
Add the two optional LiteLLM settings to `scripts/gco-dev-up.sh` with the existing validation/writing style, then split the gco dev workflow’s start step by `llm` route, add the LiteLLM preflight, and report the route in the existing summary. Two small phases keep the shell change and the workflow change independently reviewable, with the existing gco dev tests run alongside the new `tests/test_gco_dev_llm.py`.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The gco dev workflow exposes an `llm` choice of `litellm` or `direct`, defaulting to `litellm`. | 1, 2 | Phase 2 |
| Choosing `litellm` fails preflight unless `kubectl get deployment litellm -n llm` succeeds, with a message to deploy the gateway or use `llm: direct`. | 3, 4, 5 | Phase 2 |
| Choosing `litellm` passes `LITELLM_API_KEY` from `secrets.LITELLM_MASTER_KEY` and `LITELLM_BASE_URL=http://litellm.llm.svc.cluster.local:4000`, and passes no `OLLAMA_API_KEY`; choosing `direct` keeps today's environment. | 6, 7, 8, 9 | Phase 2 |
| The run summary says whether the instance uses LiteLLM or direct Ollama. | 10, 11 | Phase 2 |
| `scripts/gco-dev-up.sh` writes optional `LITELLM_API_KEY` and `LITELLM_BASE_URL` to `secrets.toml` and validates them like the other settings, with `tests/test_gco_dev_llm.py` covering this. | 12, 13, 14, 15, 16, 17 | Phase 1 |
| The existing tests still pass. | 18 | Phase 1, Phase 2 |

## Phase 1: Add optional LiteLLM settings to gco-dev-up
<!-- phase: 1 -->
<!-- targets: scripts/gco-dev-up.sh, tests/test_gco_dev_llm.py -->
<!-- frozen: .github/workflows/gco-dev.yaml, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py -->

**Goal:** `scripts/gco-dev-up.sh` accepts optional `LITELLM_API_KEY` and `LITELLM_BASE_URL`, writes them to `secrets.toml` only when non-empty, and rejects unsafe values before any `kubectl` call.

**Changes:**
- `scripts/gco-dev-up.sh`:
  - Update the header comment to list optional env `LITELLM_API_KEY`, `LITELLM_BASE_URL`.
  - Extend the existing validation loop from `for name in NAMESPACE OWNER EXPIRES_AT GCO_IMAGE ADMIN_TOKEN OLLAMA_API_KEY OLLAMA_MODEL; do` to include `LITELLM_API_KEY LITELLM_BASE_URL`. Leave the existing `case "${value}" in *\"* | *\\* | *$'\n'* | *$'\r'*) echo "${name} must not contain a double quote, backslash or line break" >&2; exit 2 ;; esac` unchanged so it also covers the new names.
  - After the existing `OLLAMA_MODEL` append block, add:
    ```bash
    if [ -n "${LITELLM_API_KEY:-}" ]; then
      secrets_toml="${secrets_toml}"$'\n'"LITELLM_API_KEY = \"${LITELLM_API_KEY}\""
    fi
    if [ -n "${LITELLM_BASE_URL:-}" ]; then
      secrets_toml="${secrets_toml}"$'\n'"LITELLM_BASE_URL = \"${LITELLM_BASE_URL}\""
    fi
    ```
  - Do not print either value. The validation block must remain before `envsubst` and every `kubectl` call.
- `tests/test_gco_dev_llm.py`: create the module with a `run_up(tmp_path: Path, extra_env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, Path]` helper. It creates `tmp_path/bin/kubectl` and `tmp_path/bin/envsubst`, prepends `tmp_path/bin` to `PATH`, sets required env `NAMESPACE=alice`, `OWNER=alice`, `EXPIRES_AT=2026-01-01T00:00:00Z`, `GCO_IMAGE=registry/gco:test`, `ADMIN_TOKEN=admin-token`, removes `LITELLM_API_KEY` and `LITELLM_BASE_URL` by default, applies `extra_env`, then runs `bash scripts/gco-dev-up.sh` from the repo root with `capture_output=True, text=True`. The fake `kubectl` records each call as `<record>/<n>.args` and its stdin as `<record>/<n>.stdin`, exits `0`, and only reads stdin when args contain `--from-file=secrets.toml=/dev/stdin`. The fake `envsubst` runs `cat`. `tmp_path` is the cleanup fixture; no background processes or services are started.

**Definition of done:**
- [ ] `tests/test_gco_dev_llm.py`, test `test_up_omits_litellm_settings_when_unset_or_empty`: parametrized over `{}` and `{"LITELLM_API_KEY": "", "LITELLM_BASE_URL": ""}`. Run the script with a fake `kubectl`; assert exit code `0`, find the recorded `kubectl create secret` stdin, and assert it contains neither `LITELLM_API_KEY` nor `LITELLM_BASE_URL`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_up_writes_litellm_settings_when_set`: run with `LITELLM_API_KEY=master-key` and `LITELLM_BASE_URL=http://litellm.llm.svc.cluster.local:4000`; assert exit code `0` and the recorded secret stdin contains exactly `LITELLM_API_KEY = "master-key"` and `LITELLM_BASE_URL = "http://litellm.llm.svc.cluster.local:4000"`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_up_rejects_invalid_litellm_values_before_kubectl`: parametrize `(name, bad)` over both names and each bad value `'"'`, `'\\'`, `'\n'`, `'\r'`. Run the script; assert exit code `2`, stderr contains exactly `<name> must not contain a double quote, backslash or line break`, and the fake `kubectl` recorded no `*.args` files.
- [ ] `tests/test_gco_dev_llm.py`, test `test_up_does_not_print_litellm_secret`: run with `LITELLM_API_KEY=super-secret-value`; assert exit code `0` and `super-secret-value` appears in neither stdout nor stderr.
- [ ] Existing `tests/test_gco_dev_platform.py` remains unchanged and passes, including `test_new_scripts_pass_bash_syntax_check`.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_llm.py tests/test_gco_dev_platform.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Route the gco dev workflow through LiteLLM or direct Ollama
<!-- phase: 2 -->
<!-- targets: .github/workflows/gco-dev.yaml, tests/test_gco_dev_llm.py -->
<!-- frozen: scripts/gco-dev-up.sh, tests/test_gco_dev_platform.py, tests/test_gco_dev_workflow.py, kubernetes/gco-dev.yaml -->

**Goal:** The gco dev workflow exposes the `llm` choice, preflights the LiteLLM deployment for `litellm`, supplies the correct start-step environment for each route, and reports the chosen route in the summary.

**Changes:**
- `.github/workflows/gco-dev.yaml`:
  - Under `on.workflow_dispatch.inputs`, add:
    ```yaml
    llm:
      description: LLM route: litellm (gateway) or direct (Ollama)
      type: choice
      options:
        - litellm
        - direct
      default: litellm
    ```
    Do not change the existing inputs.
  - In the existing `Start or update gco dev instance` step, append `&& github.event.inputs.llm == 'direct'` to its existing `if:` expression. Leave its `env:` block and `run:` block unchanged so the direct path keeps today’s environment exactly.
  - Add a new step immediately after that step named `Start or update gco dev instance with LiteLLM`. Use the same `run:` command that invokes `scripts/gco-dev-up.sh`. Use the same action-up guard as the existing start step, plus `&& github.event.inputs.llm == 'litellm'`. Its `env:` copies the five required entries (`NAMESPACE`, `OWNER`, `EXPIRES_AT`, `GCO_IMAGE`, `ADMIN_TOKEN`) verbatim from the existing start step and adds:
    ```yaml
    LITELLM_API_KEY: ${{ secrets.LITELLM_MASTER_KEY }}
    LITELLM_BASE_URL: http://litellm.llm.svc.cluster.local:4000
    ```
    It must not contain `OLLAMA_API_KEY` or `OLLAMA_MODEL`.
  - Insert a new step named `Preflight LiteLLM gateway` after `Update kubeconfig for EKS` and before the gco build/start steps; placing it immediately after the existing `Preflight gco ECR repository` step is acceptable. Use the same action-up guard as the start steps, plus `&& github.event.inputs.llm == 'litellm'`. Run:
    ```bash
    if ! kubectl get deployment litellm -n llm; then
      echo "LiteLLM deployment litellm not found in namespace llm; deploy the gateway or use llm: direct" >&2
      exit 1
    fi
    ```
  - In the existing up-only step that writes to `$GITHUB_STEP_SUMMARY`, add `LLM_ROUTE: ${{ github.event.inputs.llm }}` to its `env:` block (create the block if absent), then append:
    ```bash
    if [ "${LLM_ROUTE:-litellm}" = "litellm" ]; then
      echo "- LLM route: **LiteLLM** (the instance uses LiteLLM and not direct Ollama)" >> "$GITHUB_STEP_SUMMARY"
    else
      echo "- LLM route: **direct Ollama** (the instance uses direct Ollama and not LiteLLM)" >> "$GITHUB_STEP_SUMMARY"
    fi
    ```
- `tests/test_gco_dev_llm.py`: extend the module with `_workflow_text() -> str` reading `.github/workflows/gco-dev.yaml`, `_step_block(text: str, name: str) -> str` using `re.compile(rf"(?ms)^\s*- name: {re.escape(name)}\n(.*?)(?=^\s*- name: |\Z)")`, and an indentation-based helper to extract the `llm:` input block. Do not add a PyYAML dependency.

**Definition of done:**
- [ ] `tests/test_gco_dev_llm.py`, test `test_workflow_exposes_llm_choice_input`: extract the `llm:` input block; assert it contains `type: choice`, `- litellm`, `- direct`, and `default: litellm`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_litellm_preflight_checks_deployment_and_has_failure_message`: get the `Preflight LiteLLM gateway` step block; assert its `if:` contains `github.event.inputs.llm == 'litellm'`, its run block contains exactly `kubectl get deployment litellm -n llm`, contains `deploy the gateway or use`, contains `llm: direct`, and contains `exit 1`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_direct_skips_litellm_preflight`: assert the preflight step condition is the litellm condition only, and the `Start or update gco dev instance` block condition contains `github.event.inputs.llm == 'direct'`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_litellm_start_step_env`: get the `Start or update gco dev instance with LiteLLM` block; assert it contains `LITELLM_API_KEY: ${{ secrets.LITELLM_MASTER_KEY }}` and `LITELLM_BASE_URL: http://litellm.llm.svc.cluster.local:4000`; assert `OLLAMA_API_KEY` is absent.
- [ ] `tests/test_gco_dev_llm.py`, test `test_direct_start_step_env`: get the `Start or update gco dev instance` block; assert it contains `OLLAMA_API_KEY` and contains neither `LITELLM_API_KEY` nor `LITELLM_BASE_URL`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_summary_reports_llm_route`: find the step block containing `GITHUB_STEP_SUMMARY`; assert it contains `the instance uses LiteLLM and not direct Ollama` and `the instance uses direct Ollama and not LiteLLM`.
- [ ] `tests/test_gco_dev_llm.py`, test `test_litellm_preflight_runs_after_kubeconfig_before_litellm_start`: find the text positions of `Update kubeconfig for EKS`, `Preflight LiteLLM gateway`, and `Start or update gco dev instance with LiteLLM`; assert kubeconfig position < preflight position < litellm start position.
- [ ] Existing `tests/test_gco_dev_workflow.py` and `tests/test_gco_dev_platform.py` remain unchanged and pass.

**Verify:**
```bash
python -m pytest tests/test_gco_dev_llm.py tests/test_gco_dev_platform.py tests/test_gco_dev_workflow.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Splitting the start step could break existing workflow tests if they assume one start step. Phase 2 runs `tests/test_gco_dev_workflow.py` unchanged and keeps the existing direct step name and environment intact.
- The preflight could be placed before kubeconfig, making it fail for the wrong reason. Phase 2’s `test_litellm_preflight_runs_after_kubeconfig_before_litellm_start` catches this.
- The LiteLLM start step could accidentally include `OLLAMA_API_KEY`, preserving the direct key on the gateway route. Phase 2’s `test_litellm_start_step_env` asserts it is absent.
- Shell validation could run after `kubectl`, leaking a bad value into a Kubernetes call. Phase 1’s invalid-value test asserts no `kubectl` call is recorded.
- Secret values could be printed. Phase 1’s `test_up_does_not_print_litellm_secret` and the existing platform secret tests catch this.
- The summary could report both routes or the wrong one. Phase 2’s summary test checks both route-specific sentences.

## Open questions
None

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/016-litellm-gateway-piece-4-gco-dev/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/016-litellm-gateway-piece-4-gco-dev`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

