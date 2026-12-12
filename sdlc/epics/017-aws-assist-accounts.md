# AWS assist accounts: status

Design: [`docs/aws-assist-accounts.md`](../../docs/aws-assist-accounts.md) · Base branch: `epic/aws-assist-accounts` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Token reset | microservices-lab | 044-aws-assist-accounts-piece-1-token | #356 | #361 | merged |
| 2: Read-only view-as | microservices-lab | | | | planned |
| 3: Sessions (API) | microservices-lab | | | | planned |
| 4: The login page | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: a token reset for learners, an admin "view as" that avoids logging off and on, and a login
  flow, in that order, built for end users and maintainability ("Pydantic + LangGraph if it's worth it"). As before,
  the user merges only the final epic pull request.
- Made here: no LangGraph (the tutor's flow is linear with one retry; it would add a heavy dependency to a 128 MiB
  pod), new request bodies are Pydantic models; a reset also re-enables a disabled learner; view-as is read-only
  (no asking as the learner: it would spend their daily limit and write their history); sessions live in a Postgres
  table (so logout, disable and reset really end them), 12 hours, an HttpOnly SameSite=Strict cookie, plus an
  `X-Requested-With` header on cookie-authenticated writes; Basic auth stays for scripts and the MCP server; the page
  is served without a login and shows its own form after a 401; TLS stays out of scope (plain HTTP NLB).

## Next

Piece 2: open its `sdlc` issue with the design lines (rules, facts, done, piece-2).

## Deviations and follow-ups

- Piece 1 (feature 044): built (#357-#360); checked in Chromium on real Postgres (add, disable, New token: old token
  401, new 200, row enabled). Deviations: the route shares `_learner_post`'s check order (503 before 401);
  `requestNewToken` is called with `confirm, api`; the MCP helper is imported as `mcp_call`. Accepted review notes:
  that check order; the page's redraw is covered by the browser check, not a unit test. Whole suite: 1115.
