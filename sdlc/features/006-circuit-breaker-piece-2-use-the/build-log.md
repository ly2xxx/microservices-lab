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
