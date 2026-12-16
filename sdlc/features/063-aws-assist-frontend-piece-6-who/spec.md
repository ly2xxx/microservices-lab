<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-6@aa86084 -->
## Summary
The AWS Assist page gains one identity display for the signed-in account and role, with an explicit read-only “Viewing as” state for admins viewing a learner and a way to stop viewing. Login, session expiry and logout now consistently return to or show the login card, clear page state, and admin account management shows roles while omitting self-management actions on the admin’s own row.

## Behaviour
1. Given no authenticated identity, when the page loads, then the login card is shown with the heading “Log in to AWS Assist” and a `Token` field, and no identity display or logout button is shown.
2. Given a rendered page, when the header is inspected, then there is no `#session-bar` or `#whoami` element and the only identity display is `#identity`.
3. Given a learner session, when `renderIdentity()` runs, then `#identity` is visible, `#identity-name` shows the learner’s name, `#identity-role` shows `Learner`, `#view-as-stop` is hidden, and `#logout` is visible.
4. Given an admin session not viewing another learner, when `renderIdentity()` runs, then `#identity` is visible, `#identity-name` shows the admin’s name, `#identity-role` shows `Admin`, `#view-as-stop` is hidden, and `#logout` is visible.
5. Given an admin viewing learner `bob`, when `renderIdentity()` runs, then `#identity-role` shows `Viewing as bob (read-only)` and `#view-as-stop` is visible.
6. Given an admin viewing a learner, when `#view-as-stop` is clicked, then `#view-as` is set to `""`, a `change` event is dispatched, and `renderIdentity()` redraws the identity as the admin’s normal `Admin` state.
7. Given `identityChip` receives no `me` or a `me` whose `whoLabel(me)` is `""`, when it is called, then it returns `null`.
8. Given `identityChip` receives the nameless machine-credential admin `{ name: null, admin: true }`, when it is called, then it returns name `admin` and role `Admin`.
9. Given `identityChip` receives an admin with an empty or missing `viewAs`, when it is called, then it returns role `Admin` and `readOnly` false.
10. Given `roleLabel` receives `"admin"`, when it is called, then it returns `Admin`; given `roleLabel` receives `"learner"`, `null`, or `undefined`, when it is called, then it returns `Learner`.
11. Given a failed login response that is not a session-expiry response, when `showLogin(message)` runs, then `#login-error` keeps the failure message and no session-ended message replaces it.
12. Given an API request returns 401 while `whoLabel(currentMe)` is non-empty, when `api()` or `load()` handles it, then `showLogin("Your session ended. Log in again.")` is called.
13. Given an API request returns 401 while `currentMe` is null, when `api()` or `load()` handles it, then `showLogin("")` is called and the session-ended message is not written.
14. Given `showLogin()` runs, when it completes, then it ends by calling `clearViews()`.
15. Given `clearViews()` runs, when it completes, then `currentMe` and `openConversationId` are null; `identity`, `logout`, `chat`, `history-toggle` and `admin-toggle` are hidden; the text of `identity-name`, `identity-role`, `learner-token` and `ask-status` is emptied; `messages`, `conversation-list`, `progress-rows` and `learner-list` are emptied with `replaceChildren()`; `#view-as` is `""`; and the admin and history drawers are closed.
16. Given the user logs out successfully, when the logout response completes, then the login card is shown and the identity and all page views are cleared.
17. Given a logout request fails, when the failure is handled, then the page remains and the failure message is written to `#identity-role`.
18. Given an admin creates a new account, when the form is submitted, then `addLearner(name, role)` posts `{ body: { name, role } }` using the selected `#learner-role` value, and after success `#learner-role` is reset to `learner`.
19. Given the account-management list renders a learner row, when the row is built, then a `span` with `roleLabel(learner.role)` is appended after the name.
20. Given the account-management list renders an admin’s own row, when `isOwnRow(currentMe, learner)` is true, then the row omits the Disable and New token buttons; for any other row those buttons remain available.
21. Given an admin’s own row has a nameless admin session, when `isOwnRow` is called, then it returns false because `me.name` is not a string equal to `learner.name`.
22. Given a token reset succeeds for an account, when the row is redrawn, then `learnerRow({ ...learner, ...applied.learner })` keeps the account’s role.
23. Given `loadMe()` reloads the current account, when it completes, then it calls `renderIdentity()` instead of updating `#whoami` or `#session-bar`.
24. Given `loadLearners()` has populated `#view-as`, when it completes, then it calls `renderIdentity()`.
25. Given the `#view-as` selection changes and `applyViewAs` runs, when the change handler completes, then it calls `renderIdentity()`.
26. Given the committed page and TypeScript sources, when `npm --prefix aws-assist-ui/web test` runs offline, then the page tests pass and the committed `aws-assist-ui/index.html` matches the generated build.
27. Given the repository test suite, when `python -m pytest -q` runs offline, then the pytest tests pass.

## Interfaces
### `aws-assist-ui/web/src/accounts.ts`
Add these after `applyTokenReset` and before the `declare function api` comment, in this order:

```ts
function identityChip(
  me: Me | null | undefined,
  viewAs: string | null | undefined
): { name: string; role: string; readOnly: boolean } | null;

const SESSION_ENDED: string;

function loginMessage(me: Me | null | undefined, status: number): string;

function roleLabel(role: string | null | undefined): string;

function isOwnRow(me: Me | null | undefined, learner: LearnerRow): boolean;
```

`SESSION_ENDED` has the value `"Your session ended. Log in again."`.

### `aws-assist-ui/web/src/types.ts`
Remove the unused `ApiOptions` type.

### `aws-assist-ui/web/src/main.ts`
Change or add these page functions:

```ts
function showLogin(message: string = ""): void;

function clearViews(): void;

function renderIdentity(): void;

function addLearner(name: string, role: string); // existing return type unchanged
```

Wiring changes:
- `api()` and `load()` call `showLogin(loginMessage(currentMe, response.status))` on a 401.
- Logout keeps calling `showLogin()`.
- `loadMe()` ends with `renderIdentity()`.
- `loadLearners()` calls `renderIdentity()` after `populateViewAs`.
- The `#view-as` change handler calls `renderIdentity()` after `applyViewAs`.
- The `#view-as-stop` click handler sets `#view-as` to `""` and dispatches `new Event("change")`.
- `addLearner` posts `{ body: { name, role } }`; the form passes `$("learner-role").value`; after success `#learner-role` is reset to `learner`.
- `learnerRow` appends `element("span", roleLabel(learner.role), "role")` after the name and returns before the Disable and New token buttons when `isOwnRow(currentMe, learner)` is true.
- A token reset redraws with `learnerRow({ ...learner, ...applied.learner })`.
- A failed logout writes its message to `#identity-role`.

### `aws-assist-ui/web/index.html`
The login-state rule becomes:

```css
body.login-only > :not(#login) { display: none !important; }
```

`<form id="login" hidden>` stays first in `<body>` and gains `<h2>Log in to AWS Assist</h2>` before the Name label. The `login-password` label reads `Token`; its id, `type="password"` and autocomplete are unchanged.

Remove `<header id="session-bar">` and `#whoami`. The one `<header>` contains, in order:
- `<h1>AWS Assist</h1>`
- `<span id="identity" hidden>` containing `<strong id="identity-name">`, `<span id="identity-role">`, and `<button id="view-as-stop" type="button" hidden>Stop viewing</button>`
- `<button id="logout" type="button" hidden>Log out</button>`
- today’s history/admin toggles, region, refresh and generated controls

After `#learner-name`, add:

```html
<select id="learner-role" aria-label="Role">
  <option value="learner" selected>Learner</option>
  <option value="admin">Admin</option>
</select>
```

Add these styles:

```css
#login {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: min(360px, calc(100vw - 32px));
  margin: 12vh auto 0;
  padding: 24px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 10px;
}

#login h2 {
  margin: 0 0 8px;
}

#identity {
  display: inline-flex;
  gap: 6px;
}

#identity-role {
  border-radius: 999px;
  background: var(--muted);
}
```

## Out of scope
- Server-side authentication, account roles, sessions, `/api/me`, or machine-credential behaviour.
- The piece 7 survey-sheet visual restyle beyond the login card and identity styles listed for this piece.
- Other AWS Assist frontend pieces, diagram geometry or per-kind colours, deployment/TLS changes, new dependencies, a bundler or framework, web fonts, pod inspector or LiteLLM exposure, and multi-replica deploys.

## Open questions
None.
