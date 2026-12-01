# Epic 001: Playwright end-to-end deployment checks

Design: `docs/playwright-e2e.md`

Started: 2026-12-01
Status: complete

| Piece | Feature | Issue | PR | State |
| :-- | :-- | :-- | :-- | :-- |
| 1 — Playwright harness and endpoint wait script | 002-playwright-e2e-piece-1-harness-and | #6 | #12 | merged |
| 2 — Run the checks at the end of the deploy job | 003-playwright-e2e-piece-2-run-checks | #14 | #16 | merged |

## Log

- 2026-12-01: design document written; design PR opened for review.
- 2026-12-01: piece 1 merged (#12). 3 phases: harness, wait script, .gitignore
  and scope guard. Deviations: Windows-local test runner needed WSL paths, LF
  stub scripts and command-line exports (CI unaffected).
- 2026-12-01: piece 2 built (#16, feature 003). 1 phase: the four post-seed
  steps appended to the `deploy` job and one workflow test. The feature branch
  was recreated from main after the phase branch was cut, so the phase commit
  was rebased onto it before the phase check passed. Deviations: the piece-1
  `tests/test_scope_guard.py` pins HEAD to the piece-1 approved tag and cannot
  pass once later commits exist, so it is retired here.
- 2026-12-01: epic complete. Manual acceptance left: run the deploy workflow
  with `action=deploy` and confirm `Run end-to-end deployment checks` fails
  when `BASE_URL` is unreachable.
