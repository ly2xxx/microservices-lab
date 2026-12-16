<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-2@f139419 -->
# Intent: AWS assist frontend piece 2: admins are accounts

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins currently share the machine credential: any submitted name plus `ASSIST_UI_TOKEN` starts an admin page session with no learner row, so admins cannot have individual accounts, roles, or revocable sessions. The page cannot reliably know which admin is acting, and the machine credential can start a page session even though it is meant for tools and MCP.

## Outcome
Admins become accounts in `learners` with `role = admin`, log in with their own name and token, and `/api/me` reports the named admin without exposing a role field. The machine credential remains valid for Basic tool/MCP access and is reported by `/api/me` as `{"name": null, "admin": true}`, but it can no longer start a page session. Admins can create and list accounts with roles, cannot disable or reset their own account, and sessions end when an account is disabled, reset, or demoted. The aws-assist-ui account model owns this behaviour.

## Done when
- Accounts have a `learner` or `admin` role; existing accounts default to `learner`; admin account creation accepts an optional role and account listings show it.
- Admins log in with their own name and token, and `/api/me` reports `{"name", "admin"}` without a `role` field; the machine credential cannot start a page session but still works for Basic tool/MCP access.
- An admin cannot disable or reset their own account (409), and sessions end when the account is disabled, its token is reset, or its role changes; old master-key sessions are gone.
- The README explains creating the first admin with the machine credential, and the secure-cookie flag is on only when the public HTTPS service is applied.
- The piece-2 tests and the named existing tests are updated and pass.
- The existing tests still pass.

## Not in scope
- The TypeScript page conversion, page redesign, and the piece-6 identity rework; `canExplain` stays as it is.
- Adding a `role` field to `/api/me`, changing learner tutor access, or adding a new admin history screen in this piece.
- Public load-balancer/TLS changes beyond the piece-1 secure-cookie review, multi-replica deploys, a bundler or framework, web fonts, and new Python dependencies.

## Open questions
- How an existing account's role changes after creation is not named. Assumption: role is set at creation and any later change uses the existing account/store path, with session validation ending stale sessions.
- The global rule that admins view a learner's history read-only is not part of this piece's account work. Assumption: no new history screen is added here.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-frontend.md#rules-for-every-piece`
- `docs/aws-assist-frontend.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-frontend.md#done`
- `docs/aws-assist-frontend.md#piece-2`

