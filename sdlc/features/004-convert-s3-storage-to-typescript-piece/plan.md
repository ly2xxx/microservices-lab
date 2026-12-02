<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/convert-s3-storage-to-typescript.md#rules-for-every-piece,docs/convert-s3-storage-to-typescript.md#facts-the-plan-must-not-guess,docs/convert-s3-storage-to-typescript.md#piece-1@15774b7 -->
## Approach
Keep the change inside `s3-storage/`: move the source and test to TypeScript, add a strict CommonJS `tsconfig`, update package metadata/scripts and the lockfile, keep the existing `node:test` fake plus additive contract tests, then update the Dockerfile to build `dist/` and ignore it. CommonJS `module.exports = { startMicroservice }`, the route, headers, status codes, S3 key/range behaviour and environment-variable contract stay unchanged.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `npm --prefix s3-storage ci` succeeds from the committed lockfile. | 4, 5 | Phase 1 |
| `npm --prefix s3-storage run build` exits 0, emits `s3-storage/dist/index.js`, and `node --check s3-storage/dist/index.js` exits 0. | 1, 2, 6, 7 | Phase 1 |
| `npm --prefix s3-storage test` runs the existing `node:test` suite with the in-process S3 fake and requires no network, AWS credentials or a live bucket. | 8, 9, 10, 15, 16 | Phase 1 |
| `docker build ./s3-storage` succeeds and the image's `npm start` resolves to `dist/index.js` (a live start is verified locally where Docker is available). | 20 | Phase 3 |
| `git status` shows no uncommitted `dist/` output. | 21, 22 | Phase 3 |
| The existing tests still pass. | 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19 | Phase 1, Phase 2 |

## Phase 1: TypeScript build foundation and source/test conversion
<!-- phase: 1 -->
<!-- targets: s3-storage/src/index.js, s3-storage/src/index.ts, s3-storage/src/index.test.js, s3-storage/src/index.test.ts, s3-storage/tsconfig.json, s3-storage/package.json, s3-storage/package-lock.json, tests/test_s3_storage_typescript.py -->
<!-- frozen: video-streaming/src/index.test.js, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_wait_for_endpoint.py -->

**Goal:** The service builds from TypeScript to `dist/index.js`, the existing three `node:test` tests run through the compiled output, and the committed package metadata/lockfile install cleanly.

**Changes:**
- `s3-storage/tsconfig.json` (new): create exactly:
  ```json
  {
    "compilerOptions": {
      "target": "ES2020",
      "module": "commonjs",
      "moduleResolution": "node",
      "outDir": "dist",
      "rootDir": "src",
      "strict": true,
      "esModuleInterop": true,
      "skipLibCheck": true,
      "forceConsistentCasingInFileNames": true
    },
    "include": ["src"]
  }
  ```
- `s3-storage/package.json`: update exactly to include `main: "./dist/index.js"`; `scripts.build: "tsc"`; `scripts.start: "node ./dist/index.js"`; `scripts.start:dev: "nodemon --watch src --ext ts --exec \"npm run build && node ./dist/index.js\""`; `scripts.test: "npm run build && node --test dist/index.test.js"`; devDependencies `typescript: "5.4.5"`, `@types/node: "18.19.33"`, `@types/express: "4.17.21"`, and keep `nodemon: "^2.0.18"`. Keep runtime dependencies `@aws-sdk/client-s3: "3.699.0"` and `express: "^5.0.0-beta.1"` unchanged.
- `s3-storage/package-lock.json`: regenerate and commit with `npm --prefix s3-storage install --package-lock-only` after editing `package.json`. The lockfile root `packages[""].devDependencies` must match `package.json`, and lockfile entries must exist for `typescript`, `@types/node`, `@types/express`, and `nodemon`.
- `s3-storage/src/index.js`: delete this file after moving its logic to `s3-storage/src/index.ts`.
- `s3-storage/src/index.ts` (new): use CommonJS-compatible imports and keep `module.exports = { startMicroservice }`. Required imports/types:
  ```ts
  import express = require("express");
  import type { Express, Request, Response } from "express";
  import { S3Client, GetObjectCommand } from "@aws-sdk/client-s3";
  import type { GetObjectCommandOutput } from "@aws-sdk/client-s3";
  import type { AddressInfo } from "node:net";
  ```
  Add internal, non-exported types:
  ```ts
  type S3ClientLike = {
    send(command: GetObjectCommand): Promise<GetObjectCommandOutput>;
  };

  type StartMicroserviceOptions = {
    s3: S3ClientLike;
    bucket: string;
    keyPrefix?: string;
    host?: string;
    port?: number;
  };

  type Microservice = {
    port: number;
    close: () => Promise<void>;
  };
  ```
  Add internal `isNotFoundError(err: unknown): boolean` that returns true when `err` is an object and either `err.name === "NoSuchKey"` or `err.$metadata?.httpStatusCode === 404`.
  Keep `createApp` internal with signature:
  ```ts
  function createApp({ s3, bucket, keyPrefix = "" }: {
    s3: S3ClientLike;
    bucket: string;
    keyPrefix?: string;
  }): Express
  ```
  Keep `app.get("/video", async (req: Request, res: Response) => { ... })`. Use `const key = `${keyPrefix}${String(req.query.path)}`;`, `new GetObjectCommand({ Bucket: bucket, Key: key, Range: req.headers.range })`, and the existing header/status logic:
  - headers: `"Content-Length": object.ContentLength`, `"Content-Type": object.ContentType || "video/mp4"`, `"Accept-Ranges": object.AcceptRanges || "bytes"`; add `"Content-Range"` only when `object.ContentRange` is truthy.
  - status: `object.$metadata.httpStatusCode || 200`.
  - body: `(object.Body as NodeJS.ReadableStream).pipe(res);`.
  - 404 branch: `isNotFoundError(err)` then `res.sendStatus(404); return;`.
  - 500 branch: `console.error(\`Failed to stream video from S3.\`); console.error(err); res.sendStatus(500);`.
  Keep `startMicroservice` signature exactly:
  ```ts
  async function startMicroservice({
    s3,
    bucket,
    keyPrefix = "",
    host = "127.0.0.1",
    port = 0,
  }: StartMicroserviceOptions): Promise<Microservice>
  ```
  Implement it with `new Promise<Microservice>((resolve) => { const server = app.listen(port, host, () => { const address = server.address() as AddressInfo; resolve({ port: address.port, close: () => new Promise<void>((resolveClose, rejectClose) => server.close((err) => err ? rejectClose(err) : resolveClose())) }); }); })`.
  Keep the entry guard `if (require.main === module)`, exact missing-env error messages, `new S3Client({ region: AWS_REGION })`, and call:
  ```ts
  startMicroservice({ s3, bucket: S3_BUCKET, keyPrefix: S3_KEY_PREFIX, host: "0.0.0.0", port: Number(PORT) })
  ```
  Keep the existing `.then(() => console.log(\`Microservice online\`))` and `.catch(...)`. End with `module.exports = { startMicroservice };`.
- `s3-storage/src/index.test.js`: delete this file after moving its tests to `s3-storage/src/index.test.ts`.
- `s3-storage/src/index.test.ts` (new): keep the same three test names and assertions. Use:
  ```ts
  import { test, before, after, beforeEach } from "node:test";
  import assert from "node:assert";
  import { Readable } from "node:stream";
  import type { GetObjectCommand, GetObjectCommandOutput } from "@aws-sdk/client-s3";

  const { startMicroservice } = require("./index");
  ```
  Declare `let sentCommands: GetObjectCommand[] = [];`, `let microservice: { port: number; close: () => Promise<void> } | undefined;`, `let baseUrl = "";`. Implement the fake as `async send(command: GetObjectCommand): Promise<GetObjectCommandOutput>` that pushes into `sentCommands`, returns `{ Body: Readable.from([body]) as unknown as GetObjectCommandOutput["Body"], ContentLength: body.length, ContentType: "video/mp4", AcceptRanges: "bytes", $metadata: { httpStatusCode: 200 } }` for `existingKey`, and otherwise throws an `Error` with `name = "NoSuchKey"` and `$metadata = { httpStatusCode: 404 }`. In `before`, assign `microservice = await startMicroservice({ s3, bucket: "test-bucket", keyPrefix: "", host: "127.0.0.1", port: 0 });` and set `baseUrl`. In `after`, `await microservice?.close();`. In `beforeEach`, reset `sentCommands = [];`. Each test must call `await microservice!.close()` only if not already closed; the shared server is closed in `after`.
- `tests/test_s3_storage_typescript.py` (new): add pytest tests:
  - `test_source_files_are_typescript_only`: assert `s3-storage/src/index.ts` and `index.test.ts` exist; assert `index.js` and `index.test.js` do not exist.
  - `test_tsconfig_contract`: parse `s3-storage/tsconfig.json` and assert exact `compilerOptions` values `target: "ES2020"`, `module: "commonjs"`, `moduleResolution: "node"`, `outDir: "dist"`, `rootDir: "src"`, `strict: true`, `esModuleInterop: true`, `skipLibCheck: true`, `forceConsistentCasingInFileNames: true`, and `include: ["src"]`.
  - `test_package_metadata_and_scripts`: parse `s3-storage/package.json` and assert `main == "./dist/index.js"`, `scripts.build == "tsc"`, `scripts.start == "node ./dist/index.js"`, `scripts["start:dev"]` contains `nodemon` and `npm run build`, `scripts.test` contains `node --test`, `devDependencies.typescript` starts with `5.`, `devDependencies["@types/node"]` starts with `18.`, and `@types/express` plus `nodemon` exist.
  - `test_lockfile_has_consistent_dev_dependencies`: parse both `package.json` and `package-lock.json`; assert `lock["packages"][""]["devDependencies"] == pkg["devDependencies"]`; assert lock entries exist for `node_modules/typescript`, `node_modules/@types/node`, `node_modules/@types/express`, and `node_modules/nodemon`.

**Definition of done:**
- [ ] `tests/test_s3_storage_typescript.py`, tests `test_source_files_are_typescript_only`, `test_tsconfig_contract`, `test_package_metadata_and_scripts`, `test_lockfile_has_consistent_dev_dependencies`: prove spec behaviours 1, 2, 3, 4 and the lockfile side of 5. Use `json.loads(pathlib.Path(...).read_text())`; no fixtures or cleanup needed.
- [ ] `npm --prefix s3-storage ci` exits 0 from the committed lockfile.
- [ ] `npm --prefix s3-storage run build` exits 0, `test -f s3-storage/dist/index.js` succeeds, and `node --check s3-storage/dist/index.js` exits 0.
- [ ] `npm --prefix s3-storage test` exits 0 and runs the three existing tests through `node --test dist/index.test.js`; the shared server is closed by `after`, and no network/AWS/bucket is used.
- [ ] `node -e 'const m = require("./s3-storage/dist/index"); const keys = Object.keys(m); if (keys.length !== 1 || keys[0] !== "startMicroservice" || typeof m.startMicroservice !== "function") { throw new Error(`unexpected exports: ${keys.join(",")}`); }'` exits 0.

**Verify:**
```bash
python -m pytest tests/test_s3_storage_typescript.py -v
npm --prefix s3-storage ci
npm --prefix s3-storage run build
test -f s3-storage/dist/index.js
node --check s3-storage/dist/index.js
npm --prefix s3-storage test
node -e 'const m = require("./s3-storage/dist/index"); const keys = Object.keys(m); if (keys.length !== 1 || keys[0] !== "startMicroservice" || typeof m.startMicroservice !== "function") { throw new Error(`unexpected exports: ${keys.join(",")}`); }'
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Runtime contract and entrypoint tests
<!-- phase: 2 -->
<!-- targets: s3-storage/src/index.test.ts, tests/test_s3_storage_entrypoint.py -->
<!-- frozen: s3-storage/src/index.ts, s3-storage/package.json, s3-storage/tsconfig.json -->

**Goal:** The existing runtime contract is proven by additive `node:test` coverage for range, headers, prefixes, errors and the standalone environment entrypoint, without changing production code.

**Changes:**
- `s3-storage/src/index.test.ts`: keep the existing three tests and fake behaviour, but extend the test harness:
  - Add imports `import { spawn, spawnSync } from "node:child_process";` and `import { join } from "node:path";`.
  - Add `let nextObject: Partial<GetObjectCommandOutput> | null = null;` and `let nextError: (Error & { $metadata?: { httpStatusCode?: number } }) | null = null;`.
  - In `beforeEach`, reset `sentCommands = []; nextObject = null; nextError = null;`.
  - In the fake `send`, first if `nextError` is non-null, copy it to a local, set `nextError = null`, and throw it. Then build a `defaultObject` with the existing body, length, content type, accept ranges and `$metadata: { httpStatusCode: 200 }`; if `nextObject` is non-null, return `{ ...defaultObject, ...nextObject } as GetObjectCommandOutput`; otherwise return `defaultObject` for `existingKey` and throw the existing `NoSuchKey` error for other keys.
  - Add test `"/video forwards the Range header to the S3 GetObjectCommand"`: `fetch(`${baseUrl}/video?path=${existingKey}`, { headers: { Range: "bytes=0-3" } })`, assert status 200, `sentCommands.length === 1`, and `sentCommands[0].input.Range === "bytes=0-3"`.
  - Add test `"/video copies S3 metadata into response headers"`: set `nextObject = { ContentRange: "bytes 0-3/10", $metadata: { httpStatusCode: 206 } }`, fetch `existingKey`, assert status 206, `content-length` equals `String(body.length)`, `content-type` equals `video/mp4`, `accept-ranges` equals `bytes`, and `content-range` equals `bytes 0-3/10`.
  - Add test `"/video applies default headers and status 200 when optional S3 fields are absent"`: set `nextObject = { ContentType: undefined, AcceptRanges: undefined, ContentRange: undefined, $metadata: {} }`, fetch `existingKey`, assert status 200, `content-type` equals `video/mp4`, `accept-ranges` equals `bytes`, and `response.headers.get("content-range") === null`.
  - Add test `"/video prefixes the S3 key with keyPrefix"`: set `nextObject = {};`, start a local second microservice with `{ s3, bucket: "test-bucket", keyPrefix: "videos/", host: "127.0.0.1", port: 0 }`, fetch `http://127.0.0.1:${prefixed.port}/video?path=${existingKey}`, assert status 200 and `sentCommands[0].input.Key === \`videos/${existingKey}\``, then `await prefixed.close()` in `finally`.
  - Add test `"/video treats an S3 error with $metadata.httpStatusCode 404 as Not Found"`: set `nextError = Object.assign(new Error("Other"), { name: "Other", $metadata: { httpStatusCode: 404 } })`, fetch `missing.mp4`, assert status 404, body `"Not Found"`, and one command with key `"missing.mp4"`.
  - Add test `"/video logs and returns 500 for non-404 S3 errors"`: set `nextError = Object.assign(new Error("Boom"), { name: "Boom", $metadata: { httpStatusCode: 500 } })`; save `const originalConsoleError = console.error;`, replace `console.error` with `() => { errorCalls += 1; }`, fetch `missing.mp4`, assert status 500 and `errorCalls === 2`; restore `console.error = originalConsoleError;` in `finally`.
  - Add test `"standalone entry throws the existing missing-environment errors"`: compute `const entry = join(__dirname, "index.js");`, build `baseEnv` from `process.env` plus `PORT: "0"`, `AWS_REGION: "us-east-1"`, `S3_BUCKET: "test-bucket"`; for each of `PORT`, `AWS_REGION`, `S3_BUCKET`, delete that key, run `spawnSync(process.execPath, [entry], { env, encoding: "utf8" })`, assert `result.status !== 0`, and assert `result.stderr` contains the exact existing error message for that variable.
  - Add test `"standalone entry starts with the configured environment"`: spawn `process.execPath` with `[entry]` and env `{ ...process.env, PORT: "0", AWS_REGION: "test-region", S3_BUCKET: "test-bucket", S3_KEY_PREFIX: "videos/" }`, `stdio: ["ignore", "pipe", "pipe"]`; use `child.stdout!.setEncoding("utf8")`; accumulate stdout; resolve when it includes `"Microservice online"`; reject after 5000 ms with the accumulated output; assert stdout matches `/Serving videos from S3 bucket test-bucket in region test-region\./`; in `finally`, `child.kill("SIGTERM")` and await the `exit` event unless `child.exitCode !== null`.
- `tests/test_s3_storage_entrypoint.py` (new): add pytest tests:
  - `test_commonjs_export_and_entry_guard_are_preserved`: read `s3-storage/src/index.ts`; assert it contains `module.exports = { startMicroservice };` and `require.main === module`.
  - `test_entry_guard_environment_contract`: read the same file; assert it contains the three exact missing-environment messages from the original source and the fragments `host: "0.0.0.0"`, `port: Number(PORT)`, `bucket: S3_BUCKET`, `keyPrefix: S3_KEY_PREFIX`, `new S3Client({ region: AWS_REGION })`.

**Definition of done:**
- [ ] `s3-storage/src/index.test.ts`, test `"/video forwards the Range header to the S3 GetObjectCommand"`: proves spec behaviour 11.
- [ ] `s3-storage/src/index.test.ts`, test `"/video copies S3 metadata into response headers"`: proves spec behaviour 12.
- [ ] `s3-storage/src/index.test.ts`, test `"/video applies default headers and status 200 when optional S3 fields are absent"`: proves spec behaviour 13.
- [ ] `s3-storage/src/index.test.ts`, test `"/video prefixes the S3 key with keyPrefix"`: proves spec behaviour 14; the temporary server is closed in `finally`.
- [ ] `s3-storage/src/index.test.ts`, test `"/video treats an S3 error with $metadata.httpStatusCode 404 as Not Found"`: proves spec behaviour 15 for the metadata-404 path.
- [ ] `s3-storage/src/index.test.ts`, test `"/video logs and returns 500 for non-404 S3 errors"`: proves spec behaviour 17; `console.error` is restored in `finally`.
- [ ] `s3-storage/src/index.test.ts`, test `"standalone entry throws the existing missing-environment errors"`: proves spec behaviour 18 for `PORT`, `AWS_REGION` and `S3_BUCKET`.
- [ ] `s3-storage/src/index.test.ts`, test `"standalone entry starts with the configured environment"` plus `tests/test_s3_storage_entrypoint.py`, tests `test_commonjs_export_and_entry_guard_are_preserved` and `test_entry_guard_environment_contract`: prove spec behaviours 8 and 19; the spawned process is killed with `SIGTERM` and awaited in `finally`.

**Verify:**
```bash
npm --prefix s3-storage ci
npm --prefix s3-storage run build
npm --prefix s3-storage test
python -m pytest tests/test_s3_storage_entrypoint.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Docker build path and ignored dist output
<!-- phase: 3 -->
<!-- targets: s3-storage/Dockerfile, .gitignore, tests/test_s3_storage_dockerfile.py -->
<!-- frozen: s3-storage/src/index.ts, s3-storage/src/index.test.ts, s3-storage/package.json, s3-storage/tsconfig.json -->

**Goal:** The Dockerfile builds TypeScript inside the image, runs `npm start` from `dist/index.js` after pruning dev dependencies, and `s3-storage/dist/` is ignored.

**Changes:**
- `s3-storage/Dockerfile`: replace with exactly:
  ```dockerfile
  FROM node:18.5.0-alpine
  WORKDIR /usr/src/app
  COPY package*.json ./
  RUN npm ci
  COPY tsconfig.json ./
  COPY ./src ./src
  RUN npm run build
  RUN npm prune --omit=dev
  CMD npm start
  ```
  Keep the base image, workdir and final `CMD npm start` unchanged.
- `.gitignore`: append exactly one line `s3-storage/dist/`; change nothing else.
- `tests/test_s3_storage_dockerfile.py` (new): add pytest tests:
  - `test_dockerfile_builds_typescript_and_prunes_dev_dependencies`: read `s3-storage/Dockerfile`; strip blank lines; assert the first line is `FROM node:18.5.0-alpine`, line `WORKDIR /usr/src/app` exists, `COPY package*.json ./` appears before `RUN npm ci`, `RUN npm ci` does not contain `--omit=dev`, `COPY tsconfig.json ./` and `COPY ./src ./src` appear before `RUN npm run build`, `RUN npm run build` appears before `RUN npm prune --omit=dev`, and the last line is `CMD npm start`.
  - `test_gitignore_ignores_s3_storage_dist`: read `.gitignore`; split lines; assert `s3-storage/dist/` appears exactly once and `lines.count("s3-storage/dist/") == 1`.

**Definition of done:**
- [ ] `tests/test_s3_storage_dockerfile.py`, test `test_dockerfile_builds_typescript_and_prunes_dev_dependencies`: proves spec behaviour 20 by checking the Dockerfile instruction order.
- [ ] `tests/test_s3_storage_dockerfile.py`, test `test_gitignore_ignores_s3_storage_dist`: proves spec behaviour 21.
- [ ] `npm --prefix s3-storage ci && npm --prefix s3-storage run build && test -z "$(git status --porcelain -- s3-storage/dist || true)"`: proves spec behaviour 22; no untracked `dist/` appears after a build.
- [ ] Where Docker is available locally: `docker build -t s3-storage-phase3 ./s3-storage` exits 0; `docker run --rm --entrypoint sh s3-storage-phase3 -c 'test -f dist/index.js'` exits 0; and `docker run --rm --entrypoint node s3-storage-phase3 -e 'const p=require("./package.json"); if (p.main !== "./dist/index.js" || p.scripts.start !== "node ./dist/index.js") process.exit(1)'` exits 0. This live Docker check is manual because the automated Verify environment does not guarantee Docker or registry access.

**Verify:**
```bash
python -m pytest tests/test_s3_storage_dockerfile.py -v
npm --prefix s3-storage ci
npm --prefix s3-storage run build
test -z "$(git status --porcelain -- s3-storage/dist || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- TypeScript strict-mode errors from Express 5 beta types or the AWS SDK `GetObjectCommandOutput["Body"]` union. Phase 1’s `npm run build` and `node --check` catch this before later phases.
- Lockfile drift or missing devDependency entries. Phase 1’s `npm ci` plus `test_lockfile_has_consistent_dev_dependencies` catch it.
- `npm test` compiles the test file into `dist/`; if `dist/` were not ignored, Phase 3’s `git status` check would fail.
- The standalone-entry spawn test can hang or leave a child process if it times out. Phase 2 keeps the timeout, checks `exitCode`, kills with `SIGTERM`, and awaits `exit` in `finally`.
- Docker build is verified structurally in Phase 3’s automated Verify because the verification environment may lack Docker/registry access; the live Docker build/run remains the explicit manual check where Docker is available.
- `start:dev` uses nodemon to rebuild before running `dist/index.js`; it is dev-only and is not used by the container’s `CMD npm start`.

## Open questions
None unresolved. Assumptions used by this plan:
- Pin `typescript` to `5.4.5`, `@types/node` to `18.19.33`, and `@types/express` to `4.17.21`; keep `nodemon` at `^2.0.18`.
- `start:dev` is `nodemon --watch src --ext ts --exec "npm run build && node ./dist/index.js"`.
- `test` is `npm run build && node --test dist/index.test.js`, preserving `node:test` without adding a TS-aware runner.
- `GetObjectCommandOutput` is imported from `@aws-sdk/client-s3`; the response `Body` is cast to `NodeJS.ReadableStream` only to preserve the existing `.pipe(res)` runtime call.
- The original three `node:test` tests remain unchanged; the additional runtime-contract tests are additive.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/004-convert-s3-storage-to-typescript-piece/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/004-convert-s3-storage-to-typescript-piece`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

