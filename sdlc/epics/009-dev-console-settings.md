# Dev console and settings reference: status

Design: [`docs/dev-console-settings.md`](../../docs/dev-console-settings.md) · Base branch: `epic/dev-console-settings` (one pull request into `main` at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: An open dev console, a closed production one | microservices-lab | 022-dev-console-piece-1-open-dev | #165 | #170 | merged |
| 2: docs/settings.md lists every setting | microservices-lab | 023-dev-console-piece-2-settings-reference | #172 | #174 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user chose: a dev deployment's LiteLLM console opens to any machine over HTTP by default, communicated
  clearly and configurable; production configurable; a `docs/settings.md` listing every variable and secret with
  required/optional and the modules that use it.
- Made here: one `DEPLOY_PROFILE` variable (`dev` default, `production`); `off` removes the console explicitly;
  production with no CIDRs removes it and refuses `0.0.0.0/0`; GitHub Environments can override both per
  environment without code; a test keeps `docs/settings.md` complete against the workflows, Terraform, service
  env and gco dev settings.

## Next

Both pieces are merged into `epic/dev-console-settings`, and the `base:` line is removed from
`.github/workflows/sdlc.yml`. One pull request takes the epic into `main`, for the owner to review and merge.

## Closing checklist

1. Nothing to set for a dev cluster: after the merge, the next **Deploy** (or `llm: litellm` **gco dev**) run
   opens the console to any machine and prints `LiteLLM console: http://<host>/ui` with a warning annotation.
   If `LITELLM_UI_ALLOWED_CIDRS` is set in the repository (for example `114.92.37.243/32` from the manual
   setup), the console stays restricted to it: delete the variable to open it, or set `off` to remove it.
2. Open the URL from a machine outside your network and log in as `admin` with `LITELLM_MASTER_KEY` (not
   provable here: the real NLB, its security group and the NetworkPolicy admitting `0.0.0.0/0`).
3. For a production deployment, set `DEPLOY_PROFILE=production` (repository variable, or in a `production`
   GitHub Environment) and either CIDRs or nothing (no console).
4. The console serves the whole LiteLLM API over plain HTTP: use a long random `LITELLM_MASTER_KEY`.
5. Keep `docs/settings.md` in the same change as any new secret, variable, Terraform input or service env:
   `tests/test_settings_doc.py` fails otherwise.

## Deviations and follow-ups
- Piece 1: a new no-secrets test in `tests/test_litellm_ui.py` (the existing one is in the gateway tests); fixed on
  the epic branch: four failing LBC tests from main (#167) and the intermittent SIGPIPE 141 in
  `tests/test_gco_dev_llm.py` (#168). README wording after review: the URL is printed when the console is on.
  Not testable here: reaching the dev console from an outside machine through the real NLB.

- Piece 2: rows follow the code where the plan's text differed (`FREE_TIER_ONLY` is the node-type preflight's;
  `LITELLM_OLLAMA_API_KEY` is required for the gateway; the `S3_*` settings have defaults); the completeness test
  found three s3-storage timeouts and its AWS keys the Facts had missed; `docs/litellm-console.md` links to the
  relative `settings.md` (the review wanted `docs/settings.md`, which would be broken from inside `docs/`).
