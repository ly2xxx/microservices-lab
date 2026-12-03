# Circuit breaker for s3-storage: status

Design: [`docs/s3-storage-circuit-breaker.md`](../../docs/s3-storage-circuit-breaker.md) · Base branch: `main` · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Circuit breaker module | 005-circuit-breaker-piece-1-circuit-breaker | #27 | #29 | merged |
| 2: Use the breaker in the /video route | 006-circuit-breaker-piece-2-use-the | #31 | #34 | merged |
| 3: Cluster configuration and NetworkPolicy outage demo | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Start piece 3: Cluster configuration and NetworkPolicy outage demo.

## Deviations and follow-ups

- Piece 1, phase 1: "if the state was CLOSED" is implemented as "the state is still CLOSED
  when the call settles" (half-open trial in its own `runTrial`), so a call that
  started before the breaker opened can't change an open breaker's count.
- Piece 1, Ollama review concerns (advisory, not fixed): an `onStateChange` callback
  that throws could corrupt state or replace the original error; `exec` reads
  `now()` twice in the OPEN branch. Low risk because the only planned callback is a
  log line. The design now says `onStateChange` only logs.
- Piece 2, phase 1: the 4xx test's `NoSuchKey` error carries `$metadata.httpStatusCode: 404`
  (as real S3 errors do); a bare error with no HTTP status counts as a failure under
  piece 1's `isCircuitFailure`. Phase 1's stream-error test writes one chunk before
  failing so the response headers are sent.
- Piece 2, phase 2: the new child-process test reuses the existing `spawnSync`/`join`
  imports instead of importing them again, which wouldn't compile.
- Piece 2, Ollama review concerns (advisory): non-default `CB_*`/`S3_*` values and the
  state-change log are checked only by reading the source, not at runtime; invalid
  values are tested only as `"abc"` (not `0`, `-1`, `1.5`, `""`). Follow-up: the
  live demo in piece 3 is the runtime check.
