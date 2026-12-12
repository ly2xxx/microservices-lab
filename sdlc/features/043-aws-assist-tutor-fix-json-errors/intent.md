<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor-fix.md#fix,docs/aws-assist-tutor-fix.md#facts-the-plan-must-not-guess@e402399 -->
# Intent: AWS assist tutor JSON errors and Secret-change restart

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Users and operators of the AWS assist tutor can receive non-JSON error responses when the history store or another handler path fails, and an unreachable database can hang a request instead of failing promptly. The diagnostic traceback is not predictably exposed for operators to find. Deploys also rotate the database password in the Secret, but a normal redeploy can leave the pod running with the old Secret values, so the tutor keeps failing against the database after deployment.

## Outcome
In `aws-assist-ui`, every handled request error returns a JSON body that names only the exception class, while the full traceback is available in the pod log and database connection attempts fail fast instead of hanging. A redeploy that changes the Secret restarts the pod so it reads the new token and database URL, and the README explains how to find the traceback and why the restart happens. Existing successful page and API responses, including the current no-database 503 behavior, keep their behavior.

## Done when
- A `psycopg` error from the history store produces a 503 JSON body `{"error": "history store error: <Class>"}`; the full traceback goes to the pod log; the original exception message does not appear in the response; the existing no-`DATABASE_URL` 503 stays unchanged.
- An unexpected exception during a handled request produces a 500 JSON body `{"error": "internal error: <Class>"}`; the traceback is logged; the exception message does not appear in the response; if a response has already started, only the traceback is logged and no second response is attempted.
- An unreachable Postgres database fails within 10 seconds instead of hanging the request.
- The applied Deployment's pod template has an `aws-assist-ui/secret-sha256` annotation of 64 hex characters with no `__SECRET_SHA256__` placeholder; different token/database URL inputs produce different hashes, identical runs produce the same hash, and the raw token never appears in the annotation.
- `aws-assist-ui/README.md` has a `## Troubleshooting` section explaining the 503/500 class-name errors, the `kubectl logs -n aws-assist deploy/aws-assist-ui` command, and that a redeploy restarts the pod when the Secret changes.
- The existing tests still pass.

## Not in scope
- Changing the page or its existing `body.error` display.
- Changing routes beyond wrapping their error handling, or altering successful response bodies.
- Adding retries, fallbacks, or database connection behavior beyond the 10-second timeout.
- Changing how `db.sh` creates passwords or introducing a new secret-rotation process.
- Adding dependencies, settings, secrets, variables, or tests that read git history.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor-fix.md#fix`
- `docs/aws-assist-tutor-fix.md#facts-the-plan-must-not-guess`

