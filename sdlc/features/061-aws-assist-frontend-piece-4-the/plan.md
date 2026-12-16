<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-4@a93100d -->
## Approach
Add a small `aws-assist-ui/web` TypeScript workspace that splits today’s inline page script into six global `src/*.ts` files, compiles them with the pinned local TypeScript toolchain, and inlines the compiled output back into the committed `aws-assist-ui/index.html` through the template and `build.mjs`. The only test edits are the five named source-text tests, which move from the reprinted page to the joined TypeScript sources; all page-execution tests keep reading `aws-assist-ui/index.html`, and new pytest checks pin the package, template, build script, output shape, freshness, scope, and unchanged Docker files.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/web` has the pinned TypeScript 7.0.2 and `@types/node` 22.20.8 package and lockfile, the approved `tsconfig.json`, the `index.html` template containing `/*@app*/`, and the six global-script sources in the approved order. | 1, 2, 3, 4, 5 | 1, 2 |
| `npm --prefix aws-assist-ui/web run build` writes a committed `aws-assist-ui/index.html` containing one inline `<script>` and no `<script src>` or `<link`. | 7, 10 | 3, 4 |
| `npm --prefix aws-assist-ui/web test` passes and fails, telling the maintainer to run the build, when the committed page differs from a fresh build. | 8, 9 | 4 |
| The five source-text tests named in the approved piece read the joined TypeScript sources with unchanged assertions, while every test that executes the page keeps reading `aws-assist-ui/index.html`. | 11, 12 | 3, 4 |
| `aws-assist-ui/index.html` is build output only, never hand-edited, and the Dockerfile and `.dockerignore` are unchanged. | 6, 8, 18 | 1, 3, 4 |
| The existing tests still pass. | 17 | 3, 4 |

## Phase 1: Web scaffold and first sources
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/web/package.json, aws-assist-ui/web/package-lock.json, aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/.gitignore, aws-assist-ui/web/index.html, aws-assist-ui/web/build.mjs, aws-assist-ui/web/src/errors.ts, aws-assist-ui/web/src/layout.ts, tests/test_aws_assist_frontend_4.py -->
<!-- frozen: aws-assist-ui/index.html, aws-assist-ui/Dockerfile, .dockerignore, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_companion_2.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_workspace_3.py, tests/test_aws_assist_workspace_4.py -->

**Goal:** The web package, approved config, template, build script, and first two global source files exist, while `aws-assist-ui/index.html` remains the old committed page.

**Changes:**
- `aws-assist-ui/web/package.json`: create JSON with `"name": "aws-assist-ui-web"`, `"private": true`, `"type": "module"`, `"devDependencies": {"typescript": "7.0.2", "@types/node": "22.20.8"}`, and `"scripts": {"build": "tsc -p . && node build.mjs", "test": "tsc -p . && node build.mjs --check"}`. Do not add runtime dependencies.
- `aws-assist-ui/web/package-lock.json`: generate from that `package.json` with npm; commit the lockfile. Its root `packages[""].devDependencies` must be exactly `{"typescript": "7.0.2", "@types/node": "22.20.8"}`, `packages["node_modules/typescript"].version` must be `"7.0.2"`, and `packages["node_modules/@types/node"].version` must be `"22.20.8"`.
- `aws-assist-ui/web/tsconfig.json`: create JSON with `compilerOptions.target` `"ES2022"`, `lib` `["ES2022", "DOM"]`, `rootDir` `"src"`, `outDir` `"dist"`, `strict` `false`, `skipLibCheck` `true`, `types` `[]`, and `include` `["src"]`.
- `aws-assist-ui/web/.gitignore`: add `node_modules/` and `dist/`.
- `aws-assist-ui/web/index.html`: copy the approved `aws-assist-ui/index.html` from tag `sdlc/061-aws-assist-frontend-piece-4-the/approved` and replace everything between `<script>\n` and `</script>` with `/*@app*/`. The result must contain exactly one `<script>` element, one `</script>`, and no `<script src>` or `<link`.
- `aws-assist-ui/web/build.mjs`: create a Node ESM CLI with imports `{ readFileSync, writeFileSync }` from `"node:fs"`, `{ dirname, join }` from `"node:path"`, and `{ fileURLToPath }` from `"node:url"`. Define `const ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"];`. Read `index.html` beside `build.mjs`; for each name in `ORDER`, read `dist/<name>.js`, remove one leading `"use strict";\n` line (`/^"use strict";\r?\n/`), join the stripped scripts with `"\n"`, and form `"use strict";\n` + joined + `"\n"`. Replace `/*@app*/` with a replacer function, not a string, so `$` in code is literal. Write `../index.html`; with `--check`, write nothing, compare to `../index.html`, exit `0` when equal and `1` with a message telling the maintainer to run `npm --prefix aws-assist-ui/web run build` when different. Export no function.
- `aws-assist-ui/web/src/errors.ts`: create a global script containing the original `learnerListError` and `errorText` declarations, whole, with their preceding comments, in current source order. Include the existing leading `$` helper in the same relative position as the approved page if it belongs to this group, with signature `const $ = (id: string): any => ...`. No `import`, no `export`, and no leading `"use strict";`.
- `aws-assist-ui/web/src/layout.ts`: create a global script containing the original constants `COLUMN_ORDER` through `SVG_NS`, then `layout`, `neighbours`, `graphForRegion`, `subtitle`, `shorten`, `nodeAnchorText`, and `regionOfNode`, whole, with their preceding comments, in current source order. Include the existing `$` helper here instead of `errors.ts` only if that is where it falls in the approved page. No `import`, no `export`, and no leading `"use strict";`.
- `tests/test_aws_assist_frontend_4.py`: add the Phase 1 static tests below using `pathlib.Path`, `json`, `re`, and `pytest`; `ROOT = Path(__file__).resolve().parents[1]`, `WEB = ROOT / "aws-assist-ui" / "web"`, and `ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"]`.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_4.py::test_package_json_pins_and_scripts`: loads `aws-assist-ui/web/package.json`; asserts exactly `name == "aws-assist-ui-web"`, `private is True`, `type == "module"`, `devDependencies == {"typescript": "7.0.2", "@types/node": "22.20.8"}`, and `scripts == {"build": "tsc -p . && node build.mjs", "test": "tsc -p . && node build.mjs --check"}`.
- [ ] `tests/test_aws_assist_frontend_4.py::test_package_lock_pins_typescript_and_types_node`: loads `aws-assist-ui/web/package-lock.json`; asserts the root `packages[""].devDependencies`, `packages["node_modules/typescript"]["version"] == "7.0.2"`, and `packages["node_modules/@types/node"]["version"] == "22.20.8"`.
- [ ] `tests/test_aws_assist_frontend_4.py::test_tsconfig_options`: loads `aws-assist-ui/web/tsconfig.json`; asserts the exact `target`, `lib`, `rootDir`, `outDir`, `strict`, `skipLibCheck`, `types`, and `include` values from the spec.
- [ ] `tests/test_aws_assist_frontend_4.py::test_web_gitignore_lists_node_modules_and_dist`: reads stripped lines from `aws-assist-ui/web/.gitignore`; asserts `node_modules/` and `dist/` are present.
- [ ] `tests/test_aws_assist_frontend_4.py::test_template_has_app_placeholder_and_single_script`: reads `aws-assist-ui/web/index.html`; asserts `html.count("<script") == 1`, `html.count("</script>") == 1`, `<script src` not in `html`, `<link` not in `html`, and `/*@app*/` is the stripped text inside the sole script element.
- [ ] `tests/test_aws_assist_frontend_4.py::test_errors_and_layout_sources_are_global_scripts`: reads `src/errors.ts` and `src/layout.ts`; asserts neither text matches `^\s*(import|export)\b` in multiline mode and neither starts with `"use strict";`; asserts `learnerListError` and `errorText` are in `errors.ts`; asserts `COLUMN_ORDER`, `SVG_NS`, `layout`, `neighbours`, `graphForRegion`, `subtitle`, `shorten`, `nodeAnchorText`, and `regionOfNode` are in `layout.ts`.
- [ ] `tests/test_aws_assist_frontend_4.py::test_build_mjs_order_and_replacer`: reads `aws-assist-ui/web/build.mjs`; asserts the exact `ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"]` declaration and that `/*@app*/` is replaced with a replacer function, e.g. text contains `replace("/*@app*/", () =>`.
- [ ] `aws-assist-ui/index.html` is byte-for-byte unchanged from the approved tag.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_4.py -k "package_json_pins or package_lock_pins or tsconfig_options or web_gitignore or template_has_app or errors_and_layout_sources or build_mjs_order" -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Remaining global sources type-check cleanly
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/web/src/tutor.ts, aws-assist-ui/web/src/accounts.ts, aws-assist-ui/web/src/drawers.ts, aws-assist-ui/web/src/main.ts, tests/test_aws_assist_frontend_4.py -->
<!-- frozen: aws-assist-ui/index.html, aws-assist-ui/web/package.json, aws-assist-ui/web/package-lock.json, aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/build.mjs, aws-assist-ui/web/index.html, aws-assist-ui/web/src/errors.ts, aws-assist-ui/web/src/layout.ts, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_companion_2.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_workspace_3.py, tests/test_aws_assist_workspace_4.py -->

**Goal:** All six approved global TypeScript sources exist in the approved order and compile with `tsc --noEmit`, while the served page is still unchanged.

**Changes:**
- `aws-assist-ui/web/src/tutor.ts`: create a global script containing `chatVisible`, `showChat`, `ANSWER_SECTIONS`, `progressRows`, `ANSWER_SECTION_KEYS`, `toolCitations`, `hasContent`, `answerSections`, `practiceVisibility`, `conversationMode`, `canExplain`, `checkResultText`, and `explainQuestion`, whole, with their preceding comments, in current source order. No imports or exports; no leading `"use strict";`.
- `aws-assist-ui/web/src/accounts.ts`: create a global script containing `loginView`, `whoLabel`, the declarations from `viewAsQuery` through `applyTokenReset` inclusive, and `requestNewToken`, whole, with their preceding comments, in current source order. Add `declare function api(path: string, options?: any): Promise<any>;` immediately above `requestNewToken`. No imports or exports; no leading `"use strict";`.
- `aws-assist-ui/web/src/drawers.ts`: create a global script containing `setDrawerOpen`, `closeAdminDrawer`, `closeHistoryDrawer`, `openAdminDrawer`, and `openHistoryDrawer`, whole, with their preceding comments, in current source order. No imports or exports; no leading `"use strict";`.
- `aws-assist-ui/web/src/main.ts`: create a global script containing only the approved top-level `if (typeof document !== "undefined") { ... }` block, whole, with its preceding comments. No imports or exports; no leading `"use strict";`.
- Apply the approved type-only edits exactly where each declaration moved: `const $ = (id: string): any => ...`; the existing `api` declaration gets `path: string, options: any = {}`; `const error: any = new Error(...)` in both existing places; `const body: any = { mode: ... }` in `newConversation`; optional `text?` and `className?` on `element`; optional `attributes?` on `svgElement`; optional `className?` on `selectNode`’s `add`; optional `message?` on `renderErrors`; optional `nodeId?` on `newConversation`; `(event.target as HTMLSelectElement).value` in the four places; `(document.getElementById("login-name") as HTMLInputElement).value` and `(document.getElementById("login-password") as HTMLInputElement).value` in the three places.
- `tests/test_aws_assist_frontend_4.py`: add `test_all_sources_are_global_scripts_in_approved_order`, reading `ORDER` in order. For each source, assert the file exists, does not match `^\s*(import|export)\b` in multiline mode, does not start with `"use strict";`, and contains its approved declaration names. Assert `accounts.ts` has `declare function api(path: string, options?: any): Promise<any>;` before `requestNewToken`, and `main.ts` contains `if (typeof document !== "undefined")`.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_4.py::test_all_sources_are_global_scripts_in_approved_order`: reads all six `src/*.ts` files in `ORDER`; asserts global-script shape, absence of imports/exports, no leading `"use strict";`, approved declaration names, `api` declaration placement, and `main.ts` guard.
- [ ] `./aws-assist-ui/web/node_modules/.bin/tsc -p aws-assist-ui/web --noEmit` exits `0`, proving the moved code has no TypeScript errors.
- [ ] `aws-assist-ui/index.html` is still byte-for-byte unchanged from the approved tag.

**Verify:**
```bash
npm --prefix aws-assist-ui/web ci
./aws-assist-ui/web/node_modules/.bin/tsc -p aws-assist-ui/web --noEmit
python -m pytest tests/test_aws_assist_frontend_4.py::test_all_sources_are_global_scripts_in_approved_order -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Build the committed page and move the five source-text tests
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/index.html, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_companion_2.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_workspace_3.py, tests/test_aws_assist_workspace_4.py, tests/test_aws_assist_frontend_4.py -->
<!-- frozen: aws-assist-ui/Dockerfile, .dockerignore, aws-assist-ui/web/package.json, aws-assist-ui/web/package-lock.json, aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/build.mjs, aws-assist-ui/web/index.html, aws-assist-ui/web/src/** -->

**Goal:** `aws-assist-ui/index.html` is produced by `npm --prefix aws-assist-ui/web run build`, and the five named source-text tests read the joined TypeScript sources with their assertions unchanged.

**Changes:**
- `aws-assist-ui/index.html`: replace the whole file with the output of `npm --prefix aws-assist-ui/web run build`. Do not hand-edit it. The built page must contain exactly one inline `<script>`, no `<script src`, and no `<link`.
- `tests/test_aws_assist_accounts_2.py`: add one module-level helper `_web_source() -> str` that reads `errors.ts`, `layout.ts`, `tutor.ts`, `accounts.ts`, `drawers.ts`, `main.ts` under `Path(__file__).resolve().parents[1] / "aws-assist-ui" / "web" / "src"` in that exact order and returns them joined with `"\n"`. Change only `test_view_as_page_wires_api_paths_and_change_listener` to call `_web_source()`; leave its assertions unchanged. Do not change `_js` or any page-execution helper.
- `tests/test_aws_assist_companion_2.py`: add the same `_web_source() -> str` helper. Change only `test_anchor_node_focuses_question_and_sets_status` to call it; leave assertions unchanged.
- `tests/test_aws_assist_workspace_1.py`: add the same `_web_source() -> str` helper. Change only `test_api_copies_x_request_id_header_on_error` to call it; leave assertions unchanged.
- `tests/test_aws_assist_workspace_3.py`: add the same `_web_source() -> str` helper. Change only `test_anchor_node_shows_the_docked_chat_without_switching_views` to call it; leave assertions unchanged.
- `tests/test_aws_assist_workspace_4.py`: add the same `_web_source() -> str` helper. Change only `test_drawer_wiring_in_source` to call it; leave assertions unchanged.
- `tests/test_aws_assist_frontend_4.py`: add `test_built_page_has_single_inline_script_without_src_or_link`. Read `aws-assist-ui/index.html`; assert exactly one `<script`, exactly one `</script>`, no `<script src`, and no `<link`. Extract the sole script body with `re.search(r"<script>(.*?)</script>", page, re.S).group(1)`; assert it starts with `"\n\"use strict\";\n"` and ends with `"\n"`. Build the expected body by reading each `aws-assist-ui/web/dist/<name>.js` in `ORDER`, stripping one leading `"use strict";\n` line with `re.sub(r'^"use strict";\r?\n', "", compiled, count=1)`, and comparing to `'"use strict";\n' + "\n".join(stripped_scripts)`.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_4.py::test_built_page_has_single_inline_script_without_src_or_link`: proves the built page shape, single inline script, no external script or link, leading `"use strict";`, and exact six stripped `dist` scripts joined in `ORDER`.
- [ ] The five named tests pass after using `_web_source()`: `test_aws_assist_accounts_2.py::test_view_as_page_wires_api_paths_and_change_listener`, `test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status`, `test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error`, `test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views`, and `test_aws_assist_workspace_4.py::test_drawer_wiring_in_source`.
- [ ] Every other test in those five files still passes, proving page-execution tests still read and run `aws-assist-ui/index.html`.
- [ ] No existing test file other than the five named files and the new `tests/test_aws_assist_frontend_4.py` is changed.

**Verify:**
```bash
npm --prefix aws-assist-ui/web ci
npm --prefix aws-assist-ui/web run build
python -m pytest tests/test_aws_assist_frontend_4.py::test_built_page_has_single_inline_script_without_src_or_link tests/test_aws_assist_accounts_2.py tests/test_aws_assist_companion_2.py tests/test_aws_assist_workspace_1.py tests/test_aws_assist_workspace_3.py tests/test_aws_assist_workspace_4.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Freshness, stale-page failure, and scope checks
<!-- phase: 4 -->
<!-- targets: tests/test_aws_assist_frontend_4.py -->
<!-- frozen: aws-assist-ui/index.html, aws-assist-ui/web/package.json, aws-assist-ui/web/package-lock.json, aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/build.mjs, aws-assist-ui/web/index.html, aws-assist-ui/web/src/**, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_companion_2.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_workspace_3.py, tests/test_aws_assist_workspace_4.py, aws-assist-ui/Dockerfile, .dockerignore -->

**Goal:** The test suite proves the committed page is fresh, a stale page fails with the build instruction, `$` is literal, only the named existing tests changed, and Docker files are untouched.

**Changes:**
- `tests/test_aws_assist_frontend_4.py`: add `test_committed_page_is_fresh`. Use `shutil.which("npm")`. If `npm` is `None` and `os.environ.get("CI")` is unset, call `pytest.skip("npm not on PATH")`. If `npm` is `None` and `CI` is set, call `pytest.fail("npm must be on PATH when CI is set")`. If `aws-assist-ui/web/node_modules` does not exist, run `["npm", "--prefix", "aws-assist-ui/web", "ci"]` with `cwd=ROOT` and `check=True`. Read `PAGE.read_bytes()` before, run `["npm", "--prefix", "aws-assist-ui/web", "test"]` with `cwd=ROOT`, `capture_output=True`, and `text=True`; assert `returncode == 0` with stdout/stderr in the message; read `PAGE.read_bytes()` after and assert unchanged.
- `tests/test_aws_assist_frontend_4.py`: add `test_build_check_reports_stale_page`. Copy `aws-assist-ui/web/build.mjs` to `tmp_path / "web" / "build.mjs"`. Create `tmp_path / "web" / "index.html"` with exactly `<script>\n/*@app*/</script>`, create `tmp_path / "web" / "dist" / f"{name}.js"` for each name in `ORDER` with content `"use strict";\nconst {name}Value = 1;\n`, and create `tmp_path / "index.html"` with `stale`. Run `[shutil.which("node"), "build.mjs", "--check"]` in `tmp_path / "web"` with `capture_output=True` and `text=True`; assert `returncode != 0`, the stderr contains `npm --prefix aws-assist-ui/web run build`, and `tmp_path / "index.html"` still equals `stale` (no write).
- `tests/test_aws_assist_frontend_4.py`: add `test_build_replaces_placeholder_with_dollar_literal`. Set up the same temporary `web` directory and `dist` files, but write `tmp_path / "web" / "dist" / "main.js"` containing `"use strict";\nconst amount = "$1$&$'";\n`. Run `[shutil.which("node"), "build.mjs"]` in `tmp_path / "web"`; assert exit `0`, read `tmp_path / "index.html"`, and assert the literal `const amount = "$1$&$'";` appears and `/*@app*/` does not.
- `tests/test_aws_assist_frontend_4.py`: add `test_only_named_existing_tests_changed`. Run `["git", "diff", "--name-only", "sdlc/061-aws-assist-frontend-piece-4-the/approved", "--", "tests"]` from `ROOT`; parse non-empty lines into a set. Define `named = {the five test paths}` and `allowed = named | {"tests/test_aws_assist_frontend_4.py"}`. Assert `changed <= allowed` and `named <= changed`.
- `tests/test_aws_assist_frontend_4.py`: add `test_dockerfile_and_dockerignore_unchanged_from_approved_tag`. Run `["git", "diff", "--exit-code", "sdlc/061-aws-assist-frontend-piece-4-the/approved", "--", "aws-assist-ui/Dockerfile", ".dockerignore"]` from `ROOT`; assert returncode `0` with stdout/stderr in the message.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_4.py::test_committed_page_is_fresh`: when `node_modules` is missing and `npm` is on `PATH`, runs `npm --prefix aws-assist-ui/web ci` before `npm --prefix aws-assist-ui/web test`; skips only when `npm` is absent and `CI` unset; asserts exit `0` and `aws-assist-ui/index.html` unchanged.
- [ ] `tests/test_aws_assist_frontend_4.py::test_build_check_reports_stale_page`: proves `--check` exits nonzero, prints the run-the-build instruction, and writes nothing when the page differs.
- [ ] `tests/test_aws_assist_frontend_4.py::test_build_replaces_placeholder_with_dollar_literal`: proves `$` characters in compiled JS are emitted literally.
- [ ] `tests/test_aws_assist_frontend_4.py::test_only_named_existing_tests_changed`: proves only the five named existing tests and the new frontend test module changed.
- [ ] `tests/test_aws_assist_frontend_4.py::test_dockerfile_and_dockerignore_unchanged_from_approved_tag`: proves `aws-assist-ui/Dockerfile` and `.dockerignore` are unchanged.
- [ ] The final pipeline whole-suite command still passes after this phase.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_4.py::test_committed_page_is_fresh tests/test_aws_assist_frontend_4.py::test_build_check_reports_stale_page tests/test_aws_assist_frontend_4.py::test_build_replaces_placeholder_with_dollar_literal tests/test_aws_assist_frontend_4.py::test_only_named_existing_tests_changed tests/test_aws_assist_frontend_4.py::test_dockerfile_and_dockerignore_unchanged_from_approved_tag -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `tsc` reprints source text, so source-text assertions can fail if any test other than the five named still reads the page for source text. Phase 3 runs the five impacted files and Phase 4’s `test_only_named_existing_tests_changed` catches accidental extra test edits.
- A wrong source grouping or missed type-only edit leaves TypeScript errors. Phase 2’s `tsc --noEmit` and Phase 3’s built-page test catch this.
- A `$`-in-replacement bug corrupts compiled JavaScript. Phase 4’s dollar-literal test catches it.
- A stale committed page passes locally but fails CI. Phase 4’s freshness test runs `npm test`, and the stale-page test proves the failure message and no-write behaviour.
- Docker or unrelated test drift silently changes scope. Phase 4’s git-diff checks against the approved tag catch it.
- A package-lock mismatch breaks `npm ci`. Phase 1’s lockfile pins and Phase 2/3/4 `npm ci` runs catch it.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/061-aws-assist-frontend-piece-4-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/061-aws-assist-frontend-piece-4-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

