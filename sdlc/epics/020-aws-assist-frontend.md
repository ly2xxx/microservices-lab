# AWS assist front-end: status

Design: [`docs/aws-assist-frontend.md`](../../docs/aws-assist-frontend.md) · Base branch: `epic/aws-assist-frontend` (one pull request into `main` at the end) · State: in progress

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: HTTPS or nothing | 058-aws-assist-frontend-piece-1-https | #466, #471, #473 | #474 | merged |
| 2: Admins are accounts | 059-aws-assist-frontend-piece-2-admins | #476 | #481 | merged |
| 3: The tutor and its store hold up | 060-aws-assist-frontend-piece-3-the | #483 | #488 | merged |
| 4: The page builds from TypeScript | 061-aws-assist-frontend-piece-4-the | #490 | #495 | merged |
| 5: Strict types and page tests | 062-aws-assist-frontend-piece-5-strict | #497 | #502 | merged |
| 6: Who is logged in | | | | planned |
| 7: Survey-sheet look | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the pipeline's pull request is open),
`merged`.

## Decisions

- Asked for: move the AWS assist front-end to TypeScript and make it clear who is logged in; start with the QA run's
  security findings (47/100, grade D, on `main` 991aaf3), and fold in its seven code-review findings.
- Chosen by the user: admins are accounts (a `role` on `learners`); HTTPS or no public load balancer; TypeScript
  compiled with plain `tsc` and inlined into a committed `index.html`; a fresh visual direction.
- Made here: `/api/me` keeps its shape (a named admin has a name; no `role` field, so a dozen exact assertions stay);
  the master key stays a machine-only credential for aws-assist-tools and aws-assist-mcp; the first admin is created
  with it; an admin can't disable or reset their own account; per-learner lock for the daily limit (one replica);
  TypeScript 7.0.2 pinned, global scripts (no bundler), found by a prototype that passed 1318 of 1323 tests unchanged;
  the "survey sheet" look from the frontend-design skill. Context7 was not reachable: the controller's TLS annotations
  come from its v3.7.1 docs and the TypeScript facts from the installed packages.

## Next

Start piece 6 (prototyped: 7 named test changes, whole suite 1432, 23 page tests; checked in Chromium with a mocked API).

## Deviations and follow-ups

- Piece 1 (feature 058): prototyped before planning (6 tests + 1 README pin, all named), planned once, built in three
  phases (#467, #468, #469). Deviations: the manifest placeholder rides the existing `sed`, repository-root paths kept,
  the deploy tests reuse the existing fake kubectl, the README test reads `aws-assist-ui/README.md`. Gitleaks flagged
  the made-up invalid ARN in the tests, then the build log that quoted it: both fingerprints in `.gitleaksignore`
  (#470, #472), verified again (#471, #473). Review concern taken into piece 2: the cookie is `Secure` for any ARN, even
  when no public Service is applied. Not covered by checks: a real NLB with an ACM certificate (needs a certificate and
  DNS). Whole Python suite: 1343.
- Piece 2 (feature 059): prototyped (the 10 tests it updates named in the design), planned once, built in four phases
  (#477 to #480), verified and scanned clean on the first run. Deviations: Postgres rows are `dict_row` dicts, so
  `Learner(**row)` rather than the plan's `row[4]` (the test's fake cursor returns dicts); the curl example's JSON has
  spaces to match the plan's own README test; the README's login paragraphs and routes table were corrected to match.
  Review: concerns 1 (`verify_token` dropping `role`) and 2 (Secure condition broader than dev) checked and not real
  (`verify_token` keeps every column but the hash; `up.sh` accepts only dev or production); concern 3 (Postgres role
  paths untested) taken into piece 3. Whole Python suite: 1373.
- Piece 3 (feature 060): prototyped (no existing test broken), planned once, four phases (#484 to #487), verified and
  scanned clean first time. The plan guessed several shapes; the build followed the code and logged each: the
  transport catch is `Exception` (an unreachable server raises an `ExceptionGroup`, shown in the build log; the frozen
  no-server test needs it), `_call_tool` returns the MCP result dict and a dict without `content`/`isError` passes
  through (a frozen test), `_ask` stays a `Handler` method, the cache key stays `value`, the repository's `AwsError`
  rather than botocore, store.py unchanged in phase 4 (piece 2 already returned `role`). Review concerns: `graph.py`
  "narrower" safety net is not a regression (`_guarded` only ever caught `AwsError`); the `Exception` catch is
  deliberate. Follow-up (not in any piece): an end-to-end test that two parallel asks at the daily limit store one
  message and answer 429 to the other; tests for empty content and a missing `calls` key. Whole Python suite: 1409.
- Piece 4 (feature 061): prototyped (the 5 source-text tests it updates named), planned once, four phases (#491 to
  #494), verified and scanned clean first time. Deviations: `const $` moved with `main.ts`'s block (it is used only
  there); `test_aws_assist_workspace_1.py::test_api_copies_x_request_id_header_on_error` strips the `: any` annotations
  before running `api` in node; the built-page test skips `dist/`; the first phase-2 check failed on the test's own
  declaration list (the constants between `COLUMN_ORDER` and `SVG_NS`), fixed in the test. Review: "meets the spec with
  concerns" on a truncated diff; the one concrete concern, the request-id comment above `chatVisible` instead of
  `errorText`, is moved in piece 5. Two tests diff against piece 4's approved tag; piece 5 removes the one that pins
  the changed test files. Whole Python suite: 1423.
- Piece 5 (feature 062): prototyped (the 6 test changes named), planned once, four phases (#498 to #501), verified and
  scanned clean first time. Deviations: the plan put `regionOfNode` in `accounts.ts` (it is in `layout.ts`); its
  tutor test wanted `false` for an admin viewing as a learner, where `chatVisible` returns `true` (the test asserts the
  code); `ctx.COLUMN_ORDER` is not a context property, read with `vm.runInContext`. The phase-4 pull request first
  failed its check because the workflow file was left uncommitted; added on the same branch. Review: "meets the spec
  with concerns" (diff truncated); the unused `ApiOptions` interface goes in piece 6. Whole Python suite: 1433.
