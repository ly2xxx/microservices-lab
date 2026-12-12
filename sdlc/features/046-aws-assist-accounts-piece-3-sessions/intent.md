<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-3@1b93ad9 -->
# Intent: AWS assist accounts piece 3: sessions API

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins and learners using the AWS assist UI must authenticate every request with HTTP Basic, so browsers prompt repeatedly and there is no clean logout. That adds friction and leaves no simple way to end access on a shared browser. Scripts and the MCP server rely on Basic auth, so any session support must preserve it.

## Outcome
The AWS assist UI has a sessions API: a valid learner or admin login creates a time-limited session cookie, logout ends it, and requests authenticate by cookie before falling back to Basic. Session-backed non-GET requests require the UI header, unauthenticated challenges do not interrupt the page, and the page can be served before login while protected APIs still require credentials. This belongs in `aws-assist-ui`.

## Done when
- A session can be created for a learner or an admin, resolved to that identity, and deleted; expired sessions are rejected, and disabling a learner or resetting their token ends their sessions.
- `POST /api/login` accepts a valid `LoginRequest` and returns `{"name", "admin"}` with an `aws_assist_session` cookie (`HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`); malformed bodies are 400, invalid credentials are 401 `{"error": "invalid credentials"}`, and no history store is 503.
- `POST /api/logout` deletes the current session, returns `200 {"ok": true}`, and clears the cookie with `Max-Age=0`.
- A session cookie authenticates `/api/me`; a cookie-authenticated non-GET request without `X-Requested-With: aws-assist-ui` gets 403 `{"error": "missing X-Requested-With"}`, and a 401 carries `WWW-Authenticate` only when that header is absent.
- Basic auth still works; `GET /` serves the page to anyone, whatever the credentials; `/api/graph` still requires a login; and the `## Routes` table in `aws-assist-ui/README.md` lists the new routes.
- The existing tests still pass.

## Not in scope
- A login/logout form or any other page UI for session handling.
- Changes to the MCP server’s tools or Basic-auth client.
- New dependencies, settings, secrets or environment variables.
- Password, OAuth, identity-provider, session-refresh, remember-me or multi-device session features.
- Row-level security on the `sessions` table.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-accounts.md#rules-for-every-piece`
- `docs/aws-assist-accounts.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-accounts.md#done`
- `docs/aws-assist-accounts.md#piece-3`

