<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#piece-1@8597d1a -->
# Intent: s3-storage circuit breaker module

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
`s3-storage` maintainers lack a reusable way to stop sending requests to S3 after repeated failures. Today every video request still waits on S3, so an S3 or network outage can become repeated slow/failed requests and noisy error logs. This piece supplies the tested breaker behavior in isolation so a later change can adopt it safely.

## Outcome
A tested, dependency-free circuit breaker module exists in `s3-storage/src/circuit-breaker.ts`, providing `CircuitBreaker`, `CircuitOpenError`, `isCircuitFailure`, and the `CircuitState` type. It supports configurable failure threshold, reset timeout, failure predicate, clock, and optional state-change callback; it implements CLOSED/OPEN/HALF_OPEN behavior, status reporting, and `retryAfterSeconds`. The s3-storage service’s existing HTTP behavior remains unchanged in this piece, and no new npm dependency is added.

## Done when
- The breaker lives only in `s3-storage` as a new `circuit-breaker.ts` module, uses states named exactly `CLOSED`, `OPEN`, and `HALF_OPEN`, and adds no npm dependency or `package-lock.json` change.
- The breaker opens after exactly 5 counted consecutive failures and not 4; errors from the wrapped operation are always rethrown.
- While `OPEN` before the reset timeout, calls reject with `CircuitOpenError` without invoking the wrapped operation; `retryAfterSeconds` is exposed, minimum 1, and 1 while a trial is in flight. At or after the reset timeout, exactly one `HALF_OPEN` trial runs while concurrent calls are rejected; trial success or uncounted error returns to `CLOSED`, and counted trial failure returns to `OPEN` with a new `openedAt`.
- `isCircuitFailure` counts all errors except those with `$metadata.httpStatusCode` 400–499; 404 and 403 never open the breaker and reset the consecutive failure count. A success or uncounted error resets the count.
- `status()` returns `{ state, consecutiveFailures, openedAt, nextAttemptAt }` with both timestamps `null` when `CLOSED`, and never changes state; `onStateChange` calls happen in order.
- `s3-storage/package.json`’s test script builds and runs both `dist/index.test.js` and `dist/circuit-breaker.test.js`; the new tests cover open threshold, open rejection without calling the operation, `retryAfterSeconds`, non-counted 404/403, half-open single trial and concurrent rejection, trial outcomes, state-change callbacks, and `status()` shape using an injected clock with no network, credentials, or real waiting.
- The existing tests still pass.

## Not in scope
- Wiring the breaker into `s3-storage/src/index.ts` or changing `/video` behavior, status codes, headers, streaming, or logging in this piece.
- S3 client timeout configuration, environment-variable defaults, and `503`/`Retry-After` behavior; those belong to later pieces.
- Changing `video-streaming/`, `scripts/`, `e2e/`, or `.github/workflows/`; bucket policies or IAM; sharing breaker state between replicas; readiness/liveness probes tied to the breaker.
- New npm dependencies or package-lock changes.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/s3-storage-circuit-breaker.md#rules-for-every-piece`
- `docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess`
- `docs/s3-storage-circuit-breaker.md#piece-1`

