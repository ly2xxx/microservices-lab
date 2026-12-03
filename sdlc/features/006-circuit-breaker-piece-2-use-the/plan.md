<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#done,docs/s3-storage-circuit-breaker.md#piece-2@1e4f9c1 -->
## Approach
Add an optional `CircuitBreaker` to `createApp`/`startMicroservice`, defaulting to `new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000 })`, wrap the S3 `send` in `exec`, handle `CircuitOpenError` with `503`/`Retry-After`, add the body-stream `'error'` listener and `GET /health/circuit`; then update the standalone entry to parse the four positive-integer environment variables, build the S3 client with one attempt and the configured timeouts, and pass a breaker whose `onStateChange` logs. Tests extend the existing `node:test` suite and update the entrypoint pytest contract.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| While the breaker is OPEN, `/video` returns `503` with `Retry-After` from `CircuitOpenError.retryAfterSeconds`, logs `Circuit breaker is OPEN: not calling S3 for <key>.`, and `sentCommands` stops growing; while CLOSED the existing 404 and 500 responses remain. | 1, 2, 4, 5, 6, 7 | Phase 1 |
| After the injected clock passes 15 s, one successful S3 call closes the breaker and `/video` streams again; `GET /health/circuit` returns `200` JSON matching `breaker.status()`. | 3, 8 | Phase 1 |
| A body stream that emits `'error'` logs `Video stream from S3 failed.`, destroys the failed response, and leaves the server able to answer the next request. | 9 | Phase 1 |
| The standalone entry accepts positive integer `CB_FAILURE_THRESHOLD`, `CB_RESET_TIMEOUT_MS`, `S3_CONNECTION_TIMEOUT_MS`, and `S3_REQUEST_TIMEOUT_MS` with defaults, rejects invalid set values with the exact message, builds the S3 client with `maxAttempts: 1` and timeouts, and logs `Circuit breaker <from> -> <to>.` on state changes. | 10, 11, 12, 13 | Phase 2 |
| The s3-storage unit suite and contract tests cover the new route, health, stream-error, clock-driven recovery, and entrypoint/client-configuration behavior; `tests/test_s3_storage_entrypoint.py` checks the S3 client fields; verification runs `npm --prefix s3-storage ci && npm --prefix s3-storage test` and `python -m pytest tests -q`. | 1-13, 15 | Phase 1 (route/health/stream/clock tests); Phase 2 (entrypoint/client tests and final verification) |
| The existing tests still pass. | 14, 15 | Phase 1 and Phase 2 each Verify block; final whole suite |

## Phase 1: Route `/video` through the breaker

<!-- phase: 1 -->
<!-- targets: s3-storage/src/index.ts, s3-storage/src/index.test.ts -->
<!-- frozen: s3-storage/src/circuit-breaker.ts, s3-storage/src/circuit-breaker.test.ts, s3-storage/package.json, s3-storage/package-lock.json, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_typescript.py -->

**Goal:** `/video` uses an injected or default breaker, returns `503` with `Retry-After` while OPEN, closes after one successful half-open trial, logs and destroys body-stream errors, and exposes `/health/circuit`.

**Changes:**
- `s3-storage/src/index.ts`: add `import type { CircuitState } from "./circuit-breaker";` and load the runtime exports exactly as the existing circuit-breaker tests do:
  ```ts
  const { CircuitBreaker: CircuitBreakerClass, CircuitOpenError } = require("./circuit-breaker") as {
      CircuitBreaker: new (options: {
          failureThreshold: number;
          resetTimeoutMs: number;
          isFailure?: (err: unknown) => boolean;
          now?: () => number;
          onStateChange?: (from: CircuitState, to: CircuitState) => void;
      }) => CircuitBreaker;
      CircuitOpenError: new (retryAfterSeconds: number) => Error & {
          name: "CircuitOpenError";
          retryAfterSeconds: number;
      };
  };
  ```
  Define:
  ```ts
  type CircuitBreaker = {
      exec<T>(fn: () => Promise<T>): Promise<T>;
      status(): {
          state: CircuitState;
          consecutiveFailures: number;
          openedAt: number | null;
          nextAttemptAt: number | null;
      };
  };
  ```
  Extend `StartMicroserviceOptions` with `breaker?: CircuitBreaker`.
- `s3-storage/src/index.ts`: change `createApp` to:
  ```ts
  function createApp({ s3, bucket, keyPrefix = "", breaker }: {
      s3: S3ClientLike;
      bucket: string;
      keyPrefix?: string;
      breaker?: CircuitBreaker;
  }): Express
  ```
  Inside `createApp`, set `const activeBreaker = breaker ?? new CircuitBreakerClass({ failureThreshold: 5, resetTimeoutMs: 15000 });`.
- `s3-storage/src/index.ts`: in `/video`, replace `const object = await s3.send(command);` with `const object = await activeBreaker.exec(() => s3.send(command));`.
- `s3-storage/src/index.ts`: in the `/video` catch, handle `CircuitOpenError` before `isNotFoundError`:
  ```ts
  if (err instanceof CircuitOpenError) {
      console.log(`Circuit breaker is OPEN: not calling S3 for ${key}.`);
      res.set("Retry-After", String((err as { retryAfterSeconds: number }).retryAfterSeconds));
      res.sendStatus(503);
      return;
  }
  ```
  Leave the existing `isNotFoundError(err)` → `404` and two `console.error` calls → `500` branches unchanged.
- `s3-storage/src/index.ts`: after `res.writeHead(...)`, replace the direct pipe with:
  ```ts
  const body = object.Body as NodeJS.ReadableStream;
  body.on("error", (err: unknown) => {
      console.error("Video stream from S3 failed.", err);
      res.destroy();
  });
  body.pipe(res);
  ```
- `s3-storage/src/index.ts`: add:
  ```ts
  app.get("/health/circuit", (_req: Request, res: Response) => {
      res.status(200).json(activeBreaker.status());
  });
  ```
- `s3-storage/src/index.ts`: change `startMicroservice` to accept `breaker?: CircuitBreaker`, destructure it with the existing defaults, pass `breaker` to `createApp`, and leave the standalone entry’s existing `new S3Client({ region: AWS_REGION })` literal untouched in this phase.
- `s3-storage/src/index.test.ts`: keep all 11 existing tests unchanged. Add `const { CircuitBreaker } = require("./circuit-breaker");` and add new tests on a second server with an injected breaker and `now: () => clockNow`.

**Definition of done:**
- [ ] `s3-storage/src/index.test.ts`, test `OPEN breaker rejects /video without calling S3 and health mirrors the open status`: create `let clockNow = 0; const breaker = new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: () => clockNow });` and a fake S3 that records `sentCommands` and throws `Object.assign(new Error("timeout"), { name: "TimeoutError" })`. Start a second server with `startMicroservice({ s3, bucket: "bucket", breaker })`. Make five `/video?path=open.mp4` requests; assert each is `500`, `breaker.status().state === "OPEN"`, `breaker.status().consecutiveFailures === 5`, and `sentCommands.length === 5`. Then capture `console.log` with a temporary override, make a sixth request, assert status `503`, `retry-after` header `"15"`, `sentCommands.length` still `5`, and the captured log contains `Circuit breaker is OPEN: not calling S3 for open.mp4.`. Call `GET /health/circuit`, assert `200`, and deep-equal `JSON.parse(body)` to `breaker.status()`. Close the server in `finally` and restore `console.log`.
- [ ] `s3-storage/src/index.test.ts`, test `HALF_OPEN recovery after 15 s closes the breaker and health mirrors it`: open the breaker through five timeout requests as above, set the fake S3 to return a successful object with `Body: Readable.from(["video"])`, set `clockNow = 15000`, and request `/video?path=recovered.mp4`. Assert status `200`, body `"video"`, exactly one new `send` call, and `breaker.status().state === "CLOSED"`. Then assert `GET /health/circuit` returns `200` and JSON deep-equals `breaker.status()`. Close the server in `finally`.
- [ ] `s3-storage/src/index.test.ts`, test `body stream error logs and leaves the server answering`: use a success object whose `Body` is a `PassThrough`; start the `/video` request, wait for the response to begin, then `body.destroy(new Error("stream failed"))`. Capture `console.error` with a temporary override and assert it contains `Video stream from S3 failed.` with the error. Then switch the fake S3 to a normal successful object and request `/video` again; assert `200` and body `"video"`. Close the server and restore `console.error` in `finally`.
- [ ] `s3-storage/src/index.test.ts`, test `404 and non-404 4xx errors leave the breaker closed`: using the injected breaker, make `/video` requests whose fake S3 rejects with `Object.assign(new Error("missing"), { name: "NoSuchKey" })`, then `{ $metadata: { httpStatusCode: 403 } }`, then `{ $metadata: { httpStatusCode: 416 } }`. Assert the first response is `404`, the next two are `500`, and after each `breaker.status().state === "CLOSED"` with `consecutiveFailures === 0`.
- [ ] The existing 11 tests in `s3-storage/src/index.test.ts` remain unchanged and still prove the success headers, the existing `404`, and the existing `500` with exactly two `console.error` calls.
- [ ] Observable check: `npm --prefix s3-storage test` runs the expanded `dist/index.test.js` and `dist/circuit-breaker.test.js` without network, AWS credentials, or real waiting.

**Verify:**
```bash
npm --prefix s3-storage ci && npm --prefix s3-storage test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Configure the standalone entry

<!-- phase: 2 -->
<!-- targets: s3-storage/src/index.ts, s3-storage/src/index.test.ts, tests/test_s3_storage_entrypoint.py -->
<!-- frozen: s3-storage/src/circuit-breaker.ts, s3-storage/src/circuit-breaker.test.ts, s3-storage/package.json, s3-storage/package-lock.json, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_typescript.py -->

**Goal:** The standalone entry parses the four positive-integer environment variables with defaults, rejects invalid values with the exact message, builds the S3 client with `maxAttempts: 1` and configured timeouts, and passes a breaker that logs state changes.

**Changes:**
- `s3-storage/src/index.ts`: add an internal helper before the `require.main === module` guard, not exported:
  ```ts
  function readPositiveIntegerEnv(name: string, defaultValue: number): number {
      const raw = process.env[name];
      if (raw === undefined) {
          return defaultValue;
      }
      const value = Number(raw);
      if (!Number.isInteger(value) || value <= 0) {
          throw new Error(`Please specify a positive integer in environment variable ${name}.`);
      }
      return value;
  }
  ```
- `s3-storage/src/index.ts`: inside the existing `if (require.main === module)` guard, keep the existing `PORT`, `AWS_REGION`, and `S3_BUCKET` checks and exact error messages unchanged. After those checks, add:
  ```ts
  const CB_FAILURE_THRESHOLD = readPositiveIntegerEnv("CB_FAILURE_THRESHOLD", 5);
  const CB_RESET_TIMEOUT_MS = readPositiveIntegerEnv("CB_RESET_TIMEOUT_MS", 15000);
  const S3_CONNECTION_TIMEOUT_MS = readPositiveIntegerEnv("S3_CONNECTION_TIMEOUT_MS", 1000);
  const S3_REQUEST_TIMEOUT_MS = readPositiveIntegerEnv("S3_REQUEST_TIMEOUT_MS", 3000);
  ```
- `s3-storage/src/index.ts`: replace the existing standalone `const s3 = new S3Client({ region: AWS_REGION });` with:
  ```ts
  const s3 = new S3Client({
      region: AWS_REGION,
      maxAttempts: 1,
      requestHandler: {
          connectionTimeout: S3_CONNECTION_TIMEOUT_MS,
          requestTimeout: S3_REQUEST_TIMEOUT_MS,
      },
  });
  ```
- `s3-storage/src/index.ts`: construct the standalone breaker and pass it to `startMicroservice`:
  ```ts
  const breaker = new CircuitBreakerClass({
      failureThreshold: CB_FAILURE_THRESHOLD,
      resetTimeoutMs: CB_RESET_TIMEOUT_MS,
      onStateChange: (from: CircuitState, to: CircuitState) => {
          console.log(`Circuit breaker ${from} -> ${to}.`);
      },
  });

  startMicroservice({
      s3,
      bucket: S3_BUCKET,
      keyPrefix: S3_KEY_PREFIX,
      host: "0.0.0.0",
      port: Number(PORT),
      breaker,
  })
  ```
  Keep `module.exports = { startMicroservice };` as the only export and keep the `require.main === module` guard.
- `s3-storage/src/index.test.ts`: add `import { spawnSync } from "node:child_process";` and `import path = require("node:path");` at the top, then add a synchronous child-process test.
- `s3-storage/src/index.test.ts`, test `standalone entry rejects invalid positive-integer environment variables`: for each of `["CB_FAILURE_THRESHOLD", "CB_RESET_TIMEOUT_MS", "S3_CONNECTION_TIMEOUT_MS", "S3_REQUEST_TIMEOUT_MS"]`, run:
  ```ts
  const result = spawnSync(process.execPath, [path.join(__dirname, "index.js")], {
      env: {
          ...process.env,
          PORT: "0",
          AWS_REGION: "us-east-1",
          S3_BUCKET: "test-bucket",
          CB_FAILURE_THRESHOLD: "5",
          CB_RESET_TIMEOUT_MS: "15000",
          S3_CONNECTION_TIMEOUT_MS: "1000",
          S3_REQUEST_TIMEOUT_MS: "3000",
          [name]: "abc",
      },
      encoding: "utf8",
  });
  ```
  Assert `result.status !== 0` and `result.stderr.includes(\`Please specify a positive integer in environment variable ${name}.\`)`. No server is started because the invalid value throws before `new S3Client(...)`.
- `tests/test_s3_storage_entrypoint.py`: keep `test_commonjs_export_and_entry_guard_are_preserved()` and all existing assertions in `test_entry_guard_environment_contract()`. Replace only the old assertion `assert "new S3Client({ region: AWS_REGION })" in text` with:
  ```python
  assert "region: AWS_REGION" in text
  assert "maxAttempts: 1" in text
  assert "connectionTimeout: S3_CONNECTION_TIMEOUT_MS" in text
  assert "requestTimeout: S3_REQUEST_TIMEOUT_MS" in text
  ```
  Add assertions that the four environment-variable names and defaults are read:
  ```python
  assert 'readPositiveIntegerEnv("CB_FAILURE_THRESHOLD", 5)' in text
  assert 'readPositiveIntegerEnv("CB_RESET_TIMEOUT_MS", 15000)' in text
  assert 'readPositiveIntegerEnv("S3_CONNECTION_TIMEOUT_MS", 1000)' in text
  assert 'readPositiveIntegerEnv("S3_REQUEST_TIMEOUT_MS", 3000)' in text
  assert "Please specify a positive integer in environment variable ${name}." in text
  assert "Circuit breaker ${from} -> ${to}." in text
  ```
  Leave the existing `host: "0.0.0.0"`, `port: Number(PORT)`, `bucket: S3_BUCKET`, `keyPrefix: S3_KEY_PREFIX`, and missing-environment-message assertions unchanged.

**Definition of done:**
- [ ] `s3-storage/src/index.test.ts`, test `standalone entry rejects invalid positive-integer environment variables`: loops over all four variable names, spawns `dist/index.js` with the valid base environment above and the looped variable set to `"abc"`, asserts a non-zero exit status, and asserts stderr contains exactly `Please specify a positive integer in environment variable <NAME>.` for that variable. The child exits synchronously, so there is no server or fixture teardown.
- [ ] `tests/test_s3_storage_entrypoint.py`, `test_entry_guard_environment_contract`: updated assertions prove the S3 client has `region: AWS_REGION`, `maxAttempts: 1`, `connectionTimeout: S3_CONNECTION_TIMEOUT_MS`, and `requestTimeout: S3_REQUEST_TIMEOUT_MS`; the four parser calls use defaults `5`, `15000`, `1000`, and `3000`; the invalid-value message template and state-change log template are present.
- [ ] `tests/test_s3_storage_entrypoint.py`, existing `test_commonjs_export_and_entry_guard_are_preserved` remains unchanged and proves `module.exports = { startMicroservice };` and the `require.main === module` guard remain.
- [ ] Observable check: `python -m pytest tests/test_s3_storage_entrypoint.py -v` passes from the repository root.
- [ ] Observable check: `npm --prefix s3-storage test` still passes with the new child-process test and all Phase 1 tests.

**Verify:**
```bash
npm --prefix s3-storage ci && npm --prefix s3-storage test && python -m pytest tests/test_s3_storage_entrypoint.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- If `CircuitOpenError` is caught after the generic error branch, OPEN requests become `500` or `404`; Phase 1’s open-breaker test asserts `503`, `Retry-After`, and the exact log.
- If the breaker swallows uncounted `404`/`403`/`416` errors instead of rethrowing them to the route, the existing `404` test or Phase 1’s 4xx test fails.
- If the body-stream `'error'` listener is missing or attached after `pipe`, a stream error can crash the process or leave the next request hanging; Phase 1’s stream-error test covers the log and next-request recovery.
- If the standalone parser accepts empty strings, zero, negatives, or non-numeric values, Phase 2’s child-process test fails with the exact message.
- If the S3 client construction changes from the required `maxAttempts: 1` and timeout fields, `tests/test_s3_storage_entrypoint.py` fails.
- If any package or lockfile changes, the frozen circuit-breaker/typescript contract tests and the final whole-suite verification fail.

## Open questions
None

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/006-circuit-breaker-piece-2-use-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/006-circuit-breaker-piece-2-use-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

