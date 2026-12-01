# Epic 001: Playwright end-to-end deployment checks

Design: `docs/playwright-e2e.md`

Started: 2026-12-01
Status: in progress

| Piece | Feature | Issue | PR | State |
| :-- | :-- | :-- | :-- | :-- |
| 1 — Playwright harness and endpoint wait script | 002-playwright-e2e-piece-1-harness-and | #6 | #12 | merged |
| 2 — Run the checks at the end of the deploy job | | | | planned |

## Log

- 2026-12-01: design document written; design PR opened for review.
- 2026-12-01: piece 1 merged (#12). 3 phases: harness, wait script, .gitignore
  and scope guard. Deviations: Windows-local test runner needed WSL paths, LF
  stub scripts and command-line exports (CI unaffected).
- 2026-12-01: piece 2 next — run the checks at the end of the deploy job.
