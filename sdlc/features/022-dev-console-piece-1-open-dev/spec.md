<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/dev-console-settings.md#rules-for-every-piece,docs/dev-console-settings.md#facts-the-plan-must-not-guess,docs/dev-console-settings.md#piece-1@8feaf93 -->
## Summary
Dev deployments resolve the LiteLLM console from `DEPLOY_PROFILE` and `LITELLM_UI_ALLOWED_CIDRS`: dev opens `http://<host>/ui` by default with a loud public-exposure warning, while production stays closed and refuses open ranges. The change also passes `DEPLOY_PROFILE` from both `Deploy LiteLLM gateway` workflow steps and updates the script/manifest headers, README `## LiteLLM console` section, and tests.

## Behaviour
1. Given `DEPLOY_PROFILE` is unset or empty, when `scripts/litellm-up.sh` runs, then it behaves as `production` only if explicitly set to `production`; otherwise it behaves as `dev`.
2. Given `DEPLOY_PROFILE` is not unset, empty, `dev`, or `production`, when `scripts/litellm-up.sh` runs, then it exits 2 with `DEPLOY_PROFILE must be dev or production` before any `kubectl` call.
3. Given `DEPLOY_PROFILE=dev` and `LITELLM_UI_ALLOWED_CIDRS` is unset, empty, or whitespace-only, when `scripts/litellm-up.sh` runs, then it resolves the console as open to `0.0.0.0/0` and applies the UI Service and NetworkPolicy.
4. Given `DEPLOY_PROFILE=dev` and the resolved console is open, when `scripts/litellm-up.sh` runs, then it prints `::warning title=LiteLLM console is public::The LiteLLM console is open to the internet (0.0.0.0/0, DEPLOY_PROFILE=dev) over plain HTTP. Set LITELLM_UI_ALLOWED_CIDRS to CIDRs to restrict it, or off to remove it.` before the first `kubectl` call.
5. Given `DEPLOY_PROFILE=dev`, the resolved console is open, and `kubectl` returns hostname `<host>`, when `scripts/litellm-up.sh` runs, then it prints `LiteLLM console: http://<host>/ui`.
6. Given `DEPLOY_PROFILE=dev`, the resolved console is open, and `GITHUB_STEP_SUMMARY` is set to a writable path, when `scripts/litellm-up.sh` runs, then the summary contains the console line immediately followed by `⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP.`
7. Given `DEPLOY_PROFILE=production` and `LITELLM_UI_ALLOWED_CIDRS` is unset, empty, or whitespace-only, when `scripts/litellm-up.sh` runs, then it deletes `service,networkpolicy litellm-ui -n llm --ignore-not-found` and prints no public warning.
8. Given `LITELLM_UI_ALLOWED_CIDRS` is exactly `off` after trimming, in either profile, when `scripts/litellm-up.sh` runs, then it deletes `service,networkpolicy litellm-ui -n llm --ignore-not-found` and prints no public warning.
9. Given `LITELLM_UI_ALLOWED_CIDRS` is one or more valid CIDRs that are not `0.0.0.0/0` and contain no `/0`, when `scripts/litellm-up.sh` runs in either profile, then it applies the UI manifest with one `loadBalancerSourceRanges` entry and one NetworkPolicy `ipBlock.cidr` per CIDR, and prints the console URL without the public warning.
10. Given `DEPLOY_PROFILE=dev` and `LITELLM_UI_ALLOWED_CIDRS` contains exactly `0.0.0.0/0`, alone or with other entries, when `scripts/litellm-up.sh` runs, then it renders only `0.0.0.0/0` in the UI Service `loadBalancerSourceRanges` and NetworkPolicy `ipBlock`, applies the open console, and prints the public warning.
11. Given `DEPLOY_PROFILE=production` and `LITELLM_UI_ALLOWED_CIDRS` contains exactly `0.0.0.0/0`, alone or with other entries, when `scripts/litellm-up.sh` runs, then it exits 2 with `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production` before any `kubectl` call.
12. Given either profile and `LITELLM_UI_ALLOWED_CIDRS` contains any `/0` other than exactly `0.0.0.0/0`, when `scripts/litellm-up.sh` runs, then it exits 2 with a message beginning `LITELLM_UI_ALLOWED_CIDRS` before any `kubectl` call.
13. Given either profile and `LITELLM_UI_ALLOWED_CIDRS` contains a malformed CIDR, including an empty list item, when `scripts/litellm-up.sh` runs, then it exits 2 with a message beginning `LITELLM_UI_ALLOWED_CIDRS` before any `kubectl` call.
14. Given either profile and `LITELLM_UI_ALLOWED_CIDRS` contains an IPv4 octet with a leading zero or greater than 255, when `scripts/litellm-up.sh` runs, then it exits 2 with a message beginning `LITELLM_UI_ALLOWED_CIDRS` before any `kubectl` call.
15. Given any invalid `DEPLOY_PROFILE` or invalid `LITELLM_UI_ALLOWED_CIDRS` value, when `scripts/litellm-up.sh` runs with a fake `kubectl` on `PATH`, then the fake `kubectl` records zero calls.
16. Given any valid or invalid run of `scripts/litellm-up.sh`, when stdout, stderr, and any `GITHUB_STEP_SUMMARY` file are inspected, then the values of `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY` are not printed.
17. Given `.github/workflows/deploy.yaml`, when the `Deploy LiteLLM gateway` step is inspected, then its `env:` contains `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`.
18. Given `.github/workflows/gco-dev.yaml`, when the `Deploy LiteLLM gateway` step is inspected, then its `env:` contains `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`.
19. Given the header comment of `scripts/litellm-up.sh`, when read, then it documents `DEPLOY_PROFILE`, the `LITELLM_UI_ALLOWED_CIDRS` table, the public warning, how to restrict or remove the console, and that production fails closed.
20. Given the header comment of `kubernetes/litellm-ui.yaml`, when read, then it documents `DEPLOY_PROFILE`, the `LITELLM_UI_ALLOWED_CIDRS` table, the public warning, how to restrict or remove the console, and that production fails closed.
21. Given README section `## LiteLLM console`, when read, then it contains a table covering unset/blank, `off`, CIDR lists, and `0.0.0.0/0`; describes how to restrict or remove the console; contains the public warning; and states that production fails closed.
22. Given `tests/test_litellm_ui.py`, when pytest runs, then it covers each table row, the public warning, the summary warning line, invalid profiles, and both workflow steps passing `DEPLOY_PROFILE`.
23. Given `tests/test_litellm_db.py` and `tests/test_litellm_gateway.py`, when their script helpers run, then they set `LITELLM_UI_ALLOWED_CIDRS=off` so their existing `kubectl` call sequences remain valid.
24. Given the repository test suite, when pytest runs without network access or a cluster, then all existing tests and the updated tests pass.

## Interfaces
- `scripts/litellm-up.sh`: `parse_ui_cidrs()` — no positional parameters; reads `DEPLOY_PROFILE` and `LITELLM_UI_ALLOWED_CIDRS`; sets the global array `UI_CIDRS`; exits `2` on invalid settings, otherwise returns `0`; must run before any `kubectl` call.
- `scripts/litellm-up.sh`: top-level script flow — after `parse_ui_cidrs()` and before the first `kubectl` call, prints the exact public warning when the resolved `UI_CIDRS` is exactly `0.0.0.0/0`.
- `scripts/litellm-up.sh`: `apply_or_delete_ui()` — no positional parameters; reads `UI_CIDRS` and `GITHUB_STEP_SUMMARY`; exits `1` on `kubectl` or hostname failure, otherwise returns `0`; when the resolved console is open and `GITHUB_STEP_SUMMARY` is set, appends `⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP.` after `LiteLLM console: http://<host>/ui`.
- `scripts/litellm-up.sh`: environment interface — `DEPLOY_PROFILE` is an optional string, unset or empty means `dev`, allowed values are `dev` and `production`, and any other value exits `2` with `DEPLOY_PROFILE must be dev or production`; `LITELLM_UI_ALLOWED_CIDRS` is an optional string governed by the approved table; `GITHUB_STEP_SUMMARY` remains an optional path; `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, and `EKS_CLUSTER_NAME` remain required unchanged.
- `.github/workflows/deploy.yaml`: `Deploy LiteLLM gateway` step `env:` adds `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`.
- `.github/workflows/gco-dev.yaml`: `Deploy LiteLLM gateway` step `env:` adds `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}`.
- `kubernetes/litellm-ui.yaml`: header comment only changes; no Kubernetes kind, name, namespace, selector, port, annotation, template marker, or Service/NetworkPolicy field changes.
- `README.md`: section `## LiteLLM console` updates; no new section name.
- `tests/test_litellm_ui.py`: existing tests `test_script_deletes_ui_when_cidrs_unset_or_empty(tmp_path, value)`, `test_script_rejects_malformed_or_open_cidrs(tmp_path, value)`, `test_deploy_workflow_passes_ui_cidrs()`, `test_gco_dev_workflow_passes_ui_cidrs()`, and `test_readme_litellm_console_section_documents_operator_details()` are updated; new tests are added in this module for the warning, summary line, and invalid profile.
- `tests/test_litellm_db.py`: `_fake_script_env(tmp_path: Path) -> tuple[dict[str, str], Path]` includes `LITELLM_UI_ALLOWED_CIDRS=off`.
- `tests/test_litellm_gateway.py`: `_run_litellm_up(tmp_path: Path, env: dict[str, str], fail_on: str | None = None)` builds/sets `LITELLM_UI_ALLOWED_CIDRS=off`.

## Out of scope
- TLS or a domain name.
- Authentication in front of LiteLLM.
- Terraform changes.
- Changing the AWS Load Balancer Controller or `kubernetes/litellm-ui.yaml`'s annotations.
- gco code.
- Later dev-console pieces beyond Piece 1.

## Open questions
None.
