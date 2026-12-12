<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-2@0f952fe -->
# Intent: AWS Assist Accounts Piece 2: Read-Only View-As

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Admins supporting learners cannot see a learner's conversations, answers and progress from the Tutor tab without using that learner's own session. That makes troubleshooting slow, forces context-sharing, and risks confusing a read-only support task with acting as the learner. The admin needs a safe way to inspect exactly what a learner sees.

## Outcome
In `aws-assist-ui`, an admin can pick a learner on the Tutor tab and view that learner's conversations, answers and progress, explicitly marked read-only, while the learner's own view and permissions are unchanged. The existing conversation GET endpoints accept the admin's learner selection and return that learner's rows in the same shapes; missing or unknown selections return the approved 400/404 errors. A learner's own `?learner=` selection is ignored, and all learner-only POST routes stay forbidden to the admin so view-as never writes history or consumes a learner's daily limit. Page controls for writing/hinting/answering are hidden while viewing as someone, and restored when no learner is selected.

## Done when
- Admin requests to `GET /api/conversations?learner=<name>` and `GET /api/conversations/<uuid>?learner=<name>` return 200 with that learner's rows in the existing conversation/message shapes; missing `learner` returns 400 `{"error": "learner is required"}` and an unknown learner returns 404 `{"error": "learner not found"}`.
- A learner's `?learner=<other name>` is ignored: `GET /api/conversations` and the conversation detail still return only that learner's own rows.
- An admin POST to the learner-only tutor/conversation routes still returns 403, so view-as cannot write history or spend a learner's daily limit.
- The admin's Tutor tab has a `#view-as` select with "— pick a learner —" plus every learner, refreshed when learners change; picking one shows `#progress`, `#conversations`, `#tutor-main` and banner `#view-as-banner` "Viewing as <name> (read-only)", and hides `#new-conversation`, `#mode`'s label, `#ask` and the check-answer buttons; the empty choice hides them again.
- `viewAsQuery(me, name)` returns `""` for a learner or no name, otherwise `"?learner=" + encodeURIComponent(name)`, and the page's progress and conversations API paths append it.
- The existing tests still pass.

## Not in scope
- Acting as a learner: no admin writes, answers, new conversations, history changes or daily-limit consumption through view-as.
- Changing learner authentication, token handling, learner creation/disable/reset, or admin login behavior.
- New dependencies, settings, secrets, variables, MCP tools, or routes beyond the existing conversation GETs accepting the admin's learner selection.
- Editing, deleting or exporting a learner's history; the view is read-only only.

## Open questions
- None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-accounts.md#rules-for-every-piece`
- `docs/aws-assist-accounts.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-accounts.md#done`
- `docs/aws-assist-accounts.md#piece-2`

