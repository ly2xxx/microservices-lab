# Dev console and settings reference: status

Design: [`docs/dev-console-settings.md`](../../docs/dev-console-settings.md) · Base branch: `epic/dev-console-settings` (one pull request into `main` at the end) · State: in progress

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: An open dev console, a closed production one | microservices-lab | | | | planned |
| 2: docs/settings.md lists every setting | microservices-lab | | | | planned |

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

Start piece 1.

## Deviations and follow-ups
