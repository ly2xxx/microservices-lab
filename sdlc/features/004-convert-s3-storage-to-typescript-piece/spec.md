<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/convert-s3-storage-to-typescript.md#rules-for-every-piece,docs/convert-s3-storage-to-typescript.md#facts-the-plan-must-not-guess,docs/convert-s3-storage-to-typescript.md#piece-1@28ccd94 -->
## Summary

Convert `s3-storage` source and tests from JavaScript to TypeScript, add a committed `tsconfig.json`, update package metadata/scripts and the Dockerfile to build TypeScript and run `dist/index.js`, and ignore `dist/`. Maintainers get a typed source/test workflow while the existing `GET /video` runtime contract, environment variables, CommonJS export shape and `node:test` suite remain unchanged.

## Behaviour

1. Given `s3-storage/src`, when inspected, then `index.ts` and `index.test.ts` exist and `index.js` and `index.test.js` do not.
2. Given `s3-storage/tsconfig.json`, when parsed, then `compilerOptions` contains exactly `target: "ES2020"`, `module: "commonjs"`, `moduleResolution: "node"`, `outDir: "dist"`, `rootDir: "src"`, `strict: true`, `esModuleInterop: true`, `skipLibCheck: true`, `forceConsistentCasingInFileNames: true`, and `include` is `["src"]`.
3. Given `s3-storage/package.json`, when parsed, then `main` is `"./dist/index.js"`, `scripts.build` is `"tsc"`, `scripts.start` is `"node ./dist/index.js"`, `scripts.start:dev` invokes a dev-only TypeScript watch command, and `scripts.test` runs the existing `node:test` suite.
4. Given `s3-storage/package.json` and `s3-storage/package-lock.json`, when parsed, then devDependencies include `typescript` at an exact 5.x version, `@types/node` for Node 18, `@types/express`, and the existing `nodemon`, and the lockfile contains consistent entries for them.
5. Given the committed `s3-storage/package-lock.json`, when `npm --prefix s3-storage ci` runs, then it exits 0.
6. Given the TypeScript source, when `npm --prefix s3-storage run build` runs, then it exits 0 and emits `s3-storage/dist/index.js`.
7. Given the emitted `s3-storage/dist/index.js`, when `node --check s3-storage/dist/index.js` runs, then it exits 0.
8. Given the built CommonJS module, when `require("./s3-storage/dist/index")` is called, then it exports `startMicroservice` as a function and no additional export names.
9. Given no network, no AWS credentials and no live bucket, when `npm --prefix s3-storage test` runs, then the existing three `node:test` tests pass.
10. Given the in-process S3 fake, when `GET /video?path=my-video-1.mp4` is requested, then the response status is 200, the response body is `FAKE-VIDEO-BYTES`, and the fake receives one `GetObjectCommand` with `Bucket: "test-bucket"` and `Key: "my-video-1.mp4"`.
11. Given a request with a `Range` header, when the handler builds the `GetObjectCommand`, then the command input `Range` equals that header value.
12. Given an existing S3 object with `ContentLength`, `ContentType`, `AcceptRanges`, `ContentRange` and `$metadata.httpStatusCode`, when `GET /video` succeeds, then the response status and the `Content-Length`, `Content-Type`, `Accept-Ranges` and `Content-Range` headers equal the object values.
13. Given an existing S3 object without `ContentType`, `AcceptRanges`, `ContentRange` or `$metadata.httpStatusCode`, when `GET /video` succeeds, then the response status is 200, `Content-Type` is `video/mp4`, `Accept-Ranges` is `bytes`, and no `Content-Range` header is sent.
14. Given a `keyPrefix` of `"videos/"` and a path of `"my-video-1.mp4"`, when `GET /video` runs, then the fake receives `Key: "videos/my-video-1.mp4"`.
15. Given an S3 error named `NoSuchKey` or carrying `$metadata.httpStatusCode: 404`, when `GET /video?path=missing.mp4` runs, then the response status is 404 and the body is `Not Found`.
16. Given no `path` query parameter, when `GET /video` runs, then the response status is 404, the body is `Not Found`, and the fake receives `Key: "undefined"`.
17. Given a non-404 S3 error, when `GET /video` runs, then the response status is 500 and the handler logs the error with `console.error`.
18. Given the standalone entry point with `PORT`, `AWS_REGION` or `S3_BUCKET` unset, when `dist/index.js` is run as main, then it throws the existing missing-environment error for that variable and does not listen.
19. Given the standalone entry point with `PORT`, `AWS_REGION`, `S3_BUCKET` and optional `S3_KEY_PREFIX` set, when `dist/index.js` is started as main, then it calls `startMicroservice` with `host: "0.0.0.0"`, `port: Number(PORT)`, `bucket: S3_BUCKET`, `keyPrefix: S3_KEY_PREFIX || ""`, and region `AWS_REGION`.
20. Given `s3-storage/Dockerfile`, when inspected, then it uses `FROM node:18.5.0-alpine`, `WORKDIR /usr/src/app`, installs all dependencies, copies `package*.json`, `tsconfig.json` and `./src`, runs `npm run build`, runs `npm prune --omit=dev`, and ends with `CMD npm start`.
21. Given `.gitignore`, when inspected, then it contains `s3-storage/dist/` and no other change from this work.
22. Given a completed build, when `git status` runs, then no untracked `s3-storage/dist/` files are reported.

## Interfaces

- `s3-storage/src/index.ts` (renamed from `s3-storage/src/index.js`): keeps `module.exports = { startMicroservice }`; `createApp` remains internal and unexported. Public signature:
  ```ts
  startMicroservice({
    s3,
    bucket,
    keyPrefix = "",
    host = "127.0.0.1",
    port = 0,
  }: {
    s3: { send(command: GetObjectCommand): Promise<GetObjectCommandOutput> };
    bucket: string;
    keyPrefix?: string;
    host?: string;
    port?: number;
  }): Promise<{ port: number; close: () => Promise<void> }>
  ```
  The handler keeps `app.get("/video", ...)`, uses Express `Request`/`Response`, forwards `req.headers.range` as `GetObjectCommand.input.Range`, and observes `Body`, `ContentLength`, `ContentType`, `AcceptRanges`, `ContentRange` and `$metadata.httpStatusCode`. The entry guard remains `require.main === module` and validates `PORT`, `AWS_REGION` and `S3_BUCKET`; it passes `host: "0.0.0.0"`, `port: Number(PORT)`, `bucket: S3_BUCKET`, and `keyPrefix: S3_KEY_PREFIX || ""`.
- `s3-storage/src/index.test.ts` (renamed from `s3-storage/src/index.test.js`): no exports; imports `startMicroservice` from `./index` via `require("./index")`; keeps the same in-process S3 fake and the same three tests, using `node:test` and `node:assert`.
- `s3-storage/tsconfig.json` (new):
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
- `s3-storage/package.json`: `main` changes to `"./dist/index.js"`; `scripts.build` is `"tsc"`; `scripts.start` is `"node ./dist/index.js"`; `scripts.start:dev` replaces `nodemon ./src/index.js` with a dev-only TypeScript watch command; `scripts.test` runs the existing suite through either compile-then-`node --test` or a TS-aware runner. DevDependencies add `typescript` (exact 5.x), `@types/node` (Node 18), `@types/express`, and keep `nodemon`. Regenerate and commit `s3-storage/package-lock.json`.
- `s3-storage/Dockerfile`: base image `node:18.5.0-alpine`, workdir `/usr/src/app`, and final `CMD npm start` stay unchanged; the build installs all dependencies, copies `package*.json`, `tsconfig.json` and `./src`, runs `npm run build`, then runs `npm prune --omit=dev` before `CMD`.
- `.gitignore`: append `s3-storage/dist/` only.

## Out of scope

- Converting `video-streaming` or any other service outside `s3-storage/`.
- Changing the public HTTP API: route, status codes, response headers, response bodies, S3 key/range behaviour or environment-variable contract.
- Adding routes, features, an ESM migration or a different test framework.
- Committing `dist/`, or touching `kubernetes/`, `scripts/`, `terraform/` or any other service.
- Changing the Docker base image, workdir or entrypoint beyond the TypeScript build steps.
- Rewriting the existing three tests or replacing the in-process S3 fake.

## Open questions

- Exact devDependency versions for `typescript` (5.x), `@types/node` (Node 18) and `@types/express` are not named; assumption: choose current compatible versions and lock them in `package.json` and `package-lock.json`.
- The exact `start:dev` command/dev-only runner is not named; assumption: keep `nodemon` and use it to watch/rebuild/run the TypeScript source without adding a runtime dependency.
- The exact `test` command is allowed to compile first or use a TS-aware runner; assumption: compile with `npm run build` then run `node --test dist/index.test.js`, without adding a new test framework.
- The internal deps interface/type aliases for `startMicroservice` are not named; assumption: no new exported name, and `GetObjectCommandOutput` from `@aws-sdk/client-s3` is used for the SDK response type if available, otherwise an equivalent internal structural type.
