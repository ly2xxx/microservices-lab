<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-accounts.md#rules-for-every-piece,docs/aws-assist-accounts.md#facts-the-plan-must-not-guess,docs/aws-assist-accounts.md#done,docs/aws-assist-accounts.md#piece-2@58bdbd0 -->
## Summary
Adds a read-only view-as mode for admins on the Tutor tab: the existing conversation and progress GETs return a selected learner's data in the existing shapes, while learner logins and learner-only POST routes remain unchanged. The page gains a learner selector, a read-only banner, and hides write/answer controls while viewing as someone. Existing tests continue to pass.

## Behaviour
1. Given a logged-in admin, when they request `GET /api/conversations?learner=<name>` for a known learner, then the response is 200 with `[Conversation]` containing only that learner's conversations.
2. Given a logged-in admin, when they request `GET /api/conversations/<uuid>?learner=<name>` for a known learner and a conversation belonging to that learner, then the response is 200 with `{"conversation", "messages"}` containing that learner's conversation and messages.
3. Given a logged-in admin, when they request either conversation GET without a non-empty `learner` query parameter, then the response is 400 `{"error": "learner is required"}`.
4. Given a logged-in admin, when they request either conversation GET with an unknown `learner`, then the response is 404 `{"error": "learner not found"}`.
5. Given a logged-in learner, when they request `GET /api/conversations?learner=<other name>`, then the response is 200 with only their own conversations and the `learner` query is ignored.
6. Given a logged-in learner, when they request `GET /api/conversations/<uuid>?learner=<other name>`, then the response is the same as without the query and only their own conversation can be returned.
7. Given a logged-in admin, when they POST to any route guarded by `_learner_only()`, then the response is 403 `{"error": "admin cannot use learner routes"}` and no learner history or daily-limit state changes.
8. Given no history store, when a logged-in admin or learner requests either conversation GET, then the response is 503 `{"error": "history store unavailable"}`.
9. Given the admin's Tutor tab, when the learner list is loaded or reloaded, then `#view-as` contains the option `— pick a learner —` plus one option for every learner returned by `GET /api/admin/learners`, including disabled learners.
10. Given the admin's learner list is empty, when `#view-as` is populated, then it contains only `— pick a learner —`.
11. Given an admin selects a learner in `#view-as`, when the selection changes, then `#progress`, `#conversations`, `#tutor-main` and `#view-as-banner` are shown.
12. Given an admin selects a learner in `#view-as`, when the selection changes, then `#view-as-banner` text is exactly `Viewing as <name> (read-only)`.
13. Given an admin selects a learner in `#view-as`, when the selection changes, then `#new-conversation`, `#mode`'s label, `#ask` and the check-answer buttons are hidden.
14. Given an admin selects the empty `— pick a learner —` choice, when the selection changes, then `#progress`, `#conversations`, `#tutor-main` and `#view-as-banner` are hidden.
15. Given an admin selects the empty `— pick a learner —` choice, when the selection changes, then `#new-conversation`, `#mode`'s label, `#ask` and the check-answer buttons are shown.
16. Given the admin's Tutor tab first loads with no learner selected, when the page is ready, then `#progress`, `#conversations`, `#tutor-main` and `#view-as-banner` are hidden and `#new-conversation`, `#mode`'s label, `#ask` and the check-answer buttons are shown.
17. Given `viewAsQuery(me, name)` is called with an admin `me` and a non-empty `name`, when it returns, then it returns `"?learner=" + encodeURIComponent(name)`.
18. Given `viewAsQuery(me, name)` is called with a learner `me` or an empty `name`, when it returns, then it returns `""`.
19. Given an admin has selected a learner, when the page requests progress or conversations, then the paths are `/api/progress`, `/api/conversations`, and `/api/conversations/<uuid>` with `viewAsQuery(currentMe, selectedName)` appended.
20. Given no learner is selected or the user is a learner, when the page requests progress or conversations, then `viewAsQuery` appends nothing.
21. Given a learner logs in, when they use the Tutor tab, then no `#view-as` select or `#view-as-banner` is shown and their own progress, conversations, answers and permissions are unchanged.
22. Given the full test suite, when run offline, then all existing tests still pass.

## Interfaces

**`aws-assist-ui/app.py`**
- `Handler._reader(self) -> Learner` — new helper. A learner login returns that learner and ignores any `learner` query parameter. An admin reads the `learner` query parameter: missing or empty sends 400 `{"error": "learner is required"}`; an unknown name sends 404 `{"error": "learner not found"}`; a known name returns the `Learner`.
- Existing `Handler._progress(self)` — no signature change; uses `_reader(self)` and preserves its existing response shape and errors.
- Existing handlers reached from `Handler._handle(method)` for `GET /api/conversations` and `GET /api/conversations/<uuid>` — no new route names; they use `_reader(self)` and the existing `Store.list_conversations`, `Store.get_conversation` and `Store.list_messages` methods with the returned `Learner.id`. `GET /api/conversations` returns `list[Conversation]`; `GET /api/conversations/<uuid>` returns `{"conversation": Conversation, "messages": list[Message]}`. Both accept the optional query parameter `learner: str`.
- No `Store`, `MemoryStore` or `PostgresStore` method is added or changed.

**`aws-assist-ui/index.html`**
- `viewAsQuery(me, name) -> string` — pure function at the top of the page's `<script>`. `me` is the `/api/me` object `{"name": string | null, "admin": bool}`; `name` is the selected learner name. Returns `""` when `me` is not an admin or `name` is empty; otherwise returns `"?learner=" + encodeURIComponent(name)`.
- `#view-as` — new `<select>` in the admin's Tutor tab. The default option text is exactly `— pick a learner —`; each learner option is labelled with the learner's `name` and supplies that `name` to `viewAsQuery`.
- `#view-as-banner` — new element whose text is exactly `Viewing as <name> (read-only)` when a learner is selected, and is hidden otherwise.
- Existing IDs used by the view-as state: `#progress`, `#conversations`, `#tutor-main`, `#new-conversation`, `#mode`'s label, `#ask`, and the existing check-answer buttons.
- Existing `api(path, options)` remains the page's only fetch helper. The page appends `viewAsQuery(currentMe, selectedName)` to `/api/progress`, `/api/conversations` and `/api/conversations/<uuid>`.

## Out of scope
- Acting as a learner: no admin writes, answers, new conversations, history changes or daily-limit consumption through view-as.
- Changing learner authentication, token handling, learner creation/disable/reset, or admin login behaviour.
- New dependencies, settings, secrets, variables, MCP tools, or routes beyond the existing conversation GETs accepting the admin's learner selection.
- Editing, deleting or exporting a learner's history; the view is read-only only.
- Changing learner progress computation, conversation/message storage, or response schemas.

## Open questions
- The intent names “check-answer buttons” but gives no element id; the assumption is that the existing check-answer controls already wired by the Tutor page are toggled, without adding a new id.
- The intent does not state the `#view-as` option value attribute; the assumption is that each learner option carries the learner's `name` as its value, and the empty choice carries an empty value.
- The intent says “missing `learner`” but not an explicit empty `?learner=`; the assumption is that an empty value is treated like a missing value and returns the same 400 for an admin.
