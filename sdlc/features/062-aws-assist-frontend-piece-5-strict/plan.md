<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-5@6f0dbe8 -->
## Approach
Do the type-only migration in two safe steps: first add the global API types and strict-ready annotations while `strict` is still false, then flip `strict` on, move the one misplaced comment, and regenerate the committed page. After the page is stable, add the TypeScript page tests and the full `npm test` pipeline, then wire the same command into CI. Each phase keeps the repository buildable and is reviewed against its own pytest and npm checks.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `aws-assist-ui/web/tsconfig.json` has `strict: true` with no other compiler-option change, and `src/types.ts` declares the approved API/interface types without `import`/`export` and without joining `build.mjs`’s `ORDER`. | 1, 2, 3, 14, 15 | 1, 2 |
| The compiled sources still build to the committed page: `aws-assist-ui/index.html` is the build output and differs from piece 4’s by only the moved `errorText` comment. | 13 | 2 |
| `npm --prefix aws-assist-ui/web test` passes, running the strict build, the page-test compile, `node --test` for the errors/layout/tutor/accounts tests, and the committed-page freshness check. | 4, 5, 6, 7, 8, 9, 10, 11, 12 | 3 |
| `.github/workflows/deploy.yaml` runs `npm ci` and `npm test` for `aws-assist-ui/web` after the s3-storage test. | 16 | 4 |
| `tests/test_aws_assist_frontend_5.py` covers the strict config, the page-test tsconfig, `types.ts`, the test files and vm loader, the test script, the moved comment, `accounts.ts`’s no-generic-`querySelector` rule, and the workflow steps. | 1, 2, 3, 4, 5, 7, 14, 15, 16, 18 | 1, 2, 3, 4 |
| The existing tests still pass. | 17, 19 | 1, 2, 3, 4 (final whole suite) |

## Phase 1: Add global types and strict-ready annotations
<!-- phase: 1 -->
<!-- targets: aws-assist-ui/web/src/types.ts, aws-assist-ui/web/src/errors.ts, aws-assist-ui/web/src/layout.ts, aws-assist-ui/web/src/tutor.ts, aws-assist-ui/web/src/accounts.ts, aws-assist-ui/web/src/drawers.ts, aws-assist-ui/web/src/main.ts, tests/test_aws_assist_frontend_5.py, tests/test_aws_assist_frontend_4.py, tests/test_aws_assist_companion_2.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_workspace_3.py -->
<!-- frozen: aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/build.mjs, aws-assist-ui/web/package.json, aws-assist-ui/web/index.html, aws-assist-ui/index.html, tests/test_aws_assist_accounts_2.py, tests/test_aws_assist_workspace_4.py -->

**Goal:** The web sources carry the approved global API types and strict-ready annotations while `strict` is still false, and the committed page is unchanged.

**Changes:**
- `aws-assist-ui/web/src/types.ts`: create the global script exactly as approved, with no `import`/`export`: `Me { name: string | null; admin: boolean; }`, `GraphNode { id: string; kind: string; label: string; flags?: string[]; detail?: Record<string, any>; }`, `Edge { from: string; to: string; label?: string; }`, `GraphError { step: string; error: string; }`, `Graph { region?: string; nodes?: GraphNode[]; edges?: Edge[]; errors?: GraphError[]; }`, `GraphData { generated?: string; regions?: string[]; graphs: Graph[] | Record<string, Graph>; }`, `Citation { chunk_id: string; source: string; tool?: string | null; }`, `ClusterEvidence { node_id: string; why: string; }`, `CheckQuestion { question: string; options: string[]; answer_index: number; explanation: string; }`, `Conversation { id: string; mode: string; title: string; node_id: string | null; created_at: string; }`, `Message { id: number; conversation_id: string; question: string; answer: Answer; quiz_choice: string | null; created_at: string; }`, `QuizOutcome { correct: boolean; answer_index: number; explanation?: string; }`, `DomainProgress { domain: string; weight: number; quiz_correct: number; quiz_total: number; topics_seen: number; }`, `Progress { domains?: DomainProgress[]; }`, `LearnerRow { name: string; disabled: boolean; role?: string; }`, `ApiError extends Error { status?: number; request_id?: string; }`, and the merged `Document { getElementById(elementId: string): HTMLElement; }`. For `Answer`, read `aws-assist-ui/models.py`’s `TutorAnswer`, add every field as optional, and keep `[key: string]: unknown;`. Do not add `types` to `build.mjs`’s `ORDER`.
- `aws-assist-ui/web/src/errors.ts`, `layout.ts`, `tutor.ts`, `accounts.ts`, `drawers.ts`, `main.ts`: add parameter and return types to every function using the interfaces above. Do not rename functions or change runtime expressions. In `layout.ts` add `interface PlacedNode`, `interface PlacedEdge`, `interface ColumnTitle`, `interface Layout`, and `const COLUMN_TITLES: Record<string, string>;` using the exact keys the existing object literals already return. In `main.ts` use `async function api<T = any>(path: string, options: any = {}): Promise<T>`, type the `let` state as `current: Graph | null`, `data: GraphData | null`, `selectedRegion: string | null`, `currentMe: Me | null`, use `catch (error: any)`, `data = await response.json() as GraphData;`, `!` where the code has already set the value (`current!`, `data!`, `currentMe!`, `citation.tool!`, `document.querySelector("#learner-token")!`), and casts written as `as HTMLInputElement`, `as HTMLSelectElement`, `as HTMLElement | null`, `as NodeListOf<HTMLElement>`, never generic `querySelector<...>()`. In `accounts.ts` keep `declare function api(path: string, options?: any): Promise<any>;` exactly, change `regionOfNode`’s iteration to `(data && data.graphs as Graph[]) || []`, and remove any `querySelector<`.
- `tests/test_aws_assist_frontend_4.py`: remove `test_only_named_existing_tests_changed` and its `NAMED` set. Leave `test_tsconfig_options` and `test_package_json_pins_and_scripts` unchanged in this phase.
- `tests/test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status` and `tests/test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views`: expect the source string `async function anchorNode(node: GraphNode)`.
- `tests/test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error`: read `api` from `INDEX` between `"    async function api(path, options = {}) {"` and the next `"\n    }\n"`, and remove the old annotation-stripping step.
- `tests/test_aws_assist_frontend_5.py`: create with the Phase 1 tests below.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_types_ts_is_global_script_with_required_interfaces`: read `types.ts`; assert `re.search(r"(?m)^\s*(import|export)\b", source) is None`; assert each required `interface <Name>` appears; assert `interface Document` contains `getElementById(elementId: string): HTMLElement;`; assert `interface Answer` contains `[key: string]: unknown;`. Proves spec behaviour 2.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_build_order_does_not_include_types`: read `build.mjs`; extract the `ORDER = [...]` list; assert neither `"types"` nor `'types'` appears in that list. Proves spec behaviour 3.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_accounts_ts_has_no_generic_query_selector`: assert `"querySelector<" not in accounts.ts`. Proves spec behaviour 15.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_main_has_typed_api_and_anchor`: read `main.ts`; assert `async function api<T = any>(path: string, options: any = {}): Promise<T>` is present; assert `async function anchorNode(node: GraphNode)` is present; assert `querySelector<` is absent from every `src/*.ts`.
- [ ] `tests/test_aws_assist_frontend_4.py` and the three named existing-test call sites above pass with the updated expectations. Proves spec behaviours 17 (the parts moved in this phase) and keeps existing behaviour.
- [ ] Observable: `npm --prefix aws-assist-ui/web test` exits 0, proving `tsc -p .` and `node build.mjs --check` still pass with `strict` false and the committed page still matches the sources.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_5.py tests/test_aws_assist_frontend_4.py tests/test_aws_assist_companion_2.py::test_anchor_node_focuses_question_and_sets_status tests/test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error tests/test_aws_assist_workspace_3.py::test_anchor_node_shows_the_docked_chat_without_switching_views -v
npm --prefix aws-assist-ui/web test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Turn on strict and move the comment
<!-- phase: 2 -->
<!-- targets: aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/src/*.ts, aws-assist-ui/index.html, tests/test_aws_assist_frontend_5.py, tests/test_aws_assist_frontend_4.py -->
<!-- frozen: aws-assist-ui/web/build.mjs, aws-assist-ui/web/package.json, aws-assist-ui/web/index.html, tests/test_aws_assist_companion_2.py, tests/test_aws_assist_workspace_1.py, tests/test_aws_assist_workspace_3.py -->

**Goal:** Strict TypeScript passes, the `errorText` comment sits above `errorText`, and the rebuilt committed page differs from the approved tag only by that moved comment.

**Changes:**
- `aws-assist-ui/web/tsconfig.json`: change only `"strict": false` to `"strict": true`; leave `target`, `lib`, `rootDir`, `outDir`, `skipLibCheck`, `types`, `include` byte-for-byte unchanged.
- `aws-assist-ui/web/src/tutor.ts` and `aws-assist-ui/web/src/errors.ts`: move the single comment line whose stripped text starts `// An error as the page shows it: the message, then the request id` from above `chatVisible` in `tutor.ts` to immediately above `function errorText` in `errors.ts`; keep the exact line text and indentation.
- `aws-assist-ui/web/src/*.ts`: fix only residual strict errors with the approved patterns (`!`, `as`, explicit generic defaults, `catch (error: any)`); do not change runtime behaviour or rename functions.
- `aws-assist-ui/index.html`: regenerate with `npm --prefix aws-assist-ui/web run build`; never hand-edit it.
- `tests/test_aws_assist_frontend_4.py::test_tsconfig_options`: expect `strict` to be `True`.
- `tests/test_aws_assist_frontend_5.py`: add the Phase 2 tests below.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_tsconfig_strict_true_and_no_other_option_changed`: run `json.loads` on the current file and on `git show sdlc/062-aws-assist-frontend-piece-5-strict/approved:aws-assist-ui/web/tsconfig.json`; set `approved["compilerOptions"]["strict"] = True`; assert the parsed current object equals the approved object. Proves spec behaviour 1.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_index_diff_from_approved_tag_is_only_the_moved_comment`: read the approved tag’s `src/tutor.ts`; take the exact line containing `// An error as the page shows it:`; read approved and current `aws-assist-ui/index.html`; assert `current.replace(comment + "\n", "", 1) == approved.replace(comment + "\n", "", 1)`; assert the comment appears before `function errorText` in the current page and before `function chatVisible` in the approved page; assert `comment not in current tutor.ts`. Proves spec behaviours 13 and 14.
- [ ] `tests/test_aws_assist_frontend_4.py::test_tsconfig_options` passes with `strict` true.
- [ ] Observable: `npm --prefix aws-assist-ui/web test` exits 0; it runs `tsc -p .` under strict and `node build.mjs --check` against the regenerated committed page.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_5.py tests/test_aws_assist_frontend_4.py -v
npm --prefix aws-assist-ui/web test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Add TypeScript page tests and the full npm test script
<!-- phase: 3 -->
<!-- targets: aws-assist-ui/web/tsconfig.test.json, aws-assist-ui/web/test/load.ts, aws-assist-ui/web/test/errors.test.ts, aws-assist-ui/web/test/layout.test.ts, aws-assist-ui/web/test/tutor.test.ts, aws-assist-ui/web/test/accounts.test.ts, aws-assist-ui/web/package.json, tests/test_aws_assist_frontend_5.py, tests/test_aws_assist_frontend_4.py -->
<!-- frozen: aws-assist-ui/web/tsconfig.json, aws-assist-ui/web/build.mjs, aws-assist-ui/web/src/*.ts, aws-assist-ui/web/package-lock.json, aws-assist-ui/index.html, .github/workflows/deploy.yaml -->

**Goal:** `npm --prefix aws-assist-ui/web test` runs the strict build, compiles and runs the four TypeScript page-test files, and still checks the committed page is fresh.

**Changes:**
- `aws-assist-ui/web/tsconfig.test.json`: create exactly:
  ```json
  {
    "compilerOptions": {
      "target": "ES2022",
      "module": "nodenext",
      "moduleResolution": "nodenext",
      "lib": ["ES2022"],
      "rootDir": "test",
      "outDir": "dist/test",
      "strict": true,
      "skipLibCheck": true,
      "types": ["node"]
    },
    "include": ["test"]
  }
  ```
- `aws-assist-ui/web/test/load.ts`: create exactly:
  ```ts
  import * as vm from "node:vm";
  import { readFileSync } from "node:fs";

  export function load(...names: string[]): any {
    const context = vm.createContext({});
    for (const name of names) {
      const file = new URL(`../${name}.js`, import.meta.url);
      vm.runInContext(readFileSync(file, "utf8"), context);
    }
    return context;
  }

  export function plain<T>(value: T): T {
    return JSON.parse(JSON.stringify(value)) as T;
  }
  ```
- `aws-assist-ui/web/test/errors.test.ts`: `import test from "node:test"; import assert from "node:assert/strict"; import { load } from "./load.js";`; `const ctx = load("errors");`. Add tests: `errorText includes a request id` (assert returned string matches `/boom/` and `/req-1/` for `{ message: "boom", request_id: "req-1" }`), `errorText without a request id is the message` (`assert.equal(ctx.errorText({ message: "boom" }), "boom")`), `errorText accepts a thrown string` (`assert.equal(ctx.errorText("boom"), "boom")`), `errorText accepts null` (`assert.equal(typeof ctx.errorText(null), "string")`), `learnerListError returns a message` (`assert.equal(typeof ctx.learnerListError({ message: "no", status: 401 }), "string")`).
- `aws-assist-ui/web/test/layout.test.ts`: load only `layout`; use `plain(ctx.layout(...))` and the exact `Layout`/`PlacedNode`/`PlacedEdge`/`ColumnTitle` fields declared in Phase 1. Add tests: columns follow `ctx.COLUMN_ORDER` and are sorted by label; every returned edge has both endpoints in the returned placed-node ids; `{ graphs: [] }`-style empty input lays out with width and height both `0`; `neighbours` returns each neighbour once in both directions (`a -> b` gives `b` from `a` and `a` from `b`).
- `aws-assist-ui/web/test/tutor.test.ts`: load only `tutor`; call the existing `chatVisible` signature declared in Phase 1. Add tests: learner `{ name: "learner", admin: false }` is true; admin `{ name: "admin", admin: true }` with a view-as name is false; admin without a view-as name is false; `null` is false.
- `aws-assist-ui/web/test/accounts.test.ts`: load only `accounts`; call the existing `whoLabel` and `tokenMessage` signatures declared in Phase 1. Add tests: learner name appears in `whoLabel`; admin name appears in `whoLabel`; logged out returns a string; empty name returns a string; `tokenMessage` returns a non-empty string containing the token.
- `aws-assist-ui/web/package.json`: set `scripts.test` exactly to `tsc -p . && tsc -p tsconfig.test.json && node --test dist/test/*.test.js && node build.mjs --check`; leave `scripts.build` exactly `tsc -p . && node build.mjs`.
- `tests/test_aws_assist_frontend_5.py`: add the Phase 3 Python tests below.
- `tests/test_aws_assist_frontend_4.py::test_package_json_pins_and_scripts`: expect the new `test` script above and keep the `build` expectation unchanged.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_page_test_tsconfig_options`: parse `tsconfig.test.json`; assert exact `compilerOptions` values from spec behaviour 4 and exact `include == ["test"]`.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_page_tests_and_loader_use_node_vm`: read `load.ts`; assert `import * as vm from "node:vm"`, `vm.createContext({})`, `new URL(\`../${name}.js\`, import.meta.url)`, `export function load(...names: string[]): any`, and `export function plain<T>(value: T): T` are present; assert the four test files exist and each contains `from "node:test"`, `from "node:assert/strict"`, `load("<name>")`, and the named function under test. Proves spec behaviours 5, 6, and 18.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_package_json_test_script_runs_strict_and_page_tests`: parse `package.json`; assert `scripts.test` is exactly the approved string and `scripts.build` is unchanged. Proves spec behaviour 7.
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_page_tests_cover_named_behaviours`: assert `errorText`, `learnerListError`, `COLUMN_ORDER`, `neighbours`, `chatVisible`, `whoLabel`, and `tokenMessage` appear in the corresponding test files with the request-id, null, empty-graph, both-directions, admin/view-as, and token cases above. Proves spec behaviours 9, 10, 11, and 12.
- [ ] `tests/test_aws_assist_frontend_4.py::test_package_json_pins_and_scripts` passes with the new script.
- [ ] Observable: `npm --prefix aws-assist-ui/web test` exits 0 and runs the strict build, page-test compile, `node --test dist/test/*.test.js`, and `node build.mjs --check`. Proves spec behaviour 8.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_5.py tests/test_aws_assist_frontend_4.py -v
npm --prefix aws-assist-ui/web test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Run the web tests in CI
<!-- phase: 4 -->
<!-- targets: .github/workflows/deploy.yaml, tests/test_aws_assist_frontend_5.py -->
<!-- frozen: aws-assist-ui/web/**, tests/test_aws_assist_frontend_4.py -->

**Goal:** The deploy workflow installs and runs the AWS assist web tests immediately after the s3-storage test step.

**Changes:**
- `.github/workflows/deploy.yaml`: insert these two steps immediately after the step named `Test s3-storage` and before the next existing step:
  ```yaml
  - name: Install test dependencies (aws-assist-ui web)
    working-directory: aws-assist-ui/web
    run: npm ci

  - name: Test aws-assist-ui web
    working-directory: aws-assist-ui/web
    run: npm test
  ```
  Preserve the file’s existing indentation and step ordering.
- `tests/test_aws_assist_frontend_5.py`: add `test_deploy_workflow_runs_web_tests_after_s3_storage`:
  - read `.github/workflows/deploy.yaml`;
  - assert `re.search(r"- name: Install test dependencies \(aws-assist-ui web\)\n\s+working-directory: aws-assist-ui/web\n\s+run: npm ci", text)` matches;
  - assert `re.search(r"- name: Test aws-assist-ui web\n\s+working-directory: aws-assist-ui/web\n\s+run: npm test", text)` matches;
  - assert the index of `name: Test s3-storage` is less than the index of `Install test dependencies (aws-assist-ui web)`, which is less than the index of `Test aws-assist-ui web`. Proves spec behaviour 16.

**Definition of done:**
- [ ] `tests/test_aws_assist_frontend_5.py`, `test_deploy_workflow_runs_web_tests_after_s3_storage`: the two steps exist with `working-directory: aws-assist-ui/web`, `npm ci` and `npm test`, in the required order after `Test s3-storage`.
- [ ] Observable: `python -m pytest tests/test_aws_assist_frontend_5.py -v` exits 0 with the workflow test included.

**Verify:**
```bash
python -m pytest tests/test_aws_assist_frontend_5.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Strict mode can expose missed annotations in `main.ts`, `layout.ts`, or `drawers.ts`; Phase 1’s `npm test` and Phase 2’s strict `npm test` catch this before the page is accepted.
- Source-text tests are brittle around `anchorNode` and `api`; Phase 1 runs the exact named existing tests so they fail immediately if the expected source shape drifts.
- The vm loader must preserve one shared context and `plain()` must JSON-copy arrays; Phase 3’s `npm test` catches a missing `node:vm` loader or a `deepStrictEqual` failure.
- The committed page can accidentally change beyond the moved comment; Phase 2’s approved-tag index diff test catches any extra line.
- The CI workflow can put the new steps in the wrong order or omit `working-directory`; Phase 4’s pytest regex and ordering assertion catch that.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/062-aws-assist-frontend-piece-5-strict/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/062-aws-assist-frontend-piece-5-strict`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

