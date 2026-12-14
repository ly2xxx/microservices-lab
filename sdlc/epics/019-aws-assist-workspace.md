# AWS assist workspace: status

Design: [`docs/aws-assist-workspace.md`](../../docs/aws-assist-workspace.md) · Base branch: `epic/aws-assist-workspace` (one pull request into `main` at the end) · State: designed

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: JSON logs and request ids in the AWS assist UI | microservices-lab | | | | planned |
| 2: The same for the tools server and the pod inspector | microservices-lab | | | | planned |
| 3: The chat under the diagram | microservices-lab | | | | planned |
| 4: The admin's drawer | microservices-lab | | | | planned |

## Decisions

- The user asked for: errors that show up in the logs like a production app's (ready for OpenTelemetry later), and
  the tutor chat beside the diagram instead of on a separate Tutor tab.
- Made here: stdout JSON lines, not log files (read-only root filesystems; collectors read stdout); one stdlib-only
  module shared like `pod-inspector/aws.py`; OpenTelemetry field names; a request id per request, returned in
  `X-Request-Id`, carried into the tools server, and shown by the page in every error; logs first (pieces 1-2), the
  layout after (pieces 3-4); the chat docks under the diagram, history and admin tools in drawers; no new
  dependency, setting or secret.

## Next

The user reviews and merges this design; then epic branch `epic/aws-assist-workspace` from `main`, the `base:` line
in `.github/workflows/sdlc.yml`, and piece 1's `sdlc` issue.

## Deviations and follow-ups
