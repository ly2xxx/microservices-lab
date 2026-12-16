<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-frontend.md#rules-for-every-piece,docs/aws-assist-frontend.md#facts-the-plan-must-not-guess,docs/aws-assist-frontend.md#done,docs/aws-assist-frontend.md#piece-4@9453507 -->
# Intent: AWS assist frontend piece 4: The page builds from TypeScript

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Maintainers of the AWS assist UI page edit a single HTML file with a large inline script; there is no type checking before the page is committed, so mistakes surface only when tests or users hit them. Because the committed page is also the served artifact, it is easy for the page and its source to drift. This costs review time and makes ordinary page changes riskier than they should be.

## Outcome
The AWS assist UI page is built from global TypeScript sources under `aws-assist-ui/web/src` into the same self-contained page served today. `aws-assist-ui/web` owns the package, TypeScript configuration, template and build/check commands; `aws-assist-ui/index.html` remains committed and served but is only ever produced by the build. Contributors can build the page reproducibly, and the test suite fails if the committed page is stale.

## Done when
- `aws-assist-ui/web` has the pinned TypeScript 7.0.2 and `@types/node` 22.20.8 package and lockfile, the approved `tsconfig.json`, the `index.html` template containing `/*@app*/`, and the six global-script sources in the approved order.
- `npm --prefix aws-assist-ui/web run build` writes a committed `aws-assist-ui/index.html` containing one inline `<script>` and no `<script src>` or `<link`.
- `npm --prefix aws-assist-ui/web test` passes and fails, telling the maintainer to run the build, when the committed page differs from a fresh build.
- The five source-text tests named in the approved piece read the joined TypeScript sources with unchanged assertions, while every test that executes the page keeps reading `aws-assist-ui/index.html`.
- `aws-assist-ui/index.html` is build output only, never hand-edited, and the Dockerfile and `.dockerignore` are unchanged.
- The existing tests still pass.

## Not in scope
Changing the page’s behaviour, element ids, layout or styles; adding a bundler, framework, CDN, web font or new Python dependency; changing the Docker image contents or deployment; editing `aws-assist-ui/index.html` by hand; moving page tests to TypeScript, which begins in piece 5.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-frontend.md#rules-for-every-piece`
- `docs/aws-assist-frontend.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-frontend.md#done`
- `docs/aws-assist-frontend.md#piece-4`

