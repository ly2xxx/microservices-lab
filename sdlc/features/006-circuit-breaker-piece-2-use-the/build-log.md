# Build log: 006-circuit-breaker-piece-2-use-the

## Phase 1: Route `/video` through the breaker

**Status:** built; phase check passed.

**Files changed:**
- `s3-storage/src/index.ts`
- `s3-storage/src/index.test.ts`

**What was built:** `createApp`/`startMicroservice` take an optional breaker (default: 5 failures, 15 s). `/video` calls S3 through `exec` and answers `503` + `Retry-After` while the breaker is open. A body-stream `'error'` is logged and drops only that response, and `GET /health/circuit` returns `breaker.status()`. Four new tests on a second server with an injected clock cover the open breaker, recovery after 15 s, the stream error and 4xx errors; the 11 existing tests are unchanged.

**Commands and results:**
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "npm --prefix video-streaming ci && npm --prefix video-streaming test" --feature 006-circuit-breaker-piece-2-use-the --phase 1` → `Result: PASSED` (exit 0). Scope: 2 files, inside the targets; frozen files untouched; contract matches the approved tag.
  - `npm --prefix s3-storage ci && npm --prefix s3-storage test` → 27 tests, 27 pass (11 existing + 4 new route tests + 12 breaker tests).

**Deviations:**
- Test `404 and non-404 4xx errors leave the breaker closed`: the plan's `NoSuchKey` error has no `$metadata`. The code's `isCircuitFailure` (piece 1, frozen) counts an error with no HTTP status as a failure, so that error would increment the count. The test gives it `$metadata: { httpStatusCode: 404 }`, as a real S3 `NoSuchKey` has. The route still answers `404` and the breaker stays CLOSED with count 0, as the plan requires.
- Test `body stream error ...`: the fake body writes one chunk (`"part"`) before failing. Node only sends the response headers with the first chunk, so without it `fetch` never resolves and the test hangs.

## Phase 2: Configure the standalone entry

**Status:** built; phase check passed.

**Files changed:**
- `s3-storage/src/index.ts`
- `s3-storage/src/index.test.ts`
- `tests/test_s3_storage_entrypoint.py`

**What was built:** The standalone entry reads `CB_FAILURE_THRESHOLD`, `CB_RESET_TIMEOUT_MS`, `S3_CONNECTION_TIMEOUT_MS` and `S3_REQUEST_TIMEOUT_MS` (defaults 5 / 15000 / 1000 / 3000; a set value that isn't a positive integer stops the process with the exact message). It builds the S3 client with `maxAttempts: 1` and those timeouts, and passes `startMicroservice` a breaker that logs `Circuit breaker <from> -> <to>.`. A child-process test covers the four invalid values, and the entrypoint contract test now checks the client fields, the four defaults and both message templates.

**Commands and results:**
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "npm --prefix video-streaming ci && npm --prefix video-streaming test" --feature 006-circuit-breaker-piece-2-use-the --phase 2 --full` → `Result: PASSED` (exit 0). Whole suite ✅, Phase 1 Verify ✅ (28/28), Phase 2 Verify ✅ (28/28 s3-storage tests; `tests/test_s3_storage_entrypoint.py` 2 passed). Scope: 3 files, inside the targets; frozen files untouched.
- `python -m pytest tests -q` → 37 passed.

**Deviations:**
- The plan says to add `import { spawnSync } from "node:child_process";` and `import path = require("node:path");`. `index.test.ts` already imports `spawn, spawnSync` and `join` (the existing standalone-entry tests), and a second `spawnSync` import would not compile. The new test reuses them, using `join(__dirname, "index.js")` instead of `path.join(...)`.
