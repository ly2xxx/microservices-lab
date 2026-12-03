# Circuit breaker for s3-storage

When S3 stops responding, `s3-storage` today waits on each request with no time
limit, so every viewer's request hangs. Add a circuit breaker around the S3 call
(the pattern in *Microservices* ch. 11, fig. 11.16): after repeated failures it
**opens** and answers `503` at once without calling S3, then after a cool-down
lets one test request through (**half-open**) and **closes** again when S3
answers. A Kubernetes NetworkPolicy that blocks the pod's traffic to S3 makes the
outage real on EKS for a demo. It is built in **3 pieces**, one SDLC feature
each, in order. Each piece builds on the code the earlier ones merged: extend those files,
never redesign them.

## Rules for every piece

- **The breaker lives in `s3-storage/` only.** New module
  `s3-storage/src/circuit-breaker.ts`; `s3-storage/src/index.ts` uses it. No new
  npm dependencies (no `opossum`): `package-lock.json` must not change.
- **States are named `CLOSED`, `OPEN`, `HALF_OPEN`** (CLOSED = calls flow to S3).
- **Defaults** (each overridable by an environment variable of the same name):
  `CB_FAILURE_THRESHOLD=5` consecutive failures open the breaker;
  `CB_RESET_TIMEOUT_MS=15000` before one test request is let through;
  `S3_CONNECTION_TIMEOUT_MS=1000`; `S3_REQUEST_TIMEOUT_MS=3000`; the S3 client
  makes **one attempt** (`maxAttempts: 1`): the breaker decides, not SDK retries.
- **What counts as a failure:** every error from the S3 call *except* one whose
  `$metadata.httpStatusCode` is 400–499. So timeouts, network errors, 5xx and
  errors with no HTTP status count; 404/403/416 never do. An S3 error that does
  not count is treated as a success for the breaker (S3 answered).
- **Existing behaviour stays:** `GET /video?path=…`, its headers, 200/206 streaming,
  404 for a missing key, 500 for other errors while CLOSED, the CommonJS
  `module.exports = { startMicroservice }` and the `require.main === module`
  guard with its existing error messages.
- **Tests:** `node:test` + `node:assert`, compiled by `tsc` to `dist/` like
  `s3-storage/src/index.test.ts`; no network, AWS credentials or real waiting:
  time comes from an injected clock. Repository contract tests are pytest files
  in `tests/` that read files as text (no PyYAML; copy the style of
  `tests/test_s3_storage_entrypoint.py`).
- **Verify must run the s3-storage suite itself** (`npm --prefix s3-storage ci &&
  npm --prefix s3-storage test`) and `python -m pytest tests -q`: the pipeline's
  `test-command` only runs `video-streaming`.
- **Never in scope:** changing `video-streaming/`, `scripts/`, `e2e/` or
  `.github/workflows/`; bucket policies or IAM changes; sharing breaker state
  between replicas; readiness/liveness probes tied to the breaker.

## Facts the plan must not guess

Read from the code on 2026-12-03. Use these exactly.

- `s3-storage/src/index.ts`: internal `type S3ClientLike = { send(command:
  GetObjectCommand): Promise<GetObjectCommandOutput> }`; `createApp({ s3, bucket,
  keyPrefix })` (not exported); `startMicroservice({ s3, bucket, keyPrefix = "",
  host = "127.0.0.1", port = 0 })` resolves `{ port, close }`. The route builds
  `GetObjectCommand({ Bucket, Key: keyPrefix + String(req.query.path), Range:
  req.headers.range })`, calls `await s3.send(command)`, then pipes
  `object.Body as NodeJS.ReadableStream` to `res` with **no `'error'` listener on
  the body**. `isNotFoundError(err)` → 404; otherwise two `console.error` calls
  and `res.sendStatus(500)`.
- Standalone entry today: `const s3 = new S3Client({ region: AWS_REGION });`.
- `tests/test_s3_storage_entrypoint.py` asserts the literal text
  `new S3Client({ region: AWS_REGION })` is in `index.ts`. Piece 2 changes that
  line, so this test file is a piece 2 target. Its other asserts must still hold.
- `s3-storage/src/index.test.ts`: `const { startMicroservice } =
  require("./index")`; one shared server started in `before()`; a fake `s3` that
  records `sentCommands`, throws `nextError` once if set, returns `nextObject`
  merged over a default object, else a `Readable` body for `my-video-1.mp4` or a
  `NoSuchKey` (404) error. `beforeEach` resets all three. 11 tests pass; the
  500-test expects exactly 2 `console.error` calls.
- `s3-storage/package.json` `test` script: `npm run build && node --test
  dist/index.test.js`. `tests/test_s3_storage_typescript.py` only requires
  `"node --test"` in it and an unchanged lockfile/devDependencies.
- `@aws-sdk/client-s3` `3.699.0` accepts `requestHandler: { connectionTimeout,
  requestTimeout }` (ms, plain object). A timeout rejects with
  `err.name === "TimeoutError"` and no `$metadata.httpStatusCode`; a stalled body
  stream emits an `'error'` named `TimeoutError` *after* headers were sent.
  Default `maxAttempts` is 3.
- `video-streaming/src/index.js` copies `s3-storage`'s status code and headers to
  its own response, so a `503` with `Retry-After` reaches the viewer unchanged.
- `kubernetes/deploy.yaml`: the `s3-storage` container (label `app: s3-storage`,
  Service `video-storage` port 80) has env `PORT`, `AWS_REGION`, `S3_BUCKET`,
  `S3_KEY_PREFIX`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`.
  `scripts/deploy.sh` runs `envsubst` restricted to `${ECR_REGISTRY} ${VERSION}
  ${S3_AWS_REGION} ${S3_BUCKET} ${S3_KEY_PREFIX}`: new values must be literals.
- `terraform/kubernetes-cluster.tf`: `aws_eks_cluster.cluster` and
  `aws_eks_node_group.default`; there is **no** `aws_eks_addon`, so the VPC CNI
  is the unmanaged default and NetworkPolicy is not enforced.
- `S3_BUCKET` defaults to the Terraform state bucket
  (`terraform/backend.hcl`); the demo must not touch S3 or IAM at all.
- Seeded video id for demos: `5d9e690ad76fe06a3d7ae416`
  (`.github/workflows/deploy.yaml`).

## Done

- Piece 1 (#29): `s3-storage/src/circuit-breaker.ts` exports, via
  `module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure }`,
  plus `export type CircuitState`. Load it with `const { CircuitBreaker,
  CircuitOpenError } = require("./circuit-breaker")` (as the tests do).
  `new CircuitBreaker({ failureThreshold, resetTimeoutMs, isFailure?, now?,
  onStateChange? })`; `exec(fn)`; `status()` → `{ state, consecutiveFailures,
  openedAt, nextAttemptAt }` (in HALF_OPEN: `nextAttemptAt` is `null`, `openedAt`
  keeps the last opening). `CircuitOpenError` has `name` and `retryAfterSeconds`.
  `onStateChange` must not throw: it runs inside the breaker's bookkeeping.
- `s3-storage/package.json` `test`: `npm run build && node --test
  dist/index.test.js dist/circuit-breaker.test.js` (23 tests).
  `tests/test_s3_storage_circuit_breaker.py` pins that script, the exports and
  the unchanged dependencies; piece 2 must keep them.
- Piece 2 (#34): `s3-storage/src/index.ts` routes `/video` through the breaker
  (`503` + `Retry-After` while open, log `Circuit breaker is OPEN: not calling S3
  for <key>.`), logs `Video stream from S3 failed.` and drops only that response
  on a body-stream error, and serves `GET /health/circuit` (`200`, JSON of
  `breaker.status()`). The standalone entry reads `CB_FAILURE_THRESHOLD`,
  `CB_RESET_TIMEOUT_MS`, `S3_CONNECTION_TIMEOUT_MS`, `S3_REQUEST_TIMEOUT_MS`
  (defaults 5 / 15000 / 1000 / 3000), builds the S3 client with `maxAttempts: 1`
  and those timeouts, and logs `Circuit breaker <from> -> <to>.` on each change.
  `npm test` runs 28 tests. Log lines at runtime, in order, when S3 stops
  answering: five failures (`Failed to stream video from S3.`), then
  `Circuit breaker CLOSED -> OPEN.`, then the OPEN line per request.
- Piece 3 (#42): `kubernetes/deploy.yaml` gives `s3-storage` the four breaker
  values as literals; `terraform/kubernetes-cluster.tf` adds `aws_eks_addon
  "vpc_cni"` with `enableNetworkPolicy = "true"`; the demo is
  `s3-storage/demo/s3-outage-networkpolicy.yaml` (egress to DNS only) and
  `s3-storage/demo/README.md`, linked from the root README. Contract tests:
  `tests/test_s3_storage_demo.py`. `tests/test_e2e_harness.py` now installs
  `e2e/` itself when missing (#41), so `python -m pytest tests` (43 tests)
  passes from a fresh checkout.

## Piece 1: Circuit breaker module

A maintainer gets a tested, dependency-free circuit breaker that the route can
use, without any change to how the service behaves yet.

- `s3-storage/src/circuit-breaker.ts` (new). Exports, via
  `module.exports = { CircuitBreaker, CircuitOpenError, isCircuitFailure }`, plus
  `export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN"`:
  - `new CircuitBreaker({ failureThreshold, resetTimeoutMs, isFailure =
    isCircuitFailure, now = Date.now, onStateChange?: (from, to) => void })`.
  - `exec<T>(fn: () => Promise<T>): Promise<T>`. CLOSED: run `fn`; a counted
    failure adds 1 to `consecutiveFailures` and at `failureThreshold` moves to
    OPEN (`openedAt = now()`); a success or an uncounted error resets it to 0.
    Errors from `fn` are always rethrown. OPEN before `openedAt +
    resetTimeoutMs`: throw `CircuitOpenError` **without calling `fn`**. OPEN at
    or after it: move to HALF_OPEN and run `fn` as the one trial; while it is in
    flight other calls get `CircuitOpenError`. Trial success or uncounted error
    → CLOSED (count 0); counted failure → OPEN with a new `openedAt`.
  - `status()` → `{ state, consecutiveFailures, openedAt, nextAttemptAt }`
    (epoch ms, both `null` when CLOSED). It never changes state.
  - `CircuitOpenError extends Error`, `name = "CircuitOpenError"`,
    `retryAfterSeconds = max(1, ceil((nextAttemptAt - now()) / 1000))`, or 1
    while a trial is in flight.
  - `isCircuitFailure(err)`: false only when `err.$metadata.httpStatusCode` is
    400–499.
- `s3-storage/package.json`: `test` becomes `npm run build && node --test
  dist/index.test.js dist/circuit-breaker.test.js`. Nothing else changes.
- `s3-storage/src/circuit-breaker.test.ts` (new, fake clock): opens after
  exactly 5 counted failures and not 4; OPEN rejects without calling `fn`;
  `retryAfterSeconds`; 404 and 403 errors never open it and reset the count;
  after the reset timeout one trial runs and a concurrent call is rejected;
  trial success → CLOSED; trial failure → OPEN with a new `openedAt`;
  `onStateChange` calls in order; `status()` shape.

## Piece 2: Use the breaker in the /video route

A viewer gets an immediate `503` instead of a hanging request while S3 is down,
and the service recovers by itself when S3 is back.

- `s3-storage/src/index.ts`:
  - `startMicroservice`/`createApp` take optional `breaker?: CircuitBreaker`
    (from `./circuit-breaker`); when absent, build one with
    `{ failureThreshold: 5, resetTimeoutMs: 15000 }`.
  - `/video` calls `await breaker.exec(() => s3.send(command))`. On
    `CircuitOpenError`: log `Circuit breaker is OPEN: not calling S3 for <key>.`,
    `res.set("Retry-After", String(err.retryAfterSeconds))`,
    `res.sendStatus(503)`. Then the existing 404 and 500 handling, unchanged.
  - Add an `'error'` listener on the S3 body stream that logs
    `Video stream from S3 failed.` with the error and calls `res.destroy()`.
  - New `GET /health/circuit` → `200`, `res.json(breaker.status())`.
  - Standalone entry reads `CB_FAILURE_THRESHOLD`, `CB_RESET_TIMEOUT_MS`,
    `S3_CONNECTION_TIMEOUT_MS`, `S3_REQUEST_TIMEOUT_MS` (defaults above); a value
    that is set but not a positive integer throws `Please specify a positive
    integer in environment variable <NAME>.`. It builds `new S3Client({ region:
    AWS_REGION, maxAttempts: 1, requestHandler: { connectionTimeout:
    S3_CONNECTION_TIMEOUT_MS, requestTimeout: S3_REQUEST_TIMEOUT_MS } })` and a
    breaker whose `onStateChange` only logs `Circuit breaker <from> -> <to>.`.
- `s3-storage/src/index.test.ts`, added tests on a second server with an
  injected breaker and clock: 5 `TimeoutError`s, then `/video` answers `503`
  with `Retry-After` and `sentCommands` stops growing; after the clock passes
  15 s one success closes it and `/video` streams again; `/health/circuit` JSON;
  a body stream that emits `'error'` leaves the server answering the next
  request; the standalone entry rejects `CB_FAILURE_THRESHOLD=abc`. The 11
  existing tests pass unchanged.
- `tests/test_s3_storage_entrypoint.py`: replace the old S3Client literal check
  with checks for `maxAttempts: 1`, `connectionTimeout:
  S3_CONNECTION_TIMEOUT_MS`, `requestTimeout: S3_REQUEST_TIMEOUT_MS` and
  `region: AWS_REGION`.

## Piece 3: Cluster configuration and NetworkPolicy outage demo

An operator can switch a real S3 outage on and off for the running pod with one
`kubectl` command and watch the breaker open and close.

- `kubernetes/deploy.yaml`: add to the `s3-storage` container env, as literal
  strings: `CB_FAILURE_THRESHOLD "5"`, `CB_RESET_TIMEOUT_MS "15000"`,
  `S3_CONNECTION_TIMEOUT_MS "1000"`, `S3_REQUEST_TIMEOUT_MS "3000"`. Nothing else
  in the file changes.
- `terraform/kubernetes-cluster.tf`: add `resource "aws_eks_addon" "vpc_cni"`
  with `cluster_name = aws_eks_cluster.cluster.name`, `addon_name = "vpc-cni"`,
  `configuration_values = jsonencode({ enableNetworkPolicy = "true" })`,
  `resolve_conflicts_on_create = "OVERWRITE"`, `resolve_conflicts_on_update =
  "OVERWRITE"`. No addon version pin.
- `s3-storage/demo/s3-outage-networkpolicy.yaml` (new): `networking.k8s.io/v1`
  `NetworkPolicy` named `s3-storage-outage`, `podSelector.matchLabels.app:
  s3-storage`, `policyTypes: [Egress]` only, one egress rule allowing only port
  53 over UDP and TCP (DNS). Comment at the top: what it does and the apply/delete
  commands.
- `s3-storage/demo/README.md` (new): what the demo shows (fig. 11.16 mapped to
  CLOSED/OPEN/HALF_OPEN); prerequisites (cluster deployed, NetworkPolicy
  enforced: how to check the `vpc-cni` addon config, and the one-off
  `aws eks create-addon`/`update-addon` command with
  `--configuration-values '{"enableNetworkPolicy":"true"}'` for clusters not
  applied from Terraform); three terminals (`kubectl logs -f
  deploy/s3-storage`; `kubectl port-forward svc/video-storage 8080:80` and
  `curl localhost:8080/health/circuit`; a `curl -r 0-1023 -w "%{http_code}
  %{time_total}s"` loop on the LoadBalancer with the seeded id); the step table
  (normal 206 → apply policy → five `500`s taking ~1 s each (the connection
  timeout; ~3 s on a reused keep-alive connection) → fast `503`s → a trial every
  15 s → delete policy → CLOSED, 206); expected log lines; troubleshooting (still
  206 = policy not enforced or a reused keep-alive connection; 503 for up to 15 s
  after delete is expected); safety (only this pod's egress changes; S3 and IAM
  untouched; always `kubectl delete` at the end).
- `README.md`: one short section linking to `s3-storage/demo/README.md`.
- `tests/test_s3_storage_demo.py` (new, text checks): the policy's kind, name,
  selector, Egress-only and port-53 UDP/TCP rule; the four env values in
  `kubernetes/deploy.yaml`; the `vpc_cni` addon with `enableNetworkPolicy`; the
  demo README names the YAML file, `kubectl apply -f`, `kubectl delete -f` and
  `/health/circuit`.
