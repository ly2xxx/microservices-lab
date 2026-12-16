<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-4@afeca2b -->
## Summary
The AWS assist UI page will be built from six global TypeScript sources under `aws-assist-ui/web/src` into the committed and served `aws-assist-ui/index.html` using the pinned local TypeScript 7.0.2 toolchain. Contributors get `build` and `test` commands under `aws-assist-ui/web`; the test suite fails when the committed page differs from a fresh build. Page behaviour, element ids, layout and styles remain unchanged.

## Behaviour
1. Given `aws-assist-ui/web/package.json` and `aws-assist-ui/web/package-lock.json`, when read, then the package is named `aws-assist-ui-web`, is `private`, has `"type": "module"`, its devDependencies are exactly `"typescript": "7.0.2"` and `"@types/node": "22.20.8"`, its scripts are exactly `"build": "tsc -p . && node build.mjs"` and `"test": "tsc -p . && node build.mjs --check"`, and the lockfile pins those same two versions.
2. Given `aws-assist-ui/web/tsconfig.json`, when read, then it sets `target` `ES2022`, `lib` `["ES2022", "DOM"]`, `rootDir` `src`, `outDir` `dist`, `strict` `false`, `skipLibCheck` `true`, `types` `[]`, and `include` `["src"]`.
3. Given `aws-assist-ui/web/.gitignore`, when read, then it lists `node_modules/` and `dist/`.
4. Given `aws-assist-ui/web/index.html`, when read, then it contains `/*@app*/` inside its sole inline `<script>` and has no other `<script>` element.
5. Given the six `aws-assist-ui/web/src/*.ts` files, when read, then they are global scripts with no `import` or `export`, do not begin with `"use strict";`, and contain the approved top-level declarations and their preceding comments in the approved file grouping and current source order.
6. Given `aws-assist-ui/web/build.mjs`, when read, then `ORDER` is exactly `["errors", "layout", "tutor", "accounts", "drawers", "main"]`, the script reads `dist/<name>.js` in `ORDER`, drops each leading `"use strict";` line, joins the results with newlines, and replaces `/*@app*/` with `"use strict";\n` plus that joined text plus `\n` using a replacer function.
7. Given installed dependencies under `aws-assist-ui/web`, when `npm --prefix aws-assist-ui/web run build` completes, then it writes `aws-assist-ui/index.html` containing exactly one inline `<script>`, no `<script src` and no `<link`, and that script body starts with `"use strict";` and contains the six stripped `dist` scripts in `ORDER` separated by newlines.
8. Given the committed `aws-assist-ui/index.html` equals a fresh build, when `npm --prefix aws-assist-ui/web test` runs, then it exits 0 and leaves `aws-assist-ui/index.html` unchanged.
9. Given the committed `aws-assist-ui/index.html` differs from a fresh build, when `npm --prefix aws-assist-ui/web test` runs, then it exits nonzero, leaves `aws-assist-ui/index.html` unchanged, and prints an instruction to run the build.
10. Given compiled JavaScript containing `$` characters, when `build.mjs` replaces `/*@app*/`, then those `$` characters are emitted literally.
11. Given the five source-text tests `tests/test_aws_assist_accounts_2.py::test_view_as_page_wires_api_paths_and_change_listener`, `tests/test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status`, `tests/test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error`, `tests/test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views`, and `tests/test_aws_assist_workspace_4.py::test_drawer_wiring_in_source`, when they run, then each reads the six `aws-assist-ui/web/src/*.ts` files joined in `ORDER` through one helper in its test file and its assertions are unchanged.
12. Given every test that executes the page’s script with `node`, when it reads the page, then it still reads `aws-assist-ui/index.html` and not the TypeScript sources or the template.
13. Given `tests/test_aws_assist_frontend_4.py`, when its static checks run, then they assert the package pins and scripts, the tsconfig options, the template `/*@app*/` and no other script, the built page’s one inline `<script>` and no `<script src` or `<link`, and `build.mjs` `ORDER`.
14. Given the freshness test in `tests/test_aws_assist_frontend_4.py`, when `node_modules` is missing and `npm` is on `PATH`, then it runs `npm --prefix aws-assist-ui/web ci` before `npm --prefix aws-assist-ui/web test` and asserts exit 0.
15. Given the freshness test in `tests/test_aws_assist_frontend_4.py`, when `npm` is not on `PATH` and `CI` is unset, then that test skips; otherwise it does not skip.
16. Given the existing test files, when reviewed, then the only existing tests changed are the five named source-text tests, and each changes only its page-reading helper to read the joined sources.
17. Given the full pytest suite, when `python -m pytest -q` runs in the approved offline harness, then all existing and new tests pass, with only the specified freshness skip when `npm` is absent and `CI` is unset.
18. Given `aws-assist-ui/Dockerfile` and `.dockerignore`, when the change is reviewed, then neither file is modified.

## Interfaces
- `aws-assist-ui/web/package.json`: `"name": "aws-assist-ui-web"`, `"private": true`, `"type": "module"`, devDependencies exactly `"typescript": "7.0.2"` and `"@types/node": "22.20.8"`, scripts `build` = `tsc -p . && node build.mjs`, `test` = `tsc -p . && node build.mjs --check`.
- `aws-assist-ui/web/package-lock.json`: generated by `npm install`, pinning `typescript` 7.0.2 and `@types/node` 22.20.8.
- `aws-assist-ui/web/tsconfig.json`: `target` `ES2022`, `lib` `["ES2022", "DOM"]`, `rootDir` `src`, `outDir` `dist`, `strict` `false`, `skipLibCheck` `true`, `types` `[]`, `include` `["src"]`.
- `aws-assist-ui/web/.gitignore`: `node_modules/` and `dist/`.
- `aws-assist-ui/web/index.html`: today’s `aws-assist-ui/index.html` with everything between `<script>\n` and `</script>` replaced by `/*@app*/`.
- `aws-assist-ui/web/build.mjs`: Node CLI `node build.mjs` and `node build.mjs --check`; `ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"]`; writes `../index.html`; `--check` writes nothing and exits 0 when equal, 1 with a run-the-build message when different. No exported function.
- `aws-assist-ui/web/src/errors.ts`: `learnerListError`, `errorText`.
- `aws-assist-ui/web/src/layout.ts`: constants `COLUMN_ORDER` through `SVG_NS`, `layout`, `neighbours`, `graphForRegion`, `subtitle`, `shorten`, `nodeAnchorText`, `regionOfNode`.
- `aws-assist-ui/web/src/tutor.ts`: `chatVisible`, `showChat`, `ANSWER_SECTIONS`, `progressRows`, `ANSWER_SECTION_KEYS`, `toolCitations`, `hasContent`, `answerSections`, `practiceVisibility`, `conversationMode`, `canExplain`, `checkResultText`, `explainQuestion`.
- `aws-assist-ui/web/src/accounts.ts`: `loginView`, `whoLabel`, declarations from `viewAsQuery` through `applyTokenReset` inclusive, `requestNewToken`, and above `requestNewToken`: `declare function api(path: string, options?: any): Promise<any>;`.
- `aws-assist-ui/web/src/drawers.ts`: `setDrawerOpen`, `closeAdminDrawer`, `closeHistoryDrawer`, `openAdminDrawer`, `openHistoryDrawer`.
- `aws-assist-ui/web/src/main.ts`: the `if (typeof document !== "undefined") { ... }` block.
- Type-only changes in the moved declarations, in the file that owns each declaration after the approved move; `src/accounts.ts` is explicitly named for the `api` declaration:
  - `const $ = (id: string): any => ...`
  - `api(path, options: any = {})`
  - `const error: any = new Error(...)` in both existing places
  - `const body: any = { mode: ... }` in `newConversation`
  - optional `text?` and `className?` on `element`; optional `attributes?` on `svgElement`; optional `className?` on `selectNode`’s `add`; optional `message?` on `renderErrors`; optional `nodeId?` on `newConversation`
  - `(event.target as HTMLSelectElement).value` in four places
  - `(document.getElementById("login-name" / "login-password") as HTMLInputElement).value` in three places
  - in `aws-assist-ui/web/src/accounts.ts` above `requestNewToken`: `declare function api(path: string, options?: any): Promise<any>;`
- `tests/test_aws_assist_frontend_4.py`: new pytest module covering package pins and scripts, tsconfig, template, built page shape, `build.mjs` `ORDER`, and committed-page freshness.
- Existing tests that change: `tests/test_aws_assist_accounts_2.py::test_view_as_page_wires_api_paths_and_change_listener`, `tests/test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status`, `tests/test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error`, `tests/test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views`, `tests/test_aws_assist_workspace_4.py::test_drawer_wiring_in_source`; each test file gets one helper that returns the six `src/*.ts` files joined in `ORDER`, and the assertions stay unchanged.

## Out of scope
- Changing the page’s behaviour, element ids, layout, styles, CSS tokens, or diagram colours/geometry.
- Adding a bundler, framework, CDN, web font, or new Python dependency.
- Changing Docker image contents, deployment manifests, deployment scripts, `aws-assist-ui/Dockerfile`, or `.dockerignore`.
- Editing `aws-assist-ui/index.html` by hand.
- Moving page tests to TypeScript under `aws-assist-ui/web/test/`; that begins in piece 5.
- Changing backend/API/auth/session/database behaviour or response shapes.
- Changing existing tests other than the five named source-text tests.

## Open questions
None.
