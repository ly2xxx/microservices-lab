# AWS assist accounts: status

Design: [`docs/aws-assist-accounts.md`](../../docs/aws-assist-accounts.md) · Base branch: `epic/aws-assist-accounts` (one pull request into `main` at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Token reset | microservices-lab | 044-aws-assist-accounts-piece-1-token | #356 | #361 | merged |
| 2: Read-only view-as | microservices-lab | 045-aws-assist-accounts-piece-2-read | #363, #365 | #369 | merged |
| 3: Sessions (API) | microservices-lab | 046-aws-assist-accounts-piece-3-sessions | #371, #375 | #379 | merged |
| 4: The login page | microservices-lab | 047-aws-assist-accounts-piece-4-login | #382, #387 | #385 | merged |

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

Nothing: every piece is merged. The epic's pull request into `main` removes the `base:` line from `.github/workflows/sdlc.yml`; the user reviews and merges it.

## Deviations and follow-ups

- Piece 1 (feature 044): built (#357-#360); checked in Chromium on real Postgres (add, disable, New token: old token
  401, new 200, row enabled). Deviations: the route shares `_learner_post`'s check order (503 before 401);
  `requestNewToken` is called with `confirm, api`; the MCP helper is imported as `mcp_call`. Accepted review notes:
  that check order; the page's redraw is covered by the browser check, not a unit test. Whole suite: 1115.
- Piece 2 (feature 045): the first plan froze `tests/test_aws_assist_ui_tutor_routes.py`, which pins the admin's
  conversation GETs to 403; the design named it (#364) and the piece was re-planned (issue #365). Built (#366-#368),
  checked in Chromium on real Postgres (banner, the learner's conversation, no Ask or New, the empty choice hides
  them). Deviations: `_reader()` checks the login (401) before the admin branch; the check button is tagged when
  rendered; `for="mode"` on the Mode label; `loadLearners()` after adding a learner. Accepted review notes: some page
  wiring is proven by source checks plus the browser run; the progress test checks the shape. Whole suite: 1136.
- Piece 3 (feature 046): the first plan froze `tests/test_aws_assist_ui_learners.py`, which pins `/` to 401 for a
  disabled learner; the design named it (#374) and the piece was re-planned (issue #375), keeping the store and
  login routes already built (#372, #373) and topping them up (#376, #377); phase 3 #378. Checked on real Postgres
  (store sessions; the cookie flow with curl). Deviations: disable and reset end sessions in one SQL statement; a
  validation error answers a fixed message (Pydantic's would echo the password); closure `store`/`settings`.
  Accepted review notes: the Postgres session paths are checked by hand, not in CI; a stale cookie on `/api/me` is
  401; the login 401 carries the challenge without the page's header. Whole suite: 1169.
- Piece 4 (feature 047): built (#383, #384); checked in Chromium on real Postgres (the login form, a wrong password,
  learner and admin login, logout, a reload stays logged out, no Basic prompt), and view-as and New token again
  through the form. Deviations: `api()` keeps its parse-and-throw contract (the login handler catches); the graph
  request also shows the form on a 401. Review follow-up #386 (`"use strict"` first again; a failed logout says so),
  re-verified (issue #387). Accepted review notes: several page tests are source checks, covered by the browser runs.
  Whole suite: 1181.
