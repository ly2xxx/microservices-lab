# AWS assist accounts: status

Design: [`docs/aws-assist-accounts.md`](../../docs/aws-assist-accounts.md) · Base branch: `epic/aws-assist-accounts` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Token reset | microservices-lab | | | | planned |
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

Piece 1: open its `sdlc` issue with the design lines (rules, facts, piece-1).

## Deviations and follow-ups
