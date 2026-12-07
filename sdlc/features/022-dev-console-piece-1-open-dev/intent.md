<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/dev-console-settings.md#rules-for-every-piece,docs/dev-console-settings.md#facts-the-plan-must-not-guess,docs/dev-console-settings.md#piece-1@8f061ed -->
# Intent: Open a dev LiteLLM console, close production

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Developers need to reach the LiteLLM admin console from arbitrary machines during dev work, but today access depends on preconfigured allow-lists and the console can be accidentally exposed in production. That costs time in setup and creates a security risk if an open range reaches production.

## Outcome
A dev deployment's LiteLLM console is reachable at `http://<host>/ui` with no per-machine configuration, while production stays closed; `scripts/litellm-up.sh` decides access from `DEPLOY_PROFILE` and `LITELLM_UI_ALLOWED_CIDRS`, announces any public exposure, and fails before touching the cluster on invalid settings. Both `Deploy LiteLLM gateway` workflow steps pass `DEPLOY_PROFILE`, and the script/LB manifest headers plus the README `## LiteLLM console` section document the approved behaviour.

## Done when
- With `DEPLOY_PROFILE` unset/empty or `dev` and `LITELLM_UI_ALLOWED_CIDRS` blank, a dev deployment exposes the console at `http://<host>/ui`; the run prints the approved `::warning title=LiteLLM console is public::...` before the first `kubectl` call and appends the approved warning line after the console URL when `GITHUB_STEP_SUMMARY` is set.
- `LITELLM_UI_ALLOWED_CIDRS=off` (after trimming) removes the console, a blank value removes it in production, and a CIDR list restricts the console; `0.0.0.0/0` alone or in a list collapses to the open console with warning in dev and exits 2 with `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production` in production.
- Any other `/0`, malformed CIDR, or leading-zero octet exits 2 in both profiles, and any `DEPLOY_PROFILE` other than `dev`/`production` exits 2 (`DEPLOY_PROFILE must be dev or production`); all checks happen before any `kubectl` call, and no secret is printed.
- Both `.github/workflows/deploy.yaml` and `.github/workflows/gco-dev.yaml` `Deploy LiteLLM gateway` steps pass `DEPLOY_PROFILE: ${{ vars.DEPLOY_PROFILE }}` in `env:`.
- Header comments in `scripts/litellm-up.sh` and `kubernetes/litellm-ui.yaml` and the README `## LiteLLM console` section are updated; `tests/test_litellm_ui.py` covers each table row, the warning, summary line, invalid profile, and caller variables; pinned tests are updated and the two other helpers set `LITELLM_UI_ALLOWED_CIDRS=off`.
- The existing tests still pass.

## Not in scope
- TLS or a domain name.
- Authentication in front of LiteLLM.
- Terraform changes.
- Changing the AWS Load Balancer Controller or `kubernetes/litellm-ui.yaml`'s annotations.
- gco code.
- Later dev-console pieces beyond Piece 1.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/dev-console-settings.md#rules-for-every-piece`
- `docs/dev-console-settings.md#facts-the-plan-must-not-guess`
- `docs/dev-console-settings.md#piece-1`

