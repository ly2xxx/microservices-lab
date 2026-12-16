<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-5@f1bf717 -->
# Intent: Strict types and page tests for the AWS assist frontend

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The AWS assist page's TypeScript sources compile without strict type checking, and its pure page functions have no TypeScript tests. Maintainers changing the page cannot catch type drift or pure-function regressions until a broader test run or a broken page, which makes frontend changes riskier and slower to trust.

## Outcome
The `aws-assist-ui/web` sources compile under `strict` TypeScript with shared types for the API JSON, while the served page's behavior is unchanged: the build differs from piece 4's only by one moved comment. The page's pure functions for errors, layout, tutor visibility, and accounts labels have offline tests run through the normal web test command, and CI runs that command.

## Done when
- `aws-assist-ui/web/tsconfig.json` has `strict: true` with no other compiler-option change, and `src/types.ts` declares the approved API/interface types without `import`/`export` and without joining `build.mjs`'s `ORDER`.
- The compiled sources still build to the committed page: `aws-assist-ui/index.html` is the build output and differs from piece 4's by only the moved `errorText` comment.
- `npm --prefix aws-assist-ui/web test` passes, running the strict build, the page-test compile, `node --test` for the errors/layout/tutor/accounts tests, and the committed-page freshness check.
- `.github/workflows/deploy.yaml` runs `npm ci` and `npm test` for `aws-assist-ui/web` after the s3-storage test.
- `tests/test_aws_assist_frontend_5.py` covers the strict config, the page-test tsconfig, `types.ts`, the test files and vm loader, the test script, the moved comment, `accounts.ts`'s no-generic-`querySelector` rule, and the workflow steps.
- The existing tests still pass.

## Not in scope
- Any change to page behavior, layout, styling, element ids, SVG geometry, routes, server behavior, or the diagram/tutor/accounts features beyond type annotations and tests.
- New runtime behavior from the types; the changes are type-only apart from the approved test and build-script work.
- A bundler or framework, new Python dependencies, new JavaScript runtime dependencies, web fonts, CDN assets, deployment exposure changes, or multi-replica changes.
- New tests outside `tests/test_aws_assist_frontend_5.py` and `aws-assist-ui/web/test/`, or changes to existing tests other than the ones named in the approved design.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-frontend.md#rules-for-every-piece`
- `docs/aws-assist-frontend.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-frontend.md#done`
- `docs/aws-assist-frontend.md#piece-5`

