# Build log: 061-aws-assist-frontend-piece-4-the

## Phase 1: Web scaffold and first sources

**Status:** done. **Files:** `aws-assist-ui/web/package.json`, `package-lock.json`, `tsconfig.json`, `.gitignore`,
`index.html`, `build.mjs`, `src/errors.ts`, `src/layout.ts`; `tests/test_aws_assist_frontend_4.py` (new).

The web package pins `typescript` 7.0.2 and `@types/node` 22.20.8 (lockfile from `npm install`), the template is the
approved page with its script replaced by `/*@app*/`, and `build.mjs` strips each compiled file's `"use strict";`
line, joins them in `ORDER` and inlines them with a replacer function (`--check` writes nothing and exits 1 with the
build instruction). `errors.ts` and `layout.ts` hold their declarations, moved whole; the served page is unchanged.

- `sdlc_stage.py verify --feature 061-aws-assist-frontend-piece-4-the --phase 1`: PASSED (7 passed; scope inside
  targets, no frozen file touched, contract matches the tag).
- `git diff --quiet sdlc/061-aws-assist-frontend-piece-4-the/approved -- aws-assist-ui/index.html`: unchanged.
- `python -m pytest -q tests/`: 1416 passed, 11 skipped.

**Deviations:**
- The `$` helper is not in `errors.ts` or `layout.ts`: in the approved page it is the first line of the
  `if (typeof document !== "undefined")` block, so it moves with `main.ts` (phase 2), as the plan allows.
- `test_build_mjs_order_and_replacer` also checks `build.mjs` exports nothing; `test_package_json_pins_and_scripts`
  also checks there are no runtime dependencies.
