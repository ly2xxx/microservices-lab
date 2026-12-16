# Build log: 062-aws-assist-frontend-piece-5-strict

## Phase 1: Add global types and strict-ready annotations

Status: done. Files: `aws-assist-ui/web/src/types.ts` (new), `src/errors.ts`, `src/layout.ts`, `src/tutor.ts`,
`src/accounts.ts`, `src/drawers.ts`, `src/main.ts`, `tests/test_aws_assist_frontend_5.py` (new),
`tests/test_aws_assist_frontend_4.py`, `tests/test_aws_assist_companion_2.py`, `tests/test_aws_assist_workspace_1.py`,
`tests/test_aws_assist_workspace_3.py`.

`types.ts` declares the routes' JSON (and the `Document.getElementById` overload) as a global, types-only script, and
every function in the six sources now has typed parameters, with `!` and `as` casts where strict mode will need them;
`tsc` still emits the same JavaScript, so `aws-assist-ui/index.html` is unchanged. The piece-4 scope test and its
`NAMED` set are gone, and the three named source-text tests expect the typed `anchorNode` or read `api` from the built
page.

Commands:
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "$TEST" --feature 062-aws-assist-frontend-piece-5-strict --phase 1`: **Result: PASSED** (Verify block: 20 passed; `npm --prefix aws-assist-ui/web test` exit 0, "aws-assist-ui/index.html matches the build").
- `npm --prefix aws-assist-ui/web run build` then `git status`: `aws-assist-ui/index.html` unchanged.

Deviations:
- The plan lists `regionOfNode`'s new iteration `(data && data.graphs as Graph[]) || []` under `accounts.ts`;
  `regionOfNode` is in `layout.ts` (a phase target), so it changed there.
- `test_types_ts_is_global_script_with_required_interfaces` also checks `Message.quiz_choice` is `string | null` and
  `ApiError extends Error`; `test_accounts_ts_has_no_generic_query_selector` also checks the call text the existing
  tests match and the `declare function api` line; `test_build_order_does_not_include_types` also checks the six names.
  Stricter than the plan, nothing removed.

## Phase 2: Turn on strict and move the comment

Status: done. Files: `aws-assist-ui/web/tsconfig.json`, `aws-assist-ui/web/src/errors.ts`, `aws-assist-ui/web/src/tutor.ts`,
`aws-assist-ui/index.html` (rebuilt with `npm --prefix aws-assist-ui/web run build`), `tests/test_aws_assist_frontend_4.py`,
`tests/test_aws_assist_frontend_5.py`.

`strict` is on and the sources compile with no errors: phase 1's annotations left none to fix. The request-id comment
moved from above `chatVisible` to above `errorText`, so the rebuilt page differs from the approved tag's by that one line
moving.

Commands:
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "$TEST" --feature 062-aws-assist-frontend-piece-5-strict --phase 2`: **Result: PASSED** (Verify block: 19 passed; `npm --prefix aws-assist-ui/web test` exit 0 under strict).
- `git diff aws-assist-ui/index.html`: one line removed above `chatVisible`, the same line added above `errorText`.

Deviations: none. (`test_index_diff_from_approved_tag_is_only_the_moved_comment` also checks the comment sits directly
above `function errorText(` in the page and in `errors.ts`.)

## Phase 3: Add TypeScript page tests and the full npm test script

Status: done. Files: `aws-assist-ui/web/tsconfig.test.json`, `aws-assist-ui/web/test/load.ts`, `test/errors.test.ts`,
`test/layout.test.ts`, `test/tutor.test.ts`, `test/accounts.test.ts`, `aws-assist-ui/web/package.json`,
`tests/test_aws_assist_frontend_4.py`, `tests/test_aws_assist_frontend_5.py`.

`npm test` now compiles `test/` to `dist/test/` and runs 18 `node:test` cases against the compiled page scripts, each
loaded in its own `vm` context by `load.ts` (exactly the plan's), before the freshness check. The Python tests pin the
test tsconfig, the loader, the script and the cases.

Commands:
- `npm --prefix aws-assist-ui/web test`: exit 0; `# tests 18`, `# pass 18`, `# fail 0`, "aws-assist-ui/index.html matches the build".
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "$TEST" --feature 062-aws-assist-frontend-piece-5-strict --phase 3`: **Result: PASSED** (Verify block: 23 passed; npm test exit 0).

Deviations:
- `tutor.test.ts`: the plan says an admin *with* a view-as name gets `false`; `chatVisible` returns `true` there (the
  admin reads that learner's chat, read-only: the design's rule and piece 4's code). The test asserts `true`; spec
  behaviour 11 only names the case. Asserting `false` would fail against unchanged code.
- `layout.test.ts`: `ctx.COLUMN_ORDER` is undefined, because a top-level `const` in a script is not a property of the
  vm context. The test reads it with `vm.runInContext("COLUMN_ORDER", ctx)` (load.ts stays exactly as planned).
- The tests assert exact values (`"boom (request req-1)"`, `"Could not load learners: no"`, `whoLabel` `"admin"`, the
  full token message) besides the plan's weaker checks, which they keep. Stricter, nothing removed.

## Phase 4: Run the web tests in CI

Status: done. Files: `.github/workflows/deploy.yaml`, `tests/test_aws_assist_frontend_5.py`.

The deploy workflow installs and runs `aws-assist-ui/web`'s tests (`npm ci`, `npm test`) right after the s3-storage
test step, so the strict build and the 18 page tests run in CI. The Python test pins both steps and their order.

Commands:
- `python3 ../.github/actions/sdlc-stage/sdlc_stage.py verify --test-command "$TEST" --feature 062-aws-assist-frontend-piece-5-strict --phase 4 --full`: **Result: PASSED** (whole suite, Phases 1 to 4 all passed).
- `python -m pytest -q tests/`: 1433 passed, 11 skipped (1423 before, minus piece 4's removed scope test, plus 11 new).
- `npm --prefix aws-assist-ui/web ci` and `npm --prefix aws-assist-ui/web test`: exit 0, 18 page tests pass, the page matches the build.

Deviations: none. (The workflow test also checks that no other step sits between `Test s3-storage` and the new steps.)
