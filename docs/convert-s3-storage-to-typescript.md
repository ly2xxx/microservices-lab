# Convert s3-storage to TypeScript

The `s3-storage` microservice is written in plain JavaScript (CommonJS). Convert
it to TypeScript so the code is easier to read and maintain: typed Express
request/response wiring, typed S3 command and response shapes, and a compile
step that surfaces mistakes before deploy. The shipped image keeps running
compiled JavaScript (`tsc` emits `dist/`), so runtime behaviour is unchanged. It
is built in **1 piece**.

## Rules for every piece

- **Scope is `s3-storage/` only.** Convert `s3-storage/src/index.js` and
  `s3-storage/src/index.test.js` to `.ts`; add `s3-storage/tsconfig.json`;
  update `s3-storage/package.json` and `s3-storage/Dockerfile`. Do not touch
  `video-streaming/`, `kubernetes/`, `scripts/`, `terraform/` or any other
  service.
- **Runtime behaviour must not change.** Same route (`GET /video?path=...`),
  same status codes (200 with a streamed body; 404 for a missing key or no path;
  500 on any other error), same response headers, and the same
  environment-variable contract (`PORT`, `AWS_REGION`, `S3_BUCKET`,
  `S3_KEY_PREFIX`).
- **Build model: compile with `tsc` from `src/` to `dist/`.** Production runs
  `dist/index.js`. The container builds TypeScript inside the image and removes
  dev dependencies before `CMD`. `dist/` is build output and is never committed.
- **Tests stay on `node:test`.** The suite at `src/index.test.ts` keeps the same
  in-process S3 fake and `node:test` / `node:assert` style as today; it must
  pass without network, AWS credentials or a live bucket. `npm --prefix
  s3-storage test` is green, whether it compiles first or runs through a
  TS-aware runner.
- **CommonJS output.** `tsconfig` emits CommonJS (`module: commonjs`) so the
  existing `module.exports = { startMicroservice }` contract and the container
  entrypoint keep working without an ESM migration. The test's
  `require("./index")` import must still resolve.
- **Never in scope:** converting `video-streaming`, changing the public HTTP
  API, adding routes or features, or switching test frameworks.

## Facts the plan must not guess

Read from the code on 2026-12-02. Use these exactly.

- `s3-storage/src/index.js` exports `startMicroservice({ s3, bucket, keyPrefix,
  host, port })` via `module.exports`. It resolves to `{ port, close }` once the
  server is listening (`close` returns a Promise). `createApp` is internal and
  not exported.
- The only route is `GET /video`. `req.query.path` is concatenated with
  `keyPrefix` to form the S3 object key. The request `Range` header is forwarded
  as the S3 `Range` input (supports seeking).
- Success: streams `object.Body` to `res` with headers `Content-Length`
  (`object.ContentLength`), `Content-Type` (`object.ContentType || "video/mp4"`),
  `Accept-Ranges` (`object.AcceptRanges || "bytes"`), plus `Content-Range` when
  `object.ContentRange` is set; status is `object.$metadata.httpStatusCode || 200`.
- Errors: `err.name === "NoSuchKey"` or `err.$metadata.httpStatusCode === 404`
  → `res.sendStatus(404)` (body `Not Found`); anything else → `console.error` +
  `res.sendStatus(500)`.
- Standalone entry (`require.main === module`): throws if `PORT`, `AWS_REGION`
  or `S3_BUCKET` is unset; creates `new S3Client({ region: AWS_REGION })`; calls
  `startMicroservice` with `host: "0.0.0.0"`, `port: Number(PORT)`.
- `s3-storage/src/index.test.js` imports `startMicroservice` from `./index`,
  uses `node:test` (`test`, `before`, `after`, `beforeEach`) and `node:assert`,
  and an `s3` fake whose `send(command)` returns a `Readable` body for
  `existingKey` or throws a `NoSuchKey` error (with `$metadata.httpStatusCode:
  404`) for any other key. Three tests: existing object (200 + body bytes),
  missing key (404), no path (404, key `"undefined"`).
- `s3-storage/package.json` today: `name: "example-1"`, `main: "./src/index.js"`,
  scripts `start: "node ./src/index.js"`, `start:dev: "nodemon ./src/index.js"`,
  `test: "node --test src/index.test.js"`; deps `@aws-sdk/client-s3` `3.699.0`,
  `express` `^5.0.0-beta.1`; devDeps `nodemon` `^2.0.18`. No `typescript`, no
  `@types/*`, no `build` script. A committed `s3-storage/package-lock.json`
  exists.
- `s3-storage/Dockerfile` today: `FROM node:18.5.0-alpine`; `WORKDIR
  /usr/src/app`; `COPY package*.json ./`; `RUN npm install --omit=dev`;
  `COPY ./src ./src`; `CMD npm start`.
- `scripts/build-images.sh` builds with `docker build ... ./s3-storage` (context
  = the service dir). The image is referenced in `kubernetes/deploy.yaml` as
  `${ECR_REGISTRY}/s3-storage:${VERSION}` and run on container port `80` with
  `PORT=80`.
- The repo root `sdlc.yml` `test-command` only runs `video-streaming` tests, so
  the s3-storage suite is not exercised by that command. This piece's Verify
  block must run `npm --prefix s3-storage test` itself.
- Root `.gitignore` ignores `node_modules/` but not `s3-storage/dist/`, so
  `dist/` output must be added to ignore.

## Done

- `s3-storage` is TypeScript. `src/index.ts` and `src/index.test.ts` replace the
  `.js` files; `tsconfig.json` compiles `src/` -> `dist/` (CommonJS, strict).
- `package.json`: `main`/`start` -> `dist/index.js`; `build` = `tsc`; `test` =
  `npm run build && node --test dist/index.test.js`; `start:dev` rebuilds and
  runs via nodemon. Dev deps `typescript` 5.4.5, `@types/node` 18.19.33,
  `@types/express` 4.17.21; lockfile regenerated and committed.
- `index.ts` keeps `module.exports = { startMicroservice }`, the
  `require.main === module` guard, the `GET /video` route, response headers,
  status codes and the env-var contract.
- `Dockerfile` builds TypeScript in-image (`npm ci`, `npm run build`,
  `npm prune --omit=dev`) and runs `dist/index.js`; `.gitignore` ignores
  `s3-storage/dist/`.
- Tests: 11 `node:test` tests plus pytest contract files
  `tests/test_s3_storage_typescript.py`, `tests/test_s3_storage_entrypoint.py`,
  `tests/test_s3_storage_dockerfile.py`.

## Piece 1: Convert s3-storage source and tooling to TypeScript

A maintainer can read and edit the service as TypeScript, and the shipped image
runs the same behaviour compiled from it.

Files:

- `s3-storage/tsconfig.json` (new) — `compilerOptions`: `target: ES2020`,
  `module: commonjs`, `moduleResolution: node`, `outDir: dist`, `rootDir: src`,
  `strict: true`, `esModuleInterop: true`, `skipLibCheck: true`,
  `forceConsistentCasingInFileNames: true`; `include: ["src"]`.
- `s3-storage/package.json` — add devDeps `typescript` (exact 5.x), `@types/node`
  (Node 18), `@types/express`; keep `nodemon`. `main` → `./dist/index.js`.
  Scripts: `build: "tsc"`, `start: "node ./dist/index.js"`, `start:dev` runs the
  TS source in watch mode (dev-only runner, not needed at runtime), `test` runs
  the suite green (compile then `node --test`, or a TS-aware runner). Regenerate
  and commit `s3-storage/package-lock.json`.
- `s3-storage/src/index.ts` (renamed from `index.js`) — same logic, typed: a
  deps interface, Express `Request`/`Response` on the handler, and S3
  command/response/error shapes from `@aws-sdk/client-s3`. Keep the
  `require("./index")` import working (same `module.exports = { startMicroservice
  }` shape), and keep the `require.main === module` guard and env validation
  unchanged.
- `s3-storage/src/index.test.ts` (renamed from `index.test.js`) — the same three
  tests and S3 fake, typed; imports `startMicroservice` from `./index`.
- `s3-storage/Dockerfile` — build TS in the image: install all deps, `COPY
  tsconfig.json` + `./src`, `RUN npm run build`, then drop dev deps
  (`npm prune --omit=dev`) so the final image excludes `typescript`/`@types/*`.
  `CMD npm start` runs `dist/index.js`. Base image, workdir and entrypoint
  otherwise unchanged.
- `.gitignore` — append `s3-storage/dist/` only; change nothing else.

Definition of done:

- `npm --prefix s3-storage ci` succeeds from the committed lockfile.
- `npm --prefix s3-storage run build` exits 0 and emits `s3-storage/dist/index.js`.
- `npm --prefix s3-storage test` → all tests pass (the existing 3; no network/AWS).
- `node --check s3-storage/dist/index.js` exits 0.
- `docker build ./s3-storage` succeeds and the image's `npm start` resolves to
  `dist/index.js` (a live start is verified locally where Docker is available).
- `git status` shows no uncommitted `dist/` output.
