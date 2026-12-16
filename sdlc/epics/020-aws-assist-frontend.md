# AWS assist front-end: status

Design: [`docs/aws-assist-frontend.md`](../../docs/aws-assist-frontend.md) · Base branch: `epic/aws-assist-frontend` (one pull request into `main` at the end) · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: HTTPS or nothing | | | | planned |
| 2: Admins are accounts | | | | planned |
| 3: The tutor and its store hold up | | | | planned |
| 4: The page builds from TypeScript | | | | planned |
| 5: Strict types and page tests | | | | planned |
| 6: Who is logged in | | | | planned |
| 7: Survey-sheet look | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open),
`merged`.

## Decisions

- Asked for: move the AWS assist front-end to TypeScript and make it clear who is logged in; start with the QA run's
  security findings (47/100, grade D, on `main` 991aaf3), and fold in its seven code-review findings.
- Chosen by the user: admins are accounts (a `role` on `learners`); HTTPS or no public load balancer; TypeScript
  compiled with plain `tsc` and inlined into a committed `index.html`; a fresh visual direction.
- Made here: `/api/me` keeps its shape (a named admin has a name; no `role` field, so a dozen exact assertions stay);
  the master key stays a machine-only credential for aws-assist-tools and aws-assist-mcp; the first admin is created
  with it; an admin can't disable or reset their own account; per-learner lock for the daily limit (one replica);
  TypeScript 7.0.2 pinned, global scripts (no bundler), found by a prototype that passed 1318 of 1323 tests unchanged;
  the "survey sheet" look from the frontend-design skill. Context7 was not reachable: the controller's TLS annotations
  come from its v3.7.1 docs and the TypeScript facts from the installed packages.

## Next

Merge the design pull request, then create `epic/aws-assist-frontend` from `main`, add the `base:` line to
`.github/workflows/sdlc.yml`, prototype piece 1 and start it.

## Deviations and follow-ups

None yet.
