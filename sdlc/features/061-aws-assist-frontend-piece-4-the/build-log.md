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

## Phase 2: Remaining global sources type-check cleanly

**Status:** done. **Files:** `aws-assist-ui/web/src/tutor.ts`, `accounts.ts`, `drawers.ts`, `main.ts`,
`tests/test_aws_assist_frontend_4.py`.

The rest of today's script moved whole into four more global scripts, and the type-only edits the design lists take
the 76 errors to none. A script split them by top-level declaration (with the comments above each) and checked no
non-blank line was lost or added; `main.ts` is the `if (typeof document !== "undefined") { ... }` block.

- `sdlc_stage.py verify --feature 061-aws-assist-frontend-piece-4-the --phase 2`: PASSED (`npm ci`, `tsc --noEmit`
  exit 0, 1 passed; scope inside targets, no frozen file touched, contract matches the tag), on the second run: the
  first failed only because the new test's list for `layout.ts` left out the constants between `COLUMN_ORDER` and
  `SVG_NS`; the test was corrected, the sources were not changed.
- `git diff --quiet sdlc/061-aws-assist-frontend-piece-4-the/approved -- aws-assist-ui/index.html`: unchanged.
- `python -m pytest -q tests/`: 1417 passed, 11 skipped.

**Deviations:**
- The new test checks each file's top-level declarations equal the approved list in order (a stronger form of
  "contains its approved declaration names"), and that `main.ts` has no other top-level declaration.
- Two comment lines that sit just above `chatVisible` in the approved page (the first of them describes `errorText`)
  moved with `chatVisible` into `tutor.ts`, as "with the comments above it" says.
