# AWS assist workspace: status

Design: [`docs/aws-assist-workspace.md`](../../docs/aws-assist-workspace.md) · Base branch: `epic/aws-assist-workspace` (one pull request into `main` at the end) · State: complete

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: JSON logs and request ids in the AWS assist UI | microservices-lab | 054-aws-assist-workspace-piece-1-json | #431, #433, #434, #436, #444 | #441 | merged |
| 2: The same for the tools server and the pod inspector | microservices-lab | 055-aws-assist-workspace-piece-2-json | #446 | #450 | merged |
| 3: The chat under the diagram | microservices-lab | 056-aws-assist-workspace-piece-3-the | #452, #456 | #454 | merged |
| 4: The admin's drawer | microservices-lab | 057-aws-assist-workspace-piece-4-the | #458 | #460 | merged |

## Decisions

- The user asked for: errors that show up in the logs like a production app's (ready for OpenTelemetry later), and
  the tutor chat beside the diagram instead of on a separate Tutor tab.
- Made here: stdout JSON lines, not log files (read-only root filesystems; collectors read stdout); one stdlib-only
  module shared like `pod-inspector/aws.py`; OpenTelemetry field names; a request id per request, returned in
  `X-Request-Id`, carried into the tools server, and shown by the page in every error; logs first (pieces 1-2), the
  layout after (pieces 3-4); the chat docks under the diagram, history and admin tools in drawers; no new
  dependency, setting or secret.

## Next

Epic complete: main merged into the epic, the `base:` lines removed from `sdlc.yml`, the final pull request into
`main` is with the user.

## Deviations and follow-ups

- Piece 1 (feature 054): planned four times. The first plan followed the design's "error bodies carry request_id",
  which would break 34 exact body assertions in 12 frozen test files; the design moved the id to the header only
  (#432) and the piece was re-planned (#433), but a plan-only re-plan kept the old spec, so the intent was revised
  (#434); a prototype then showed four tests in `tests/test_aws_assist_ui_errors.py` to update, named in the design
  (#435) and re-planned (#436). Lesson kept: prototype each piece and run the suite before its plan. Built
  (#437, #438, #439, #440), real checks (JSON stdout from a real run, the id on a page error in Chromium), review
  follow-ups #442/#443 (ids on the 401/409/logout texts; the late-failure line names the request), re-verified (#444).
  Deviations: one `except` branch; a late failure logs its own ERROR line; the logout text keeps a pinned prefix.
  Whole Python suite: 1294.
- Piece 2 (feature 055): prototyped before planning (only the named pod-inspector test broke), planned once, built
  (#447, #448, #449); real runs of the tools server (an MCP client with `X-Request-Id`: every line JSON, the tool line
  carries the id, no query) and the pod inspector. Deviations: `_request_id` also guards the context property that
  raises outside a request; the pod inspector puts its folder on `sys.path` for `jsonlog`; its request lines use
  levels by status like the UI's. Accepted review notes: keep-alive timing (the pod inspector speaks HTTP/1.0); the
  spec's `abc` example is shorter than `REQUEST_ID_RE`. Whole suite: 1308.
- Piece 3 (feature 056): prototyped and checked in Chromium before planning; planned once, built (#453), checked in
  Chromium as a learner (chat under the diagram, the drawer's toggle/close/Escape, "Explain this" keeps the diagram).
  Review follow-up #455: `#chat` after `</main>` as specified, with `<main>` `display: contents` in one workspace
  grid; re-verified (#456). Deviations: the pure `showChat(doc)` (anchorNode is pinned by the companion tests);
  `applyViewAs` uses the admin identity (only the admin views as someone). Whole suite: 1314.
- Piece 4 (feature 057): prototyped before planning; planned once, built, checked in Chromium as the admin (drawer
  open, add keeps it open, one drawer at a time, View as closes it and shows the learner's chat read-only, a routed
  503 shows the error with the request id and Retry works). Deviations: piece 3's CSS test pinned the selector
  order (`#admin-drawer, #history-drawer`); the `#view-as` change listener also closes the drawer, because a
  programmatic select doesn't focus. Accepted review notes: tests read the source (Chromium covered the runtime);
  `learnerListError` is unused beside `errorText`; a failed reload replaces the earlier rows. Whole suite: 1323.
