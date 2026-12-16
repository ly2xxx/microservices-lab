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

## Phase 3: Build the committed page and move the five source-text tests

**Status:** done. **Files:** `aws-assist-ui/index.html` (the output of `npm --prefix aws-assist-ui/web run build`),
`tests/test_aws_assist_accounts_2.py`, `test_aws_assist_companion_2.py`, `test_aws_assist_workspace_1.py`,
`test_aws_assist_workspace_3.py`, `test_aws_assist_workspace_4.py`, `tests/test_aws_assist_frontend_4.py`.

The served page is now the build: one inline script, `"use strict";` then the six compiled files in `ORDER`. Each of
the five tests that matched source text gets a `_web_source()` helper (the six `src/*.ts` joined in `ORDER`) and
reads it in place of the page; their assertions are unchanged, and every test that runs the page with node still
reads `aws-assist-ui/index.html`.

- `sdlc_stage.py verify --feature 061-aws-assist-frontend-piece-4-the --phase 3`: PASSED (`npm ci`, `npm run build`,
  78 passed; scope inside targets, no frozen file touched, contract matches the tag).
- `python -m pytest -q tests/`: 1418 passed, 11 skipped.

**Deviations:**
- `test_api_copies_x_request_id_header_on_error` cuts `api()` out of the source and runs it with node, so with
  `_web_source()` its locating string becomes `async function api(path, options: any = {}) {` (the source's
  signature) and it removes the two `: any` annotations before running the cut-out code (node 22's `-e` runs
  JavaScript). Its assertions are unchanged.
- `test_anchor_node_shows_the_docked_chat_without_switching_views` still runs `showChat` on the built page (`_js`);
  only its `anchorNode` slice reads `_web_source()`.
- `test_built_page_has_single_inline_script_without_src_or_link` skips its last comparison, with the build
  instruction, when `aws-assist-ui/web/dist` is missing (a checkout that has not built); the page-shape assertions
  always run, and phase 4's freshness test builds and compares in every case.

## Phase 4: Freshness, stale-page failure, and scope checks

**Status:** done. **Files:** `tests/test_aws_assist_frontend_4.py`.

Tests that the committed page is the build (running `npm ci` first when `node_modules` is missing, then `npm test`),
that `build.mjs --check` fails with the build instruction and writes nothing on a stale page, that `$` sequences in
compiled code are copied literally, that only the five named existing tests changed, and that the Dockerfile and
`.dockerignore` are as the approved tag has them.

- `sdlc_stage.py verify --feature 061-aws-assist-frontend-piece-4-the --phase 4 --full`: PASSED (whole suite and the
  Verify blocks of phases 1 to 4; scope inside targets, no frozen file touched, contract matches the tag).
- `test_committed_page_is_fresh` with `aws-assist-ui/web/node_modules` removed: passed, and `npm ci` recreated it.
- `npm --prefix aws-assist-ui/web ci` and `npm --prefix aws-assist-ui/web test`: run by that test; exit 0.
- `python -m pytest -q tests/`: 1423 passed, 11 skipped.

**Deviations:**
- `_scratch_web` (the temporary `web` directory the stale and `$` tests share) skips when `node` is not on `PATH`.
- Note for later pieces: `test_only_named_existing_tests_changed` and
  `test_dockerfile_and_dockerignore_unchanged_from_approved_tag` compare with this piece's approved tag, so they need
  the tag fetched, and a later piece that changes another test (piece 5 adds tests under `aws-assist-ui/web/test/` and
  changes `deploy.yaml`, not `tests/`, but piece 6 will change page tests) must update the first of them, naming it.
