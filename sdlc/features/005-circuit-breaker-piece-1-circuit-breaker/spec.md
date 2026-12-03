<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#piece-1@ee951b4 -->
## Summary
Adds a new dependency-free circuit breaker module at `s3-storage/src/circuit-breaker.ts` exporting `CircuitBreaker`, `CircuitOpenError`, `isCircuitFailure`, and `CircuitState`. It provides CLOSED/OPEN/HALF_OPEN behavior, status reporting, retry-after reporting, and unit tests while leaving the existing `s3-storage` HTTP behavior and dependencies unchanged.

## Behaviour
1. Given a `CircuitBreaker` with `failureThreshold: 5`, when exactly four consecutive counted failures occur, then `status().state` is `"CLOSED"` and `status().consecutiveFailures` is `4`.
2. Given a `CircuitBreaker` with `failureThreshold: 5`, when the fifth consecutive counted failure occurs, then `status().state` is `"OPEN"`, `status().consecutiveFailures` is `5`, `status().openedAt` is the injected clock value at that failure, and `status().nextAttemptAt` is `openedAt + resetTimeoutMs`.
3. Given `exec(fn)` invokes `fn`, when `fn` rejects with any error, then that same error is rethrown to the caller.
4. Given the breaker is `OPEN` and the injected clock is before `nextAttemptAt`, when `exec(fn)` is called, then `fn` is not invoked.
5. Given the breaker is `OPEN` and the injected clock is before `nextAttemptAt`, when `exec(fn)` is called, then it rejects with an instance of `CircuitOpenError` whose `name` is `"CircuitOpenError"`.
6. Given the breaker is `OPEN` and the injected clock is before `nextAttemptAt`, when the `CircuitOpenError` is inspected, then `retryAfterSeconds` equals `max(1, ceil((nextAttemptAt - now()) / 1000))`.
7. Given the breaker is `HALF_OPEN` with a trial in flight, when a concurrent `exec(fn)` is called, then `fn` is not invoked.
8. Given the breaker is `HALF_OPEN` with a trial in flight, when a concurrent `exec(fn)` is called, then it rejects with `CircuitOpenError` and `retryAfterSeconds` is `1`.
9. Given the breaker is `OPEN` and the injected clock is at or after `nextAttemptAt`, when `exec(fn)` is called, then the state becomes `HALF_OPEN` and `fn` is invoked once as the sole trial.
10. Given a `HALF_OPEN` trial resolves successfully, when it settles, then the state becomes `CLOSED` and `consecutiveFailures` is `0`.
11. Given a `HALF_OPEN` trial rejects with an uncounted error whose `$metadata.httpStatusCode` is 400–499, when it settles, then the state becomes `CLOSED` and `consecutiveFailures` is `0`.
12. Given a `HALF_OPEN` trial rejects with a counted failure, when it settles, then the state becomes `OPEN` and `openedAt` is updated to the injected clock value at that failure.
13. Given the breaker is `CLOSED` with a nonzero `consecutiveFailures`, when `exec(fn)` resolves successfully, then `consecutiveFailures` becomes `0` and the state remains `CLOSED`.
14. Given the breaker is `CLOSED` with a nonzero `consecutiveFailures`, when `exec(fn)` rejects with an uncounted error whose `$metadata.httpStatusCode` is 400–499, then `consecutiveFailures` becomes `0` and the state remains `CLOSED`.
15. Given a `CircuitBreaker` constructed with a custom `isFailure` predicate, when `exec(fn)` rejects with an error for which that predicate returns `true`, then `consecutiveFailures` increments.
16. Given a `CircuitBreaker` constructed with a custom `isFailure` predicate, when `exec(fn)` rejects with an error for which that predicate returns `false`, then `consecutiveFailures` becomes `0` and the state remains `CLOSED`.
17. Given `isCircuitFailure(err)`, when `err.$metadata.httpStatusCode` is a number from 400 through 499 inclusive, then it returns `false`.
18. Given `isCircuitFailure(err)`, when `err` has no `$metadata`, no `httpStatusCode`, a non-number `httpStatusCode`, or a status outside 400–499, then it returns `true`.
19. Given `isCircuitFailure(err)`, when `err` is `null` or a non-object value, then it returns `true`.
20. Given the breaker is `CLOSED`, when `status()` is called, then it returns `{ state: "CLOSED", consecutiveFailures, openedAt: null, nextAttemptAt: null }` and does not change state.
21. Given the breaker is `OPEN`, when `status()` is called, then it returns `state: "OPEN"`, the epoch-ms `openedAt`, and `nextAttemptAt` equal to `openedAt + resetTimeoutMs`, and does not change state.
22. Given the breaker transitions `CLOSED`→`OPEN`→`HALF_OPEN`→`CLOSED`, when the transitions occur, then `onStateChange` is called in order with `("CLOSED","OPEN")`, `("OPEN","HALF_OPEN")`, and `("HALF_OPEN","CLOSED")`.
23. Given the `s3-storage` package, when `npm test` is run, then it executes `npm run build && node --test dist/index.test.js dist/circuit-breaker.test.js`.
24. Given the new `dist/circuit-breaker.test.js` suite, when it is run without network access or AWS credentials, then it passes using the injected clock and without real waiting.
25. Given the existing `s3-storage` tests, when `npm test` is run, then they still pass.
26. Given the `s3-storage` package metadata and lockfile, when dependencies are inspected, then no npm dependency is added and `package-lock.json` is unchanged.

## Interfaces
**`s3-storage/src/circuit-breaker.ts` (new)**
```ts
export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";

class CircuitBreaker {
    constructor(options: {
        failureThreshold: number;
        resetTimeoutMs: number;
        isFailure?: (err: unknown) => boolean;
        now?: () => number;
        onStateChange?: (from: CircuitState, to: CircuitState) => void;
    });

    exec<T>(fn: () => Promise<T>): Promise<T>;

    status(): {
        state: CircuitState;
        consecutiveFailures: number;
        openedAt: number | null;
        nextAttemptAt: number | null;
    };
}

class CircuitOpenError extends Error {
    name: "CircuitOpenError";
    retryAfterSeconds: number;
}

function isCircuitFailure(err: unknown): boolean;

module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure };
```
Defaults: `isFailure = isCircuitFailure`, `now = Date.now`; `onStateChange` is optional.

**`s3-storage/package.json`**
- Change only `scripts.test` to: `"npm run build && node --test dist/index.test.js dist/circuit-breaker.test.js"`.

**`s3-storage/src/circuit-breaker.test.ts` (new)**
- Compiled to `dist/circuit-breaker.test.js`; uses `node:test`, `node:assert`, and an injected fake clock. No production exports.

## Out of scope
- Wiring the breaker into `s3-storage/src/index.ts` or changing `/video` behavior, status codes, headers, streaming, or logging.
- S3 client timeout configuration, environment-variable defaults, and `503`/`Retry-After` behavior.
- Changing `video-streaming/`, `scripts/`, `e2e/`, `.github/workflows/`, Kubernetes deployment files, or Terraform.
- Bucket policies, IAM, sharing breaker state between replicas, and readiness/liveness probes tied to the breaker.
- New npm dependencies or `package-lock.json` changes.

## Open questions
- The approved design does not state `status()` values while the breaker is `HALF_OPEN`, nor `consecutiveFailures` after a counted `HALF_OPEN` trial failure. Assumption: during `HALF_OPEN`, `status().state` is `"HALF_OPEN"`, `openedAt` remains the timestamp from the opening that led to the trial, `nextAttemptAt` is `null`, and `consecutiveFailures` remains at its pre-trial value; after a counted trial failure, the breaker is `OPEN` with a new `openedAt` and `consecutiveFailures` remains at `failureThreshold` until a success or uncounted error resets it.
- The approved design does not specify the `CircuitOpenError` constructor parameters or message. Assumption: tests rely only on `instanceof`, `name === "CircuitOpenError"`, and `retryAfterSeconds`; no specific message is required.
