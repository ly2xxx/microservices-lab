<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#piece-1@b46a926 -->
## Approach
Add one dependency-free TypeScript module and its compiled `node:test` suite in `s3-storage`, then change only the package test script so `npm test` builds and runs both existing and new tests. The module implements the CLOSED/OPEN/HALF_OPEN state machine, injected clock, failure predicate, status shape, retry-after error, and ordered state-change callback; no service wiring, new dependency, or lockfile change is made.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The breaker lives only in `s3-storage` as a new `circuit-breaker.ts` module, uses states named exactly `CLOSED`, `OPEN`, and `HALF_OPEN`, and adds no npm dependency or `package-lock.json` change. | 1, 2, 9–12, 17–22, 26 | 1 |
| The breaker opens after exactly 5 counted consecutive failures and not 4; errors from the wrapped operation are always rethrown. | 1, 2, 3 | 1 |
| While `OPEN` before the reset timeout, calls reject with `CircuitOpenError` without invoking the wrapped operation; `retryAfterSeconds` is exposed, minimum 1, and 1 while a trial is in flight. At or after the reset timeout, exactly one `HALF_OPEN` trial runs while concurrent calls are rejected; trial success or uncounted error returns to `CLOSED`, and counted trial failure returns to `OPEN` with a new `openedAt`. | 4–12 | 1 |
| `isCircuitFailure` counts all errors except those with `$metadata.httpStatusCode` 400–499; 404 and 403 never open the breaker and reset the consecutive failure count. A success or uncounted error resets the count. | 13–19 | 1 |
| `status()` returns `{ state, consecutiveFailures, openedAt, nextAttemptAt }` with both timestamps `null` when `CLOSED`, and never changes state; `onStateChange` calls happen in order. | 20–22 | 1 |
| `s3-storage/package.json`’s test script builds and runs both `dist/index.test.js` and `dist/circuit-breaker.test.js`; the new tests cover open threshold, open rejection without calling the operation, `retryAfterSeconds`, non-counted 404/403, half-open single trial and concurrent rejection, trial outcomes, state-change callbacks, and `status()` shape using an injected clock with no network, credentials, or real waiting. | 23, 24 | 1 |
| The existing tests still pass. | 25 | 1 |

## Phase 1: Dependency-free circuit breaker module and tests
<!-- phase: 1 -->
<!-- targets: s3-storage/src/circuit-breaker.ts, s3-storage/src/circuit-breaker.test.ts, s3-storage/package.json, tests/test_s3_storage_circuit_breaker.py -->
<!-- frozen: s3-storage/src/index.ts, s3-storage/src/index.test.ts, s3-storage/tsconfig.json, s3-storage/package-lock.json, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py -->

**Goal:** A new dependency-free `s3-storage/src/circuit-breaker.ts` exports the requested breaker API, its compiled tests pass with `npm test`, and the package lockfile/dependencies are unchanged.

**Changes:**
- `s3-storage/src/circuit-breaker.ts` (new; no imports):
  - Export `export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";`.
  - Define `type CircuitBreakerOptions = { failureThreshold: number; resetTimeoutMs: number; isFailure?: (err: unknown) => boolean; now?: () => number; onStateChange?: (from: CircuitState, to: CircuitState) => void; };`.
  - Define `class CircuitOpenError extends Error` with `name: "CircuitOpenError"; retryAfterSeconds: number;` and constructor `constructor(retryAfterSeconds: number)`. Call `super("Circuit is open")`, set `this.name = "CircuitOpenError"`, set `this.retryAfterSeconds = retryAfterSeconds`, and call `Object.setPrototypeOf(this, CircuitOpenError.prototype)`.
  - Define `function isCircuitFailure(err: unknown): boolean`: return `true` when `err` is not an object or is `null`; return `true` when `err.$metadata` is not an object or is `null`; return `true` when `err.$metadata.httpStatusCode` is not a `number`; otherwise return `!(status >= 400 && status <= 499)`. This makes `null`, non-objects, missing metadata, non-number status, `NaN`, and statuses outside 400–499 all count as failures.
  - Define `class CircuitBreaker` with private fields `state: CircuitState = "CLOSED"`, `consecutiveFailures: number = 0`, `openedAt: number | null = null`, `nextAttemptAt: number | null = null`, `failureThreshold: number`, `resetTimeoutMs: number`, `isFailure: (err: unknown) => boolean`, `now: () => number`, and optional `onStateChange`.
  - Constructor signature: `constructor(options: { failureThreshold: number; resetTimeoutMs: number; isFailure?: (err: unknown) => boolean; now?: () => number; onStateChange?: (from: CircuitState, to: CircuitState) => void; })`. Default `isFailure` to `isCircuitFailure`, `now` to `Date.now`, and preserve optional `onStateChange`.
  - Private `transition(to: CircuitState): void`: read `from = this.state`; if `from === to`, return; set `this.state = to`; call `this.onStateChange?.(from, to)`.
  - Public `status(): { state: CircuitState; consecutiveFailures: number; openedAt: number | null; nextAttemptAt: number | null }`: return exactly those four keys from current fields and never mutate state.
  - Public `async exec<T>(fn: () => Promise<T>): Promise<T>`:
    - If `state === "OPEN"` and `this.nextAttemptAt !== null && this.now() < this.nextAttemptAt`, throw `new CircuitOpenError(Math.max(1, Math.ceil((this.nextAttemptAt - this.now()) / 1000)))` without calling `fn`.
    - If `state === "OPEN"` and `this.now() >= this.nextAttemptAt`, set `this.nextAttemptAt = null`, call `this.transition("HALF_OPEN")`, and continue into the trial.
    - If `state === "HALF_OPEN"` at entry, throw `new CircuitOpenError(1)` without calling `fn` (concurrent call while the sole trial is in flight).
    - In `try`, `const result = await fn();`. On success set `this.consecutiveFailures = 0`; if the state was `HALF_OPEN`, set `openedAt = null`, `nextAttemptAt = null`, call `this.transition("CLOSED")`; return `result`.
    - In `catch (err)`, compute `const counted = this.isFailure(err)`. If the state was `HALF_OPEN`: on counted failure set `this.consecutiveFailures = this.failureThreshold`, `this.openedAt = this.now()`, `this.nextAttemptAt = this.openedAt + this.resetTimeoutMs`, call `this.transition("OPEN")`; on uncounted failure set `this.consecutiveFailures = 0`, `this.openedAt = null`, `this.nextAttemptAt = null`, call `this.transition("CLOSED")`. If the state was `CLOSED`: on counted failure increment `this.consecutiveFailures` by 1 and, when it reaches `failureThreshold`, set `openedAt = this.now()`, `nextAttemptAt = openedAt + resetTimeoutMs`, and call `this.transition("OPEN")`; on uncounted failure set `consecutiveFailures = 0`. Always `throw err` unchanged.
  - End with `module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure };`.
- `s3-storage/src/circuit-breaker.test.ts` (new):
  - Imports: `import { test } from "node:test"; import assert from "node:assert";`.
  - Load production code with `const { CircuitBreaker, CircuitOpenError, isCircuitFailure } = require("./circuit-breaker");`.
  - Use only an injected fake clock (`let now = ...; const clock = () => now;`). Do not use `setTimeout`, real waiting, network, AWS credentials, or servers.
- `s3-storage/package.json`: change only `scripts.test` to exactly `"npm run build && node --test dist/index.test.js dist/circuit-breaker.test.js"`. Do not change `dependencies`, `devDependencies`, or any other script.
- `tests/test_s3_storage_circuit_breaker.py` (new): static contract test reading files as text/JSON, no PyYAML. Assert `s3-storage/src/circuit-breaker.ts` contains `export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";` and `module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure };`; assert `s3-storage/src/circuit-breaker.test.ts` exists; parse `s3-storage/package.json` and assert `scripts["test"] == "npm run build && node --test dist/index.test.js dist/circuit-breaker.test.js"`; assert `dependencies == {"@aws-sdk/client-s3": "3.699.0", "express": "^5.0.0-beta.1"}` and `devDependencies == {"@types/express": "4.17.21", "@types/node": "18.19.33", "nodemon": "^2.0.18", "typescript": "5.4.5"}`; parse `s3-storage/package-lock.json` and assert `packages[""].dependencies` and `packages[""].devDependencies` equal those dicts.

**Definition of done:**
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"isCircuitFailure counts only non-4xx errors"`: proves spec behaviours 17–19. Assert `isCircuitFailure` is `false` for `{ $metadata: { httpStatusCode: 400 } }`, `403`, `404`, `416`, and `499`; assert `true` for `{}`, `{ $metadata: {} }`, `{ $metadata: { httpStatusCode: "404" } }`, `{ $metadata: { httpStatusCode: 399 } }`, `{ $metadata: { httpStatusCode: 500 } }`, `null`, `undefined`, `"boom"`, and `42`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"breaker stays CLOSED after four counted failures and opens on the fifth"`: proves spec behaviours 1–2. Use `let now = 1000; const clock = () => now;` and `new CircuitBreaker({ failureThreshold: 5, resetTimeoutMs: 15000, now: clock })`. Run four `assert.rejects(breaker.exec(async () => { throw new Error("boom"); }))`; after each assert `status()` deep-equals `{ state: "CLOSED", consecutiveFailures: n, openedAt: null, nextAttemptAt: null }` for `n = 1..4`. Set `now = 2000`; run the fifth rejection; assert `status()` deep-equals `{ state: "OPEN", consecutiveFailures: 5, openedAt: 2000, nextAttemptAt: 17000 }`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"exec rethrows the same error from the wrapped operation"`: proves spec behaviour 3. Create `const err = Object.assign(new Error("boom"), { $metadata: { httpStatusCode: 500 } });`, call `breaker.exec(async () => { throw err; })`, catch the received error, and `assert.strictEqual(received, err)`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"OPEN before nextAttemptAt rejects with CircuitOpenError without invoking the operation and reports retryAfterSeconds"`: proves spec behaviours 4–6. Use threshold `1`, reset `15000`, trigger a counted failure at `now = 1000`; set `now = 11000`; set `let called = false`; assert `breaker.exec(async () => { called = true; return "x"; })` rejects with an instance of `CircuitOpenError`, `name === "CircuitOpenError"`, and `retryAfterSeconds === 5`; assert `called === false`. Set `now = 15999` and assert a fresh rejection has `retryAfterSeconds === 1`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"uncounted 404 and 403 rejections reset consecutiveFailures and never open"`: proves spec behaviours 14 and 17–18. Use threshold `5`; run three 500 errors and assert count `3`; reject with `Object.assign(new Error("not found"), { $metadata: { httpStatusCode: 404 } })` and assert count `0`, state `"CLOSED"`; run three 500 errors again, reject with a 403 error, and assert count `0`, state `"CLOSED"`. Also use a threshold-`1` breaker, send three 403 rejections, and assert it remains `CLOSED` with count `0`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"success and custom predicate reset consecutiveFailures"`: proves spec behaviours 13, 15, and 16. Use a breaker with `failureThreshold: 5`, `resetTimeoutMs: 15000`, and `isFailure: (err) => (err as { code?: string }).code === "COUNT"`. Reject twice with `Object.assign(new Error("counted"), { code: "COUNT" })` and assert count `2`; resolve `breaker.exec(async () => "ok")` and assert count `0`, state `"CLOSED"`. Reject twice with `code: "COUNT"` again, then reject with `code: "IGNORE"` and assert count `0`, state `"CLOSED"`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"status returns the documented shape for CLOSED and OPEN and does not change state"`: proves spec behaviours 20–21. Use threshold `1`, reset `5000`. Assert initial `status()` deep-equals `{ state: "CLOSED", consecutiveFailures: 0, openedAt: null, nextAttemptAt: null }` and call it twice with the same result. Trigger a counted failure at `now = 1234`; assert `status()` deep-equals `{ state: "OPEN", consecutiveFailures: 1, openedAt: 1234, nextAttemptAt: 6234 }` and call it twice with the same result. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"OPEN at reset timeout starts exactly one HALF_OPEN trial and rejects concurrent calls with retryAfterSeconds 1"`: proves spec behaviours 7–9. Use threshold `1`, reset `1000`; open at `now = 1000`; set `now = 2000`; create a deferred promise and `const first = breaker.exec(() => trialPromise);`. Assert `status()` has `state: "HALF_OPEN"`, `consecutiveFailures: 1`, `openedAt: 1000`, `nextAttemptAt: null`, and the trial was invoked once. Set `let concurrentCalled = false`; assert `breaker.exec(async () => { concurrentCalled = true; })` rejects with `CircuitOpenError` and `retryAfterSeconds === 1`; assert `concurrentCalled === false`. Resolve the trial, await `first`, and assert `status()` is `CLOSED` with count `0`. Teardown: resolve or reject the deferred promise in a `try/finally` so no pending promise remains.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"HALF_OPEN trial success closes and resets"`: proves spec behaviour 10. Open with threshold `1`, reset `1000` at `now = 1000`; set `now = 2000`; `await breaker.exec(async () => "ok")`; assert `status()` deep-equals `{ state: "CLOSED", consecutiveFailures: 0, openedAt: null, nextAttemptAt: null }`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"HALF_OPEN trial uncounted 404 closes and resets"`: proves spec behaviour 11. Open with threshold `1`, reset `1000` at `now = 1000`; set `now = 2000`; reject the trial with `Object.assign(new Error("not found"), { $metadata: { httpStatusCode: 404 } })`; assert the same error is rethrown and `status()` is `CLOSED` with count `0`, `openedAt: null`, `nextAttemptAt: null`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"HALF_OPEN trial counted failure reopens with new openedAt"`: proves spec behaviour 12. Use threshold `5`, reset `1000`; open after five counted failures at `now = 1000`; set `now = 2500`; reject the trial with a 500 error; assert the same error is rethrown and `status()` deep-equals `{ state: "OPEN", consecutiveFailures: 5, openedAt: 2500, nextAttemptAt: 3500 }`. No teardown.
- [ ] `s3-storage/src/circuit-breaker.test.ts`, test `"onStateChange fires in order for CLOSED→OPEN→HALF_OPEN→CLOSED"`: proves spec behaviour 22. Use `const events: Array<[string, string]> = [];`, threshold `1`, reset `1000`, and `onStateChange: (from, to) => events.push([from, to])`; trigger a counted failure at `now = 1000`; set `now = 2000`; resolve the trial; assert `events` deep-equals `[["CLOSED", "OPEN"], ["OPEN", "HALF_OPEN"], ["HALF_OPEN", "CLOSED"]]`. No teardown.
- [ ] `tests/test_s3_storage_circuit_breaker.py`, test `test_sources_and_package_contract`: proves spec behaviours 23 and 26. Assert source text contains `export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";` and `module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure };`; assert `s3-storage/src/circuit-breaker.test.ts` exists; assert `package.json` `scripts["test"] == "npm run build && node --test dist/index.test.js dist/circuit-breaker.test.js"`; assert `dependencies == {"@aws-sdk/client-s3": "3.699.0", "express": "^5.0.0-beta.1"}` and `devDependencies == {"@types/express": "4.17.21", "@types/node": "18.19.33", "nodemon": "^2.0.18", "typescript": "5.4.5"}`; assert `package-lock.json` `packages[""].dependencies` and `packages[""].devDependencies` equal those dicts. No teardown.
- [ ] Observable check: `npm --prefix s3-storage ci && npm --prefix s3-storage test` exits 0; this builds and runs `dist/index.test.js` and `dist/circuit-breaker.test.js`, proving spec behaviours 23–25 and that the new suite needs no network, AWS credentials, or real waiting because all time comes from the injected `now` function.
- [ ] Observable check: `python -m pytest tests/test_s3_storage_circuit_breaker.py tests/test_s3_storage_entrypoint.py tests/test_s3_storage_typescript.py -v` exits 0, proving the new contract test and existing s3-storage contract tests still pass.
- [ ] Observable check: `test "$(git show sdlc/005-circuit-breaker-piece-1-circuit-breaker/approved:s3-storage/package-lock.json)" = "$(cat s3-storage/package-lock.json)"` exits 0, proving the lockfile is unchanged.

**Verify:**
```bash
npm --prefix s3-storage ci && npm --prefix s3-storage test
python -m pytest tests/test_s3_storage_circuit_breaker.py tests/test_s3_storage_entrypoint.py tests/test_s3_storage_typescript.py -v
test "$(git show sdlc/005-circuit-breaker-piece-1-circuit-breaker/approved:s3-storage/package-lock.json)" = "$(cat s3-storage/package-lock.json)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- TypeScript strict-mode compile errors around `CircuitOpenError.name`, `module.exports`, or optional callback types: caught by `npm --prefix s3-storage test` because it runs `npm run build` before tests.
- HALF_OPEN allows more than one trial or lets a concurrent call invoke `fn`: caught by the deferred-promise test `"OPEN at reset timeout starts exactly one HALF_OPEN trial and rejects concurrent calls with retryAfterSeconds 1"`.
- Callback order or transition bookkeeping is wrong: caught by `"onStateChange fires in order for CLOSED→OPEN→HALF_OPEN→CLOSED"` and the status tests.
- A new dependency or lockfile change slips in: caught by `tests/test_s3_storage_circuit_breaker.py` and the approved-tag lockfile comparison in the Verify block.
- Existing `s3-storage` tests break: caught by `npm --prefix s3-storage test`, which runs `dist/index.test.js` alongside the new suite.
- Tests become flaky from real clocks or network: avoided by injected `now`, no servers, no `setTimeout`, and no AWS calls; the Verify block runs the deterministic suite.

## Open questions
None. The spec’s stated assumptions are implemented as written: during `HALF_OPEN`, `status()` returns `state: "HALF_OPEN"`, the opening `openedAt`, `nextAttemptAt: null`, and the pre-trial `consecutiveFailures`; after a counted trial failure, `consecutiveFailures` remains at `failureThreshold`. Tests do not assert a specific `CircuitOpenError` message.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/005-circuit-breaker-piece-1-circuit-breaker/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/005-circuit-breaker-piece-1-circuit-breaker`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

