# Build log: 022-dev-console-piece-1-open-dev

## Before the hand-back (on the epic branch, outside this plan's targets)

- `tests/test_aws_load_balancer_controller.py` (from main's 3c0e39c and 5b0b847) had four failing tests: the
  fake `aws`/`helm`/`kubectl` append to `<dir>/calls` but the directories were never created, and the role-name
  check pinned spacing that `terraform fmt` changed. Fixed on the epic branch (#167). Phase 2's Verify runs the
  whole suite, so it needed these green.
- `tests/test_gco_dev_llm.py` failed about one run in five with exit 141: its fake `kubectl` didn't read a piped
  manifest, so `envsubst` died of SIGPIPE under `pipefail`. The fake now drains it (#168): 0 failures in 25 runs.
  This was the one-off failure seen at the end of the last two epics.

## Phase 1: Resolve and announce console access

- Files: `scripts/litellm-up.sh`, `tests/test_litellm_ui.py`, `tests/test_litellm_db.py`, `tests/test_litellm_gateway.py` (PR #166).
- Verify: `python -m pytest tests/test_litellm_ui.py tests/test_litellm_db.py tests/test_litellm_gateway.py -v` — passed (116).
- Deviations:
  - `ui_is_public()` helper; the profile is trimmed before the check; `UI_PUBLIC_WARNING` / `UI_SUMMARY_WARNING`
    hold the exact lines. Every row of the table was also exercised by hand.
  - `tests/test_litellm_ui.py` had no `test_script_does_not_print_secret_values` (it lives in the gateway tests),
    so a new one covers an open dev run and an invalid profile, checking stdout, stderr and the summary.
  - All three modules' fake environments also clear `DEPLOY_PROFILE`; extra cases: `DEV`/`prod` profiles refused,
    `1.2.3.4/0`, `00.0.0.0/0`, `0.0.0.00/0`, `10.0.0.01/32`, `300.0.0.0/8` refused in both profiles.

## Phase 2: Pass the profile and document the console

- Files: `.github/workflows/deploy.yaml`, `.github/workflows/gco-dev.yaml`, `scripts/litellm-up.sh`,
  `kubernetes/litellm-ui.yaml`, `README.md`, `tests/test_litellm_ui.py` (PR #169).
- Verify: `python -m pytest tests -v` — passed (468).
- Deviations: the README also says the console serves the whole LiteLLM API (anyone with the master key can spend
  the Ollama credits) and to use a long random key; the workflow tests check every step that runs
  `litellm-up.sh` passes both variables.
- Not testable here: a real dev deploy reaching `http://<host>/ui` from an outside machine (the NLB through the
  AWS Load Balancer Controller with `loadBalancerSourceRanges` and the `ipBlock` set to `0.0.0.0/0`).
