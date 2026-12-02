# Convert s3-storage to TypeScript: status

Design: [`docs/convert-s3-storage-to-typescript.md`](../../docs/convert-s3-storage-to-typescript.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Convert s3-storage source and tooling to TypeScript | 004-convert-s3-storage-to-typescript-piece | #20 | #24 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Epic complete. `s3-storage` is TypeScript on `main`. Outstanding follow-up:
confirm the live Docker image build/run where Docker and registry access are
available (see below).

## Deviations and follow-ups

- Phase 1: `src/index.test.ts` uses `microservice!.port` (non-null assertion) —
  a strict-mode fix because the CommonJS `require("./index")` is typed `any`.
  Behaviour unchanged.
- Phase 3: the live `docker build`/`docker run` was not executed (no Docker
  engine available locally). The Dockerfile is verified structurally by
  `tests/test_s3_storage_dockerfile.py`, and each command it runs (`npm ci`,
  `npm run build`, compiled `dist/index.js` entrypoint) passes locally and in
  the pipeline Verify. Follow-up: confirm the image build/run where Docker and
  registry access are available.
