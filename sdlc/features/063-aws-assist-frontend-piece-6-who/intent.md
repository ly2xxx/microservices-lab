<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-6@7b6cc29 -->
# Intent: AWS Assist frontend piece 6: who is logged in

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People using the AWS Assist page cannot reliably tell which account or role is active, and an admin viewing a learner’s history can mistake the read-only view for their own session. Login, logout and session expiry are not consistently explained, so users lose context or try to act in the wrong mode.

## Outcome
Every page session has one clear identity display naming the signed-in account and role. An admin viewing a learner sees an explicit read-only state and can stop viewing; login and logout are predictable, an ended session returns to a clear login card with an explanation, and all page views are emptied. Admin account management shows roles and does not offer self-management actions on the admin’s own row. This belongs in `aws-assist-ui/web`.

## Done when
- The page has one identity display that shows a learner as `Learner`, an admin as `Admin`, and an admin viewing another learner as `Viewing as <name> (read-only)` with a way to stop viewing; no separate whoami/session bar is shown.
- The login card is presented as “Log in to AWS Assist” with a `Token` field; a failed login keeps its own error, while a 401 during an active session shows “Your session ended. Log in again.” and clears all views and identity.
- Logout returns to the login card and clears the identity and page views; stopping a view-as returns the admin out of the read-only learner view and redraws identity.
- Admin account management lets a new account be created as Learner or Admin, shows each account’s role, and on the admin’s own row omits Disable and New token; a token reset keeps the account’s role.
- The piece’s specified page tests and pytest tests pass, and the generated page matches its frontend build.
- The existing tests still pass.

## Not in scope
- Server-side authentication, account roles, sessions, `/api/me`, or machine-credential behaviour.
- The piece 7 survey-sheet visual restyle beyond the login card and identity styles listed for this piece.
- Other AWS Assist frontend pieces, diagram geometry or per-kind colours, deployment/TLS changes, new dependencies, a bundler or framework, web fonts, pod inspector or LiteLLM exposure, and multi-replica deploys.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-frontend.md#rules-for-every-piece`
- `docs/aws-assist-frontend.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-frontend.md#done`
- `docs/aws-assist-frontend.md#piece-6`

