<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#done,docs/s3-storage-circuit-breaker.md#piece-2@3e4db47 -->
# Intent: Use the circuit breaker in the video route

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Viewers requesting `/video` can still hang while S3 is unavailable, even though `s3-storage` now has a circuit breaker, because the route does not use it and SDK retries delay failure. This delays clear errors and makes brief S3 outages feel like extended stalls. Operators also lack a breaker-status endpoint and cannot see the service recovering by itself.

## Outcome
`s3-storage`’s `/video` route uses the breaker so a viewer gets an immediate `503` with `Retry-After` while S3 is down, and the service recovers by itself after the reset timeout with a single trial. `GET /health/circuit` exposes breaker status, S3 body-stream errors are logged and cleanly destroy only that response, and the standalone entry configures breaker thresholds and S3 timeouts from the approved environment variables while making one S3 attempt. The service accepts an injected breaker for tests and otherwise uses the approved default breaker. Existing `/video` behavior, CommonJS export, entry-guard errors, and the existing circuit-breaker module/package contracts remain intact.

## Done when
- While the breaker is OPEN, `/video` returns `503` with `Retry-After` from `CircuitOpenError.retryAfterSeconds`, logs `Circuit breaker is OPEN: not calling S3 for <key>.`, and `sentCommands` stops growing; while CLOSED the existing 404 and 500 responses remain.
- After the injected clock passes 15 s, one successful S3 call closes the breaker and `/video` streams again; `GET /health/circuit` returns `200` JSON matching `breaker.status()`.
- A body stream that emits `'error'` logs `Video stream from S3 failed.`, destroys the failed response, and leaves the server able to answer the next request.
- The standalone entry accepts positive integer `CB_FAILURE_THRESHOLD`, `CB_RESET_TIMEOUT_MS`, `S3_CONNECTION_TIMEOUT_MS`, and `S3_REQUEST_TIMEOUT_MS` (defaults 5, 15000, 1000, 3000), rejects an invalid set value with `Please specify a positive integer in environment variable <NAME>.`, builds the S3 client with `maxAttempts: 1` and the configured connection/request timeouts, and logs `Circuit breaker <from> -> <to>.` on state changes.
- The s3-storage unit suite and contract tests cover the new route, health, stream-error, clock-driven recovery, and entrypoint/client-configuration behavior; `tests/test_s3_storage_entrypoint.py` checks `maxAttempts: 1`, `connectionTimeout: S3_CONNECTION_TIMEOUT_MS`, `requestTimeout: S3_REQUEST_TIMEOUT_MS`, and `region: AWS_REGION`; verification runs `npm --prefix s3-storage ci && npm --prefix s3-storage test` and `python -m pytest tests -q`.
- The existing tests still pass.

## Not in scope
No changes to `video-streaming/`, `scripts/`, `e2e/`, or `.github/workflows/`; no new npm dependencies and no `package-lock.json` change. No bucket policies or IAM changes; no sharing breaker state between replicas; no readiness/liveness probes tied to the breaker; no changes to unrelated `/video` behavior or existing entrypoint error messages.

## Open questions
None

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/s3-storage-circuit-breaker.md#rules-for-every-piece`
- `docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess`
- `docs/s3-storage-circuit-breaker.md#done`
- `docs/s3-storage-circuit-breaker.md#piece-2`

