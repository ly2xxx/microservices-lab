<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#done,docs/s3-storage-circuit-breaker.md#piece-2@e88fcfe -->
## Summary
`s3-storage`’s `/video` route will run its S3 `GetObjectCommand` through the existing circuit breaker, so viewers get an immediate `503` with `Retry-After` while S3 is failing and the service recovers after the reset timeout. Operators get `GET /health/circuit`, and the standalone entry configures breaker thresholds and S3 timeouts from the approved positive-integer environment variables while using one S3 attempt. Existing `/video` responses, CommonJS export, entry-guard errors, and circuit-breaker contracts remain intact.

## Behaviour
1. Given an injected breaker with `failureThreshold` 5 and a fake S3 client whose `send` rejects with a `TimeoutError` that has no `$metadata.httpStatusCode`, when five `/video` requests are made, then after the fifth request `breaker.status()` reports `state: "OPEN"` and `consecutiveFailures: 5`.
2. Given the breaker is OPEN and the injected clock has not reached `nextAttemptAt`, when `GET /video?path=<key>` is requested, then the fake S3 `send` is not called for that request, the response is `503`, the `Retry-After` header is `String(CircuitOpenError.retryAfterSeconds)`, and the log `Circuit breaker is OPEN: not calling S3 for <key>.` is emitted.
3. Given the breaker is OPEN and the injected clock advances to or past `nextAttemptAt` (15 s after opening), when one `/video?path=<key>` request is made and S3 returns a successful object, then exactly one S3 `send` occurs, the response streams the object, and `breaker.status().state` is `"CLOSED"`.
4. Given the breaker is CLOSED and S3 returns a successful object, when `GET /video?path=<key>` is requested, then the existing `/video` success behavior is unchanged: the response status is the S3 status or `200` by default, the body is streamed, and `Content-Length`, `Content-Type`, `Accept-Ranges`, and optional `Content-Range` are copied.
5. Given the breaker is CLOSED and S3 rejects with `NoSuchKey` or `$metadata.httpStatusCode` 404, when `GET /video?path=<key>` is requested, then the response is the existing `404 Not Found` and the breaker remains `CLOSED` because that error is not counted.
6. Given the breaker is CLOSED and S3 rejects with a non-404 error whose `$metadata.httpStatusCode` is 500, when `GET /video?path=<key>` is requested, then the response is the existing `500` and the existing two `console.error` calls occur.
7. Given the breaker is CLOSED and S3 rejects with `$metadata.httpStatusCode` 403 or 416, when `GET /video?path=<key>` is requested, then `/video` keeps its existing non-404 `500` response and the breaker does not count the error as a failure.
8. Given any breaker state, when `GET /health/circuit` is requested, then the response status is `200` and the JSON body exactly matches `breaker.status()` with fields `state`, `consecutiveFailures`, `openedAt`, and `nextAttemptAt`.
9. Given S3 `send` resolves and its body stream emits an `'error'`, when that `/video` response is being handled, then the log `Video stream from S3 failed.` is emitted with the error, that response is destroyed, and the server answers the next `/video` request successfully.
10. Given each of `CB_FAILURE_THRESHOLD`, `CB_RESET_TIMEOUT_MS`, `S3_CONNECTION_TIMEOUT_MS`, and `S3_REQUEST_TIMEOUT_MS` is either unset or set to a positive integer, when the standalone entry reads configuration, then it uses the set positive integers, or the defaults `5`, `15000`, `1000`, and `3000` respectively when unset.
11. Given any one of those four environment variables is set to a value that is not a positive integer, when the standalone entry runs, then it fails with the message `Please specify a positive integer in environment variable <NAME>.` for that variable name.
12. Given the standalone entry constructs its S3 client, when the contract test reads `s3-storage/src/index.ts`, then the construction contains `region: AWS_REGION`, `maxAttempts: 1`, `connectionTimeout: S3_CONNECTION_TIMEOUT_MS`, and `requestTimeout: S3_REQUEST_TIMEOUT_MS`.
13. Given the standalone entry’s breaker changes from `<from>` to `<to>`, when `onStateChange` runs, then it logs `Circuit breaker <from> -> <to>.` and does not throw.
14. Given `s3-storage/src/index.ts` is loaded, when the CommonJS module is inspected, then `module.exports = { startMicroservice };` and the `require.main === module` guard with the existing missing `PORT`, `AWS_REGION`, and `S3_BUCKET` messages are unchanged.
15. Given the updated s3-storage unit tests and repository contract tests, when the suites are run, then the existing tests still pass and the circuit-breaker package contract remains unchanged.

## Interfaces

### `s3-storage/src/index.ts`

Existing `S3ClientLike` and `Microservice` types are unchanged.

```ts
type StartMicroserviceOptions = {
    s3: S3ClientLike;
    bucket: string;
    keyPrefix?: string;
    host?: string;
    port?: number;
    breaker?: CircuitBreaker;
};

function createApp({ s3, bucket, keyPrefix = "", breaker }: {
    s3: S3ClientLike;
    bucket: string;
    keyPrefix?: string;
    breaker?: CircuitBreaker;
}): Express;

async function startMicroservice({
    s3,
    bucket,
    keyPrefix = "",
    host = "127.0.0.1",
    port = 0,
    breaker,
}: StartMicroserviceOptions): Promise<Microservice>;
```

`CircuitBreaker` is the class from `./circuit-breaker`; when `breaker` is absent, the app uses `new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000 })`. `module.exports = { startMicroservice };` remains the only export.

Routes in `s3-storage/src/index.ts`:

```ts
app.get("/video", ...); // existing route, with `s3.send(command)` wrapped by `breaker.exec(...)`
app.get("/health/circuit", ...); // 200 with `res.json(breaker.status())`
```

`GET /health/circuit` returns the existing `breaker.status()` shape:

```ts
{
    state: CircuitState;
    consecutiveFailures: number;
    openedAt: number | null;
    nextAttemptAt: number | null;
}
```

Standalone entry environment variables in `s3-storage/src/index.ts`:

```ts
CB_FAILURE_THRESHOLD        // positive integer, default 5
CB_RESET_TIMEOUT_MS         // positive integer, default 15000
S3_CONNECTION_TIMEOUT_MS    // positive integer, default 1000
S3_REQUEST_TIMEOUT_MS       // positive integer, default 3000
```

Invalid set value error message:

```text
Please specify a positive integer in environment variable <NAME>.
```

Standalone S3 client construction:

```ts
new S3Client({
    region: AWS_REGION,
    maxAttempts: 1,
    requestHandler: {
        connectionTimeout: S3_CONNECTION_TIMEOUT_MS,
        requestTimeout: S3_REQUEST_TIMEOUT_MS,
    },
});
```

Standalone breaker construction uses the existing `CircuitBreaker` constructor fields `failureThreshold` and `resetTimeoutMs`, with `onStateChange` logging `Circuit breaker <from> -> <to>.` only.

### `s3-storage/src/circuit-breaker.ts`

No changes. The route uses the existing exported contracts:

```ts
export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";

exec<T>(fn: () => Promise<T>): Promise<T>;

status(): {
    state: CircuitState;
    consecutiveFailures: number;
    openedAt: number | null;
    nextAttemptAt: number | null;
};

class CircuitOpenError extends Error {
    name: "CircuitOpenError";
    retryAfterSeconds: number;
}
```

### Test contracts

- `s3-storage/src/index.test.ts`: add tests on a second server with an injected `CircuitBreaker` and injected clock for open, recovery, health, and stream-error behavior; the existing 11 tests remain unchanged.
- `tests/test_s3_storage_entrypoint.py`: keep `test_commonjs_export_and_entry_guard_are_preserved()` and `test_entry_guard_environment_contract()`; in the latter, replace the old `new S3Client({ region: AWS_REGION })` assertion with `maxAttempts: 1`, `connectionTimeout: S3_CONNECTION_TIMEOUT_MS`, `requestTimeout: S3_REQUEST_TIMEOUT_MS`, and `region: AWS_REGION`. Its other assertions remain unchanged.

## Out of scope
- No changes to `video-streaming/`, `scripts/`, `e2e/`, or `.github/workflows/`.
- No new npm dependencies and no `package-lock.json` change.
- No changes to `s3-storage/src/circuit-breaker.ts`, its exports, its test script, or existing circuit-breaker package contracts.
- No changes to existing missing-environment entrypoint error messages for `PORT`, `AWS_REGION`, or `S3_BUCKET`.
- No changes to unrelated `/video` behavior beyond wrapping the S3 call with the breaker and adding the body-stream `'error'` listener.
- No bucket policies or IAM changes.
- No sharing breaker state between replicas.
- No readiness or liveness probes tied to the breaker.
- No changes to deployment manifests or Terraform.

## Open questions
None
