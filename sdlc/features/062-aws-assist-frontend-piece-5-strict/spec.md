<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-5@3b60eac -->
## Summary
Piece 5 turns on strict TypeScript for the AWS assist web sources, adds global API/interface types, and adds offline TypeScript page tests for the pure errors, layout, tutor-visibility, and accounts-label functions. It wires those tests into `npm --prefix aws-assist-ui/web test` and runs that command in CI after the s3-storage test. The served page’s behavior is unchanged; the built page differs from piece 4’s only by one moved comment.

## Behaviour
1. Given `aws-assist-ui/web/tsconfig.json`, when parsed, then `compilerOptions.strict` is `true` and every other compiler option is unchanged from piece 4.
2. Given `aws-assist-ui/web/src/types.ts`, when read, then it declares `Me`, `GraphNode`, `Edge`, `GraphError`, `Graph`, `GraphData`, `Citation`, `ClusterEvidence`, `CheckQuestion`, `Answer`, `Conversation`, `Message`, `QuizOutcome`, `DomainProgress`, `Progress`, `LearnerRow`, `ApiError`, and the merged `Document` interface, and contains no `import` or `export`.
3. Given `aws-assist-ui/web/build.mjs`, when `ORDER` is read, then it does not contain `"types"`.
4. Given `aws-assist-ui/web/tsconfig.test.json`, when parsed, then it has `target` `ES2022`, `module` and `moduleResolution` `nodenext`, `lib` `["ES2022"]`, `rootDir` `test`, `outDir` `dist/test`, `strict` true, `skipLibCheck` true, `types` `["node"]`, and `include` `["test"]`.
5. Given `aws-assist-ui/web/test/load.ts`, when `load(...names)` is called, then it runs each `dist/<name>.js` in one `node:vm` context in the given order and returns that context.
6. Given a value, when `plain(value)` is called, then it returns a JSON copy so `assert.deepStrictEqual` can compare the context’s arrays with ordinary arrays.
7. Given `aws-assist-ui/web/package.json`, when the scripts are read, then `test` is `tsc -p . && tsc -p tsconfig.test.json && node --test dist/test/*.test.js && node build.mjs --check` and `build` is unchanged.
8. Given `npm --prefix aws-assist-ui/web test`, when run offline, then it exits 0 after the strict build, the page-test compile, the four `node --test` page-test files, and the committed-page freshness check.
9. Given `errors.test.ts`, when run, then `errorText` is covered with and without a request id, with a thrown string, and with null, and `learnerListError` is covered.
10. Given `layout.test.ts`, when run, then columns are in `COLUMN_ORDER` sorted by label, curves are drawn only between placed nodes, an empty graph lays out as 0 by 0, and `neighbours` returns each neighbour once in both directions.
11. Given `tutor.test.ts`, when run, then `chatVisible` is covered for a learner, an admin with a view-as name, an admin without a view-as name, and nobody.
12. Given `accounts.test.ts`, when run, then `whoLabel` is covered for a learner, an admin, logged out, and an empty name, and `tokenMessage` is covered.
13. Given `aws-assist-ui/index.html` rebuilt from the sources, when compared with piece 4’s approved tag, then it differs only by the moved `errorText` comment.
14. Given `aws-assist-ui/web/src/errors.ts`, when read, then the comment `// An error as the page shows it: the message, then the request id ...` is above `errorText`; given `aws-assist-ui/web/src/tutor.ts`, when read, then that comment is not above `chatVisible`.
15. Given `aws-assist-ui/web/src/accounts.ts`, when searched, then it contains no `querySelector<`.
16. Given `.github/workflows/deploy.yaml`, when read after the `Test s3-storage` step, then it has `Install test dependencies (aws-assist-ui web)` running `npm ci` and `Test aws-assist-ui web` running `npm test`, both with `working-directory: aws-assist-ui/web`.
17. Given the named existing tests, when the suite runs, then `test_aws_assist_frontend_4.py::test_package_json_pins_and_scripts` expects the new `test` script, `::test_tsconfig_options` expects `strict` true, `::test_only_named_existing_tests_changed` and its `NAMED` set are removed, the two anchor tests find `async function anchorNode(node: GraphNode)`, and `test_api_copies_x_request_id_header_on_error` reads `api` from `INDEX` between `"    async function api(path, options = {}) {"` and the next `"\n    }\n"` with no annotation stripping.
18. Given `tests/test_aws_assist_frontend_5.py`, when run, then it checks the strict tsconfig, the page-test tsconfig, `types.ts`, the four test files and `load.ts` using `node:vm`, the `test` script, the moved comment, `accounts.ts`’s no `querySelector<`, and the two `deploy.yaml` steps.
19. Given `python -m pytest -q`, when run, then the whole suite passes with the existing tests and the new tests.

## Interfaces

`aws-assist-ui/web/tsconfig.json`:
```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM"],
    "rootDir": "src",
    "outDir": "dist",
    "strict": true,
    "skipLibCheck": true,
    "types": []
  },
  "include": ["src"]
}
```
Only `strict` changes to `true`.

`aws-assist-ui/web/src/types.ts` (new; global script, no `import`/`export`; not in `build.mjs`’s `ORDER`):
```ts
interface Me { name: string | null; admin: boolean; }

interface GraphNode {
  id: string;
  kind: string;
  label: string;
  flags?: string[];
  detail?: Record<string, any>;
}

interface Edge { from: string; to: string; label?: string; }

interface GraphError { step: string; error: string; }

interface Graph {
  region?: string;
  nodes?: GraphNode[];
  edges?: Edge[];
  errors?: GraphError[];
}

interface GraphData {
  generated?: string;
  regions?: string[];
  graphs: Graph[] | Record<string, Graph>;
}

interface Citation { chunk_id: string; source: string; tool?: string | null; }

interface ClusterEvidence { node_id: string; why: string; }

interface CheckQuestion {
  question: string;
  options: string[];
  answer_index: number;
  explanation: string;
}

interface Answer {
  [key: string]: unknown;
  // every models.TutorAnswer field, all optional
}

interface Conversation {
  id: string;
  mode: string;
  title: string;
  node_id: string | null;
  created_at: string;
}

interface Message {
  id: number;
  conversation_id: string;
  question: string;
  answer: Answer;
  quiz_choice: string | null;
  created_at: string;
}

interface QuizOutcome {
  correct: boolean;
  answer_index: number;
  explanation?: string;
}

interface DomainProgress {
  domain: string;
  weight: number;
  quiz_correct: number;
  quiz_total: number;
  topics_seen: number;
}

interface Progress { domains?: DomainProgress[]; }

interface LearnerRow { name: string; disabled: boolean; role?: string; }

interface ApiError extends Error {
  status?: number;
  request_id?: string;
}

// Merged into the DOM's Document; chosen first so every id the page asks for is in its own markup.
interface Document {
  getElementById(elementId: string): HTMLElement;
}
```

`aws-assist-ui/web/src/layout.ts`:
```ts
interface PlacedNode { /* fields required by existing layout() */ }
interface PlacedEdge { /* fields required by existing layout() */ }
interface ColumnTitle { /* fields required by existing layout() */ }
interface Layout { /* what layout() returns */ }

const COLUMN_TITLES: Record<string, string>;

function layout(/* existing parameters */): Layout;
```

`aws-assist-ui/web/src/main.ts`:
```ts
async function api<T = any>(path: string, options: any = {}): Promise<T>;

let current: Graph | null;
let data: GraphData | null;
let selectedRegion: string | null;
let currentMe: Me | null;

// catch (error: any)
// data = await response.json() as GraphData;
// use ! where the code has already set the value: current!, data!, currentMe!, citation.tool!, document.querySelector("#learner-token")!
// casts use as HTMLInputElement, as HTMLSelectElement, as HTMLElement | null, as NodeListOf<HTMLElement>
// never the generic querySelector<...>() forms
```

`aws-assist-ui/web/src/accounts.ts`:
```ts
declare function api(path: string, options?: any): Promise<any>;

// regionOfNode iterates:
(data && data.graphs as Graph[]) || []

// no querySelector<...>() anywhere in this file
```

`aws-assist-ui/web/tsconfig.test.json` (new):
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

`aws-assist-ui/web/test/load.ts` (new):
```ts
export function load(...names: string[]): any;
export function plain<T>(value: T): T;
```
`load` reads each `dist/<name>.js` with `new URL(\`../${name}.js\`, import.meta.url)` and runs the files in one `vm.createContext({})` in the given order, returning the context.

`aws-assist-ui/web/test/errors.test.ts`, `aws-assist-ui/web/test/layout.test.ts`, `aws-assist-ui/web/test/tutor.test.ts`, `aws-assist-ui/web/test/accounts.test.ts` (new):
```ts
// node:test + node:assert/strict
// each file loads only its own script with load()
```

`aws-assist-ui/web/package.json`:
```json
{
  "scripts": {
    "build": "tsc -p . && node build.mjs",
    "test": "tsc -p . && tsc -p tsconfig.test.json && node --test dist/test/*.test.js && node build.mjs --check"
  }
}
```

`.github/workflows/deploy.yaml`:
```yaml
- name: Install test dependencies (aws-assist-ui web)
  working-directory: aws-assist-ui/web
  run: npm ci

- name: Test aws-assist-ui web
  working-directory: aws-assist-ui/web
  run: npm test
```
These steps come after `Test s3-storage`.

## Out of scope
- Any change to page behavior, layout, styling, element ids, SVG geometry, routes, server behavior, or the diagram/tutor/accounts features beyond type annotations and tests.
- New runtime behavior from the types; the changes are type-only apart from the approved test and build-script work.
- A bundler or framework, new Python dependencies, new JavaScript runtime dependencies, web fonts, CDN assets, deployment exposure changes, or multi-replica changes.
- New tests outside `tests/test_aws_assist_frontend_5.py` and `aws-assist-ui/web/test/`, or changes to existing tests other than the ones named in the approved design.
- Editing `aws-assist-ui/index.html` by hand.

## Open questions
None.
