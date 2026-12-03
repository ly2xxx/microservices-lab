# Circuit breaker for s3-storage: status

Design: [`docs/s3-storage-circuit-breaker.md`](../../docs/s3-storage-circuit-breaker.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Circuit breaker module | 005-circuit-breaker-piece-1-circuit-breaker | #27 | #29 | merged |
| 2: Use the breaker in the /video route | | | | planned |
| 3: Cluster configuration and NetworkPolicy outage demo | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Start piece 2: Use the breaker in the /video route.

## Deviations and follow-ups

- Piece 1, phase 1: "if the state was CLOSED" is implemented as "the state is still CLOSED
  when the call settles" (half-open trial in its own `runTrial`), so a call that
  started before the breaker opened can't change an open breaker's count.
- Piece 1, Ollama review concerns (advisory, not fixed): an `onStateChange` callback
  that throws could corrupt state or replace the original error; `exec` reads
  `now()` twice in the OPEN branch. Low risk because the only planned callback is a
  log line. The design now says `onStateChange` only logs.
